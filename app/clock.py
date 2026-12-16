"""应用内统一时钟。

正常模式下直接返回系统时间；开发者模式开启后，应用时间 = 真实时间 + 测试偏移量。
测试偏移只保存在内存里（重启应用即恢复真实时间），不会改动系统时间，也不会改动角色数据。
"""
from datetime import datetime, timedelta

_OFFSET = None   # None 表示未开启开发者模式；timedelta 表示相对真实时间的偏移


def is_dev_mode():
    return _OFFSET is not None


def enable_dev_mode():
    """开启开发者模式：初始偏移为 0（仍显示真实当前时间）。"""
    global _OFFSET
    if _OFFSET is None:
        _OFFSET = timedelta(0)


def disable_dev_mode():
    """关闭开发者模式，恢复真实时间。"""
    global _OFFSET
    _OFFSET = None


def now():
    """应用内当前时间。开发者模式开启时仍会随着真实时间自然流逝。"""
    if _OFFSET is None:
        return datetime.now()
    return datetime.now() + _OFFSET


def today():
    return now().date()


def set_now(value):
    """把测试时间设为指定 datetime；之后仍随时间自然流逝。"""
    global _OFFSET
    _OFFSET = value - datetime.now()


def shift(days=0, hours=0, minutes=0, seconds=0):
    """在当前测试时间上增减（如果开发者模式还没开，先归零再偏移）。"""
    global _OFFSET
    if _OFFSET is None:
        _OFFSET = timedelta(0)
    _OFFSET += timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def reset_to_real():
    """保持开发者模式开启，但把偏移归零（回到真实当前时间）。"""
    global _OFFSET
    if _OFFSET is not None:
        _OFFSET = timedelta(0)


def parse(text):
    """解析用户输入的测试时间，返回 datetime 或 None。

    支持 YYYY-MM-DD HH:MM:SS、YYYY-MM-DD HH:MM、YYYY-MM-DD；
    也接受 T 分隔或 / 分隔。
    """
    text = (text or "").strip().replace("T", " ").replace("/", "-")
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def format_now(value=None):
    value = value or now()
    return (f"{value.year:04d}-{value.month:02d}-{value.day:02d} "
            f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}")
