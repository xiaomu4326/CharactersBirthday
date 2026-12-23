"""生日日期计算与提醒时间：纯逻辑，不依赖 Flet。

模块职责：集中实现不依赖界面的日期与文案辅助逻辑：
- 生日文本归一化/解析、真实日期与「设定上不存在的日期」的换算；
- 距下次生日剩余天数、下次生日时刻与秒级倒计时；
- 全部角色、Top N、收藏角色的排序以及键名/显示名搜索；
- Android 生日提醒的触发时刻与稳定的通知 ID。

主要符号：DEFAULT_BIRTHDAYS/DEFAULT_NAMES（导入时保存的默认快照，供恢复与导出判断使用）、
_normalize_birthday/_parse_birthday、_remaining_days/_next_birthday/_countdown、
_all_characters/_top_characters/_favorite_characters、_search_norm/_search_characters、
_reminder_datetime/_reminder_id。

日期口径与边界：
- 合法月份为 1~12、日期为 1~32，不按具体月份校验真实天数；超过当月最大天数（如 08-32）称
  虚拟日期，按「下个月 1 日 00:00」参与倒计时/剩余天数，到达该时刻后顺延一年，因此永远不会
  真正到达生日当天；系统提醒对虚拟日期直接不排期。
- 02-29 不算虚拟日期；平年由 _make_date/_make_datetime 回退到 02-28，构造其它非法日期返回 None。
- 日期运算使用本机时区的 naive date/datetime；倒计时和排序取 clock.py 的应用时钟（会受开发者
  测试偏移影响）；_reminder_datetime 的默认基准却是真实系统 datetime.now()，不受测试时钟影响。

依赖：标准库 re、unicodedata、zlib、datetime；data.py 的 BIRTHDAYS/NAMES（DEFAULT_* 仅做浅拷贝，
运行期间其它模块会原地更新 BIRTHDAYS/NAMES，以反映本地存储和用户操作）；clock.py 的应用时钟；
constants.py 的提醒时刻、次数、ID 基数。
数据流/副作用：本模块不写存储或文件、不修改角色表；函数只读全局数据并返回新值/新列表。默认快照
只在模块首次导入时建立；测试时间或角色数据的变化会改变后续计算结果。
"""
import re
import unicodedata
import zlib
from datetime import date, datetime

from .data import BIRTHDAYS, NAMES
from .clock import _clock_now, _clock_today
from .constants import NOTIFY_HOUR, NOTIFY_MINUTE, REMINDER_OCCURRENCES, REMINDER_ID_BASE

# 软件最初的默认角色数据（「恢复初始设置」用）：运行时增删改只改内存/本地存储，这里保留快照
# 在导入时做 dict 浅拷贝：值是字符串，因此即使外部原地改写 BIRTHDAYS/NAMES，这两份默认表也不变。
DEFAULT_BIRTHDAYS = dict(BIRTHDAYS)
DEFAULT_NAMES = dict(NAMES)

def _normalize_birthday(text):
    """把生日文本规范成 "MM-DD"（允许 4-1、04/01 这类写法）；非法时返回 None。

    月份 1~12、日期 1~32：日期超过当月天数时按「设定日期」处理
    （例如 08-32 会按 9 月 1 日那一刻倒计时，且永远不会真正到达）。

    参数 text：预期为生日输入字符串；None 或空值在 text or "" 处等同于空文本。
    匹配规则：整体只能是两个 1~2 位数字，中间夹一个 -、/ 或 . 分隔符，允许首尾及分隔符
    两侧有空白（如 " 4 / 1 "）；月、日再各自转成整数校验范围，通过后补零为两位 MM-DD。
    返回：规范化字符串；不匹配或月/日越界时返回 None。注意这里只做粗粒度范围校验，不检查
    具体月份天数，02-29、08-32 均算可保存的「设定日期」。失败路径：真值非字符串可能由
    re.fullmatch 抛 TypeError，本函数不捕获；无副作用。
    """
    # 月、日各限制为 1~2 位数字，只允许单个 "-"、"/"、"." 分隔；fullmatch 要求整串匹配，禁止额外前后缀。
    match = re.fullmatch(r"\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*", text or "")
    if match is None:
        return None
    month, day = int(match.group(1)), int(match.group(2))
    # 统一的范围门槛：月必须 1~12，日放宽到 1~32，具体月份天数留给虚拟日期机制处理。
    if not (1 <= month <= 12 and 1 <= day <= 32):
        return None
    return f"{month:02d}-{day:02d}"

