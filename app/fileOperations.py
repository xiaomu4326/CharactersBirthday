import json
import os
import tempfile

from . import defaultData, paths


def _data_file(relative_path):
    """返回当前用户数据目录（%APPDATA%\\CharactersBirthday）下某个文件的绝对路径。"""
    return os.path.join(paths.user_data_dir(), relative_path)


#查询所有角色的生日
def read_all_characters_birthday():
    with open(_data_file("characters_birthday_data.json"), 'r', encoding='utf-8') as file:
        character_birthday_data = json.load(file)
    return character_birthday_data

#查询单个角色的生日
def read_selected_character_birthday(character_name):
    character_birthday_data_select = read_all_characters_birthday()
    return character_birthday_data_select.get(character_name, None)

#查询所有角色的日文名
def read_all_characters_names():
    with open(_data_file("characters_name.json"), 'r', encoding='utf-8') as file:
        character_names_data = json.load(file)
    return character_names_data

#查询单个角色的日文名
def read_selected_character_name(character_name):
    character_names_data_select = read_all_characters_names()
    return character_names_data_select.get(character_name, None)


#---------- 写入 ----------

def _newline_style(path):
    """沿用目标文件原有的换行风格（CRLF / LF），文件不存在时用当前系统默认。"""
    try:
        with open(path, "rb") as file:
            head = file.read(4096)
    except OSError:
        return os.linesep
    return "\r\n" if b"\r\n" in head else "\n"


def _write_json(relative_path, data):
    """把数据原子地写回用户数据目录：先写临时文件再替换，避免写到一半损坏原文件。"""
    target = _data_file(relative_path)
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=_newline_style(target)) as file:
            # 与仓库现有文件保持一致：4 空格缩进、保留中文、末尾不额外加换行
            json.dump(data, file, ensure_ascii=False, indent=4)
        os.replace(temp_path, target)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def read_favorites():
    """读取收藏角色的键名集合（data/favorites.json）。

    文件不存在或内容损坏时视为空集；返回 set[str]。
    """
    try:
        with open(_data_file("favorites.json"), "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return set()
    if not isinstance(data, list):
        return set()
    return {item for item in data if isinstance(item, str)}


def write_favorites(favorites):
    """把收藏角色的键名集合写回 data/favorites.json（原子写入、排序、去重）。"""
    _write_json("favorites.json", sorted(set(favorites)))


def reset_to_defaults():
    """恢复初始设置：把角色数据写回随软件分发的内置默认值，并清空收藏。

    「恢复初始」只涉及角色数据与收藏；语言等界面设置由调用方保留。
    写入中途失败时会把三个文件按原字节恢复；最终仍失败则抛出 OSError。
    """
    birthdays_path = _data_file("characters_birthday_data.json")
    names_path = _data_file("characters_name.json")
    favorites_path = _data_file("favorites.json")
    previous = {}
    for path in (birthdays_path, names_path, favorites_path):
        try:
            with open(path, "rb") as file:
                previous[path] = file.read()
        except FileNotFoundError:
            previous[path] = None
    try:
        _write_json("characters_birthday_data.json", dict(defaultData.DEFAULT_BIRTHDAYS))
        _write_json("characters_name.json", dict(defaultData.DEFAULT_NAMES))
        if previous[favorites_path] is not None:
            os.remove(favorites_path)
    except BaseException:
        # 尽力回滚到操作前的文件内容，避免中途失败留下半恢复状态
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


def character_exists(character_name):
    """判断 data 中是否已有该键名。"""
    return character_name in read_all_characters_birthday()


def add_character(character_name, display_name, birthday):
    """新增一个角色，把生日与显示名分别写回 data 下的两个 JSON。

    参数:
        character_name: 键名（程序内唯一标识，不可与已有键重复）。
        display_name: 显示名；留空时直接使用键名。
        birthday: 生日，格式 "MM-DD"。

    返回:
        (键名, 显示名, 生日) 三元组，其中显示名已填充为最终值。

    异常:
        ValueError: 键名为空或已存在。
    """
    character_name = (character_name or "").strip()
    if not character_name:
        raise ValueError("character name is empty")
    # 没填角色名时，用键名占位
    display_name = (display_name or "").strip() or character_name
    birthday = (birthday or "").strip()

    birthdays = read_all_characters_birthday()
    if character_name in birthdays:
        raise ValueError(f"character already exists: {character_name}")
    names = read_all_characters_names()

    birthdays[character_name] = birthday
    names[character_name] = display_name
    # 两个文件依次原子替换；即便中途失败，读取端也能容忍缺项
    _write_json("characters_birthday_data.json", birthdays)
    _write_json("characters_name.json", names)
    return character_name, display_name, birthday


def update_character(original_key, new_key, display_name, birthday):
    """修改一个角色的信息：键名、显示名、生日都可改。

    参数:
        original_key: 要修改的角色原键名。
        new_key: 修改后的键名（可以与原来相同；改键名相当于重命名）。
        display_name: 新的显示名；留空时使用新键名。
        birthday: 新的生日，格式 "MM-DD"。

    返回:
        (键名, 显示名, 生日) 三元组。

    异常:
        ValueError: 原角色不存在、新键名为空或与其它角色冲突。
    """
    original_key = (original_key or "").strip()
    new_key = (new_key or "").strip()
    if not original_key or original_key not in read_all_characters_birthday():
        raise ValueError(f"character not found: {original_key}")
    if not new_key:
        raise ValueError("character name is empty")
    display_name = (display_name or "").strip() or new_key
    birthday = (birthday or "").strip()

    birthdays = read_all_characters_birthday()
    names = read_all_characters_names()
    if new_key != original_key and new_key in birthdays:
        raise ValueError(f"character already exists: {new_key}")

    # 保持原有顺序：把原键名就地替换成新键名
    birthdays = {(new_key if k == original_key else k): v for k, v in birthdays.items()}
    names = {(new_key if k == original_key else k): v for k, v in names.items()}
    birthdays[new_key] = birthday
    names[new_key] = display_name
    _write_json("characters_birthday_data.json", birthdays)
    _write_json("characters_name.json", names)
    if new_key != original_key:
        # 改键名时收藏记录跟着走
        favorites = read_favorites()
        if original_key in favorites:
            favorites.discard(original_key)
            favorites.add(new_key)
            write_favorites(favorites)
    return new_key, display_name, birthday


def remove_character(character_name):
    """删除一个角色：同时从两个 JSON 中移除。

    参数:
        character_name: 要删除的键名。

    返回:
        True 表示确实删除了；键不存在时返回 False。
    """
    character_name = (character_name or "").strip()
    if not character_name:
        return False

    birthdays = read_all_characters_birthday()
    names = read_all_characters_names()
    if character_name not in birthdays and character_name not in names:
        return False

    birthdays.pop(character_name, None)
    names.pop(character_name, None)
    _write_json("characters_birthday_data.json", birthdays)
    _write_json("characters_name.json", names)
    favorites = read_favorites()
    if character_name in favorites:
        favorites.discard(character_name)
        write_favorites(favorites)
    return True

"""if __name__ == "__main__":
    character_birthday_data = read_all_characters_birthday()
    print(character_birthday_data)
    input_character_name = input("Enter the character's English name to get their birthday: ")
    birthday = read_selected_character_birthday(input_character_name)
    print(f"{input_character_name}'s birthday is: {birthday}")"""
