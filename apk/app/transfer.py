"""角色数据 JSON 导出 / 导入的格式校验与文档生成（与桌面版规则一致）。

模块职责：只处理 Python/JSON 数据对象，不直接读写文件、不显示控件，也不修改传入的角色表：
- _parse_character_import(data)：对 json.loads 的结果做整份校验，返回规范化的角色条目；
- _build_character_export(...)：把当前内存角色表整理成版本 1 的导出文档；
- _ImportDataError：用 code 字段区分「格式非法」与「空角色列表」，供界面选择提示文案。

导入文档要求顶层是对象，且 app=="CharactersBirthday"、format==1、characters 是非空列表；每个条目
必须是对象，key 非空且去空白后不重复，name 为字符串（空值回退为 key），birthday 为可规范成
"MM-DD" 的字符串。任一条目不合法都会拒绝整份文件，不会只导入一部分。合并进现有角色以及写入
客户端存储是 transferView.py 的职责。

导出文档字段：app（应用标识）、format（格式版本 1）、exported_at（本机本地时间、精确到秒、
不带时区）、includes_default（是否包含默认角色）、count（实际导出数量）、characters（按传入
映射的迭代顺序排列；每项含 key、name、birthday、default）。默认角色按键名是否在启动时保存的
DEFAULT_BIRTHDAYS 快照中识别；不包含默认角色时仅按该键名过滤。

依赖：datetime（生成导出时间）、constants（格式标识/版本）、birthdayCore（默认键名快照与生日
归一化）。数据流/副作用：导入仅构造新的列表与字典；导出读取参数与系统当前时间，不改动输入，
也没有文件或网络 I/O。
"""
from datetime import datetime

from .constants import EXPORT_APP_MARK, EXPORT_FORMAT_VERSION
from .birthdayCore import DEFAULT_BIRTHDAYS, _normalize_birthday

class _ImportDataError(ValueError):
    """导入文件不合法；code 为 "invalid_format" 或 "empty"。

    继承 ValueError，使异常同时可被当作普通值错误捕获。异常消息就是传入的 code；上层的
    transferView 捕获本类型后，根据 code 区分「格式不正确/非本应用导出」与「没有可导入角色」。
    """

    def __init__(self, code):
        """初始化导入校验异常。

        参数 code：机器可读的错误码，当前调用点只会传 "invalid_format" 或 "empty"；本类不校验
        其取值。返回 None。副作用：把 code 同时交给 ValueError 作为消息，并保存为同名属性，
        不执行 I/O。
        """
        super().__init__(code)
        self.code = code


