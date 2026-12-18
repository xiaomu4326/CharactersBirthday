"""定位程序/资源目录与用户数据目录，兼容源码运行、便携版与标准 Windows 安装。

目录分工：
- 程序目录 app_dir()：exe 所在目录（或源码项目根目录）。安装到 Program Files 后只读。
- 资源目录 resource_dir()：随程序分发的只读文件 data/lang/*.json、data/icon.png、data/LICENSE。
- 用户数据目录 user_data_dir()：当前用户可写的 %APPDATA%\\CharactersBirthday，
  保存角色数据、收藏、设置等；不再写入 Program Files。
- 旧版便携数据目录 legacy_data_dir()：<程序目录>/data（仅首次启动迁移时读取）。
"""

import os
import sys

APP_FOLDER_NAME = "CharactersBirthday"
# 自动化测试 / 高级用法：显式指定用户数据目录（不设置时使用 %APPDATA%\CharactersBirthday）
USER_DATA_DIR_ENV = "CHARACTERSBIRTHDAY_DATA_DIR"
# 自动化测试 / 安装器迁移：显式指定旧版 data 目录（最高优先级）
LEGACY_DATA_DIR_ENV = "CHARACTERSBIRTHDAY_LEGACY_DATA_DIR"
# 安装器选择的旧版数据目录指针文件（与 exe 同级、可选）
LEGACY_SOURCE_POINTER = "legacy_data_source.txt"


def app_dir():
    """返回程序所在目录：
    - 打包后为 exe 所在目录；
    - 源码运行时为 app 包的上一级（项目根目录）。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    package_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(package_dir)


def resource_dir():
    """随程序分发的只读资源目录：<程序目录>/data。"""
    return os.path.join(app_dir(), "data")


def legacy_data_dir():
    """旧版便携布局的用户数据目录：<程序目录>/data（迁移源）。"""
    return os.path.join(app_dir(), "data")


def legacy_pointer_file():
    """安装器写入的旧版数据目录指针文件路径（可能不存在）。"""
    return os.path.join(app_dir(), LEGACY_SOURCE_POINTER)


def user_data_dir():
    """返回当前用户的可写数据目录。

    - 标准：%APPDATA%\\CharactersBirthday（Windows）；
    - 环境变量 CHARACTERSBIRTHDAY_DATA_DIR 非空时优先使用它（测试/高级用法）；
    - 非 Windows 开发环境回退到 ~/.config/CharactersBirthday。
    """
    override = os.environ.get(USER_DATA_DIR_ENV)
    if override:
        return os.path.abspath(override)
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Roaming")
        return os.path.join(base, APP_FOLDER_NAME)
    return os.path.join(os.path.expanduser("~"), ".config", APP_FOLDER_NAME)
