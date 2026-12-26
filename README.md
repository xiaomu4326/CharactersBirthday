<div align="center">

<img src="apk/assets/icon.png" width="170" alt="角色生日倒计时">

# 角色生日倒计时

**Character Birthday Countdown**

把喜欢的角色生日收进一个小窗口 —— 按生日临近排序，倒计时精确到秒，中 / 英 / 日三语切换。

**中文** · [English](README.en.md)

**Windows 桌面版（Tkinter，零第三方依赖）** · **Android 版（Flet）**

</div>

---

## 功能

| 功能 | 说明 |
| --- | --- |
| 秒级倒计时 | 详情卡每秒刷新 `N天 HH:MM:SS` 直到下一次生日，无需手动刷新 |
| 最近生日 Top 5 | 卡片按剩余天数从近到远排序，支持鼠标滚轮滚动 |
| 全量选择 | 只读下拉框列出全部角色，顺序同样按生日临近排列 |
| 今天生日高亮 | 剩余 0 天时徽章转为暖色 `#D08770`，文案显示「今天」；1 天显示「明天」 |
| 跨天自动重排 | 零点过后自动重建卡片、更新日期与语言文案，不用重启程序 |
| 三语切换 | 右上角「设置」→「语言设置」，点选 中文 / English / 日本語，立即生效并刷新全局文案；**语言选择会被保存，退出重进后保持上次语言**：桌面版写入 `%APPDATA%\CharactersBirthday\settings.json`，APK 写入设备存储的 `app_language` 键（缺失、损坏或非法值回退中文） |
| 闰日兜底 | 2 月 29 日遇到平年自动回退到 2 月 28 日 |
| 设定日期 | 8 月 32 日这类现实中不存在的设定日期同样能倒计时，到 9 月 1 日零点自动翻年 |
| 高分屏适配 | Windows 下调用 `SetProcessDpiAwareness(1)`，避免界面发虚 |
| 生日提醒（仅 APK） | 生日当天 **09:00** 推送系统通知；用 AlarmManager 提前排好闹钟，App 不在前台甚至被杀掉也能响，每个角色排未来 2 次 |
| 生日日历 | 主页顶部「日历」打开月历窗口（APK 为整页）：周一至周日七列，每个日期为**等大的正方形**（桌面 96×96 像素；APK 按屏宽约 48dp、平板封顶 72dp），格内日号下方标注当天生日角色；日期区域可上下滚动（滚动条 / 鼠标滚轮），**星期标题固定置顶**；支持上个月 / 下个月 / 回到本月，今天与有生日日期高亮；只显示真实公历日期，8 月 32 日等虚拟生日不显示，2 月 29 日只在闰年 2 月显示 |
| 设置页 | 右上角「设置」分三类：「角色设置」（添加 / 修改 / 收藏角色管理 / 删除角色）、「语言设置」、「开发者模式」、「关于」 |
| 独立页面（仅 APK） | 设置相关的各个页面（菜单 / 角色设置 / 语言设置 / 添加 / 删除 / 关于）都是**整页**（顶部返回箭头，Android 返回键可逐层退回），不再以小窗浮在主界面上 |
| 关于页 | 应用图标、简介、版本号、许可证摘要（代码 MIT · 数据 CC0 1.0）、可折叠展开的 **MIT License 全文**（默认收起，点「▶ 查看 MIT License 全文」展开只读可滚动全文，再点「▼ 收起 MIT License 全文」收起）、**AI 生成注释（模型：DeepSeek Flash / deepseek-flash）**与指向 GitHub 仓库的链接（点击直接在浏览器打开） |
| 应用内添加角色 | 设置 → 角色设置 →「添加角色」填键名 / 角色名 / 生日；桌面版写回 `%APPDATA%\CharactersBirthday\`，APK 存入设备本地存储 |
| 修改角色信息 | 设置 → 角色设置 →「修改角色信息」搜索并选定角色后改键名 / 角色名 / 生日（改键名即重命名）；桌面版写回 `%APPDATA%\CharactersBirthday\`，APK 把修改存进设备本地存储 |
| 应用内删除角色（多选） | 设置 → 角色设置 →「删除角色」搜索并按复选框多选角色（初始不预选；搜索过滤保留已选；「全选」选中当前筛选结果、「清空选择」清除全部；摘要显示已选数量与名称预览），点「删除」后一次确认批量删除；桌面版同步删除 `%APPDATA%\CharactersBirthday\` 中的记录（写盘失败按原字节回滚），APK 记下「墓碑」后重启也不再显示，并逐个取消已排生日提醒 |
| 设置内搜索角色 | 修改角色信息与收藏角色管理「添加收藏」使用**单选搜索框**：输入键名或显示名称即时筛选（大小写、全半角、长音符号不敏感），点结果或按回车选定，搜索框清空并显示「已选择：名称 · 键名」；无匹配提示「没有找到匹配的角色」。桌面版结果列表最多 5 行可滚动，APK 在搜索框下方显示计数；超过 5 个匹配时结果区固定约 5 行高并在列表内上下滑动，不超过 5 个时按内容自然高度显示。**删除角色**改为带搜索的多选复选框列表：默认不预选，点击复选框可勾选多位（APK 也支持全选当前筛选结果/清空选择），搜索过滤时已选项保留不丢失，摘要显示已选数量与名称预览 |
| 恢复初始设置 | 设置菜单最下方红色按钮「恢复初始设置」：确认后删除添加的角色、清除收藏、撤销修改并还原被删除的默认角色，同时关闭开发者模式、恢复真实时间；**语言保持当前设置不变**。桌面版用内置默认数据 `app/defaultData.py` 覆写 `%APPDATA%\CharactersBirthday` 下的角色 JSON 并删除其中的 `favorites.json`，APK 清空本地存储的 `custom_characters` / `deleted_characters` / `edited_characters` / `favorite_characters` 并用 `data.py` 默认值重建。写盘失败会报错并回滚（桌面版按原字节），成功后弹出完成提示；此操作不可撤销 |
| 空角色快捷添加 | 角色全部删除（0 位）时，主界面预览区标题下方显示一行提示「点我添加角色」，下面放一个强调色「＋ 添加角色」按钮：点击直接跳到「设置 → 角色设置 → 添加角色」页（桌面版直接打开添加页，返回 / Esc 逐层回角色设置、设置；APK 把 设置 → 角色设置 → 添加角色 三层压栈后显示添加页，系统返回逐层退回）；切换语言时提示与按钮文案同步翻译；创建第一位角色后提示与按钮消失，删除最后一位后重新出现 |
| 操作提示 | 添加 / 修改 / 删除角色完成后，无论成功或失败都会弹出提示框（桌面版为系统消息框，APK 为应用内对话框） |
| 收藏分区 | 详情卡点「☆ 收藏」切换收藏。收藏角色独立成区显示在主页 Top 5 上方（标题「★ 我的收藏 · N 位 · 点击卡片选择」，名字前带 ★，收藏之间按生日临近排序，超过 5 个也全部显示）。**不影响下方 Top 5**：始终是全体角色里生日最近的 5 位。若收藏角色本身在 Top 5，会同时出现在收藏区和 Top 5（Top 5 里的那张不带 ★，选中高亮同步）；全部取消收藏后收藏分区消失。下拉框里收藏也排最前。**管理**：设置 → 角色设置 → 收藏角色管理，可查看当前收藏列表（按生日临近排序）并「取消收藏」，或在下方搜索选择非收藏角色点「☆ 收藏」添加；列表最多显示 7 行可滚动，全部收藏时提示「所有角色都已经在收藏里了」。桌面版存 `%APPDATA%\CharactersBirthday\favorites.json`，APK 存设备本地存储 `favorite_characters`；删除角色时一并取消收藏 |
| 开发者模式 | 设置 → 开发者模式 开启后，主页面底部出现「测试时间」控制条：上下滑动年 / 月 / 日 / 时 / 分 / 秒的滚轮切换时间（桌面版用鼠标滚轮或按住拖动滚轮），也可按天/小时前后拨动或「回到现在」。测试时间只影响本应用的当前时间、倒计时、今日/明日徽章与生日排序，不改动角色数据与系统时间；关闭开发者模式或重启应用即恢复真实时间 |

界面配色统一使用 Nord 风格柔和色板（定义在 [app/theme.py](app/theme.py)），深浅分明且不刺眼：

| 用途 | 色值 |
| --- | --- |
| 窗口背景 | `#ECEFF4` |
| 顶部栏 | `#2E3440` |
| 卡片 / 描边 | `#FFFFFF` / `#E5E9F0` |
| 强调色（常规徽章） | `#5E81AC` |
| 强调色（今天生日） | `#D08770` |

## 界面

窗口默认 `380 × 640`（最小 `340 × 520`），启动时在屏幕居中，自上而下分为五块：

1. **顶部深色栏** —— 应用标题、当前日期与时间（精确到秒）、右上角「设置」按钮
2. **角色选择** —— 标签 + 只读下拉框（`中文名 · EnglishName`）
3. **详情卡** —— 选中角色的名字、`生日 MM-DD · 英文名`、距下次生日的秒级倒计时
4. **预览区** —— 「最近生日 Top 5」，每张卡片含序号徽章、名字与生日、剩余天数徽章；点击卡片即选中并同步下拉框
5. **底部统计** —— 例如「共 31 位角色 · 按生日临近排序显示前 5 位」

## 快速开始

### 源码运行（Windows 桌面版）

需要 **Python 3.8+**（开发与打包使用 3.12 / 3.14 验证）。`tkinter` 随官方安装包自带，**没有任何第三方依赖**。

```bat
python main.py
```

> 字体写死为 `Microsoft YaHei UI`、DPI 适配走 `ctypes`，因此桌面版面向 Windows。

### Windows 桌面版：安装包与免安装 zip

推荐用一键脚本构建（需要已安装 PyInstaller 与 Inno Setup 6）：

```powershell
pwsh -File build_windows_installer.ps1
# 如 Inno Setup 不在默认路径，可指定： -Iscc "C:\...\ISCC.exe"
```

脚本读取 [app/appInfo.py](app/appInfo.py) 的版本号，依次产出：