# 每个月最多允许的"日期"（2 月留到 29 日，闰年由 _make_date 处理）
# 这是虚拟日期的判定阈值，不是精确的公历月长：2 月放宽到 29 日，所以平年的 02-29 不算虚拟，
# 而是在构造时回退成 02-28。
_MAX_DAY = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30,
            7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}


def _parse_birthday(birthday):
    """把 "MM-DD" 拆成 (月, 日)；格式不对时返回 None。

    只拆格式、不校验日期真伪 —— 设定上的 8 月 32 日这种日期也要能存。

    参数 birthday：通常为 _normalize_birthday 生成的字符串，但本函数只按 "-" 拆成恰好两段
    再转 int，不强制两位宽度或真实月长。返回 (month, day) 二元组，月/日范围同样为
    1<=month<=12、1<=day<=32；拆分失败（如 None 或无 split 的对象触发 AttributeError，
    段数不是恰好两段触发 ValueError）、非整数或越界时返回 None；bytes 等 split 签名不匹配
    的输入可能抛 TypeError，本函数未捕获。不读取年份、不处理闰年，无副作用。
    """
    try:
        month, day = (int(part) for part in birthday.split("-"))
    except (AttributeError, ValueError):
        return None
    # 这里也只检查粗粒度范围；超过当月实际天数的值保留下来，由 _is_virtual_date 识别。
    if not (1 <= month <= 12) or not (1 <= day <= 32):
        return None
    return month, day


def _is_virtual_date(month, day):
    """日期是否在现实中不存在（超过当月最大天数，如 8 月 32 日）。

    参数 month、day：已经过 _parse_birthday 校验的整数月/日。返回 bool：day 大于 _MAX_DAY[month]
    即视为虚拟日期。此判定不涉及年份，02-29 因为阈值预留到 29 而不算虚拟；04-31、08-32 等返回
    True。失败路径：month 不在 1~12 时查表抛 KeyError（调用方保证先解析校验）；无副作用。
    """
    return day > _MAX_DAY[month]


def _virtual_date(year, month):
    """设定日期对应的时刻：下个月 1 日（8 月 32 日 → 9 月 1 日）。

    参数 year、month：当前参考年份与虚拟日期所在月份（1~12）。返回 date；12 月的虚拟日期
    顺延到次年 1 月 1 日。该换算只依赖月份，不区分具体多出的日期数（8 月 31 日后的任何虚拟日
    都映射为 9 月 1 日）。失败路径：month 越界或 year 超出 date 支持范围时 date() 抛 ValueError；
    本函数不捕获；无副作用。
    """
    return date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)


def _virtual_moment(year, month):
    """同上，返回 datetime（当天 00:00:00）。

    参数 year、month：参考年份与虚拟日期月份，规则同 _virtual_date：映射到下个月 1 日的零点，
    12 月映射到次年 1 月 1 日零点。返回 naive datetime。失败路径：非法月/年份由 datetime()
    抛 ValueError，本函数不捕获；无副作用。
    """
    return (datetime(year + 1, 1, 1) if month == 12
            else datetime(year, month + 1, 1))


