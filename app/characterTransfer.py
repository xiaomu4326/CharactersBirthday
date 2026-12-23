"""桌面版角色数据的导出 / 导入（JSON 文件）。

职责与数据流：
- 通过 fileOperations 读取当前用户数据目录中的
  characters_birthday_data.json（键名 -> 生日文本）和
  characters_name.json（键名 -> 显示名），生成导出文档或把导入条目合并回去。
  用户数据目录的定位与写入细节见 app/paths.py、app/fileOperations.py。
- 导出流程只生成 Python 文档对象与 JSON 文本，不直接决定保存位置或写文件；
  界面层负责另存为并以 UTF-8 落盘。
- 导入拆成两步：parse_document 只做校验与规范化，apply_import 才读写两份角色
  JSON 数据。favorites.json（收藏角色键集合）不参与导出或导入。
- 默认角色按固定键名集合 DEFAULT_KEYS（来自 defaultData.DEFAULT_BIRTHDAYS）
  识别，与当前生日值和名称值无关。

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

- 不勾选「同时导出默认角色」时只导出键名不在内置列表里的「自己添加的角色」。
- 导入按 key 合并：键名相同则覆盖名称与生日，键名不存在则新增；其余现有角色与收藏不受影响。
- 导入时所有条目必须合法（key 非空且不重复、名称是字符串、生日可规范成 MM-DD），
  否则整份文件拒绝导入，不会出现导入一半的情况。
- exported_at 取本机本地时间（秒精度、不带时区），仅作导出标记，导入时不校验。
  持久化目录遵循平台约定：Windows 通常为 %APPDATA%\\CharactersBirthday，
  也可由环境变量 CHARACTERSBIRTHDAY_DATA_DIR 覆盖（详见 app/paths.py）。

主要接口：
- CharacterTransferError：导入校验失败，code 为 "invalid_format" 或 "empty"。
- summarize / build_document / dumps_document：统计与导出。
- parse_document / apply_import：校验规范化与带失败回滚的合并写盘。
"""

import json
import os
import re
from datetime import datetime

from . import defaultData, fileOperations

# ---- 导出格式标识与内置角色键名 ----
# 顶层 app/format 必须同时与这两个常量匹配，parse_document 才接受文档。
APP_MARK = "CharactersBirthday"
FORMAT_VERSION = 1
# 在模块导入时把内置生日表的键名固化为不可变集合；导出过滤和 default 标记都以
# 键名是否为内置角色为准，用户修改默认角色的生日或名称不会改变其归类。
DEFAULT_KEYS = frozenset(defaultData.DEFAULT_BIRTHDAYS.keys())


class CharacterTransferError(ValueError):
    """导入文档校验失败的业务异常，供界面按 code 选择提示文案。

    code 的取值：
    - "invalid_format"：顶层结构、格式标识、条目字段或键名唯一性不合法；
    - "empty"：文档结构合法，但 characters 是空列表。

    继承 ValueError，便于既有的值错误处理直接捕获；异常消息就是 code，
    实际分支使用 self.code。
    """

    def __init__(self, code):
        """记录错误码并初始化 ValueError。

        参数:
            code: 错误分类字符串，本模块只会传入 "invalid_format" 或 "empty"；
                构造函数不做额外校验或转换。
        副作用:
            调用父类构造器，使 args 为 (code,)；随后保存 self.code。
        """
        super().__init__(code)
        self.code = code


def summarize():
    """统计当前用户数据里的角色数量（不修改磁盘）。

    只以 characters_birthday_data.json 的键为准：键名在 DEFAULT_KEYS 中的计为
    内置默认角色，其余（无论生日内容如何）计为自己添加的角色；仅在名称表中
    残留的孤儿键不会计入。

    返回:
        (总数, 默认角色数, 自己添加的角色数) 三元组。

    异常:
        文件缺失、无法读取或 JSON 非法时，由 fileOperations 的读取函数抛出
        相应异常，本函数不吞掉。
    """
    birthdays = fileOperations.read_all_characters_birthday()
    defaults = sum(1 for key in birthdays if key in DEFAULT_KEYS)
    return len(birthdays), defaults, len(birthdays) - defaults


