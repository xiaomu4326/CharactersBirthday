"""应用内时钟：开发者模式可切换测试时间（只影响本进程，重启即恢复真实时间）。

模块职责：为界面时钟、生日排序、倒计时和日期比较提供统一的「现在」与「今天」。普通模式下直接
读取系统本地时间；开发者模式开启后，在系统时间上叠加进程级偏移 _DEV_OFFSET，因此测试时间
仍会按真实速度自然走秒，而不是停在一个固定值。

主要符号：
- _clock_now / _clock_today：读取当前应用时间或日期。
- _clock_dev_enabled / enable / disable / set / shift / reset：检查并修改测试时间。
- reset_dev_clock：应用每次创建控制器时调用，彻底关闭开发者测试时钟。

依赖：仅标准库 datetime、timedelta。偏移只保存于内存，不写入本地存储；进程重启后恢复真实时间。
返回的时间均为本机时区的 naive datetime/date。副作用：只有 _clock_dev_* 与 reset_dev_clock
会改写全局 _DEV_OFFSET；读取函数不修改状态。
"""

from datetime import datetime, timedelta

# None 表示未开启；timedelta 表示相对系统真实时间的偏移，timedelta(0) 同样算已开启。
_DEV_OFFSET = None   # None=未开启开发者模式；timedelta=相对真实时间的偏移


def _clock_now():
    """返回应用内当前时间。

    无参数。未开启开发者模式（_DEV_OFFSET 为 None）时直接返回 datetime.now()；开启时每次调用
    都重新取系统时间并加上偏移，所以返回值会继续随真实时间走秒。

    返回：本机时区的 naive datetime。失败路径：无额外异常处理，系统时间读取异常会向外传播。
    副作用：无，不修改全局偏移。
    """
    if _DEV_OFFSET is None:
        return datetime.now()
    return datetime.now() + _DEV_OFFSET


def _clock_today():
    """返回应用内「今天」的日期。

    无参数。对 _clock_now() 取 .date()，因此跨日判断、生日剩余天数和排序都会跟随开发者
    测试时间。返回：datetime.date。异常与副作用：同 _clock_now()，不修改全局状态。
    """
    return _clock_now().date()


def _clock_dev_enabled():
    """检查开发者测试时间是否开启。

    无参数。以 _DEV_OFFSET 是否为 None 判断，而非偏移是否非零：偏移为 0 仍表示已开启。
    返回：bool（True 表示开启）。无副作用，不抛业务异常。
    """
    return _DEV_OFFSET is not None


def _clock_dev_enable():
    """开启开发者测试时间，但保持在真实当前时刻。

    无参数、返回 None。若尚未开启，把 _DEV_OFFSET 设为 timedelta(0)；若已经开启则保持原偏移
    不变，因此本函数是幂等的。副作用：可能改写全局 _DEV_OFFSET。
    """
    global _DEV_OFFSET
    # 必须用 timedelta(0) 而不是 None：零偏移与「关闭」在 _clock_dev_enabled 中语义不同。
    if _DEV_OFFSET is None:
        _DEV_OFFSET = timedelta(0)


def _clock_dev_disable():
    """关闭开发者测试时间并丢弃已有偏移。

    无参数、返回 None。把 _DEV_OFFSET 置回 None，此后 _clock_now() 直接返回系统真实时间。
    副作用：改写全局状态；重复调用无额外影响。
    """
    global _DEV_OFFSET
    _DEV_OFFSET = None


def _clock_dev_set(target):
    """把应用时钟校准到指定时间；之后仍随着真实时间自然流逝。

    参数：
    - target：期望的应用当前时间，通常是 naive datetime。

    返回 None。实现以「目标时间 - 系统真实当前时间」重新计算偏移，而不是在当前偏移上累加，
    因此无论此前是否已偏移，调用后应用时钟立即对准 target。若参数类型不适合相减，TypeError
    会向外传播；本函数不校验范围，也不写存储。
    副作用：改写全局 _DEV_OFFSET，并顺带开启开发者模式。
    """
    global _DEV_OFFSET
    # 记录相对于真实系统时间的偏移；每次 _clock_now 都会重新加偏移来继续走秒。
    _DEV_OFFSET = target - datetime.now()


def _clock_dev_shift(days=0, hours=0, minutes=0, seconds=0):
    """按给定日/时/分/秒平移开发者测试时间。

    参数（均为整数或浮点数值，默认 0，可正可负）：
    - days：平移的天数；
    - hours：平移的小时数；
    - minutes：平移的分钟数；
    - seconds：平移的秒数。

    返回 None。若开发者模式原本未开启，会先以零偏移开启，再叠加增量；若已开启，则在原偏移
    上累加。timedelta 接受超范围分量并自动进位，非数值参数可能抛 TypeError，极端数值可能抛
    OverflowError，本函数不捕获。副作用：改写全局 _DEV_OFFSET；不会直接修改界面或角色数据，
    界面由调用方刷新。
    """
    global _DEV_OFFSET
    # 平移属于测试时钟操作：未开启时先进入零偏移的开启状态。
    if _DEV_OFFSET is None:
        _DEV_OFFSET = timedelta(0)
    _DEV_OFFSET += timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def _clock_dev_reset():
    """保持开发者模式开启，但把偏移归零（回到真实当前时间）。

    无参数、返回 None。仅当已经开启（_DEV_OFFSET 非 None）时将其改为 timedelta(0)；
    未开启时保持关闭，不会意外开启开发者模式。副作用：可能改写全局 _DEV_OFFSET。
    """
    global _DEV_OFFSET
    if _DEV_OFFSET is not None:
        _DEV_OFFSET = timedelta(0)


def reset_dev_clock():
    """每次启动应用：开发者测试时间从真实时间开始。

    无参数、返回 None。与 _clock_dev_reset 不同，这里会把 _DEV_OFFSET 清为 None，即完全
    关闭开发者测试模式，而不是保持开启的零偏移。供 BirthdayApp.__init__ 启动时调用；
    副作用是改写全局状态，不影响系统时钟或本地存储。
    """
    global _DEV_OFFSET
    _DEV_OFFSET = None