def _make_date(year, month, day):
    """构造日期；2 月 29 日在平年回退到 2 月 28 日，其它不存在的日期返回 None。

    参数 year、month、day：待构造的公历分量。返回 datetime.date；若 date() 因该日期不存在
    而抛 ValueError，仅当 month==2 且 day==29 时改构造当年 02-28（平年兼容规则），其余情况
    返回 None。正常年份范围内无副作用；此函数不处理虚拟日期，08-32 之类会走 None 分支。
    """
    try:
        return date(year, month, day)
    except ValueError:
        # 仅对 2 月 29 日做平年回退；其它超过当月天数或月份/年份非法的输入都判为无法构造。
        if month == 2 and day == 29:
            return date(year, 2, 28)
        return None


def _make_datetime(year, month, day):
    """构造当天 00:00:00 的 datetime；规则同 _make_date。

    参数 year、month、day：待构造的日期分量。返回 naive datetime（时:分:秒和微秒均为 0）；
    若构造失败，仅 02-29 回退为当年 02-28 00:00:00，其余不存在的日期返回 None。失败路径与
    异常策略同 _make_date；无 I/O、无副作用。
    """
    try:
        return datetime(year, month, day)
    except ValueError:
        # 与 _make_date 保持一致：平年遇到 02-29 时按 02-28 的零点计算。
        if month == 2 and day == 29:
            return datetime(year, 2, 28)
        return None

def _remaining_days(name, today=None):
    """返回角色距离下次生日的剩余天数；找不到角色或日期无法解析时返回 None。

    参数：
    - name：角色键名，从全局 BIRTHDAYS 查生日；不存在则返回 None；
    - today：可选的 date 基准日；省略或假值时使用 _clock_today()（含开发者测试时钟偏移）。

    返回：非负整数，表示 (目标日 - today).days；今天生日为 0。规则如下：
    - 虚拟日期（如 08-32）：目标取基准年内的下月 1 日；若该目标已不晚于 today（<=），则再
      顺延到下一年同一虚拟时刻。因此不会返回 0：8/31 看 08-32 差 1 天，到 9/1 就直接算次年 9/1。
    - 真实日期：构造 today 所在年的生日；若严格早于 today（<）则顺延到次年重新构造。今天恰好
      是生日时保留当年日期并返回 0；02-29 在平年由 _make_date 回退为 02-28。
    失败路径：角色不存在、生日解析失败或 _make_date 返回 None 时返回 None；年份越界等由构造
    函数抛出的 ValueError 在本函数中未捕获。副作用：只读 BIRTHDAYS，通常读一次应用时钟。
    """
    birthday = BIRTHDAYS.get(name)
    if birthday is None:
        return None
    parsed = _parse_birthday(birthday)
    if parsed is None:
        return None
    month, day = parsed
    today = today or _clock_today()

    # 设定上不存在的日期：按"下个月 1 日"计算，到点即翻到明年，永远到不了 0
    if _is_virtual_date(month, day):
        target = _virtual_date(today.year, month)
        # 用 <= 而非 <：目标日当天 00:00 起就视为已过，立即滚到下一年，避免虚拟日期出现 0 天。
        if target <= today:
            target = _virtual_date(today.year + 1, month)
        return (target - today).days

    bd = _make_date(today.year, month, day)
    if bd is None:
        return None
    # 真实生日当天仍返回 0；只有已经过去（严格早于今天）才改算下一年的生日。
    if bd < today:
        bd = _make_date(today.year + 1, month, day)
        if bd is None:
            return None
    return (bd - today).days


