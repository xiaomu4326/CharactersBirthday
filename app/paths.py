"""定位程序/资源目录与用户数据目录，兼容源码运行、便携版与标准 Windows 安装。

目录分工：
- 程序目录 app_dir()：exe 所在目录（或源码项目根目录）。安装到 Program Files 后只读。
- 资源目录 resource_dir()：随程序分发的只读文件 data/lang/*.json、data/icon.png、data/LICENSE。
- 用户数据目录 user_data_dir()：当前用户可写的 %APPDATA%\\CharactersBirthday，
  保存角色数据、收藏、设置等；不再写入 Program Files。
- 旧版便携数据目录 legacy_data_dir()：<程序目录>/data（仅首次启动迁移时读取）。

实现约定：
- 本模块只依赖标准库 os、sys，只负责计算路径字符串；不创建目录、不判断
  文件是否存在、不读写文件，也不做权限检测。目录创建与原子写入由设置、
  用户数据等调用方负责。
- 函数不缓存结果，每次调用都会重新读取 sys.frozen、sys.executable 以及
  相关环境变量；因此测试或安装器在调用前改变环境即可切换路径。
- resource_dir() 与 legacy_data_dir() 当前都拼出 <程序目录>/data，但语义
  不同：前者表示随包分发的只读资源，后者表示旧版便携布局的迁移源。
- 标准布局面向 Windows 桌面版；非 Windows 分支为开发和测试提供 XDG 风格
  的 ~/.config 回退，并不代表打包时以该平台为目标。
"""

import os
import sys

# ---------- 目录名与环境变量 key ----------
APP_FOLDER_NAME = "CharactersBirthday"
# 自动化测试 / 高级用法：显式指定用户数据目录（不设置时使用 %APPDATA%\CharactersBirthday）
# 值为路径字符串；为空/未设置时不生效，非空时由 user_data_dir() 转成绝对路径。
USER_DATA_DIR_ENV = "CHARACTERSBIRTHDAY_DATA_DIR"
# 自动化测试 / 安装器迁移：显式指定旧版 data 目录（最高优先级）
# 实际读取者与优先级判断在 userData.py；本文件只导出变量名供其共用。
LEGACY_DATA_DIR_ENV = "CHARACTERSBIRTHDAY_LEGACY_DATA_DIR"
# 安装器选择的旧版数据目录指针文件（与 exe 同级、可选）
# 这里保存的是文件名而非绝对路径；userData 会把它拼到 app_dir() 下再尝试读取。
LEGACY_SOURCE_POINTER = "legacy_data_source.txt"


def app_dir():
    """返回程序所在目录，不检查目录是否存在。

     - 打包后为 exe 所在目录；
    - 源码运行时为 app 包的上一级（项目根目录）。

    返回:
        str: 本机文件系统目录路径。通过 sys.frozen 是否为真区分冻结/打包
        运行与源码运行；冻结时取 sys.executable 的 dirname，否则由本文件
        的绝对路径向上退两级（app -> 项目根目录）。不会解析符号链接，
        也不会执行目录枚举或写入。
    """
    # PyInstaller 等冻结工具会设置 sys.frozen；此时 __file__ 不再代表源码布局。
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    # 源码模式：__file__ 是 <项目根>/app/paths.py，先定位 app 目录再取上一级。
    package_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(package_dir)


def resource_dir():
    """返回随程序分发的只读资源目录路径：<程序目录>/data。

    返回:
        str: data/lang/*.json 多语言文案、图标与许可证等只读资源所在目录。
        只做路径拼接，不检查存在性，也不保证安装位置可写。
    """
    return os.path.join(app_dir(), "data")


def legacy_data_dir():
    """返回旧版便携布局的用户数据目录路径：<程序目录>/data（迁移源）。

    返回:
        str: 与 resource_dir() 相同的路径拼法，但这里表示首次启动时可供
        迁移读取的旧版角色数据/收藏/设置所在位置。本函数不读目录也不
        执行迁移，是否采用由 userData 模块决定。
    """
    return os.path.join(app_dir(), "data")


def legacy_pointer_file():
    """返回安装器写入的旧版数据目录指针文件路径（文件可能不存在）。

    返回:
        str: <程序目录>/legacy_data_source.txt。只负责拼接路径，不创建、
        不读取也不删除该文件；其内容解析由 userData 模块完成。
    """
    return os.path.join(app_dir(), LEGACY_SOURCE_POINTER)


def user_data_dir():
    """返回当前用户的可写数据目录。

    - 标准：%APPDATA%\\CharactersBirthday（Windows）；
    - 环境变量 CHARACTERSBIRTHDAY_DATA_DIR 非空时优先使用它（测试/高级用法）；
    - 非 Windows 开发环境回退到 ~/.config/CharactersBirthday。

    返回:
        str: 用户数据目录路径，供角色数据、收藏、settings.json 等共用。
        本函数不创建目录、不检查权限或存在性。

    优先级与细节:
        1. 只要 CHARACTERSBIRTHDAY_DATA_DIR 的值非空（真值），就直接返回
           os.path.abspath(该值)，不再走平台默认布局；相对路径相对于当前
           工作目录解析，os.path.abspath 会规范化路径，但不会展开 ~ 或
           %VAR% 形式的环境变量。
        2. Windows 上若 APPDATA 为空或缺失，回退到当前用户主目录下的
           AppData/Roaming，再拼上 APP_FOLDER_NAME。
        3. 其它系统拼出 ~/.config/CharactersBirthday；主要用于非 Windows
           的开发与测试。
    """
    # 显式覆盖优先，便于自动化测试隔离真实用户目录；abspath 同时处理相对路径。
    override = os.environ.get(USER_DATA_DIR_ENV)
    if override:
        return os.path.abspath(override)
    # 标准 Windows 安装：写入当前用户的漫游 Application Data，避免 Program Files 只读。
    if os.name == "nt":
        # 个别精简环境可能没有 APPDATA；用主目录推导相同层级作为保底。
        base = os.environ.get("APPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Roaming")
        return os.path.join(base, APP_FOLDER_NAME)
    # 非 Windows 仅作开发/测试回退，不代表正式发行的数据目录。
    return os.path.join(os.path.expanduser("~"), ".config", APP_FOLDER_NAME)
