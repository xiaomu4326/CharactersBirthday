"""桌面版角色数据的导出 / 导入（JSON 文件）。

导出格式（format 1）：
{
    "app": "CharactersBirthday",
    "format": 1,
    "exported_at": "2026-12-18T19:30:00",
    "includes_default": false,
    "count": 1,
    "characters": [
        {"key": "FirstChar", "name": "第一位", "birthday": "01-02", "default": false}
    ]
}

- 默认角色按键名是否属于软件内置的默认角色（defaultData.DEFAULT_BIRTHDAYS）识别；
  不勾选「同时导出默认角色」时只导出键名不在内置列表里的「自己添加的角色」。
- 导入按 key 合并：键名相同则覆盖名称与生日，键名不存在则新增；其余现有角色与收藏不受影响。
- 导入时所有条目必须合法（key 非空且不重复、名称是字符串、生日可规范成 MM-DD），
  否则整份文件拒绝导入，不会出现导入一半的情况。
"""

import json
import os
import re
from datetime import datetime

from . import defaultData, fileOperations

APP_MARK = "CharactersBirthday"
FORMAT_VERSION = 1
DEFAULT_KEYS = frozenset(defaultData.DEFAULT_BIRTHDAYS.keys())


class CharacterTransferError(ValueError):
    """导入文件不合法；code 为 "invalid_format" 或 "empty"，供界面选择提示文案。"""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def summarize():
    """返回当前角色统计 (总数, 默认角色数, 自己添加的角色数)。"""
    birthdays = fileOperations.read_all_characters_birthday()
    defaults = sum(1 for key in birthdays if key in DEFAULT_KEYS)
    return len(birthdays), defaults, len(birthdays) - defaults


def build_document(include_defaults):
    """按当前 data/ 生成导出文档；include_defaults=False 时只含自己添加的角色。"""
    birthdays = fileOperations.read_all_characters_birthday()
    names = fileOperations.read_all_characters_names()
    characters = []
    for key, birthday in birthdays.items():
        is_default = key in DEFAULT_KEYS
        if is_default and not include_defaults:
            continue
        characters.append({
            "key": key,
            "name": names.get(key) or key,
            "birthday": birthday,
            "default": is_default,
        })
    return {
        "app": APP_MARK,
        "format": FORMAT_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "includes_default": bool(include_defaults),
        "count": len(characters),
        "characters": characters,
    }


def dumps_document(document):
    """把导出文档序列化成 UTF-8 友好、带缩进的 JSON 文本（末尾换行）。"""
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def _normalize_birthday(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*", value)
    if match is None:
        return None
    month, day = int(match.group(1)), int(match.group(2))
    if not (1 <= month <= 12) or not (1 <= day <= 32):
        return None
    return f"{month:02d}-{day:02d}"


def parse_document(data):
    """校验导入的 JSON 对象；返回 [{"key", "name", "birthday"}]。

    文件结构不对、条目字段缺失/非法、键名重复都抛 CharacterTransferError("invalid_format")；
    characters 为空列表时抛 CharacterTransferError("empty")。
    """
    if not isinstance(data, dict):
        raise CharacterTransferError("invalid_format")
    if data.get("app") != APP_MARK or data.get("format") != FORMAT_VERSION:
        raise CharacterTransferError("invalid_format")
    characters = data.get("characters")
    if not isinstance(characters, list):
        raise CharacterTransferError("invalid_format")

    entries = []
    seen = set()
    for item in characters:
        if not isinstance(item, dict):
            raise CharacterTransferError("invalid_format")
        key = item.get("key")
        if not isinstance(key, str) or not key.strip():
            raise CharacterTransferError("invalid_format")
        key = key.strip()
        if key in seen:
            raise CharacterTransferError("invalid_format")
        name = item.get("name", "")
        if not isinstance(name, str):
            raise CharacterTransferError("invalid_format")
        name = name.strip() or key
        birthday = _normalize_birthday(item.get("birthday"))
        if birthday is None:
            raise CharacterTransferError("invalid_format")
        seen.add(key)
        entries.append({"key": key, "name": name, "birthday": birthday})

    if not entries:
        raise CharacterTransferError("empty")
    return entries


def apply_import(entries):
    """把已校验的条目合并写入 data/ 的两份角色 JSON，返回 (新增数, 更新数)。

    同名键覆盖显示名与生日；其它现有角色、收藏保持不变。
    写入前记录两个文件的原字节，中途失败会尽力回滚后重新抛出 OSError。
    """
    birthdays_path = fileOperations._data_file("characters_birthday_data.json")
    names_path = fileOperations._data_file("characters_name.json")
    previous = {}
    for path in (birthdays_path, names_path):
        try:
            with open(path, "rb") as file:
                previous[path] = file.read()
        except FileNotFoundError:
            previous[path] = None

    birthdays = fileOperations.read_all_characters_birthday()
    names = fileOperations.read_all_characters_names()
    added = updated = 0
    for entry in entries:
        key = entry["key"]
        if key in birthdays:
            updated += 1
        else:
            added += 1
        birthdays[key] = entry["birthday"]
        names[key] = entry["name"]
    names = {key: names.get(key, key) for key in birthdays}

    try:
        fileOperations._write_json("characters_birthday_data.json", birthdays)
        fileOperations._write_json("characters_name.json", names)
    except BaseException:
        for path, content in previous.items():
            try:
                if content is None:
                    if os.path.exists(path):
                        os.remove(path)
                else:
                    with open(path, "wb") as file:
                        file.write(content)
            except OSError:
                pass
        raise
    return added, updated