def _next_birthday(name):
    """返回角色下一次生日的时刻（当天 00:00:00）；日期无法解析时返回 None。

    参数 name：角色键名；生日来自全局 BIRTHDAYS，基准时间取 clock._clock_now()（含测试偏移）。
    返回：严格晚于当前应用时间的下一个生日零点，类型为 naive datetime；找不到角色或日期无法
    解析/构造时返回 None。

    边界规则：
    - 虚拟日期映射为下月 1 日 00:00:00；若该时刻已不晚于 now（<=），顺延到下一年同一虚拟时刻。
    - 真实日期先构造今年零点；只要 nxt <= now（包括生日当天已经过了零点、或恰好等于零点），
      就改构造次年零点。因此它始终指向「未来」而非展示用的剩余 0 天；页面在生日当天会先由
      today_key 显示「今天」，不会拿它来展示 0 秒倒计时。
    - 平年 02-29 回退到 02-28 零点。
    失败路径：角色/解析失败或 _make_datetime 返回 None 时返回 None；其它构造异常不捕获。
    副作用：只读 BIRTHDAYS 与时钟，不修改状态。
    """
    birthday = BIRTHDAYS.get(name)
    if birthday is None:
        return None
    parsed = _parse_birthday(birthday)
    if parsed is None:
        return None
    month, day = parsed
    now = _clock_now()

    if _is_virtual_date(month, day):
        target = _virtual_moment(now.year, month)
        # 与 _remaining_days 的虚拟日期口径一致：到点即顺延一年，永远不把目标当作已到达的生日。
        if target <= now:
            target = _virtual_moment(now.year + 1, month)
        return target

    nxt = _make_datetime(now.year, month, day)
    if nxt is None:
        return None
    # 用 <= now 保证返回严格未来时刻；当天零点即已算「过去」，倒计时将指向下一年。
    if nxt <= now:
        nxt = _make_datetime(now.year + 1, month, day)
        if nxt is None:
            return None
    return nxt


def _countdown(name):
    """返回 (days, hours, minutes, seconds) 精确倒计时；找不到返回 None。

    参数 name：角色键名。调用 _next_birthday(name) 取得严格未来的目标零点，再减一次
    _clock_now()；目标不存在或无法构造时返回 None。总秒数用 int(...total_seconds()) 截去
    小数秒，然后依次按 86400、3600、60 用 divmod 拆成天、时、分、秒四个整数元组。
    目标为虚拟日期的下月 1 日零点，到达后 _next_birthday 会自动滚到明年；平年 02-29 按 02-28。
    目标时刻由 _next_birthday 内的第一次读时钟决定，减法用第二次读数；若两次之间时钟被调整，
    结果会按该差异偏移。不修改角色数据，无副作用。
    """
    nxt = _next_birthday(name)
    if nxt is None:
        return None
    # _next_birthday 已选出严格未来的目标时刻；int 截断小数秒后按日/时/分/秒逐级拆分。
    total = int((nxt - _clock_now()).total_seconds())
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    return days, hours, minutes, seconds

def _all_characters(favorites=None):
    """返回全部角色英文名列表：收藏在前，各自按生日临近排序（缺失生日的排最后）。

    参数 favorites：收藏角色键名集合或可迭代对象；None/空值按空集合处理，不会修改传入对象。
    返回包含 BIRTHDAYS 全部键的新列表（list[str]）；favorites 中不存在于 BIRTHDAYS 的多余键
    不影响结果，只用于判断分组。排序键为三元组：
    (0 收藏 / 1 非收藏, 剩余天数是否为 None, 剩余天数；缺失时用 0 占位)。
    因而两组内部都先按天数升序，无法计算天数的角色排在本组末尾；Python 稳定排序使剩余天数
    相同的角色保持 BIRTHDAYS 的插入顺序。无副作用，读取全局角色表与当前应用时钟。
    """
    favorites = favorites or set()
    items = [(name, _remaining_days(name)) for name in BIRTHDAYS]
    # 第一项把收藏分组置前；第二项把 None 排在有效天数之后；第三项按天数升序（None 以 0 占位，
    # 但同组内第二项已将它排到最后，所以该占位不会参与有效天数之间的比较）。
    items.sort(key=lambda item: (
        0 if item[0] in favorites else 1,
        item[1] is None,
        item[1] if item[1] is not None else 0,
    ))
    return [name for name, _ in items]


