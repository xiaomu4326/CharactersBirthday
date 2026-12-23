"""应用内统一时钟。

正常模式下直接返回系统时间；开发者模式开启后，应用时间 = 真实时间 + 测试偏移量。
测试偏移只保存在内存里（重启应用即恢复真实时间），不会改动系统时间，也不会改动角色数据。

实现约定：
- 所有偏移状态集中在模块级变量 _OFFSET 中，由本进程内所有调用者共享；
  日历计算通过 now()/today() 读取时间，才能与开发者模式保持一致。
- 时间为不带时区信息的本机本地 datetime/date，不做 UTC 转换、夏令时处理
  或网络对时。偏移量是“真实时间 + 固定偏移”，测试时间仍以真实速率流逝，
  不会停在某一瞬间。
- 模块没有持久化逻辑，不读写 settings.json，也不调用系统 API 改系统时钟；
  关闭应用或重启解释器后自动回到真实时间模式。
"""
from datetime import datetime, timedelta

# ---------- 进程内时钟偏移状态 ----------
_OFFSET = None   # None 表示未开启开发者模式；timedelta 表示相对真实时间的偏移


def is_dev_mode():
    """判断开发者模式（测试时间）当前是否开启。

    参数:
        无。

    返回:
        bool: 模块级 _OFFSET 不为 None 时为 True，否则为 False。

    副作用:
        只读取模块状态，不修改时间偏移。
    """
    return _OFFSET is not None


def enable_dev_mode():
    """开启开发者模式：初始偏移为 0（仍显示真实当前时间）。

    参数:
        无。

    返回:
        None。

    副作用:
        仅在尚未开启时把模块级 _OFFSET 设为 timedelta(0)。重复调用是幂等的，
        不会清除或重置已经设置的测试偏移。
    """
    global _OFFSET
    # 只在关闭状态初始化；若已开启，保留当前测试时间不变。
    if _OFFSET is None:
        _OFFSET = timedelta(0)


def disable_dev_mode():
    """关闭开发者模式，恢复真实时间。

    参数:
        无。

    返回:
        None。

    副作用:
        丢弃当前进程内的测试偏移（把 _OFFSET 置为 None）；不改系统时钟
        或磁盘文件。原本未开启时调用也安全。
    """
    global _OFFSET
    _OFFSET = None


def now():
    """返回应用内当前时间。开发者模式开启时仍会随着真实时间自然流逝。

    参数:
        无。

    返回:
        datetime: 不带时区的本机本地时间。未开启开发者模式时直接取
        datetime.now()；开启时返回 datetime.now() + _OFFSET。由于每次
        调用都重新读取真实时间，测试时间会继续按真实速率推进。

    副作用:
        读取模块状态与系统时钟；底层 datetime 运算异常时向外传播。
    """
    if _OFFSET is None:
        return datetime.now()
    return datetime.now() + _OFFSET


def today():
    """返回应用内“今天”的日期。

    参数:
        无。

    返回:
        datetime.date: now() 的日期部分。开发者模式开启时返回加过偏移的
        测试日期；日期相关业务应使用本函数而非直接调用 date.today()。

    副作用:
        间接受 now() 的时钟读取影响，不修改状态。
    """
    return now().date()


def set_now(value):
    """把测试时间设为指定 datetime；之后仍随时间自然流逝。

    参数:
        value: 目标本地时间，预期为 naive datetime。函数会计算它与
            datetime.now() 的差；若传入类型不兼容（例如 aware datetime），
            减法可能抛出 TypeError。

    返回:
        None。

    副作用:
        开启或更新开发者模式，把模块级 _OFFSET 设为调用瞬间的
        value - datetime.now()。因为基准是调用时现取的真实时间，之后
        now() 会从 value 附近继续随真实时钟前进；不改系统时间或用户数据。
    """
    global _OFFSET
    # 记录目标时刻相对当前系统时钟的差值；以后每次 now() 用当前真实时间加回。
    _OFFSET = value - datetime.now()


def shift(days=0, hours=0, minutes=0, seconds=0):
    """在当前测试时间上增减（如果开发者模式还没开，先归零再偏移）。

    参数:
        days, hours, minutes, seconds: 传给 datetime.timedelta 的增减量，
            允许正负数，范围与类型约束沿用标准库 timedelta。

    返回:
        None。

    副作用:
        未开启开发者模式时先把 _OFFSET 初始化为零，因此调用后会启用
        开发者模式并相对真实时间偏移指定时长；已开启时在原偏移上累加。
        只改内存状态，不影响系统时钟。
    """
    global _OFFSET
    # 首次调用 shift 等价于“开启模式并立即偏移”，而不是在关闭状态下无效。
    if _OFFSET is None:
        _OFFSET = timedelta(0)
    _OFFSET += timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def reset_to_real():
    """保持开发者模式开启，但把偏移归零（回到真实当前时间）。

    参数:
        无。

    返回:
        None。

    副作用:
        仅在开发者模式已开启时把 _OFFSET 设回 timedelta(0)；若原本
        未开启（_OFFSET 为 None），本函数什么都不做，不会顺手启用模式。
    """
    global _OFFSET
    if _OFFSET is not None:
        _OFFSET = timedelta(0)


def parse(text):
    """解析用户输入的测试时间，返回 datetime 或 None。

    支持 YYYY-MM-DD HH:MM:SS、YYYY-MM-DD HH:MM、YYYY-MM-DD；
    也接受 T 分隔或 / 分隔。

    参数:
        text: 待解析的字符串（或 None/空值）。先去除首尾空白，再把大写
            "T" 替换为空格、"/" 替换为 "-"，随后按上述三种格式依次调用
            datetime.strptime 尝试完整解析；未提供时间部分时时刻为 00:00:00。

    返回:
        datetime | None: 匹配成功返回 naive datetime；空输入、格式不符或
        日期在日历上不存在（如 2026-02-30）时返回 None。

    注意:
        仅替换大写 T，接受的是无时区偏移的本地时间；不修改模块时钟状态。
        输入预期是 str 或 None/空串，其他真值类型可能因没有 strip 方法而
        抛 AttributeError。
    """
    # 统一输入中的分隔符后再匹配，避免为 T 分隔和斜杠格式重复写解析逻辑。
    text = (text or "").strip().replace("T", " ").replace("/", "-")
    if not text:
        return None
    # 从含秒到只含日期依次尝试；strptime 不匹配时抛 ValueError，换下一种格式。
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def format_now(value=None):
    """把时间格式化为固定宽度的本地日期时间字符串。

    参数:
        value: 可选的 datetime（或具有 year/month/day/hour/minute/second
            属性的对象）。为 None 或其他假值时改用应用时钟 now()，因此
            开发者模式下显示的是测试时间。

    返回:
        str: "YYYY-MM-DD HH:MM:SS" 格式，月份、日、时、分、秒均补零到
        两位，年份至少补足四位（例如 "2026-04-01 09:05:07"）。

    副作用:
        仅在需要默认值时读取应用时钟；不修改状态，不检查日期是否合法。
    """
    value = value or now()
    # 用显式格式而非 strftime 的本地化格式，确保各平台输出列宽固定。
    return (f"{value.year:04d}-{value.month:02d}-{value.day:02d} "
            f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}")
