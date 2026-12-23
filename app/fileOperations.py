"""桌面版用户数据文件的读写与角色增删改辅助模块。

职责：
- 通过 paths.user_data_dir() 定位当前用户可写数据目录：Windows 通常为
  %APPDATA%\\CharactersBirthday，环境变量 CHARACTERSBIRTHDAY_DATA_DIR 非空时优先，
  非 Windows 开发环境回退到 ~/.config/CharactersBirthday（见 app/paths.py）。
- 持久化三类 JSON：
  * characters_birthday_data.json：角色键名 -> 生日文本（通常为 MM-DD）的映射；
  * characters_name.json：角色键名 -> 显示名的映射；
  * favorites.json：收藏角色键名数组（写出时去重并按字符串字典序排序）。
- 提供读取、存在性检查、新增/修改/删除角色、读写收藏与恢复内置默认值。
  写入角色的函数只对文本做去首尾空白，不校验生日是否符合日历或 MM-DD 格式，
  该规则由界面或导入层负责。

依赖：
- 标准库 json、os、tempfile；
- 同包 defaultData（恢复初始值时提供内置角色映射）与 paths（目录约定）。

数据流与写入约定：
- 读取函数每次调用直接读盘，不缓存；除 read_favorites 外，文件缺失、编码或
  JSON 错误通常直接向上抛出。
- _write_json 以 UTF-8 无 BOM、ensure_ascii=False、4 空格缩进写出 JSON，末尾
  不追加换行；先在目标同目录创建临时文件，再用 os.replace 原子替换，避免出现
  只写了一半的目标文件。
- 已有文件的换行风格由 _newline_style 判断：前 4096 字节中出现 CRLF 就沿用
  CRLF，否则用 LF；目标不存在或读取失败时使用 os.linesep（Windows 新文件通常
  为 CRLF）。
- add_character / update_character / remove_character 会顺序写多个文件，各自
  单文件原子但不构成跨文件事务，中途失败可能留下部分更新；remove_characters
  会先快照再批量写入并在失败时尽力按原字节回滚；reset_to_defaults 同样带有
  按原字节回滚逻辑，而且两者的回滚都是尽力而为。

主要接口：read_all_characters_birthday / read_selected_character_birthday /
read_all_characters_names / read_selected_character_name / read_favorites /
write_favorites / character_exists / add_character / update_character /
remove_character / remove_characters / reset_to_defaults。
"""
import json
import os
import tempfile

from . import defaultData, paths


def _data_file(relative_path):
    """返回当前用户数据目录下某个文件的路径。

    路径根取自 paths.user_data_dir()：Windows 标准位置是
    %APPDATA%\\CharactersBirthday；非空环境变量 CHARACTERSBIRTHDAY_DATA_DIR
    可覆盖它，非 Windows 环境回退到 ~/.config/CharactersBirthday。函数只做
    os.path.join，不创建目录、不检查文件是否存在。

    参数:
        relative_path: 通常是不带目录的文件名；若传入绝对路径，按 os.path.join
            的规则会丢弃前面的用户数据目录而采用该绝对路径。
    返回:
        拼接后的路径字符串。
    """
    return os.path.join(paths.user_data_dir(), relative_path)


#查询所有角色的生日
def read_all_characters_birthday():
    """读取并返回全部角色的生日映射。

    数据来自用户数据目录下的 characters_birthday_data.json，以 UTF-8 文本打开
    后 json.load，原样返回解析结果（正常为 dict[str, str]）。不校验结构、不补全
    默认值、不去空白，也不捕获异常：文件缺失抛 FileNotFoundError，其它 I/O、
    UTF-8 解码或 JSON 语法错误分别按相应异常向上传播。每次调用都会重新读盘。
    """
    with open(_data_file("characters_birthday_data.json"), 'r', encoding='utf-8') as file:
        character_birthday_data = json.load(file)
    return character_birthday_data

#查询单个角色的生日
def read_selected_character_birthday(character_name):
    """查询单个角色的生日文本，键不存在时返回 None。

    每次调用先读取完整的生日映射，再用 dict.get 按传入的 character_name 原样
    查找（不去首尾空白）。返回值是 JSON 中保存的原始值，通常为 "MM-DD" 字符串；
    读盘/解析异常与 read_all_characters_birthday 相同，不在此处吞掉。
    """
    character_birthday_data_select = read_all_characters_birthday()
    return character_birthday_data_select.get(character_name, None)