def build_document(include_defaults):
    """按当前用户数据构造待导出的文档对象（全程只读）。

    参数:
        include_defaults: 为真值时导出全部生日记录；为假值时只跳过键名属于
            DEFAULT_KEYS 的内置默认角色。

    返回:
        dict，字段依次为 app、format、exported_at、includes_default、count、
        characters。exported_at 是 datetime.now() 的本地秒精度 ISO 字符串
        （无时区）；includes_default 是 bool(include_defaults)；characters 保持
        生日映射的迭代顺序，每项包含 key、name、birthday、default。
        名称优先取名称表，缺失或为空串时退回键名。

    异常:
        读取角色文件或解析 JSON 失败直接向上传播；调用方需确保角色数据可读。
    """
    birthdays = fileOperations.read_all_characters_birthday()
    names = fileOperations.read_all_characters_names()
    characters = []
    for key, birthday in birthdays.items():
        # 是否默认角色只看固定键集合；生日允许被用户修改（甚至为空）也不影响。
        is_default = key in DEFAULT_KEYS
        if is_default and not include_defaults:
            continue
        # names.get(key) or key：缺失、空串等假值名称统一回退为键名。
        characters.append({
            "key": key,
            "name": names.get(key) or key,
            "birthday": birthday,
            "default": is_default,
        })
    return {
        "app": APP_MARK,
        "format": FORMAT_VERSION,
        # 仅作为导出时刻记录，不参与 parse_document 的合法性判断。
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "includes_default": bool(include_defaults),
        "count": len(characters),
        "characters": characters,
    }


def dumps_document(document):
    """把导出文档序列化为保留中文、带缩进的 JSON 文本。

    参数:
        document: 可被 json.dumps 序列化的文档对象，通常来自 build_document。

    返回:
        str，使用 ensure_ascii=False 保留中文，indent=2 缩进，末尾固定追加
        一个 LF 换行；不是 bytes，也不在函数内写盘。实际文件编码由调用方决定。

    异常:
        文档包含不可 JSON 序列化的对象时抛出 TypeError/ValueError。
    """
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def _normalize_birthday(value):
    """把导入值规范成两位月份和两位日期的 "MM-DD"。

    仅接受 str；去首尾与分隔符两侧的空白后，必须完整匹配
    `月(1-2 位) + [-/.] + 日(1-2 位)`。数值范围只校验月 1..12、日 1..32，
    不按具体月份或闰年检查实际天数，因此 "02-31"、内置数据中的 "08-32"
    这类值也会通过。无法匹配或超范围返回 None，不抛异常、不修改原值。

    参数:
        value: 导入条目的 birthday 字段原值。
    返回:
        零填充的 "MM-DD" 字符串；非法或非字符串时为 None。
    """
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*", value)
    if match is None:
        return None
    month, day = int(match.group(1)), int(match.group(2))
    # 日期上限设到 32 以兼容项目既有数据（DEFAULT_BIRTHDAYS 含 "08-32"），
    # 因此这里只做文本规范化，不等价于日历日期校验。
    if not (1 <= month <= 12) or not (1 <= day <= 32):
        return None
    return f"{month:02d}-{day:02d}"


