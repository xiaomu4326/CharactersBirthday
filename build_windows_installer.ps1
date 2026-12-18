param(
    [string]$Python = "python",
    [string]$Iscc = ""
)

# 一键构建 Windows 桌面版：
#   1. PyInstaller onedir 打包 CharactersBirthday.exe（带应用图标）
#   2. 只复制只读资源（data\lang、icon.png、LICENSE）到 dist\CharactersBirthday\data
#      —— 角色数据/收藏/设置不再放在程序目录，运行时写入 %APPDATA%\CharactersBirthday
#   3. 生成免安装便携 zip：dist\CharactersBirthday-v<版本>-win64.zip
#   4. 用 Inno Setup 6 生成标准安装包：dist\CharactersBirthday-v<版本>-win64-setup.exe
#      （默认安装到 C:\Program Files\CharactersBirthday，需要管理员权限；用户数据在 %APPDATA%\CharactersBirthday）
#
# Inno Setup 6 默认查找路径：
#   %LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
#   C:\Program Files (x86)\Inno Setup 6\ISCC.exe
#   C:\Program Files\Inno Setup 6\ISCC.exe
# 也可以用 -Iscc "完整路径\ISCC.exe" 指定。

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$versionText = Get-Content (Join-Path $root "app\appInfo.py") -Raw -Encoding UTF8
if ($versionText -match 'APP_VERSION\s*=\s*"([^"]+)"') {
    $version = $Matches[1]
} else {
    throw "无法从 app\appInfo.py 读取 APP_VERSION"
}

if (-not $Iscc) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Iscc -or -not (Test-Path $Iscc)) {
    throw "未找到 Inno Setup 6 的 ISCC.exe，请安装 Inno Setup 6 或用 -Iscc 指定路径"
}

$icon = Join-Path $root "installer\app.ico"
$iss = Join-Path $root "installer\CharactersBirthday.iss"
foreach ($required in @($icon, $iss)) {
    if (-not (Test-Path $required)) { throw "缺少构建文件：$required" }
}

$dist = Join-Path $root "dist"
$stage = Join-Path $dist "CharactersBirthday"
$zip = Join-Path $dist "CharactersBirthday-v$version-win64.zip"
$installer = Join-Path $dist "CharactersBirthday-v$version-win64-setup.exe"

Write-Host "== 1/4 PyInstaller ($version) =="
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
& $Python -m PyInstaller --noconfirm --clean CharactersBirthday.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败（exit=$LASTEXITCODE）" }

Write-Host "== 2/4 复制只读资源到 data =="
$destData = Join-Path $stage "data"
New-Item -ItemType Directory -Path $destData -Force | Out-Null
Copy-Item (Join-Path $root "data\lang") (Join-Path $destData "lang") -Recurse -Force
Copy-Item (Join-Path $root "data\icon.png") $destData -Force
Copy-Item (Join-Path $root "data\LICENSE") $destData -Force
# 程序目录 data 只放只读资源；角色数据/收藏/设置位于 %APPDATA%\CharactersBirthday
foreach ($mutable in @("characters_birthday_data.json", "characters_name.json", "favorites.json", "settings.json")) {
    $p = Join-Path $destData $mutable
    if (Test-Path $p) { Remove-Item $p -Force }
}
if (-not (Test-Path (Join-Path $destData "lang\zh.json"))) { throw "语言资源复制失败" }

Write-Host "== 3/4 生成便携 zip =="
Remove-Item $zip -Force -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -CompressionLevel Optimal

Write-Host "== 4/4 Inno Setup 生成安装包 =="
Remove-Item $installer -Force -ErrorAction SilentlyContinue
& $Iscc "/DMyAppVersion=$version" "/DBuildDir=$stage" "/DOutputDir=$dist" "/DIconFile=$icon" $iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup 编译失败（exit=$LASTEXITCODE）" }
if (-not (Test-Path $installer)) { throw "未生成安装包：$installer" }

Write-Host ""
Write-Host "构建完成："
Get-Item $installer, $zip | ForEach-Object {
    Write-Host ("  {0}  ({1:N2} MB)" -f $_.FullName, ($_.Length / 1MB))
}
Write-Host ("  解压目录：{0}" -f $stage)
Write-Host "安装包默认安装到 C:\Program Files\CharactersBirthday；用户数据保存在 %APPDATA%\CharactersBirthday。"