- `dist\CharactersBirthday-v<版本>-win64-setup.exe`：标准 Inno Setup 安装包（默认中文向导，可切换英文）。默认安装到 `C:\Program Files\CharactersBirthday`，安装时请求管理员权限；创建开始菜单快捷方式（可选勾选桌面快捷方式），附带卸载器与安装后启动选项，安装包约 11 MB。
- `dist\CharactersBirthday-v<版本>-win64.zip`：免安装便携 zip（约 13 MB），解压即可运行，同样保留；用户数据仍然写入 `%APPDATA%\CharactersBirthday`，不写程序目录。
- `dist\CharactersBirthday\`：PyInstaller onedir 目录，可直接运行（已放好只读资源）。

**程序目录只放只读资源**：打包后 `dist\CharactersBirthday\data\` 只包含 `lang\`、`icon.png`、`LICENSE`；角色数据和设置不随程序分发。源码、zip、安装版都从 `app/defaultData.py` 初始化角色默认值。

> 旧版 `build.bat` 仍可用（只做免安装 PyInstaller 目录、不做安装包）；它调用同一份 `CharactersBirthday.spec`（含图标）并复制只读资源。

### 用户数据目录与旧版数据迁移

桌面版把当前用户的可写数据统一放在：

```
%APPDATA%\CharactersBirthday\
├── characters_birthday_data.json   # 当前角色生日
├── characters_name.json            # 当前角色显示名
├── favorites.json                  # 收藏键名列表（没有收藏时可能不存在）
├── settings.json                   # 界面语言等设置（未改过语言时可能不存在）
└── .initialized                    # 首次初始化/迁移完成标记
```

- 只读资源（`lang/*.json`、`icon.png`、`LICENSE`）从 `<安装目录>\data` 读取；安装到只读的 Program Files 也能正常切换语言、添加/修改/删除角色、收藏和恢复初始设置。
- 每个 Windows 用户有独立的 `%APPDATA%\CharactersBirthday`；可用环境变量 `CHARACTERSBIRTHDAY_DATA_DIR` 覆盖（自动化测试或高级用法）。
- **首次启动迁移**（`.initialized` 尚不存在时）按以下来源优先级找旧版数据：
  1. 环境变量 `CHARACTERSBIRTHDAY_LEGACY_DATA_DIR`（测试/高级用法）；
  2. 安装器写入的 `legacy_data_source.txt`：安装向导「旧版角色数据（可选）」页可选择旧版便携版的 `data` 文件夹（或旧版程序所在文件夹）；安装器只记录路径，首次启动时应用读取；静默安装可用 `/LEGACY_DATA=<路径>`；
  3. 程序目录下的 `data\`（旧 zip 便携版布局中实际存在的旧角色 JSON）。
- 迁移只复制实际存在的 `characters_birthday_data.json` / `characters_name.json` / `favorites.json` / `settings.json` 四个文件到 `%APPDATA%\CharactersBirthday`，**不修改或删除旧目录**，也不覆盖用户目录里已有的同名文件；完成后写入 `.initialized`，以后不再重复迁移（避免清空收藏或切换语言后被旧文件回灌）。没有旧数据时用 `app/defaultData.py` 创建默认 31 位角色的两个 JSON。安装器指针文件由 Inno Setup 按系统 ANSI 代码页写入（中文 Windows 为 GBK），应用读取时兼容 UTF-8 / GBK / 系统 ANSI。
- 旧版便携数据在其他任意位置且安装时没有选择时，也可以先在旧版导出角色 JSON，再到新版「导出 / 导入角色数据」导入。
- **卸载**默认只移除程序目录、快捷方式与卸载项，保留 `%APPDATA%\CharactersBirthday` 中的角色/收藏/设置；如需彻底删除，卸载后手动删除该文件夹即可（建议先导出备份）。
- 安装包脚本在 [installer/CharactersBirthday.iss](installer/CharactersBirthday.iss)（中文翻译见 `installer/ChineseSimplified.isl`，应用图标为 [installer/app.ico](installer/app.ico)，由 `data/icon.png` 生成）。当前安装包与 exe 均未做 Authenticode 代码签名，首次下载运行可能出现 Windows SmartScreen「未知发布者」提示。

**关键点**：[app/paths.py](app/paths.py) 区分程序/只读资源目录（`app_dir()` / `resource_dir()`）与用户数据目录（`user_data_dir()`）；[app/userData.py](app/userData.py) 在每次 `build_window()` 开始时保证用户数据目录就绪（必要时迁移或生成默认角色），然后才读取设置与角色。PyInstaller exe 目录必须包含只读资源 `data\lang`、`data\icon.png`、`data\LICENSE`。

### 打包 Android APK

```bash
cd apk
flet build apk . --arch arm64-v8a --yes --skip-flutter-doctor
```

必须在 **`apk/` 目录**内执行（`apk/pyproject.toml` 里的 `tool.flet.template.url = "flet-template"` 相对当前工作目录解析）。产物在 `apk/build/apk/`。首次构建会下载 Flutter SDK、Android SDK 与通知插件依赖，耗时较长。

**发布用的包必须带正式签名**，否则装到已安装正式签名的手机上会报 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`。用仓库里的脚本构建即可（口令从 keystore 说明文件读取，不写进仓库）：

```powershell
pwsh -File apk/build_apk_signed.ps1 -KeystoreInfo "<你的 charactersbirthday-keystore-info.txt>"
```

脚本默认依次构建 **arm64-v8a**（大多数 Android 真机）与 **x86_64**（x86_64 模拟器 / Intel 设备）两个架构，产物按架构区分命名并复制到 `dist/`：

- `CharactersBirthday-v<版本>-arm64-v8a.apk`
- `CharactersBirthday-v<版本>-x86_64.apk`

发布时两个 APK 都作为独立附件上传，文件名里的架构后缀不要省略或混用。只构建单个架构可加 `-Arch x86_64`（或 `-Arch arm64-v8a`）；`-DryRun` 只校验口令、版本与参数，不执行构建。

同一目录下的 `build_apk.bat` 只做不带签名的快速构建（debug 签名），仅适合在模拟器或全新安装的设备上试跑。

详见 [apk/README.md](apk/README.md)。

## 项目结构

```
CharactersBirthday/
├── main.py                     # 桌面版入口（只有这一行是启动代码）
├── app/                        # 桌面版实现，全部逻辑都在这个包里
│   ├── __init__.py
│   ├── window.py               # 界面组装：标题栏 / 下拉框 / 详情倒计时 / Top5 卡片 / 滚动区
│   ├── calendarView.py         # 生日日历窗口：周一列起的月历网格，按真实日期在格内标注角色生日
│   ├── theme.py                # 配色与字号常量
│   ├── appInfo.py              # 版本号与仓库地址（「关于」页使用）
│   ├── mitLicense.py           # MIT License 全文（「关于」页折叠展示）
│   ├── remainDays.py           # 剩余天数、下次生日时刻、秒级倒计时
│   ├── fileOperations.py       # 读写 %APPDATA%\CharactersBirthday 下的角色/收藏 JSON
│   ├── settings.py             # 桌面版用户设置持久化（界面语言 → %APPDATA%\CharactersBirthday\settings.json）
│   ├── paths.py                # 程序/只读资源目录、用户数据目录（%APPDATA%\CharactersBirthday）与旧数据目录定位
│   ├── userData.py             # 首次启动：迁移旧版 data/ 用户数据、初始化默认角色
│   ├── characterTransfer.py    # 角色数据 JSON 导出/导入（校验、合并、回滚）
│   └── translator.py           # 读取只读资源 data/lang/*.json 并填充占位符
├── data/                       # 仓库内的默认角色数据（源）、三语文案、应用图标（只读资源）
├── build.bat                   # PyInstaller 一键打包（免安装目录）
├── build_windows_installer.ps1 # PyInstaller + 便携 zip + Inno Setup 安装包一键构建
├── installer/                  # Inno Setup 脚本、简体中文翻译、应用图标 app.ico
├── CharactersBirthday.spec     # PyInstaller 配置（onedir + windowed + 图标）
├── LICENSE                     # MIT 许可证
└── apk/                        # Android 版（Flet 独立工程；根入口 main.py + app/ 实现包）
    ├── main.py                 # 极简入口（from app.birthdayApp import main 后 ft.run）
    ├── app/                    # APK 的 Python 实现包（命名同桌面版 app/：camelCase，首字母小写）
    │   ├── __init__.py
    │   ├── birthdayApp.py      # BirthdayApp 控制器：组合各 Mixin、维护 state、启动应用
    │   ├── homeView.py         # 主页控件/卡片/详情、语言切换持久化、每秒刷新
    │   ├── settingsViews.py    # 设置菜单、收藏管理、语言、开发者入口、关于
    │   ├── characterViews.py   # 添加 / 修改 / 删除角色子页
    │   ├── transferView.py     # 导出/导入角色数据页、文件选择器、导入合并
    │   ├── characterActions.py # 收藏、增删改、恢复初始设置、启动读回存储
    │   ├── developer.py        # 开发者模式测试时间与控制条
    │   ├── notifications.py    # 生日系统通知排期（AlarmManager）
    │   ├── calendarView.py     # 生日日历整页：月历网格、翻月/回到本月与真实日期过滤
    │   ├── uiWidgets.py        # 通用页面骨架/按钮/搜索选择器/结果弹窗
    │   ├── theme.py / constants.py / clock.py / birthdayCore.py / transfer.py / storage.py
    │   └── data.py             # 内嵌数据（规避 Android 资源目录解析问题）
    ├── logs/                   # APK 构建日志归档（*.log 被 .gitignore 忽略）
    ├── pyproject.toml          # 应用名、包名、通知依赖与权限
    ├── assets/icon.png         # 应用图标
    └── flet-template/          # 自定义 Android 构建模板（见下文）
```

两个版本**完全独立**：桌面版不引用 `apk/`，APK 版也不引用根目录的 Python 模块，唯一需要保持一致的是界面配色、字号与数据内容。

## 数据格式

### 角色生日

[data/characters_birthday_data.json](data/characters_birthday_data.json) —— 键是角色的**英文名**（程序内唯一标识），值是 `MM-DD`：

```json
{
    "OumiShiori": "04-01",
    "NanamiTōko": "02-19"
}
```

缺少某个角色的生日时，该角色仍会出现在下拉框里并被排到最后，剩余天数显示为空。

如果角色设定上的日期在现实中不存在（例如《超かぐや姫！》的月見ヤチヨ设定为 **8 月 32 日**），照样按 `MM-DD` 写成 `08-32` 即可。程序会把它当作「8 月 31 日之后的那一刻」（9 月 1 日 00:00）参与倒计时：8 月 31 日显示还剩 1 天，到 9 月 1 日零点自动翻到明年 —— 所以这个「生日」永远不会真正到达，也不会显示「今天」。添加角色时日期允许 1~32，直接输入 `8-32` 即可。

### 角色显示名

[data/characters_name.json](data/characters_name.json) —— 与上面**键完全对应**：

```json
{
    "OumiShiori": "近江汐莉"
}
```

界面上展示「显示名 · 英文名」，英文名同时作为下拉框与卡片选中的内部 key。

### 添加一个新角色

**方式一：在程序里添加。** 点右上角「设置」→「角色设置」→「添加角色」，填写键名、角色名与生日后保存（APK 版是整页，顶部有返回箭头）。桌面版会立即把两个 JSON 写回 `%APPDATA%\CharactersBirthday\`；APK 版则把自定义角色保存在设备本地存储里（不写内嵌的 `data.py`，卸载应用后随之清除）。两者保存后都会立刻刷新界面并选中新角色，页面保持打开，方便连续添加。

- 键名必填且不能与已有键重复；角色名可以留空，此时显示名直接用键名。
- 生日支持 `MM-DD`、`M-D`、`MM/DD`、`MM.DD` 等写法，保存时统一规范为 `MM-DD`；`02-29` 合法。

**方式二：手动改 JSON。** 在 `characters_birthday_data.json` 和 `characters_name.json` 中**同时**加入同名键；若同时维护 APK 版，还需要同步 [apk/app/data.py](apk/app/data.py) 里的 `BIRTHDAYS` 与 `NAMES`。

JSON 的书写顺序无关紧要 —— 程序启动时会按剩余天数重新排序。

### 修改角色信息

点右上角「设置」→「角色设置」→「修改角色信息」，先在搜索框输入键名或角色名筛选，点结果（或按回车）选中角色，下面的键名 / 角色名 / 生日会预填当前值；改完点「保存」即可。改键名相当于重命名（旧键名不再存在），键名不能与其它角色重复。

- **桌面版**：直接改写 `%APPDATA%\CharactersBirthday\` 里的两个 JSON；保存后主界面立即刷新并选中该角色，编辑页保持打开并回填修改后的信息。
- **APK 版**：包内的 `data.py` 改不了，修改会写进设备本地存储的 `edited_characters`（`{"键名": {"name": "显示名", "birthday": "MM-DD"}}`），启动时读回来覆盖内存数据；应用内添加的自定义角色则直接更新 `custom_characters`。

### 删除角色

点右上角「设置」→「角色设置」→「删除角色」，在子页搜索框输入键名或名称筛选，按复选框勾选一个或多个要删除的角色（**默认不预选**，避免误删；搜索过滤时已勾选但被隐藏的角色保持不变；「全选」选中当前筛选结果、「清空选择」清除全部已选；下方摘要显示已选数量与名称预览，最多展示 4 个名称，其余以 `… (+N)` 概括）。点「删除」后：只选 1 位仍显示原单角色确认文案，选 2 位及以上显示 `确定要删除以下 N 位角色吗？` 和最多 5 个名称预览；确认后一次批量删除并刷新页面（选择清空、候选更新为剩余角色），取消则不改任何数据。

- **桌面版**：从 `characters_birthday_data.json`、`characters_name.json` 与 `favorites.json` 中一次删除所选键并清理对应收藏；写入前按原字节快照三个文件，任一写入失败会尽力回滚并提示「删除失败」，成功后弹「已删除 N 位角色：…」。操作不可撤销（仓库里的数据还可以用 git 恢复）。
- **APK 版**：应用内添加的角色会从设备存储的 `custom_characters` 中删除；内置角色及改名键在 `deleted_characters` 中逐个记一条「墓碑」、并清掉 `edited_characters` 与收藏引用，重启后依旧不显示；同时逐个取消这些角色已排的生日提醒。想恢复就再用「＋ 添加角色」加回同一个键名并重新填写生日，墓碑会自动清除。

### 生日日历

点主页右上角「日历」打开生日日历（桌面版为独立月历窗口，APK 为整页，顶部返回箭头回主页）：

- 周一至周日七列，**每个日期格都是大小一致的正方形**（桌面固定 96×96 像素；APK 按页面宽度计算边长并限制在 40~72dp，手机约 48dp），没有生日的日期与前后补位格也保持同样尺寸；日号下方标注当天生日的角色显示名（桌面最多 3 位、APK 手机方块最多 2 位、较宽方块最多 3 位，其余概括为「另有 N 位」）
- **星期标题（一~日）固定置顶不随日期滚动**；日期区域独立上下滚动（桌面右侧滚动条 + 鼠标滚轮，APK 直接用手指上下滑动日期网格），窗口或视口高度变化只改变可见行数，不会改变正方形尺寸；翻月后日期区回到当月顶部
- 今天格浅蓝底加粗边框，有生日的日期用强调色日号、名字和边框
- **点击有生日的日期可跳回主页面并自动选中角色**：带生日的日期格显示手形光标。当天只有 1 位角色时，点击日期格空白或日号直接选中并回主页；当天有多位角色时（如 04-10），点击日期格空白或日号会先弹出「选择角色」窗口，列出当天全部生日角色（包括格内被折叠为「另有 N 位」的角色），点选其中一位后才关闭日历并回主页自动选中，取消/Esc 则留在日历不改变选中；当天角色超过 5 位时，选择窗口的角色列表固定为 5 行高度并可用右侧滚动条或鼠标滚轮上下滑动，标题/提示/取消按钮保持固定；点击具体角色名始终直接选中该角色。随后主窗口回到前台并聚焦，主页下拉框、卡片高亮与详情倒计时同步切换到该角色；没有生日的日期不可点击
- 顶部显示当前年月与「本月 N 位角色生日」；「◀ 上个月 / 下个月 ▶ / 回到本月」可切换月份并正确跨年，APK 翻月会原地替换日历页，不增加返回层数
- **只显示真实存在的公历日期**：`08-32` 等设定上的虚拟生日永远不会出现在日历里（如 月見ヤチヨ 不显示）；`02-29` 只在闰年的 2 月出现（平年 2 月只有 28 天，没有 29 日格）
- 使用当前角色数据（包含添加、修改后的角色；删除的角色不显示），并遵循当前界面语言（中 / 英 / 日）

**全部删光（零角色）时**：主页详情显示「暂无角色数据」与 `--`、下拉框为空、列表只剩「全部预览 · 最近生日 Top 0 · 点击卡片选择」、底栏「共 0 位角色…」，收藏按钮禁用；同时在预览区标题下方显示一行提示「**点我添加角色**」，下面是一个强调色按钮「**＋ 添加角色**」。点击按钮直接打开「设置 · 添加角色」页（跳过设置菜单和角色设置菜单），返回 / Esc 会逐层回到「设置 · 角色设置」→「设置」→ 主界面。切换语言时提示行与按钮文案同步翻译（英：Tap here to add a character / ＋ Add character；日：タップしてキャラクターを追加 / ＋ キャラクターを追加）。从该入口创建第一位角色后提示行和按钮自动消失并显示角色卡片；编辑页 / 收藏管理提示「暂无角色数据」，删除页提示「没有可删除的角色」；也可「恢复初始设置」还原 31 位默认角色。

| 导出 / 导入角色数据 | 设置 → 角色设置 →「导出 / 导入角色数据」：导出为 JSON 文件，可勾选「同时导出默认角色」（默认不勾选，只导出自己添加的角色）；导入按关键名合并、键名相同的角色覆盖名称与生日，其余角色与收藏不变；角色为空时显示提示并禁止导出，但仍可导入恢复 |
| 导出 / 导入角色数据格式 | 导出文件名 `CharactersBirthday_年月日_时分秒.json`，UTF-8、带缩进：`{"app": "CharactersBirthday", "format": 1, "exported_at": "...", "includes_default": false, "count": N, "characters": [{"key": "...", "name": "...", "birthday": "MM-DD", "default": false}]}`；默认角色按软件内置的 31 个键名识别（改过键名的内置角色会按添加角色处理） |

### 恢复初始设置

点右上角「设置」→ 菜单最下方红色「恢复初始设置」，确认后把应用恢复到初始状态：

- 删除在当前设备上添加的角色：桌面版用随软件分发的默认数据 [app/defaultData.py](app/defaultData.py) 覆写 `%APPDATA%\CharactersBirthday\characters_birthday_data.json` 与 `characters_name.json`；APK 清空本地存储的 `custom_characters`
- 清除全部收藏：桌面版删除 `%APPDATA%\CharactersBirthday\favorites.json`；APK 清空 `favorite_characters`
- 撤销对默认角色的键名 / 角色名 / 生日修改，并还原被删除的默认角色（APK 清空 `edited_characters` 与 `deleted_characters`，再用内置 `data.py` 的默认值重建内存数据）
- 关闭开发者模式、恢复真实时间（开发者模式属于设置，初始为关闭）
- **语言设置保持不变**：当前界面是中文 / English / 日本語，恢复后仍保持同一种语言（标题、按钮、成功/失败提示都用当前语言）
- 桌面版把三个文件按原字节备份，写盘中途失败会回滚并弹出「恢复初始设置失败：…」；APK 写入本地存储失败同样弹出失败提示，内存状态保持不变
- 成功后弹出「已恢复初始设置…」，主页回到默认角色与最近生日 Top 5，并默认选中最近生日的角色；APK 会撤掉已不存在角色（自定义 / 改名）的系统生日闹钟并按默认角色重新排期
- 此操作不可撤销（如需保留自定义角色，请先手动备份 `%APPDATA%\CharactersBirthday\`）

### 导出 / 导入角色数据

入口：**设置 → 角色设置 →「导出 / 导入角色数据」**。页面顶部显示当前统计「当前共 N 位角色：默认角色 M 位，自己添加 K 位」。

**空状态**
- 当前一个角色都没有时，页面用红色提示「当前没有任何角色，暂时无法导出；仍可导入角色数据文件来恢复角色。」；此时无论是否勾选默认角色，点导出都只弹出「当前没有任何角色，无法导出。」，不会打开保存对话框；导入按钮仍然可用，可把角色数据文件导入恢复角色。
- 只有默认角色、没有自己添加的角色时，不勾选默认角色直接点导出会提示「没有自己添加的角色可导出（当前只有默认角色）」，不生成空文件。

**导出**
- 勾选框「同时导出默认角色」默认**不勾选**：只导出自己添加的角色（键名不在软件内置默认角色列表中的角色）；勾选后导出当前全部角色（默认角色 + 自己添加的角色）。
- 导出的是**当前存在**的角色：改过信息的默认角色带着修改后的显示名与生日；已删除的默认角色不会出现。默认角色按软件内置的 31 个键名识别，改过键名的内置角色按「添加角色」处理。
- 桌面版弹出系统「另存为」对话框（默认文件名 `CharactersBirthday_YYYYMMDD_HHMMSS.json`，`.json` 后缀）；APK 使用系统文件保存界面（`FilePicker.save_file`，直接写入所选位置）。
- 取消保存不弹提示；成功弹出「已导出 N 位角色：<路径>」；写入失败弹出「导出失败：…」。

**导入**
- 选择本应用导出的 JSON 文件（`.json`）；取消选择不弹提示。文件先整体校验：不是有效 JSON →「导入失败：文件不是有效的 JSON 文件。」；缺少 `app: "CharactersBirthday"` / `format: 1` / `characters` 列表，或某条角色键名为空、生日非法、键名重复等 →「导入失败：文件格式不正确，或不是本应用导出的角色数据。」；`characters` 为空列表 →「导入失败：文件中没有可导入的角色。」。任何错误都不会改动现有数据。
- 校验通过后弹出确认框「将导入 N 位角色：键名相同的角色会被覆盖，其余现有角色与收藏保持不变。确定继续吗？」；点取消不改任何数据。
- 确认后**按 `key` 合并**：
  - 键名不存在：新增该角色；
  - 键名已存在：用文件中的显示名与生日覆盖；
  - 文件里没有的角色保持原样，收藏列表保持不变（不会自动收藏或取消收藏）；
  - APK 上：内置默认键会清除对应删除墓碑；导入值与内置默认值不同则记为修改覆盖，相同则清除覆盖；非内置键按自定义角色或已有改名记录更新。
- 完成后弹出「导入完成：新增 X 位，更新 Y 位角色。」并刷新主界面与页面统计。
- 写盘失败：桌面版把两份角色 JSON 按原字节回滚后提示「导入失败：…」；APK 写本地存储失败会尽力回滚已写入的键、内存数据保持不变并提示「导入失败：…」。APK 导入/更新角色的生日提醒会按新数据重新排期；桌面版导入后重启应用即可（倒计时本身立即生效）。
- 想从零角色恢复：直接把之前导出的 JSON（建议勾选过「同时导出默认角色」的完整备份）导入即可。

### 文案与多语言

[data/lang/](data/lang) 下是 `zh.json` / `en.json` / `ja.json`，键集合必须完全一致，值支持 `str.format` 占位符：

| 占位符 | 使用位置 |
| --- | --- |
| `{top}` | `preview_title`、`total_count`（Top N 的数量） |
| `{n}` | `total_count`（角色总数） |
| `{year}` `{month}` `{day}` `{hour}` `{minute}` `{second}` | `date_format`（顶部日期与时间，时分秒补零） |

**语言选择的保存（桌面版 / APK）**

桌面版：
- 在「设置 → 语言设置」点选语言后，立即原子写入 `%APPDATA%\CharactersBirthday\settings.json`（格式如 `{"language": "en"}`）；退出后重新打开 exe 会自动读取并保持上次的语言
- 读取时文件不存在、内容损坏或语言值不受支持（只接受 `zh` / `en` / `ja`）都会回退到中文，不会阻止程序启动
- `%APPDATA%\CharactersBirthday\settings.json` 是用户本地设置，不随仓库分发；「恢复初始设置」只重置角色数据与收藏，**不会改动该文件**，所以语言仍会保留
- 写盘失败（例如程序目录没有写权限）时弹出「语言已切换，但保存语言设置失败…」提示：本次运行仍切到新语言，但退出后不会保留；旧的设置文件保持不变
- 想手动恢复默认中文：关闭程序后删除 `%APPDATA%\CharactersBirthday\settings.json` 即可

APK：
- 在「设置 → 语言设置」点选语言后，立即把 `zh` / `en` / `ja` 写入设备 SharedPreferences 的 `app_language` 键；退出重进（包括强制停止后重新打开）会在启动时与角色数据一起读回，并刷新全部界面文案、倒计时徽章与生日提醒文案，保持上次的语言
- `app_language` 缺失、不是字符串或值不在 `zh` / `en` / `ja` 中时忽略该值并保持默认中文，不影响角色数据加载
- 「恢复初始设置」只清空 `custom_characters` / `deleted_characters` / `edited_characters` / `favorite_characters` 四个角色数据键，**不会清除 `app_language`**，所以重置并重启后语言仍保留
- 写入存储失败会弹出「语言已切换，但保存语言设置失败…」提示：本次运行仍切到新语言，但退出重进后不会保留；旧的已保存值不会被覆盖（连续快速切换按顺序写入，最终以最后一次选择为准）
- 想恢复默认中文：在系统里清除应用数据或重新安装即可（或手动删除 `app_language` 键）

**新增一门语言**需要改三处：

1. 新建 `data/lang/xx.json`（键与 `zh.json` 保持一致）
2. [app/window.py](app/window.py) 顶部的 `LANG_ORDER` 与 `LANG_NAMES`
3. APK 版：[apk/app/constants.py](apk/app/constants.py) 的 `LANG_ORDER` / `LANG_NAMES`，以及 [apk/app/data.py](apk/app/data.py) 的 `TRANSLATIONS`

> `birthday_notification`（生日通知文案）是 APK 版独有的键，只存在于 `apk/app/data.py`，不在 `data/lang/*.json` 中。

## 关于构建产物与版本管理

仓库**只提交源码**，构建产物全部由 [.gitignore](.gitignore) 排除：

| 被忽略 | 原因 |
| --- | --- |
| `/build/` | PyInstaller 中间产物（`.toc`、`PYZ`、中间 exe 等） |
| `/dist/` | 打包好的 exe 目录、便携 zip 与 Windows 安装包 setup.exe |
| `/apk/build/` | `flet build` 生成的 Android 工程，体积可达 1 GB 以上 |
| `__pycache__/`、`*.py[cod]` | Python 字节码缓存 |
| `.idea/`、`.venv/` | IDE 配置与虚拟环境 |
| `*.log`、`*.zip` | 构建日志与发布包 |
| `.gradle/`、`.dart_tool/`、`/apk/.flet/` | Gradle / Flutter 缓存 |

**例外**：`apk/flet-template/` 必须提交 —— 它是**手改过的**官方模板副本，不是自动生成物，改动包括：

- `isCoreLibraryDesugaringEnabled = true` + `coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")` —— `flutter_local_notifications` 用到 `java.time` 等 API，`minSdk < 26` 必须开启
- `multiDexEnabled = true` —— `serious_python` 加通知插件后方法数超过 64K
- `jniLibs` 的 `pickFirsts` / `excludes` —— 规避 AGP 处理多来源 `.so` 的冲突

`flet build` 本身没有构建前钩子，无法在生成工程后再改 Gradle 配置，所以只能通过 `tool.flet.template.url` 指向这份自定义模板。


## 开发提示

- 想验证跨天重排效果：`app/window.py` 末尾有一段被注释掉的「模拟日期 +1 天」测试代码（含一个测试按钮），临时取消注释即可，验证完记得删掉。
- 修改配色或字号只需改 [app/theme.py](app/theme.py)（桌面版）与 [apk/main.py](apk/main.py) 顶部的同名常量（APK 版）。
- `app/remainDays.py` 与 `apk/main.py` 里的 `_make_date` / `_make_datetime` 都做了闰日回退，改动时请一并同步。
- **版本号有三处需要同步**：[app/appInfo.py](app/appInfo.py)（桌面版「关于」页）、[apk/pyproject.toml](apk/pyproject.toml) 的 `project.version`（打包与 APK 版本名）、[apk/app/data.py](apk/app/data.py) 的 `APP_VERSION`（APK「关于」页）。

## 数据说明

角色生日资料整理自公开资料，仅供个人使用与参考，如与官方设定有出入以官方为准。角色名称及相关作品版权归原作者与版权方所有。

数据本身以 CC0 1.0 释出并进入公有领域，可以自由取用 —— 详见 [data/LICENSE](data/LICENSE)。

<details>
<summary><b>内置角色（31 位 · 按原作分组）</b></summary>

| 英文名（JSON 键） | 显示名 | 生日 | 原作（官网） |
| --- | --- | --- | --- |
| `OumiShiori` | 近江汐莉 | 04-01 | [私を喰べたい、ひとでなし](https://wata-tabe.com/) |
| `YashiroMiko` | 社美胡 | 10-22 | [私を喰べたい、ひとでなし](https://wata-tabe.com/) |
| `YaotoseHinako` | 八百歳比名子 | 07-02 | [私を喰べたい、ひとでなし](https://wata-tabe.com/) |
| `MiyagiShiori` | 宮城志緒里 | 09-25 | [週に一度クラスメイトを買う話](https://promo.kadokawa.co.jp/fantasiabunko/special/202302shuichi/) |
| `SendaiHatsuki` | 仙台葉月 | 08-23 | [週に一度クラスメイトを買う話](https://promo.kadokawa.co.jp/fantasiabunko/special/202302shuichi/) |
| `AdachiSakura` | 安達桜 | 10-19 | [安達としまむら](https://www.tbs.co.jp/anime/adashima/) |
| `ShimamuraHōgetsu` | 島村抱月 | 04-10 | [安達としまむら](https://www.tbs.co.jp/anime/adashima/) |
| `KinoHimari` | 木野ひまり | 07-18 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `AsanaGiyori` | 朝凪依 | 11-26 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `MizukguchiAki` | 水口亜季 | 04-12 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `IzumiShiho` | 泉志帆 | 10-16 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `KamiinaBotan` | 上伊那ぼたん | 04-07 | [上伊那ぼたん、酔へる姿は百合の花](https://kamiina-botan.com/) |
| `TonamiIbuki` | 砺波いぶき | 08-08 | [上伊那ぼたん、酔へる姿は百合の花](https://kamiina-botan.com/) |
| `NanamiTōko` | 七海燈子 | 02-19 | [やがて君になる](https://yagakimi.com/) |
| `KoitoYū` | 小糸侑 | 04-05 | [やがて君になる](https://yagakimi.com/) |
| `AmaoriRenako` | 甘織れな子 | 03-03 | [わたなれ](https://www.watanare-anime.com/) |
| `KoyanagiKaho` | 小柳香穂 | 04-10 | [わたなれ](https://www.watanare-anime.com/) |
| `AmaoriHaruna` | 甘織遥奈 | 05-28 | [わたなれ](https://www.watanare-anime.com/) |
| `KotoSatsuki` | 琴紗月 | 07-26 | [わたなれ](https://www.watanare-anime.com/) |
| `ŌdzukaMai` | 王塚真唯 | 08-31 | [わたなれ](https://www.watanare-anime.com/) |
| `SenaAjisai` | 瀬名紫陽花 | 12-12 | [わたなれ](https://www.watanare-anime.com/) |
| `Anisphia` | アニスフィア | 04-16 | [転生王女と天才令嬢の魔法革命](https://tenten-kakumei.com/) |
| `Euphyllia` | ユフィリア | 11-10 | [転生王女と天才令嬢の魔法革命](https://tenten-kakumei.com/) |
| `TotsukiShīna` | トツキ・シーナ | 11-14 | [きみが死ぬまで恋をしたい](https://kimishinu-anime.com/) |
| `KagariMimi` | カガリ・ミミ | 12-03 | [きみが死ぬまで恋をしたい](https://kimishinu-anime.com/) |
| `SakayoriIroha` | 酒寄彩葉 | 05-11 | [超かぐや姫！](https://www.cho-kaguyahime.com/) |
| `Kaguya` | かぐや | 07-12 | [超かぐや姫！](https://www.cho-kaguyahime.com/) |
| `RunamiYachiyo` | 月見ヤチヨ | 08-32 | [超かぐや姫！](https://www.cho-kaguyahime.com/) |
| `ClaireFrancois` | クレア・フランソワ | 03-28 | [私の推しは悪役令嬢。](https://wataoshi-anime.com/) |
| `RaeTaylor` | レイ・テイラー | 07-19 | [私の推しは悪役令嬢。](https://wataoshi-anime.com/) |
| `Tohru` | トール | 06-30 | [小林さんちのメイドラゴン](https://maidragon.jp/) |

> 作品名为原作的日文标题，链接指向**官方站点**（TV 动画官网或出版方特设页）。「わたなれ」是『わたしが恋人になれるわけないじゃん、ムリムリ！（※ムリじゃなかった!?）』的官方简称。《安達としまむら》原官网（`adashima.jp`）已失效，此处改用 TBS 动画官网。

</details>

## 许可证

**源代码**以 [MIT License](LICENSE) 授权，Copyright (c) 2026 近江汐莉。

**角色生日数据**（`data/` 以及 `apk/app/data.py` 中的同一份数据）以 [CC0 1.0](data/LICENSE) 释出并进入公有领域：可自由复制、修改、再分发，甚至商用，无需署名。

以下内容不在上述授权范围内，权利归各自所有者：

- **角色名称与相关作品** —— 版权归原作者与版权方所有，本项目仅作个人整理与展示。CC0 的释出只覆盖生日数据与界面文案本身，不能也不意图改变角色名与作品的权属。
- **`apk/flet-template/`** —— 派生自 Flet 官方的 Flutter 构建模板，授权以上游 Flet 项目为准。
