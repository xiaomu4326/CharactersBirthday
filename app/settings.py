"""桌面版用户设置的持久化：读写 %APPDATA%\\CharactersBirthday\\settings.json。

目前保存的内容：
- language: "zh" / "en" / "ja"（界面语言；退出重进后保留）

settings.json 不存在、损坏或字段非法时回退默认值，保证程序仍能正常启动。
角色数据（characters_birthday_data.json / characters_name.json / favorites.json）
与这里的设置分开存放：「恢复初始设置」不会改动 settings.json，所以语言选择会被保留。
"""

import json
import os
import tempfile

from . import paths

DEFAULT_LANGUAGE = "zh"
SUPPORTED_LANGUAGES = ("zh", "en", "ja")


def settings_file():
    """返回设置文件的绝对路径：<用户数据目录>/settings.json。"""
    return os.path.join(paths.user_data_dir(), "settings.json")


def load_language():
    """读取上次保存的界面语言；文件不存在、损坏或语言不受支持时返回 "zh"。"""
    try:
        with open(settings_file(), "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return DEFAULT_LANGUAGE
    if not isinstance(data, dict):
        return DEFAULT_LANGUAGE
    language = data.get("language", DEFAULT_LANGUAGE)
    if language not in SUPPORTED_LANGUAGES:
        return DEFAULT_LANGUAGE
    return language


def save_language(language):
    """把界面语言保存到 <用户数据目录>/settings.json。

    - 原子写入：先写同目录临时文件再 os.replace，避免写一半留下损坏的设置文件；
    - 保留 settings.json 中已有的其它键（为以后的设置项留余地）；
    - 语言不受支持抛 ValueError；写盘失败抛 OSError，由调用方决定如何提示。
    """
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"unsupported language: {language}")

    path = settings_file()
    data = {}
    try:
        with open(path, "r", encoding="utf-8") as file:
            existing = json.load(file)
        if isinstance(existing, dict):
            data = existing
    except (OSError, ValueError):
        pass

    data["language"] = language
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            json.dump(data, file, ensure_ascii=False, indent=4)
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise
