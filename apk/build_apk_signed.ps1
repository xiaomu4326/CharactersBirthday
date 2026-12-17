# CharactersBirthday —— 带签名的 Android 多架构构建脚本
#
# 为什么需要它：`flet build` 每次重新渲染 android 工程时，签名配置来自环境变量；
# 少了这几个变量就会退回 debug 签名，装到「已安装正式签名版本」的手机上会报
# INSTALL_FAILED_UPDATE_INCOMPATIBLE。
#
# 用法（在仓库任意位置执行）：
#   pwsh -File apk/build_apk_signed.ps1
#   pwsh -File apk/build_apk_signed.ps1 -KeystoreInfo "D:\keys\charactersbirthday-keystore-info.txt"
#   pwsh -File apk/build_apk_signed.ps1 -KeystoreInfo "..." -Arch x86_64      # 只构建指定架构
#   pwsh -File apk/build_apk_signed.ps1 -KeystoreInfo "..." -DryRun          # 只校验口令/版本/架构，不构建
#
# 默认依次构建 arm64-v8a（Android 真机）与 x86_64（模拟器 / Intel 设备）两个架构，
# 产物按架构区分命名并复制到 dist/：
#   dist/CharactersBirthday-v<版本>-arm64-v8a.apk
#   dist/CharactersBirthday-v<版本>-x86_64.apk
#
# 说明文件格式：由 keytool 生成时写入的 txt，含一行「store 口令：xxxx」。
# 口令不进仓库：本脚本只保存说明文件的路径（通过参数或环境变量传入）。