def _top_characters(limit=5):
    """最近生日 Top N：按生日剩余天数从近到远排序（与收藏无关，始终是全体角色里最近的 N 位）。

    参数 limit：最多返回的条数，默认 5。先对 BIRTHDAYS 中所有能算出剩余天数的角色组成
    (键名, 天数) 列表，无法计算（缺失或非法生日）的剔除；按天数升序稳定排序（同天数沿用
    BIRTHDAYS 顺序），最后按 limit 切片。返回 list[(name, days)]，无有效角色时为空列表；
    不读取 favorites，不改动输入，无副作用。
    """
    items = [(name, days) for name, days in
             ((n, _remaining_days(n)) for n in BIRTHDAYS) if days is not None]
    # 稳定升序排序；这里不按收藏加权，收藏角色只影响首页独立收藏区与下拉顺序。
    items.sort(key=lambda item: item[1])
    return items[:limit]


def _favorite_characters(favorites=None):
    """收藏分区：收藏角色按生日剩余天数从近到远排序（缺失生日的忽略）。

    参数 favorites：收藏键名集合或可迭代对象；None/空值按空集合处理。仅保留同时存在于
    favorites 与 BIRTHDAYS、且 _remaining_days 能返回非 None 的角色，按剩余天数升序稳定排序
    （同天数保持 BIRTHDAYS 顺序）。返回 list[(键名, 剩余天数)]；不修改 favorites 或角色表。
    收藏集合里不存在于 BIRTHDAYS 的键会被忽略；虚拟日期仍能算出天数，若在收藏中且角色存在则
    会被包含。读取应用时钟，无副作用。
    """
    favorites = favorites or set()
    items = [(name, days) for name, days in
             ((n, _remaining_days(n)) for n in BIRTHDAYS)
             if name in favorites and days is not None]
    # 仅按剩余天数升序；排序稳定，同天数时按 BIRTHDAYS 的插入顺序排列。
    items.sort(key=lambda item: item[1])
    return items


def _search_norm(text):
    """搜索用规范化：统一全角/半角等兼容字符、忽略大小写，并去掉 NFKD 拆分出的组合附加符。

    参数 text：搜索输入或被搜索文本；None 等假值在 text or "" 处按空字符串处理。
    处理顺序：unicodedata.normalize("NFKD") 做兼容分解（全角字母数字等变基础形式），过滤掉
    unicodedata.combining(ch) 非零的组合附加符（如带重音/浊点的组合），再 casefold() 做
    Unicode 大小写折叠，最后 strip() 去首尾空白。注意 ー 等非组合字符的独立符号不会被删除，
    也不做假名/罗马字互转。返回规范化后的字符串；真值非字符串时 normalize 可能抛 TypeError，
    本函数不捕获。只构造新字符串，无副作用。
    """
    # NFKD 把兼容字符拆成基础字符与附加符；再丢弃 combining 非零的附加符，比较时忽略重音差异。
    text = unicodedata.normalize("NFKD", text or "")
    # casefold 比 lower 更彻底地折叠 Unicode 大小写，strip 去掉首尾空白（不改中间空格）。
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().strip()


def _search_characters(query, keys, names):
    """按键名或显示名称搜索角色，返回匹配的键名列表（保留 keys 的顺序）。

    参数：
    - query：用户输入的搜索串，经 _search_norm 规范化；
    - keys：待筛选角色键名序列，保持原顺序遍历；
    - names：键名到显示名的映射，缺失时以键名本身作为显示名。

    返回 list[str]：规范化后的查询非空时，键名或显示名规范化后包含该查询作为子串的角色键名；
    空/纯空白查询返回 []（不返回全部候选）。匹配不区分大小写与兼容字符形式。失败路径：keys
    或 names 缺少预期方法/类型异常会向上传播；真值文本非字符串在规范化时可能 TypeError。
    只读输入，无副作用。
    """
    q = _search_norm(query)
    # 空白查询直接无结果，避免把整个角色库当作搜索结果铺开。
    if not q:
        return []
    return [en for en in keys
            if q in _search_norm(en) or q in _search_norm(names.get(en, en))]