def parse_document(data):
    """校验并规范化已反序列化的导入文档（纯内存操作，不读写文件）。

    参数:
        data: json.load/json.loads 得到的 Python 值，通常直接来自 UTF-8 导入文件。

    返回:
        [{"key": str, "name": str, "birthday": "MM-DD"}, ...]，保留输入条目顺序
        但丢弃 default 与其它额外字段。

    校验规则:
        - 顶层必须是 dict，app 必须等于 APP_MARK，format 必须等于 FORMAT_VERSION；
        - characters 必须是 list，其中每项必须是 dict；
        - key 必须是字符串，strip 后非空；按 strip 后的值判重，出现重复即失败；
        - name 可以省略（默认空串）；给出时必须是 str，strip 后为空则用 key 占位；
        - birthday 必须可被 _normalize_birthday 规范，否则失败；
        - 全部条目通过后条目列表不能为空。
        与导出格式无关的字段（count、includes_default、exported_at、default 等）
        不会被校验或使用。

    异常:
        任一结构或字段不合法抛 CharacterTransferError("invalid_format")；
        合法的空 characters 列表抛 CharacterTransferError("empty")。由于所有
        校验都在返回前完成，本函数抛错时不会产生部分导入或磁盘副作用。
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
        # 先规范化键名再判重，确保 "A" 与 " A "、以及带首尾空白的重复键不能绕过。
        key = key.strip()
        if key in seen:
            raise CharacterTransferError("invalid_format")
        name = item.get("name", "")
        if not isinstance(name, str):
            raise CharacterTransferError("invalid_format")
        # 缺少名称或用纯空白名称时以键名作为可显示的兜底名称。
        name = name.strip() or key
        birthday = _normalize_birthday(item.get("birthday"))
        if birthday is None:
            raise CharacterTransferError("invalid_format")
        # 只有整条记录全部校验通过后才登记键名；异常会立刻中断，不会返回半份列表。
        seen.add(key)
        entries.append({"key": key, "name": name, "birthday": birthday})

    if not entries:
        # 文档结构合法但没有任何条目，单独用 "empty" 供界面显示不同提示。
        raise CharacterTransferError("empty")
    return entries


def apply_import(entries):
    """把已校验的导入条目合并写入用户数据目录的两份角色 JSON。

    参数:
        entries: 与 parse_document 返回结构一致的条目序列；本函数不再校验字段，
            调用方应先完成 parse_document（重复 key 等非法情况会直接参与计数与赋值）。

    合并规则:
        - 逐条处理 entries：key 已存在于生日映射时 updated 加一，否则 added 加一；
        - 用条目的 birthday/name 覆盖或新增两项映射内容，其余键的值不变；
        - 最后按生日映射的键集合和顺序重建名称映射：已有名称原样保留，缺失的
          用键名占位，并丢弃只在名称映射中存在的孤儿键；
        - favorites.json 完全不参与本操作，收藏保持不变。

    返回:
        (added, updated) 两个整数计数。

    异常与回滚:
        修改前先以二进制读取两个目标文件的原始字节，缺失的记为 None。两次
        fileOperations._write_json 各自原子替换，但跨文件不构成单一事务；任一
        步抛出 BaseException（含 OSError 与中断）时，会尽力把两份文件恢复到
        原字节状态（原本不存在而当前存在的文件尝试删除），随后重新抛出原异常。
        回滚期间的 OSError 会被忽略，所以不能保证回滚一定成功；回滚失败不会
        掩盖最初异常。写入前读取/解析失败没有副作用；成功后不保留备份。
    """
    birthdays_path = fileOperations._data_file("characters_birthday_data.json")
    names_path = fileOperations._data_file("characters_name.json")
    # 在任何写入之前按原字节记录快照；None 表示当时文件不存在，回滚时应删除。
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
        # 以生日映射中的存在性判定新增/更新；仅名称表残留的同名键仍算新增。
        if key in birthdays:
            updated += 1
        else:
            added += 1
        birthdays[key] = entry["birthday"]
        names[key] = entry["name"]
    # 对齐两份映射：清理名称表中的孤儿键，并为新键/原缺名称键补上键名占位。
    # 注意 names.get(key, key) 只在键缺失时回退，不会把已有空字符串替换为键名。
    names = {key: names.get(key, key) for key in birthdays}

    try:
        # 两次写入各自是原子的，但合起来不是事务；第二份失败时需要恢复第一份。
        fileOperations._write_json("characters_birthday_data.json", birthdays)
        fileOperations._write_json("characters_name.json", names)
    except BaseException:
        # 尽力恢复两份文件的原始字节状态；无论回滚是否完全成功都重抛最初异常。
        for path, content in previous.items():
            try:
                if content is None:
                    if os.path.exists(path):
                        os.remove(path)
                else:
                    with open(path, "wb") as file:
                        file.write(content)
            except OSError:
                # 回滚本身也可能因权限/文件占用失败；忽略它，保留并传播原异常。
                pass
        raise
    return added, updated