param(
    # keystore 说明文件路径；也可用环境变量 CHARACTERSBIRTHDAY_KEYSTORE_INFO 指定
    [string]$KeystoreInfo = $env:CHARACTERSBIRTHDAY_KEYSTORE_INFO,

    # keystore 路径；留空则取说明文件同目录下的 charactersbirthday-release.jks
    [string]$Keystore,

    # 要构建的架构；默认同时构建 arm64-v8a 与 x86_64
    [string[]]$Arch = @('arm64-v8a', 'x86_64'),

    # 命名产物输出目录；留空则用仓库根目录下的 dist
    [string]$OutDir,

    # 只做校验，不真正构建
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot      # apk/ 的上一级 = 仓库根
if (-not $OutDir) { $OutDir = Join-Path $repo 'dist' }
$Arch = @($Arch | Select-Object -Unique)
$supportedArch = @('arm64-v8a', 'x86_64')

if (-not $KeystoreInfo) {
    Write-Host "缺少 keystore 说明文件路径。" -ForegroundColor Yellow
    Write-Host '请用 -KeystoreInfo "<路径>\charactersbirthday-keystore-info.txt" 指定，'
    Write-Host '或设置环境变量 CHARACTERSBIRTHDAY_KEYSTORE_INFO。'
    exit 2
}
if (-not (Test-Path -LiteralPath $KeystoreInfo)) {
    Write-Host "说明文件不存在：$KeystoreInfo" -ForegroundColor Red
    exit 2
}

# 版本号来自 apk/pyproject.toml（与 APP_VERSION 保持同步），用于命名产物
$projectFile = Join-Path $repo 'apk\pyproject.toml'
$projectText = Get-Content -LiteralPath $projectFile -Raw -Encoding UTF8
$version = ([regex]::Match($projectText, '(?m)^version\s*=\s*"([^"]+)"')).Groups[1].Value.Trim()
if (-not $version) {
    Write-Host "读不到 $projectFile 里的 version。" -ForegroundColor Red
    exit 2
}
foreach ($a in $Arch) {
    if ($supportedArch -notcontains $a) {
        Write-Host "不支持的架构：$a（支持：$($supportedArch -join '、')）" -ForegroundColor Red
        exit 2
    }
}

# 从说明文件里读出口令与 alias（口令只在内存里，不落盘）
$info = Get-Content -LiteralPath $KeystoreInfo -Raw -Encoding UTF8
$storePass = ([regex]::Match($info, 'store 口令：(.+)')).Groups[1].Value.Trim()
$alias = ([regex]::Match($info, 'alias\s*：(.+)')).Groups[1].Value.Trim()
$ksFromInfo = ([regex]::Match($info, 'keystore\s*：(.+)')).Groups[1].Value.Trim()

if (-not $Keystore) {
    $Keystore = if ($ksFromInfo) { $ksFromInfo } else {
        Join-Path (Split-Path -Parent $KeystoreInfo) 'charactersbirthday-release.jks'
    }
}
if (-not $storePass) { Write-Host "说明文件里没读到「store 口令：」。" -ForegroundColor Red; exit 2 }
if (-not $alias) { $alias = 'charactersbirthday' }
if (-not (Test-Path -LiteralPath $Keystore)) {
    Write-Host "keystore 不存在：$Keystore" -ForegroundColor Red; exit 2
}

$env:FLET_ANDROID_SIGNING_KEY_STORE = $Keystore
$env:FLET_ANDROID_SIGNING_KEY_ALIAS = $alias
$env:FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD = $storePass
$env:FLET_ANDROID_SIGNING_KEY_PASSWORD = $storePass

Write-Host "keystore : $Keystore"
Write-Host "alias    : $alias"
Write-Host "口令     : 已读取（长度 $($storePass.Length)，不回显）"
Write-Host "version  : $version"
Write-Host "arch     : $($Arch -join ', ')"
foreach ($a in $Arch) {
    Write-Host ("output   : {0}" -f (Join-Path $OutDir "CharactersBirthday-v$version-$a.apk"))
}

if ($DryRun) {
    Write-Host 'DryRun：环境变量与参数已就绪，未执行构建。' -ForegroundColor Green
    exit 0
}

# flet 可能不在 PATH 里；找不到时回退到当前用户的 Python Scripts 目录
$flet = $null
$fletCmd = Get-Command flet -ErrorAction SilentlyContinue | Select-Object -First 1
if ($fletCmd) { $flet = $fletCmd.Source }
if (-not $flet) {
    $candidates = @(
        (Join-Path $env:APPDATA 'Python\Python314\Scripts\flet.exe'),
        (Join-Path $env:APPDATA 'Python\Python313\Scripts\flet.exe'),
        (Join-Path $env:APPDATA 'Python\Python312\Scripts\flet.exe')
    )
    $flet = $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
}
if (-not $flet) {
    Write-Host '找不到 flet 命令；请先安装 Flet 并确保 flet 在 PATH 中。' -ForegroundColor Red
    exit 2
}

# 构建环境：Flutter 自带的 Kotlin 解析不了 JDK 25，必须显式指定 JDK 17；
# TEMP 指到仓库内，避开系统临时目录的权限问题。
$jdk17 = @(
    'C:\Users\Administrator\java\17.0.13+11',
    'C:\Program Files\Eclipse Adoptium\jdk-17.0.21.9-hotspot'
) | Where-Object { Test-Path (Join-Path $_ 'bin\java.exe') } | Select-Object -First 1

if (-not $jdk17) {
    Write-Host "没找到 JDK 17，请用 flutter config --jdk-dir 指定后重试。" -ForegroundColor Red
    exit 2
}

$tmp = Join-Path $repo '.buildtmp'
New-Item -ItemType Directory -Path $tmp -Force | Out-Null
$env:TEMP = $tmp
$env:TMP = $tmp
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

$gp = Join-Path $env:USERPROFILE '.gradle\gradle.properties'
$hasGp = Test-Path -LiteralPath $gp
if ($hasGp) { $gpBackup = [System.IO.File]::ReadAllBytes($gp) }

# 已下载过的 Flutter 依赖不再重复下载（离线/代理不稳时避免构建卡在下载任务）
$initDir = Join-Path $env:USERPROFILE '.gradle\init.d'
$initFile = Join-Path $initDir 'zz-flet-download-skip.gradle'
$hadInit = Test-Path -LiteralPath $initFile
if ($hadInit) { $initBackup = [System.IO.File]::ReadAllBytes($initFile) }
$initScript = @'
allprojects { proj ->
    proj.afterEvaluate {
        proj.tasks.matching { t -> t.name.startsWith('downloadDistArchive_') || t.name.startsWith('downloadDartBridge_') }
            .configureEach { t -> try { if (t.hasProperty('dest') && t.dest != null && t.dest.exists()) { t.enabled = false } } catch (ignored) { } }
    }
}
'@

$failure = 0
$builtApks = @()
try {
    if ($hasGp) {
        # 用户级配置里可能把 JDK 固定在 25，临时改成本机的 17，构建后还原
        $text = [System.IO.File]::ReadAllText($gp)
        $replaced = $text -replace '(?m)^org\.gradle\.java\.home=.*$',
            ('org.gradle.java.home=' + $jdk17.Replace('\', '/'))
        [System.IO.File]::WriteAllText($gp, $replaced, (New-Object System.Text.UTF8Encoding($false)))
    }
    New-Item -ItemType Directory -Path $initDir -Force | Out-Null
    [System.IO.File]::WriteAllText($initFile, $initScript, (New-Object System.Text.UTF8Encoding($false)))
    New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

    foreach ($arch in $Arch) {
        Write-Host ''
        Write-Host "==== 构建 $arch ====" -ForegroundColor Cyan
        Push-Location (Join-Path $repo 'apk')
        try {
            & $flet build apk . --arch $arch --yes --skip-flutter-doctor
            $code = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        if ($code -ne 0) { throw "flet build 失败（arch=$arch，exit=$code）" }

        $built = Join-Path $repo 'apk\build\apk\CharactersBirthday.apk'
        if (-not (Test-Path -LiteralPath $built)) { throw "找不到构建产物：$built" }
        $name = "CharactersBirthday-v$version-$arch.apk"
        $target = Join-Path $OutDir $name
        Copy-Item -LiteralPath $built -Destination $target -Force
        $sizeMB = (Get-Item -LiteralPath $target).Length / 1MB
        Write-Host ("产物: {0} ({1:N1} MB)" -f $target, $sizeMB) -ForegroundColor Green
        $builtApks += $target
    }

    # 校验每个 APK 的正式签名
    $signer = Join-Path $env:LOCALAPPDATA 'Android\Sdk\build-tools\34.0.0\apksigner.bat'
    if (-not (Test-Path -LiteralPath $signer)) { $signer = 'C:\Users\Administrator\Android\sdk\build-tools\34.0.0\apksigner.bat' }
    if (Test-Path -LiteralPath $signer) {
        foreach ($apk in $builtApks) {
            Write-Host "校验签名: $apk"
            $verifyOut = & $signer verify --print-certs $apk 2>&1
            $verifyCode = $LASTEXITCODE
            $verifyOut | Where-Object { $_ -match 'certificate DN|certificate SHA-256' } |
                ForEach-Object { '  ' + ($_.ToString().Trim() -replace '^Signer #1 ', '') }
            if ($verifyCode -ne 0) { throw "签名校验失败：$apk" }
        }
    } else {
        Write-Host '未找到 apksigner，跳过签名校验。' -ForegroundColor Yellow
    }
} catch {
    Write-Host ("构建失败：{0}" -f $_.Exception.Message) -ForegroundColor Red
    $failure = 1
} finally {
    if ($hasGp) { [System.IO.File]::WriteAllBytes($gp, $gpBackup) }
    if ($hadInit) {
        [System.IO.File]::WriteAllBytes($initFile, $initBackup)
    } elseif (Test-Path -LiteralPath $initFile) {
        Remove-Item -LiteralPath $initFile -Force -ErrorAction SilentlyContinue
    }
}

if ($failure -ne 0) { exit 1 }
Write-Host ''
Write-Host "全部完成（$($builtApks.Count) 个架构）：" -ForegroundColor Green
foreach ($apk in $builtApks) { Write-Host "  $apk" }