def _reminder_datetime(name, occurrence=0, now=None):
    """该角色第 occurrence 次未来生日的提醒时刻（本机时区的 naive datetime）。

    设定上不存在的日期（如 8 月 32 日）永远等不到"当天"，与 _remaining_days
    的口径一致，直接不排提醒。日期无法解析时同样返回 None。

    参数：
    - name：BIRTHDAYS 中的角色键名；缺失或生日无法解析返回 None；
    - occurrence：未来提醒的 0 基下标，0 表示现在之后的第一次生日提醒；
    - now：可选基准时间（naive datetime）；省略或假值时直接用 datetime.now()。这里直接读取
      系统时钟而不调用 _clock_now()，所以开发者测试时间只影响展示与排序，不改变真实系统
      闹钟排期。

    计算口径：虚拟日期直接不排；其余从 now.year 起检查连续 4 个年份，用 _make_datetime 构造
    每年生日零点（平年 02-29 回退到 02-28），替换为当天的 NOTIFY_HOUR:NOTIFY_MINUTE:00，
    只收集严格晚于 now 的时刻（remind > now；恰等于 now 视为已到点）。列表按年份升序，
    返回 upcoming[occurrence]；若 occurrence 超出这 4 年内的可用提醒数则返回 None。occurrence
    应为非负整数；负数不会被提前拒绝，会按 Python 负下标取列表靠后的项。
    副作用：只读 BIRTHDAYS 与常量，不写存储、不调度通知；默认读取真实系统本地时钟。
    """
    birthday = BIRTHDAYS.get(name)
    if birthday is None:
        return None
    parsed = _parse_birthday(birthday)
    if parsed is None:
        return None
    month, day = parsed
    # 虚拟日期没有真实「生日当天」，与剩余天数口径保持一致：不安排系统提醒。
    if _is_virtual_date(month, day):
        return None

    # 默认直接用真实系统本地时间，而不是开发者测试时钟；保证提醒落点与设备日历一致。
    now = now or datetime.now()
    upcoming = []
    # 扫描连续 4 个年份：当前年提醒可能已过，仍要为 occurrence=0/1 等后续顺序补齐候选；
    # 按年份递增收集，得到的 upcoming 天然按时间升序排列。
    for year in range(now.year, now.year + 4):
        moment = _make_datetime(year, month, day)
        if moment is None:
            continue
        remind = moment.replace(hour=NOTIFY_HOUR, minute=NOTIFY_MINUTE,
                                second=0, microsecond=0)
        if remind > now:            # 今天已过提醒时刻就顺延到明年
            upcoming.append(remind)
    # occurrence 是“仍然在未来的提醒”列表下标，而非从今年起的固定年份偏移。
    if occurrence >= len(upcoming):
        return None
    return upcoming[occurrence]


def _reminder_id(name, occurrence=0):
    """定时通知的 id：按角色键名取稳定哈希，重复排同一角色只会覆盖、不会堆叠。

    参数 name：角色键名，按 UTF-8 字节计算 CRC32；occurrence：0 基的提醒序号，默认 0。
    计算：digest = zlib.crc32(name.encode("utf-8")) % 900000（范围 0~899999），返回
    REMINDER_ID_BASE + digest * REMINDER_OCCURRENCES + occurrence。同一 name 与 occurrence
    在任何进程、任何日期都得到同一个整数 ID，所以重排同一提醒会复用它，取消时也能由同一公式
    找回。CRC32 取模只有 90 万个桶，不同名字可能哈希碰撞而共享 ID 组，并非唯一性保证；
    occurrence 应处于 0~REMINDER_OCCURRENCES-1，超出范围可能与其他角色的槽位重叠。
    返回 int；name 非字符串时 .encode 会抛 AttributeError，本函数不捕获。无副作用。
    """
    # CRC32 是稳定但非加密哈希；取模缩小 Android 通知 id 范围，保留发生碰撞的可能。
    digest = zlib.crc32(name.encode("utf-8")) % 900000
    # 每个哈希桶预留 REMINDER_OCCURRENCES 个连续槽位；再加基数，避开即时通知 id=1。
    return REMINDER_ID_BASE + digest * REMINDER_OCCURRENCES + occurrence