#查询所有角色的日文名
def read_all_characters_names():
    """读取并返回全部角色的显示名映射。

    来源为用户数据目录下的 characters_name.json（UTF-8）。返回 json.load 的
    原始结果，正常为键名到显示名的 dict，值可包含日文等非 ASCII 字符；函数不做
    结构校验、不规范化名称，也不捕获文件或 JSON 解析异常。每次调用都重新读盘。
    """
    with open(_data_file("characters_name.json"), 'r', encoding='utf-8') as file:
        character_names_data = json.load(file)
    return character_names_data

#查询单个角色的日文名
def read_selected_character_name(character_name):
    """查询单个角色的显示名，键不存在时返回 None。

    每次调用先读取完整的名称映射，再按键名原样 get；不执行“名称缺失时回退为
    键名”的展示规则，也不去空白。读取或 JSON 解析错误照常向上传播。
    """
    character_names_data_select = read_all_characters_names()
    return character_names_data_select.get(character_name, None)


#---------- 写入 ----------

def _newline_style(path):
    """探测目标文本文件原有的换行风格，供写回时尽量沿用。

    以二进制方式读取目标文件前 4096 字节：只要样本中出现 CRLF 字节序列就返回
    CRLF 字符串，否则返回 LF 字符串。只看开头这一段，因此 CRLF 若只出现在
    4096 字节之后，或文件混用换行，都会按 LF 处理。文件不存在或读取时抛
    OSError 则返回 os.linesep，作为新建文件的平台默认换行。

    参数:
        path: 目标文件路径。
    返回:
        "\\r\\n"、"\\n" 或 os.linesep，可直接传给 open(newline=...)。只读，不修改文件。
    """
    try:
        with open(path, "rb") as file:
            head = file.read(4096)
    except OSError:
        return os.linesep
    # 只抽样开头 4 KiB，避免为了探测换行把大文件整个读入内存。
    return "\r\n" if b"\r\n" in head else "\n"