def _parse_character_import(data):
    """校验导入的 JSON 对象，返回 [{"key", "name", "birthday"}]（规则与桌面版一致）。

    参数：
    - data：已由调用方解码的 JSON 值（通常来自 json.loads），尚不一定满足本应用格式。

    返回：按输入顺序排列的字典列表；每项的 key 已去首尾空白，name 已去首尾空白且空字符串
    回退为 key，birthday 已用 _normalize_birthday 规范成两位月日 "MM-DD"（如 "4/1" → "04-01"）。
    条目里的 default 字段以及顶层 exported_at/includes_default/count 等额外信息不参与校验，
    会被忽略，不原样带入返回值。

    失败路径：以下任一情况都会立即抛出 _ImportDataError，整份输入被拒绝且不产生部分结果：
    - code="invalid_format"：顶层不是 dict；app 或 format 不匹配当前标识/版本；characters
      不是 list；某个条目不是 dict；key 不是字符串、全空白或在去空白后与先前条目重复；
      name 存在但不是字符串；birthday 不是字符串或不能规范为合法范围（月 1~12、日 1~32）。
    - code="empty"：结构合法但 characters 为空列表 []，即没有任何可导入条目。

    本函数只读取并构造新对象，不修改 data、现有角色表或存储，也不进行合并。
    """
    # 顶层必须是对象，才能按导出格式读取 app/format/characters 三个字段。
    if not isinstance(data, dict):
        raise _ImportDataError("invalid_format")
    # 同时核对软件标识与整数版本，避免把其它 JSON 或未来不兼容版本误当角色数据。
    if data.get("app") != EXPORT_APP_MARK or data.get("format") != EXPORT_FORMAT_VERSION:
        raise _ImportDataError("invalid_format")
    characters = data.get("characters")
    if not isinstance(characters, list):
        raise _ImportDataError("invalid_format")
    entries = []
    seen = set()  # 记录去空白后的 key；任意重复都会使整份文件失败。
    for item in characters:
        if not isinstance(item, dict):
            raise _ImportDataError("invalid_format")
        key = item.get("key")
        if not isinstance(key, str) or not key.strip():
            raise _ImportDataError("invalid_format")
        key = key.strip()
        # 在 strip 之后判重，因此 "alice" 与 " alice " 被视为同一个键名。
        if key in seen:
            raise _ImportDataError("invalid_format")
        name = item.get("name", "")
        if not isinstance(name, str):
            raise _ImportDataError("invalid_format")
        # 名称允许留空；缺省、空串或纯空白都回退使用已规范化的 key 作为显示名。
        name = name.strip() or key
        raw_birthday = item.get("birthday")
        if not isinstance(raw_birthday, str):
            raise _ImportDataError("invalid_format")
        # 归一化只规定月/日数值范围，并容许 02-29、08-32 这类设定日期；格式不符则返回 None。
        birthday = _normalize_birthday(raw_birthday)
        if birthday is None:
            raise _ImportDataError("invalid_format")
        seen.add(key)
        entries.append({"key": key, "name": name, "birthday": birthday})
    # 必须放在逐项校验之后：非法条目仍报 invalid_format，只有整份结构合法且确实没有条目才报 empty。
    if not entries:
        raise _ImportDataError("empty")
    return entries


def _build_character_export(birthday_data, names_data, include_defaults):
    """按当前内存角色生成导出文档；默认角色按键名是否属于内置默认角色识别。

    参数：
    - birthday_data：角色键名到生日字符串的映射（通常传入运行时 BIRTHDAYS）；决定导出项及顺序。
    - names_data：角色键名到显示名的映射（通常传入 NAMES）；缺失或值为空时回退为键名。
    - include_defaults：是否同时导出默认角色；按真值判断，并规范成 bool 写入 includes_default。

    返回：可直接交给 json.dumps 的导出文档字典（结构见模块说明）。characters 中每个条目的
    default 表示键名是否属于启动时保存的内置默认键名集合；即使内置角色已被修改，只要键名仍
    属于默认集合，就仍视为默认角色。include_defaults 为假时跳过这些键，只保留其它键。
    函数不校验 birthday_data 里的生日是否规范，而是原样写入；正常调用方传入的是已规范化数据。

    失败路径：不捕获异常；birthday_data 缺少 items() 或 names_data 缺少 get() 会抛 AttributeError，
    datetime.now() 等系统调用异常会向外传播。副作用：无输入修改、无 I/O，仅读取系统本地当前时间。
    """
    # 快照只提供“哪些键是软件内置默认角色”的集合；与当前显示名是否被修改无关。
    default_keys = set(DEFAULT_BIRTHDAYS)
    characters = []
    for key, birthday in birthday_data.items():
        is_default = key in default_keys
        # 不包含默认角色时只过滤默认键名；非默认键名（用户添加或改名产生的新键）都会导出。
        if is_default and not include_defaults:
            continue
        characters.append({
            "key": key,
            # 显示名为空或缺失时用键名兜底，保证导出项仍可被识别与展示。
            "name": names_data.get(key) or key,
            "birthday": birthday,
            "default": is_default,
        })
    return {
        "app": EXPORT_APP_MARK,
        "format": EXPORT_FORMAT_VERSION,
        # 本机本地时间、精确到秒且不带时区偏移；仅记录导出时刻，不参与导入校验。
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "includes_default": bool(include_defaults),
        "count": len(characters),
        "characters": characters,
    }