def _write_json(relative_path, data):
    """把可 JSON 序列化的数据原子地写入用户数据目录中的文件。

    参数:
        relative_path: 相对于用户数据目录的目标文件名，如 characters_name.json。
        data: 传给 json.dump 的 Python 值。

    格式:
        UTF-8 无 BOM、ensure_ascii=False、indent=4，末尾不追加换行；换行风格由
        _newline_style(target) 决定。json.dump 的序列化错误发生在临时文件写入
        阶段，不会破坏原有目标文件；目录不存在时先创建（父目录本身可能保留）。

    原子性与清理:
        在目标同目录用 tempfile.mkstemp 创建 ".tmp-*.json"，完整写入后用
        os.replace 覆盖目标；同目录保证通常处于同一文件系统，读端一般只能看到
        旧文件或完整的新文件。写入或替换过程中若抛 BaseException，尝试删除
        仍存在的临时文件后原样重抛；若清理时的 os.remove 自身出错，该错误未被
        捕获，可能替代原异常。函数不 fsync，不保证突然掉电时的持久性，也不提供
        跨文件事务。成功时返回 None。
    """
    target = _data_file(relative_path)
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    # 临时文件与目标处于同一目录，os.replace 才不需要跨卷复制，替换更接近原子。
    fd, temp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=_newline_style(target)) as file:
            # 与仓库现有文件保持一致：4 空格缩进、保留中文、末尾不额外加换行
            json.dump(data, file, ensure_ascii=False, indent=4)
        # 临时文件已完整写入并关闭；替换成功前原目标保持不动。
        os.replace(temp_path, target)
    except BaseException:
        # 替换前失败时目标未受影响；尝试清理临时文件，不吞掉原始异常。
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def read_favorites():
    """读取收藏角色的键名集合（用户数据目录下的 favorites.json）。

    文件不存在或内容损坏时视为空集；返回 set[str]。

    容错范围包括 OSError（含文件缺失、权限问题）以及 ValueError（含 UTF-8 解码
    错误和 JSON 语法错误），这些情况均返回新建空 set。顶层不是 list 时也返回
    空集；顶层是 list 时仅保留 isinstance(item, str) 的元素，丢弃非字符串与
    重复项。字符串不 strip，也不检查对应角色是否仍存在；文件保持原样不改写。
    返回 set 会丢失原 JSON 数组顺序。
    """
    try:
        with open(_data_file("favorites.json"), "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        # 收藏文件缺失/损坏不应阻断启动或角色读取，统一退化为空收藏。
        return set()
    if not isinstance(data, list):
        return set()
    return {item for item in data if isinstance(item, str)}


def write_favorites(favorites):
    """把收藏键名规范化并原子写回 favorites.json。

    参数:
        favorites: 可迭代的字符串键名集合（通常是 set）。
    处理:
        先用 set 去重，再用 sorted 按 Python 字符串默认顺序排序，得到每次输出
        稳定的 JSON 数组，最后经 _write_json 原子写入用户数据目录。
    异常:
        favorites 含不可哈希元素时 set() 抛 TypeError，混有不可比较元素时
        sorted() 在写盘前抛 TypeError；写盘失败的处理同 _write_json。本函数不
        校验收藏键是否仍对应现有角色，也不修改其它文件。返回 None。
    """
    _write_json("favorites.json", sorted(set(favorites)))


def reset_to_defaults():
    """恢复角色相关的初始数据：写回内置默认角色，并清除收藏。

    只处理三个文件：characters_birthday_data.json、characters_name.json、
    favorites.json；语言等界面设置（如 settings.json）完全不读写。操作前逐个
    按原始字节读取三文件内容，不存在的用 None 标记；读取遇到非缺失的 OSError
    会在任何写入前直接抛出。

    步骤:
        1. 经 _write_json 写回 dict(defaultData.DEFAULT_BIRTHDAYS) 与
           dict(defaultData.DEFAULT_NAMES)，两份文件各自原子替换。
        2. 仅当 favorites.json 在操作前存在时删除它；原本不存在就保持缺失。
           read_favorites 对缺失文件返回空集，所以收藏逻辑上被清空，但不会
           额外创建一个空的 favorites.json。

    异常与回滚:
        上述步骤中任一 BaseException 都会触发对三个文件原字节状态的尽力恢复：
        原本不存在而现在存在的文件尝试删除，原本存在的用二进制写回旧内容
        （回滚写入本身不是原子替换）；回滚过程中发生的 OSError 被忽略，随后
        重新抛出最初异常。因此回滚失败时仍可能留下部分恢复状态，不应视为成功
        保证。成功时返回 None。
    """
    birthdays_path = _data_file("characters_birthday_data.json")
    names_path = _data_file("characters_name.json")
    favorites_path = _data_file("favorites.json")
    # 写入前快照三份原文件；None 明确区分“原本不存在”，回滚时据此删除新文件。
    previous = {}
    for path in (birthdays_path, names_path, favorites_path):
        try:
            with open(path, "rb") as file:
                previous[path] = file.read()
        except FileNotFoundError:
            previous[path] = None
    try:
        # 传 dict(...) 副本给写入层，不把 defaultData 模块级字典暴露出去。
        _write_json("characters_birthday_data.json", dict(defaultData.DEFAULT_BIRTHDAYS))
        _write_json("characters_name.json", dict(defaultData.DEFAULT_NAMES))
        # 原本不存在就保持缺失；若文件存在（包括空/损坏内容）则按“清空”删除。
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
                # 回滚失败也不能再抛新异常，否则会掩盖最初导致失败的异常。
                pass
        raise


def character_exists(character_name):
    """判断给定键名当前是否存在于生日映射中。

    每次调用重新读取 characters_birthday_data.json，按传入值原样做成员测试，
    不去首尾空白；仅存在于名称表的孤儿键会返回 False。文件读取或 JSON 解析
    异常照常向上传播。返回 bool，不修改磁盘。
    """
    return character_name in read_all_characters_birthday()


def add_character(character_name, display_name, birthday):
    """新增一个角色，把生日与显示名分别写入两份用户数据 JSON。

    处理流程:
        1. 对 character_name、display_name、birthday 去首尾空白；键名去空白后
           为空抛 ValueError("character name is empty")。显示名为空（或 None）
           回退为最终键名；生日为空时保存空串。此处不验证 MM-DD 格式。
        2. 读取生日映射，若键名已存在抛 ValueError（消息含键名）；随后读取
           名称映射。读取失败或 JSON 解析异常在写入前向上传播。
        3. 在内存映射中写入两项，再依次调用 _write_json 写生日文件、名称文件。
           两次替换各自原子，但不是跨文件事务：第二次失败时生日文件已更新，
           本函数不回滚；名称映射里的同名旧值会被显示名覆盖。

    参数:
        character_name: 键名（程序内唯一标识，不可与已有键重复）。
        display_name: 显示名；留空时直接使用键名。
        birthday: 生日，格式 "MM-DD"。

    返回:
        (键名, 显示名, 生日) 三元组，其中显示名已填充为最终值。

    异常:
        ValueError: 键名为空或已存在；读/写阶段的 OSError 与 JSON 解码错误等
            由底层函数直接传播。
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
    # 两次写盘不是跨文件事务；日期格式也留给调用方校验，这里只保存去空白文本。
    # 两个文件依次原子替换；即便中途失败，读取端也能容忍缺项
    _write_json("characters_birthday_data.json", birthdays)
    _write_json("characters_name.json", names)
    return character_name, display_name, birthday


def update_character(original_key, new_key, display_name, birthday):
    """修改一个角色的键名、显示名与生日，必要时同步收藏引用。

    参数:
        original_key: 要修改的角色原键名。
        new_key: 修改后的键名（可以与原来相同；改键名相当于重命名）。
        display_name: 新的显示名；留空时使用新键名。
        birthday: 新的生日，格式 "MM-DD"。

    返回:
        (最终键名, 最终显示名, 去空白后的生日) 三元组。

    规范化与校验:
        两个键名先去首尾空白；原键为空或不在生日映射中抛 ValueError（不存在）。
        新键为空抛 ValueError；display_name 去空白后为空回退为新键名；birthday
        只去空白，不验证 MM-DD。随后读取生日与名称映射；若改了键名且新键已在
        生日映射中，抛 ValueError 表示冲突（冲突检查不针对仅存在于名称表的键）。

    合并、写盘与副作用:
        用字典推导把两份映射中等于原键的键改为新键，再覆盖新键的生日和显示名；
        普通情况下保持其余项的原有顺序，不清理名称表中的孤儿键。先写生日文件，
        再写名称文件；各自原子但无跨文件回滚，第二步失败时第一步已生效。仅当
        new_key != original_key 时才在角色文件写完后读取收藏：若原键在集合中，
        移除旧键并加入新键后写 favorites.json（不在集合则不写收藏）；这一步
        失败同样不回滚已写的角色文件。收藏读取对缺失/损坏文件返回空集，此时
        不会改写收藏文件。

    异常:
        ValueError 为上述校验/存在性失败；底层读写或 JSON 解析错误直接传播。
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
    # 两份映射都替换；若名称表巧合残留同名孤儿键，推导后会自然合并到同一新键。
    birthdays = {(new_key if k == original_key else k): v for k, v in birthdays.items()}
    names = {(new_key if k == original_key else k): v for k, v in names.items()}
    birthdays[new_key] = birthday
    names[new_key] = display_name
    _write_json("characters_birthday_data.json", birthdays)
    _write_json("characters_name.json", names)
    if new_key != original_key:
        # 收藏同步发生在角色文件写入之后，失败时不会撤销前面已经生效的修改。
        # 改键名时收藏记录跟着走
        favorites = read_favorites()
        if original_key in favorites:
            favorites.discard(original_key)
            favorites.add(new_key)
            write_favorites(favorites)
    return new_key, display_name, birthday


def remove_character(character_name):
    """删除一个角色：从两份角色 JSON 中移除键，并清理收藏引用。

    参数:
        character_name: 要删除的键名。

    返回:
        True 表示执行了删除流程并完成写盘；空键或两张表都找不到键时返回 False。

    边界与副作用:
        先对键名去首尾空白；为空字符串直接返回 False，不访问磁盘。读取生日和
        名称映射后，仅当键在两表都不存在才返回 False；只存在于其中一张表的
        孤儿项也会被清理。分别 pop 后先写生日文件、再写名称文件，最后若收藏
        集合包含该键则移除并重写 favorites.json。各次写入分别原子但无整体
        回滚：中途失败可能只删掉部分表项或留下过期收藏，异常向上传播。收藏
        文件原本缺失/损坏时 read_favorites 返回空集，不会额外重写该文件。
    """
    character_name = (character_name or "").strip()
    if not character_name:
        return False

    birthdays = read_all_characters_birthday()
    names = read_all_characters_names()
    # 两表都找不到才视为无此角色；只有一张表残留的键也应允许清理。
    if character_name not in birthdays and character_name not in names:
        return False

    # pop(..., None) 容忍该键只存在于其中一份映射。
    birthdays.pop(character_name, None)
    names.pop(character_name, None)
    _write_json("characters_birthday_data.json", birthdays)
    _write_json("characters_name.json", names)
    favorites = read_favorites()
    if character_name in favorites:
        favorites.discard(character_name)
        write_favorites(favorites)
    return True


def remove_characters(character_names):
    """一次批量删除多个角色，并清理收藏引用；任一写入失败时尽力回滚。

    参数:
        character_names: 角色键名序列（列表、集合或其它可迭代对象）；传入单个字符串
            时按一个键名处理，避免被拆成单个字符。键名会先做与 remove_character
            相同的首尾去空白，空字符串忽略，重复键只处理一次并保留首次出现顺序。

    返回:
        list[str]: 实际在两份角色数据中至少一张表找到并清理的键名列表（按输入顺序）。
        没有任何有效键或所有键都不存在时不写盘，直接返回空列表。

    处理流程:
        1. 读取生日映射与名称映射；只要键存在于任意一张表就纳入删除目标，从而一并
           清理只残留于单表的孤儿项（与 remove_character 的兼容行为一致）。
        2. 在写入前按原始字节快照 characters_birthday_data.json、characters_name.json
           与 favorites.json；原本不存在的文件记为 None，回滚时据此删除新建文件。
           读取快照时除文件缺失外的 OSError 在任何写入前直接向上抛出。
        3. 在内存中从两张表 pop 掉全部目标，依次用 _write_json 原子写入生日表与
           名称表；随后读取收藏集合，仅当存在目标键交集时剔除目标并重写 favorites.json。
           收藏文件缺失或损坏时 read_favorites 返回空集，此时不额外创建或改写收藏文件。
        4. 任意步骤抛出 BaseException 时，按快照尽力恢复三个文件（原本存在的写回旧
           字节，原本不存在的删除），回滚中的 OSError 被忽略，最后重新抛出原异常。
           各单文件写入本身仍是原子替换，但跨文件回滚是尽力而为，不保证掉电持久性。
    """
    if isinstance(character_names, str):
        character_names = [character_names]
    # 先清洗输入：去空白、忽略空键、去重并保持首次出现顺序，供后续写回与结果使用。
    keys = []
    seen = set()
    for name in character_names or []:
        key = (name or "").strip() if isinstance(name, str) else ""
        if key and key not in seen:
            seen.add(key)
            keys.append(key)
    if not keys:
        return []

    birthdays = read_all_characters_birthday()
    names = read_all_characters_names()
    # 只删除确实存在的键；任一表里有记录就清理，返回的也是这份实际删除列表。
    targets = [key for key in keys if key in birthdays or key in names]
    if not targets:
        return []

    birthday_path = _data_file("characters_birthday_data.json")
    names_path = _data_file("characters_name.json")
    favorites_path = _data_file("favorites.json")
    # None 明确表示“操作前文件不存在”，这样失败回滚时不会平白留下一个空文件。
    previous = {}
    for path in (birthday_path, names_path, favorites_path):
        try:
            with open(path, "rb") as file:
                previous[path] = file.read()
        except FileNotFoundError:
            previous[path] = None

    target_set = set(targets)
    try:
        for key in targets:
            birthdays.pop(key, None)
            names.pop(key, None)
        _write_json("characters_birthday_data.json", birthdays)
        _write_json("characters_name.json", names)
        favorites = read_favorites()
        remaining_favorites = favorites - target_set
        # 只有收藏确实包含被删角色时才重写文件，避免为无关操作创建/改写 favorites.json。
        if remaining_favorites != favorites:
            write_favorites(remaining_favorites)
    except BaseException:
        # 与 reset_to_defaults 一致：失败时按原字节恢复三份文件，回滚错误不覆盖原异常。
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
    return targets
