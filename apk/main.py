"""APK 版主入口：用 Flet 复刻 Windows/Tkinter 版的界面与交互。

说明：
- 本文件仅用于 `flet build apk` 打包，与仓库根目录的 Tkinter 版
  （main.py / window.py / theme.py 等）相互独立、互不影响。
- 数据内嵌在 data.py 中，内容与根目录 data/*.json 保持一致。
- 配色与字号沿用根目录 theme.py 的 Nord 柔和配色。
"""

import asyncio
import calendar
import json
import re
import unicodedata
import zlib
from datetime import date, datetime, timedelta

import flet as ft

# 系统通知（仅 Android 打包环境会安装该包；Windows 本地运行时退化为应用内 SnackBar）。
# flet-android-notifications 底层是 flutter_local_notifications。
try:
    from flet_android_notifications import FletAndroidNotifications as _BaseNotifications
except Exception:  # pragma: no cover - 包未安装（非打包环境）
    _BaseNotifications = None

if _BaseNotifications is not None and not getattr(_BaseNotifications, "_c", None):
    # 兼容 Flet 1.0.5：该包 0.12.0 未用 @control 声明 Dart 控件类型名，
    # 而 1.0.5 的控件在实例化时会校验 _c，缺失会抛 ValueError。这里补上。
    _BaseNotifications._c = "flet_android_notifications"

from data import APP_VERSION, BIRTHDAYS, GITHUB_URL, NAMES, TRANSLATIONS

# 软件最初的默认角色数据（「恢复初始设置」用）：运行时增删改只改内存/本地存储，这里保留快照
DEFAULT_BIRTHDAYS = dict(BIRTHDAYS)
DEFAULT_NAMES = dict(NAMES)

# ---------- 配色（与 theme.py 一致） ----------
BG = "#ECEFF4"           # 页面背景
HEADER_BG = "#2E3440"    # 顶部栏
HEADER_FG = "#ECEFF4"    # 顶部标题文字
HEADER_SUB = "#88C0D0"   # 顶部日期文字
CARD_BG = "#FFFFFF"      # 卡片背景
CARD_BORDER = "#E5E9F0"  # 卡片描边
TEXT = "#2E3440"         # 主要文字
SUBTEXT = "#7B8794"      # 次要文字
RANK_BG = "#88C0D0"      # 序号底色
RANK_FG = "#2E3440"      # 序号文字
ACCENT = "#5E81AC"       # 强调色 / 剩余天数徽章（常规）
ACCENT_TODAY = "#D08770"  # 剩余天数徽章（今天生日）
ERROR = "#BF616A"        # 表单错误提示文字

# ---------- 字号（与 theme.py 一致） ----------
FONT_TITLE = 16
FONT_SUB = 10
FONT_NAME = 13
FONT_META = 9
FONT_DAYS = 11
FONT_RANK = 12
FONT_COUNTDOWN = 18

LANG_ORDER = ["zh", "en", "ja"]
LANG_NAMES = {"zh": "中文", "en": "English", "ja": "日本語"}

# 自定义角色（应用内添加）在客户端存储中的键名
CUSTOM_STORAGE_KEY = "custom_characters"
# 已删除的内置角色（墓碑）：内置数据随包分发不能改，只能记下"别显示它"
DELETED_STORAGE_KEY = "deleted_characters"
# 内置角色被修改后的覆盖信息：键名 -> {"name", "birthday"}（包内 data.py 改不了）
EDITED_STORAGE_KEY = "edited_characters"
# 收藏角色的键名列表（首页置顶显示）
FAVORITE_STORAGE_KEY = "favorite_characters"
# 界面语言（"zh" / "en" / "ja"）：退出重进后保留；缺失或非法时默认中文
LANGUAGE_STORAGE_KEY = "app_language"

# 角色数据导出 / 导入的 JSON 格式标识（与桌面版 app/characterTransfer.py 保持一致）
EXPORT_APP_MARK = "CharactersBirthday"
EXPORT_FORMAT_VERSION = 1


class _ImportDataError(ValueError):
    """导入文件不合法；code 为 "invalid_format" 或 "empty"。"""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _parse_character_import(data):
    """校验导入的 JSON 对象，返回 [{"key", "name", "birthday"}]（规则与桌面版一致）。"""
    if not isinstance(data, dict):
        raise _ImportDataError("invalid_format")
    if data.get("app") != EXPORT_APP_MARK or data.get("format") != EXPORT_FORMAT_VERSION:
        raise _ImportDataError("invalid_format")
    characters = data.get("characters")
    if not isinstance(characters, list):
        raise _ImportDataError("invalid_format")
    entries = []
    seen = set()
    for item in characters:
        if not isinstance(item, dict):
            raise _ImportDataError("invalid_format")
        key = item.get("key")
        if not isinstance(key, str) or not key.strip():
            raise _ImportDataError("invalid_format")
        key = key.strip()
        if key in seen:
            raise _ImportDataError("invalid_format")
        name = item.get("name", "")
        if not isinstance(name, str):
            raise _ImportDataError("invalid_format")
        name = name.strip() or key
        raw_birthday = item.get("birthday")
        if not isinstance(raw_birthday, str):
            raise _ImportDataError("invalid_format")
        birthday = _normalize_birthday(raw_birthday)
        if birthday is None:
            raise _ImportDataError("invalid_format")
        seen.add(key)
        entries.append({"key": key, "name": name, "birthday": birthday})
    if not entries:
        raise _ImportDataError("empty")
    return entries


def _build_character_export(birthday_data, names_data, include_defaults):
    """按当前内存角色生成导出文档；默认角色按键名是否属于内置默认角色识别。"""
    default_keys = set(DEFAULT_BIRTHDAYS)
    characters = []
    for key, birthday in birthday_data.items():
        is_default = key in default_keys
        if is_default and not include_defaults:
            continue
        characters.append({
            "key": key,
            "name": names_data.get(key) or key,
            "birthday": birthday,
            "default": is_default,
        })
    return {
        "app": EXPORT_APP_MARK,
        "format": EXPORT_FORMAT_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "includes_default": bool(include_defaults),
        "count": len(characters),
        "characters": characters,
    }

# ---------- 生日提醒（Android AlarmManager 定时通知） ----------
# 以前只在 App 运行（前台/后台）时才发通知，因为那是 Python 的每秒循环里判断的；
# 现在改用系统闹钟提前排好，到点由系统的 receiver 自己发通知，
# 与 App 是否在前台/后台/已被杀死无关。
NOTIFY_HOUR = 9           # 生日当天几点提醒（本机时区）
NOTIFY_MINUTE = 0
REMINDER_OCCURRENCES = 2  # 每个角色往后排几次生日（排得多，长期不打开 App 也还能响）
REMINDER_ID_BASE = 1000   # 定时通知 id 起点，避开即时通知用的 id=1
REMINDER_CHANNEL_ID = "birthday_reminders"


# ---------- 应用内时钟：开发者模式可切换测试时间（只影响本进程，重启即恢复真实时间） ----------
_DEV_OFFSET = None   # None=未开启开发者模式；timedelta=相对真实时间的偏移


def _clock_now():
    """应用内当前时间：开发者模式开启时 = 真实时间 + 测试偏移（仍会自然走秒）。"""
    if _DEV_OFFSET is None:
        return datetime.now()
    return datetime.now() + _DEV_OFFSET


def _clock_today():
    return _clock_now().date()


def _clock_dev_enabled():
    return _DEV_OFFSET is not None


def _clock_dev_enable():
    global _DEV_OFFSET
    if _DEV_OFFSET is None:
        _DEV_OFFSET = timedelta(0)


def _clock_dev_disable():
    global _DEV_OFFSET
    _DEV_OFFSET = None


def _clock_dev_set(target):
    """把测试时间设为指定 datetime；之后仍随着真实时间自然流逝。"""
    global _DEV_OFFSET
    _DEV_OFFSET = target - datetime.now()


def _clock_dev_shift(days=0, hours=0, minutes=0, seconds=0):
    global _DEV_OFFSET
    if _DEV_OFFSET is None:
        _DEV_OFFSET = timedelta(0)
    _DEV_OFFSET += timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def _clock_dev_reset():
    """保持开发者模式开启，但把偏移归零（回到真实当前时间）。"""
    global _DEV_OFFSET
    if _DEV_OFFSET is not None:
        _DEV_OFFSET = timedelta(0)


def _normalize_birthday(text):
    """把生日文本规范成 "MM-DD"（允许 4-1、04/01 这类写法）；非法时返回 None。

    月份 1~12、日期 1~32：日期超过当月天数时按「设定日期」处理
    （例如 08-32 会按 9 月 1 日那一刻倒计时，且永远不会真正到达）。
    """
    match = re.fullmatch(r"\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*", text or "")
    if match is None:
        return None
    month, day = int(match.group(1)), int(match.group(2))
    if not (1 <= month <= 12 and 1 <= day <= 32):
        return None
    return f"{month:02d}-{day:02d}"


def _storage(page):
    """取客户端的持久化键值存储。

    旧版 Flet：page.shared_preferences（1.0 起更名）/ page.client_storage。
    Flet 1.0.5+：上面两个属性已不存在，存储改为 SharedPreferences 服务——
    在页面上下文里构造 ft.SharedPreferences() 时会自动注册到当前 page，
    之后用 await prefs.get/set 读写。这里按页面缓存同一个实例复用。
    """
    legacy = getattr(page, "shared_preferences", None) or getattr(page, "client_storage", None)
    if legacy is not None:
        return legacy
    prefs_cls = getattr(ft, "SharedPreferences", None)
    if prefs_cls is None:
        return None
    prefs = getattr(page, "_birthday_storage", None)
    if prefs is None:
        try:
            prefs = prefs_cls()
        except Exception:
            return None
        try:
            page._birthday_storage = prefs
        except Exception:
            pass
    return prefs


# 每个月最多允许的"日期"（2 月留到 29 日，闰年由 _make_date 处理）
_MAX_DAY = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30,
            7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}


def _parse_birthday(birthday):
    """把 "MM-DD" 拆成 (月, 日)；格式不对时返回 None。

    只拆格式、不校验日期真伪 —— 设定上的 8 月 32 日这种日期也要能存。
    """
    try:
        month, day = (int(part) for part in birthday.split("-"))
    except (AttributeError, ValueError):
        return None
    if not (1 <= month <= 12) or not (1 <= day <= 32):
        return None
    return month, day


def _is_virtual_date(month, day):
    """日期是否在现实中不存在（超过当月最大天数，如 8 月 32 日）。"""
    return day > _MAX_DAY[month]


def _virtual_date(year, month):
    """设定日期对应的时刻：下个月 1 日（8 月 32 日 → 9 月 1 日）。"""
    return date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)


def _virtual_moment(year, month):
    """同上，返回 datetime（当天 00:00:00）。"""
    return (datetime(year + 1, 1, 1) if month == 12
            else datetime(year, month + 1, 1))


def _make_date(year, month, day):
    """构造日期；2 月 29 日在平年回退到 2 月 28 日，其它不存在的日期返回 None。"""
    try:
        return date(year, month, day)
    except ValueError:
        if month == 2 and day == 29:
            return date(year, 2, 28)
        return None


def _make_datetime(year, month, day):
    """构造当天 00:00:00 的 datetime；规则同 _make_date。"""
    try:
        return datetime(year, month, day)
    except ValueError:
        if month == 2 and day == 29:
            return datetime(year, 2, 28)
        return None


def _remaining_days(name, today=None):
    """返回角色距离下次生日的剩余天数；找不到角色或日期无法解析时返回 None。"""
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
        if target <= today:
            target = _virtual_date(today.year + 1, month)
        return (target - today).days

    bd = _make_date(today.year, month, day)
    if bd is None:
        return None
    if bd < today:
        bd = _make_date(today.year + 1, month, day)
        if bd is None:
            return None
    return (bd - today).days


def _next_birthday(name):
    """返回角色下一次生日的时刻（当天 00:00:00）；日期无法解析时返回 None。"""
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
        if target <= now:
            target = _virtual_moment(now.year + 1, month)
        return target

    nxt = _make_datetime(now.year, month, day)
    if nxt is None:
        return None
    if nxt <= now:
        nxt = _make_datetime(now.year + 1, month, day)
        if nxt is None:
            return None
    return nxt


def _countdown(name):
    """返回 (days, hours, minutes, seconds) 精确倒计时；找不到返回 None。"""
    nxt = _next_birthday(name)
    if nxt is None:
        return None
    total = int((nxt - _clock_now()).total_seconds())
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    return days, hours, minutes, seconds


def _all_characters(favorites=None):
    """返回全部角色英文名列表：收藏在前，各自按生日临近排序（缺失生日的排最后）。"""
    favorites = favorites or set()
    items = [(name, _remaining_days(name)) for name in BIRTHDAYS]
    items.sort(key=lambda item: (
        0 if item[0] in favorites else 1,
        item[1] is None,
        item[1] if item[1] is not None else 0,
    ))
    return [name for name, _ in items]


def _top_characters(limit=5):
    """最近生日 Top N：按生日剩余天数从近到远排序（与收藏无关，始终是全体角色里最近的 N 位）。"""
    items = [(name, days) for name, days in
             ((n, _remaining_days(n)) for n in BIRTHDAYS) if days is not None]
    items.sort(key=lambda item: item[1])
    return items[:limit]


def _favorite_characters(favorites=None):
    """收藏分区：收藏角色按生日剩余天数从近到远排序（缺失生日的忽略）。"""
    favorites = favorites or set()
    items = [(name, days) for name, days in
             ((n, _remaining_days(n)) for n in BIRTHDAYS)
             if name in favorites and days is not None]
    items.sort(key=lambda item: item[1])
    return items


def _search_norm(text):
    """搜索用规范化：全角半角统一、大小写不敏感、去掉长音符号等组合字符。"""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().strip()


def _search_characters(query, keys, names):
    """按键名或显示名称搜索角色，返回匹配的键名列表（保留 keys 的顺序）。"""
    q = _search_norm(query)
    if not q:
        return []
    return [en for en in keys
            if q in _search_norm(en) or q in _search_norm(names.get(en, en))]


def _reminder_datetime(name, occurrence=0, now=None):
    """该角色第 occurrence 次未来生日的提醒时刻（本机时区的 naive datetime）。

    设定上不存在的日期（如 8 月 32 日）永远等不到"当天"，与 _remaining_days
    的口径一致，直接不排提醒。日期无法解析时同样返回 None。
    """
    birthday = BIRTHDAYS.get(name)
    if birthday is None:
        return None
    parsed = _parse_birthday(birthday)
    if parsed is None:
        return None
    month, day = parsed
    if _is_virtual_date(month, day):
        return None

    now = now or datetime.now()
    upcoming = []
    for year in range(now.year, now.year + 4):
        moment = _make_datetime(year, month, day)
        if moment is None:
            continue
        remind = moment.replace(hour=NOTIFY_HOUR, minute=NOTIFY_MINUTE,
                                second=0, microsecond=0)
        if remind > now:            # 今天已过提醒时刻就顺延到明年
            upcoming.append(remind)
    if occurrence >= len(upcoming):
        return None
    return upcoming[occurrence]


def _reminder_id(name, occurrence=0):
    """定时通知的 id：按角色名取稳定哈希，重复排同一角色只会覆盖、不会堆叠。"""
    digest = zlib.crc32(name.encode("utf-8")) % 900000
    return REMINDER_ID_BASE + digest * REMINDER_OCCURRENCES + occurrence


def _border(width, color):
    """构造四边等宽描边（Flet 1.x 无 border.all 便捷方法）。"""
    side = ft.BorderSide(width, color)
    return ft.Border(top=side, right=side, bottom=side, left=side)


def main(page: ft.Page):
    global _DEV_OFFSET
    _DEV_OFFSET = None   # 每次启动应用：开发者测试时间从真实时间开始
    # 可变状态：语言、当前选中角色、今天日期、全部角色列表、Top 数量等
    state = {
        "lang": "zh",
        "selected": None,
        "today": _clock_today(),
        "today_key": "",
        "all": [],
        "top": [],
        "top_count": 0,
        "notified_date": None,
        "custom": {},      # 应用内添加的角色：键名 -> {"name", "birthday"}
        "deleted": set(),  # 已删除的内置角色键名（重启后也不显示）
        "edited": {},      # 修改角色信息后的覆盖值：键名 -> {"name", "birthday"}
        "favorites": set(),  # 收藏的角色键名（独立分区显示在 Top5 上方）
        "fav_list": [],      # 收藏分区当前显示的角色 [(键名, 剩余天数)]，按生日临近排序
        "fav_header": None,  # 收藏分区标题控件
        "top_header": None,  # Top5 分区标题控件
        "empty_hint_text": None,        # 零角色引导：提示行控件
        "empty_add_button_text": None,  # 零角色引导：添加入口按钮文字控件
    }
    state["today_key"] = f"{state['today'].month:02d}-{state['today'].day:02d}"

    # 系统通知服务（仅 Android 打包环境可用）；本地运行时为 None，退化为 SnackBar
    notifications = _BaseNotifications() if _BaseNotifications is not None else None

    card_refs = []      # [(en, card, rank_box, rank_text)]：同一角色可能同时在收藏区与 Top5 各有一张卡片
    card_badges = []   # (badge_box, badge_text, en)

    def t(text_key, **kwargs):
        """取 text_key 对应的文案，可用关键字参数填充占位符（如 {n}）。

        参数名不用 key，是为了让文案占位符可以直接叫 {key}。
        """
        text = TRANSLATIONS[state["lang"]].get(text_key, text_key)
        if kwargs:
            return text.format(**kwargs)
        return text

    def _days_text(days):
        """把剩余天数转成显示文案，并标记是否为今天生日。"""
        if days == 0:
            return t("today"), True
        if days == 1:
            return t("tomorrow"), False
        return f"{days} {t('days_unit')}", False

    # ---------- 控件（先创建，供回调与布局共同引用） ----------
    title_text = ft.Text("", size=FONT_TITLE, weight="bold", color=HEADER_FG,
                         text_align=ft.TextAlign.CENTER)
    subtitle_text = ft.Text("", size=FONT_SUB, color=HEADER_SUB,
                            text_align=ft.TextAlign.CENTER)

    settings_button = ft.TextButton(
        content=ft.Text("", size=FONT_META, color=HEADER_SUB),
        on_click=lambda e: _open_settings(),
        style=ft.ButtonStyle(color=HEADER_SUB),
    )

    select_label = ft.Text("", size=FONT_SUB, color=SUBTEXT)

    def _dropdown_menu_height():
        # 菜单最多占屏幕高度的 40%（夹在 140~420 dp 之间）。
        # 不限制时，角色一多菜单会往下铺满并超出屏幕，最下面的条目既看不到也点不到；
        # 显式给高度后，菜单内部可滚动。
        screen_height = page.height or 800
        return max(140, min(int(screen_height * 0.4), 420))

    dropdown = ft.Dropdown(
        options=[],
        on_select=lambda e: _select(e.control.value),
        text_size=FONT_SUB,
        fill_color=CARD_BG,
        border_color=CARD_BORDER,
        color=TEXT,
        expand=True,
        menu_height=_dropdown_menu_height(),
        # 角色很多时可以直接输入名字筛选，不用在长列表里翻
        enable_filter=True,
    )

    def _sync_dropdown_menu_height():
        # 屏幕尺寸变化（首次布局完成 / 旋转 / 分屏）后重新计算菜单高度
        height = _dropdown_menu_height()
        if dropdown.menu_height != height:
            dropdown.menu_height = height
            page.update()

    detail_name = ft.Text("", size=FONT_NAME, weight="bold", color=TEXT)
    detail_caption = ft.Text("", size=FONT_META, color=SUBTEXT)
    favorite_button = ft.TextButton(
        content=ft.Text(t("favorite_add"), size=FONT_META, color=SUBTEXT),
        style=ft.ButtonStyle(padding=ft.Padding(4, 0, 4, 0)),
        on_click=lambda e: page.run_task(_toggle_favorite, state["selected"]),
    )
    detail_meta = ft.Text("", size=FONT_META, color=SUBTEXT)
    detail_countdown = ft.Text("--", size=FONT_COUNTDOWN, weight="bold",
                               color=ACCENT, text_align=ft.TextAlign.CENTER)

    footer = ft.Text("", size=FONT_META, color=SUBTEXT,
                     text_align=ft.TextAlign.CENTER)

    cards_list = ft.ListView(controls=[], spacing=0, expand=True,
                             padding=ft.Padding(0, 4, 0, 4))

    # ---------- 交互逻辑 ----------
    def _refresh_favorite_button():
        # 刷新详情卡上的收藏按钮：☆ 收藏 / ★ 已收藏
        en = state["selected"]
        if en is None:
            favorite_button.content.value = t("favorite_add")
            favorite_button.content.color = SUBTEXT
            return
        is_fav = en in state["favorites"]
        favorite_button.content.value = (t("favorite_added") if is_fav
                                         else t("favorite_add"))
        favorite_button.content.color = ACCENT_TODAY if is_fav else SUBTEXT

    def _refresh_detail():
        # 根据当前选中的角色刷新详情区的名字、生日和秒级倒计时
        _refresh_favorite_button()
        en = state["selected"]
        if en is None:
            detail_name.value = t("no_data")
            detail_meta.value = ""
            detail_countdown.value = "--"
            detail_countdown.color = ACCENT
            return

        birthday = BIRTHDAYS.get(en)
        detail_name.value = NAMES.get(en, en)
        detail_meta.value = f"{t('birthday')} {birthday} · {en}"

        if birthday == state["today_key"]:
            detail_countdown.value = t("today")
            detail_countdown.color = ACCENT_TODAY
            return

        countdown = _countdown(en)
        if countdown is None:
            # 生日写在那里、但现实中没有这一天（例如 8 月 32 日）：给个明确说法
            detail_countdown.value = t("no_such_date") if birthday else "--"
            detail_countdown.color = SUBTEXT if birthday else ACCENT
            return
        days, hours, minutes, seconds = countdown
        detail_countdown.value = (
            f"{days}{t('days_unit')} {hours:02d}:{minutes:02d}:{seconds:02d}"
        )
        detail_countdown.color = ACCENT

    def _refresh_badges():
        # 重新计算各卡片徽章的剩余天数，刷新文案与“今天生日”配色
        for badge_box, badge_text, en in card_badges:
            days = _remaining_days(en)
            if days is None:
                continue
            days_text, is_today = _days_text(days)
            badge_text.value = days_text
            badge_box.bgcolor = ACCENT_TODAY if is_today else ACCENT

    def _select(en):
        # 切换选中角色：同步下拉框显示、高亮对应卡片，并刷新详情卡片
        state["selected"] = en
        dropdown.value = en
        for key, card, rank_box, rank_text in card_refs:
            if key == en:
                card.border = _border(2, ACCENT)
                rank_box.bgcolor = ACCENT
                rank_text.color = "#FFFFFF"
            else:
                card.border = _border(2, CARD_BORDER)
                rank_box.bgcolor = RANK_BG
                rank_text.color = RANK_FG
        _refresh_detail()

    def _build_cards():
        # 重建预览区：收藏角色单独成区放在最上方（按生日临近排序）；
        # 下方始终是全体角色的最近生日 Top5（收藏不占 Top5 的名额）。
        state["all"] = _all_characters(state["favorites"])
        state["top"] = _top_characters(5)
        state["top_count"] = len(state["top"])
        fav_list = _favorite_characters(state["favorites"])
        state["fav_list"] = fav_list
        state["fav_header"] = None
        state["top_header"] = None
        state["empty_hint_text"] = None
        state["empty_add_button_text"] = None

        dropdown.options = [
            ft.dropdown.Option(key=en, text=f"{NAMES.get(en, en)} · {en}")
            for en in state["all"]
        ]

        card_refs.clear()
        card_badges.clear()
        cards_list.controls.clear()

        def _add_section_header(text):
            header = ft.Text(text, size=FONT_META, color=SUBTEXT)
            cards_list.controls.append(ft.Container(
                content=header, margin=ft.Margin(18, 10, 18, 0)))
            return header

        def _add_card(en, days, index, starred=False):
            days_text, is_today = _days_text(days)
            badge_bg = ACCENT_TODAY if is_today else ACCENT

            rank_text = ft.Text(str(index), size=FONT_RANK, weight="bold",
                                color=RANK_FG)
            rank_box = ft.Container(
                content=rank_text,
                bgcolor=RANK_BG,
                width=28, height=28,
                alignment=ft.Alignment.CENTER,
                border_radius=14,
            )

            display_name = NAMES.get(en, en)
            if starred:
                display_name = f"★ {display_name}"
            name_block = ft.Column(
                [
                    ft.Text(display_name, size=FONT_NAME, weight="bold",
                            color=TEXT),
                    ft.Text(f"{BIRTHDAYS.get(en, '')} · {en}", size=FONT_META,
                            color=SUBTEXT),
                ],
                spacing=2,
                expand=True,
            )

            badge_text = ft.Text(days_text, size=FONT_DAYS, weight="bold",
                                 color="#FFFFFF")
            badge_box = ft.Container(
                content=badge_text,
                bgcolor=badge_bg,
                border_radius=6,
                padding=ft.Padding(12, 5, 12, 5),
            )

            card = ft.Container(
                content=ft.Row(
                    [rank_box, name_block, badge_box],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=CARD_BG,
                border=_border(2, CARD_BORDER),
                border_radius=8,
                padding=ft.Padding(12, 12, 12, 12),
                margin=ft.Margin(16, 6, 16, 6),
                on_click=lambda e, en=en: _select(en),
            )

            card_refs.append((en, card, rank_box, rank_text))
            card_badges.append((badge_box, badge_text, en))
            cards_list.controls.append(card)

        # 收藏分区（仅当有收藏时显示）：全部收藏按生日临近排序，独立编号
        if fav_list:
            state["fav_header"] = _add_section_header(
                t("favorites_title", n=len(fav_list)))
            for index, (en, days) in enumerate(fav_list, start=1):
                _add_card(en, days, index, starred=True)

        # 最近生日 Top5：始终是全体角色里生日最近的 5 位，不受收藏影响
        state["top_header"] = _add_section_header(
            t("preview_title", top=state["top_count"]))
        for index, (en, days) in enumerate(state["top"], start=1):
            _add_card(en, days, index)

        if not fav_list and not state["top"]:
            # 一个角色都没有：一行提示 + 一个按钮，点击直达「设置 → 角色设置 → 添加角色」
            empty_hint_text = ft.Text(t("empty_add_hint"), size=FONT_SUB, color=TEXT,
                                      text_align=ft.TextAlign.CENTER)
            empty_add_button_text = ft.Text(f"＋ {t('add_character')}", size=FONT_SUB,
                                            weight="bold", color="#FFFFFF")
            add_button = ft.Container(
                content=empty_add_button_text,
                bgcolor=ACCENT,
                border_radius=8,
                padding=ft.Padding(24, 12, 24, 12),
                on_click=lambda e: _open_add_from_home(),
            )
            cards_list.controls.append(ft.Container(
                content=empty_hint_text, alignment=ft.Alignment.CENTER,
                margin=ft.Margin(18, 34, 18, 0)))
            cards_list.controls.append(ft.Container(
                content=ft.Row([add_button], alignment=ft.MainAxisAlignment.CENTER),
                margin=ft.Margin(18, 12, 18, 24)))
            state["empty_hint_text"] = empty_hint_text
            state["empty_add_button_text"] = empty_add_button_text

    def _refresh_clock():
        # 顶部显示应用当前日期与时间，精确到秒（开发者模式下显示测试时间）
        now = _clock_now()
        subtitle_text.value = t(
            "date_format",
            year=now.year, month=now.month, day=now.day,
            hour=now.hour, minute=now.minute, second=now.second,
        )
        if _clock_dev_enabled():
            dev_time_text.value = (
                f"{now.year:04d}-{now.month:02d}-{now.day:02d} "
                f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}"
            )

    def _apply_lang():
        # 按当前语言刷新所有静态文案与徽章
        page.title = t("app_title")
        title_text.value = t("app_title")
        _refresh_clock()
        select_label.value = t("select_character")
        detail_caption.value = t("until_next_birthday")
        if state.get("fav_header") is not None:
            state["fav_header"].value = t("favorites_title", n=len(state["fav_list"]))
        if state.get("top_header") is not None:
            state["top_header"].value = t("preview_title", top=state["top_count"])
        if state.get("empty_hint_text") is not None:
            state["empty_hint_text"].value = t("empty_add_hint")
            state["empty_add_button_text"].value = f"＋ {t('add_character')}"
        footer.value = t("total_count", n=len(state["all"]), top=state["top_count"])
        settings_button.content.value = t("settings")
        # 开发者模式控制条上的文案
        dev_title.value = t("dev_title")
        dev_reset_btn.content.value = t("dev_reset_now")
        dev_minus_day_btn.content.value = t("dev_minus_day")
        dev_plus_day_btn.content.value = t("dev_plus_day")
        dev_minus_hour_btn.content.value = t("dev_minus_hour")
        dev_plus_hour_btn.content.value = t("dev_plus_hour")
        _refresh_badges()
        _refresh_detail()

    language_save_lock = asyncio.Lock()   # 连续切换语言时保证写入顺序

    async def _persist_language(lang):
        # 把界面语言写入客户端存储（SharedPreferences）；
        # 写失败不阻止本次切换，只提示退出重进后不会保留
        storage = _storage(page)
        if storage is None:
            _show_result_dialog(False, t("lang_save_failed", error="storage unavailable"))
            return
        try:
            async with language_save_lock:
                await storage.set(LANGUAGE_STORAGE_KEY, lang)
        except Exception as exc:
            _show_result_dialog(False, t("lang_save_failed", error=str(exc)))

    def _set_lang(lang):
        # 在 设置 → 语言设置 里选定语言后切换并刷新界面文案，同时保存选择
        if lang == state["lang"]:
            return
        state["lang"] = lang
        _apply_lang()
        page.update()
        # 文案变了，已排的闹钟正文也要跟着换成新语言
        page.run_task(_schedule_reminders, list(BIRTHDAYS))
        # 记住语言：退出重进后从客户端存储读回
        page.run_task(_persist_language, lang)

    # ---------- 页面栈：设置与详情都是整页 ----------
    def _push_page(view):
        # 压入一层整页；安卓返回键会触发 page.on_view_pop
        page.views.append(view)
        page.update()

    def _pop_page(view=None):
        # 返回上一页：系统返回键会把被弹出的页传进来
        if len(page.views) <= 1:
            return
        if view is not None and view in page.views:
            page.views.remove(view)
        else:
            page.views.pop()
        page.update()

    page.on_view_pop = lambda e: _pop_page(getattr(e, "view", None))

    def _page_appbar(title):
        # 每个整页统一的顶栏：返回箭头 + 标题
        return ft.AppBar(
            title=title,
            bgcolor=HEADER_BG,
            color=HEADER_FG,
            leading=ft.IconButton(
                icon=ft.Icons.ARROW_BACK,
                icon_color=HEADER_FG,
                tooltip=t("btn_back"),
                on_click=lambda e: _pop_page(),
            ),
        )

    def _page(title, controls, route, spacing=12):
        # 整页骨架：顶栏 + 可滚动内容
        return ft.View(
            route=route,
            appbar=_page_appbar(
                ft.Text(title, size=FONT_SUB, weight="bold", color=HEADER_FG)
            ),
            controls=[
                ft.SafeArea(
                    content=ft.Column(
                        controls,
                        spacing=spacing,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        scroll=ft.ScrollMode.AUTO,
                        expand=True,
                    ),
                    expand=True,
                )
            ],
            bgcolor=BG,
            padding=ft.Padding(16, 12, 16, 16),
        )

    def _settings_entry(text, color, on_click):
        # 设置菜单里的一行
        return ft.Container(
            content=ft.Text(text, size=FONT_SUB, color=color),
            bgcolor=CARD_BG,
            border=_border(1, CARD_BORDER),
            border_radius=8,
            padding=ft.Padding(14, 12, 14, 12),
            on_click=on_click,
        )

    def _action_button(text, on_click, color=ACCENT):
        # 页面底部的主操作按钮
        return ft.TextButton(
            content=ft.Text(text, size=FONT_SUB, weight="bold", color=color),
            style=ft.ButtonStyle(
                bgcolor=CARD_BG,
                padding=ft.Padding(18, 12, 18, 12),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_click,
        )

    def _make_character_search(candidates, initial_key, label_text, on_choose=None):
        """搜索式角色选择器：输入键名或显示名称实时筛选，点结果选中。

        返回 (controls, get_selected, refresh)：
        - controls: [搜索框, 匹配结果列表, 已选择提示]
        - get_selected(): 当前选中的键名（没有候选时为 None）
        - refresh(keys, select_key=None): 候选变化后重建（删除 / 改名后），并清空搜索
        """
        pool = {"keys": list(candidates)}
        chosen = {"key": initial_key if initial_key in pool["keys"] else (
            pool["keys"][0] if pool["keys"] else None)}

        def _selected_text(en):
            if en is None:
                return t("search_not_selected")
            return t("search_selected", name=NAMES.get(en, en), key=en)

        selected_text = ft.Text(_selected_text(chosen["key"]), size=FONT_META,
                                color=ACCENT)
        # 结果区：超过 5 个匹配时固定为约 5 行高并在内部上下滚动，其余匹配不会铺满页面
        results_column = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)

        def _choose(en):
            chosen["key"] = en
            selected_text.value = _selected_text(en)
            search_field.value = ""
            results_column.controls.clear()
            results_column.height = None
            if on_choose is not None:
                on_choose(en)
            page.update()

        def _on_search_change(e):
            query = (e.control.value or "") if e is not None else (search_field.value or "")
            results_column.controls.clear()
            results_column.height = None
            if query.strip():
                found = _search_characters(query, pool["keys"], NAMES)
                if found:
                    many = len(found) > 5
                    results_column.controls.append(ft.Text(
                        t("search_results_more" if many else "search_results",
                          n=len(found)),
                        size=FONT_META, color=SUBTEXT))
                    for en in found:
                        results_column.controls.append(ft.Container(
                            content=ft.Text(f"{NAMES.get(en, en)} · {en}",
                                            size=FONT_SUB, color=TEXT),
                            height=36,
                            alignment=ft.Alignment.CENTER_LEFT,
                            bgcolor=CARD_BG,
                            border=_border(1, CARD_BORDER),
                            border_radius=6,
                            padding=ft.Padding(12, 0, 12, 0),
                            on_click=lambda e, k=en: _choose(k),
                        ))
                    if many:
                        # 固定视口约 5 行（计数行 + 5×36 + 间距，留一点余量）；内部滚动查看全部
                        results_column.height = 232
                else:
                    results_column.controls.append(ft.Text(
                        t("search_no_match"), size=FONT_META, color=SUBTEXT))
            page.update()

        search_field = ft.TextField(
            label=label_text,
            hint_text=t("search_placeholder"),
            text_size=FONT_SUB,
            color=TEXT,
            border_color=CARD_BORDER,
            filled=True,
            fill_color=CARD_BG,
            on_change=_on_search_change,
        )

        def refresh(keys, select_key=None):
            pool["keys"] = list(keys)
            if select_key in pool["keys"]:
                chosen["key"] = select_key
            elif chosen["key"] in pool["keys"]:
                pass
            else:
                chosen["key"] = pool["keys"][0] if pool["keys"] else None
            selected_text.value = _selected_text(chosen["key"])
            search_field.value = ""
            results_column.controls.clear()
            results_column.height = None
            return chosen["key"]

        refresh(candidates, initial_key)
        return [search_field, results_column, selected_text], (lambda: chosen["key"]), refresh

    def _open_settings(view="menu"):
        # 设置：菜单 / 添加 / 删除 / 关于，各自压一层整页
        _push_page(_settings_view(view))

    def _open_add_from_home():
        # 主页零角色引导按钮：直接进入 设置 → 角色设置 → 添加角色；返回键逐层退回
        page.views.append(_settings_view("menu"))
        page.views.append(_settings_view("characters"))
        page.views.append(_settings_view("add"))
        page.update()

    def _settings_view(view):
        # 按名称构造设置页（每次打开重新构造，文案与候选都是最新的）
        if view == "menu":
            return _page(
                t("settings"),
                [
                    _settings_entry(
                        t("character_settings"), TEXT,
                        lambda e: _open_settings("characters"),
                    ),
                    _settings_entry(
                        t("language_settings"), TEXT,
                        lambda e: _open_settings("language"),
                    ),
                    _settings_entry(
                        t("developer_mode"), TEXT,
                        lambda e: _open_settings("developer"),
                    ),
                    _settings_entry(
                        t("about"), TEXT,
                        lambda e: _open_settings("about"),
                    ),
                    _settings_entry(
                        t("reset_settings"), ERROR,
                        lambda e: _confirm_reset_settings(),
                    ),
                ],
                "/settings",
            )

        if view == "characters":
            return _page(
                f"{t('settings')} · {t('character_settings')}",
                [
                    _settings_entry(
                        f"＋ {t('add_character')}", TEXT,
                        lambda e: _open_settings("add"),
                    ),
                    _settings_entry(
                        t("edit_character"), TEXT,
                        lambda e: _open_settings("edit"),
                    ),
                    _settings_entry(
                        t("favorite_manage"), TEXT,
                        lambda e: _open_settings("favorites"),
                    ),
                    _settings_entry(
                        t("transfer_data"), TEXT,
                        lambda e: _open_settings("transfer"),
                    ),
                    _settings_entry(
                        f"－ {t('delete_character')}", ERROR,
                        lambda e: _open_settings("delete"),
                    ),
                ],
                "/settings/characters",
            )

        if view == "favorites":
            fav_items = _favorite_characters(state["favorites"])
            controls = [
                ft.Text(t("favorite_manage_hint"), size=FONT_META, color=SUBTEXT),
                ft.Text(t("favorite_list_label", n=len(fav_items)),
                        size=FONT_SUB, weight="bold", color=TEXT),
            ]
            if not fav_items:
                controls.append(ft.Text(t("favorite_none"), size=FONT_SUB,
                                        color=SUBTEXT))
            else:
                for en, days in fav_items:
                    info = ft.Column(
                        [
                            ft.Text(f"★ {NAMES.get(en, en)}", size=FONT_SUB,
                                    weight="bold", color=TEXT),
                            ft.Text(f"{BIRTHDAYS.get(en, '')} · {_days_text(days)[0]}",
                                    size=FONT_META, color=SUBTEXT),
                        ],
                        spacing=2,
                        expand=True,
                    )
                    remove_button = ft.TextButton(
                        content=ft.Text(t("favorite_remove"), size=FONT_META,
                                        color=ERROR),
                        on_click=lambda e, k=en: page.run_task(_manage_toggle, k, False),
                    )
                    controls.append(ft.Container(
                        content=ft.Row(
                            [info, remove_button],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=CARD_BG,
                        border=_border(1, CARD_BORDER),
                        border_radius=8,
                        padding=ft.Padding(14, 8, 8, 8),
                    ))
            controls.append(ft.Text(t("favorite_add_section"), size=FONT_SUB,
                                    weight="bold", color=TEXT))
            non_favorites = [en for en in _all_characters()
                             if en not in state["favorites"]]
            if non_favorites:
                add_search_controls, get_add_selected, _refresh_add_search = _make_character_search(
                    non_favorites, non_favorites[0], t("favorite_pick"))

                def _add_from_manage(e):
                    page.run_task(_manage_toggle, get_add_selected(), True)

                controls.extend(add_search_controls)
                controls.append(_settings_entry(t("favorite_add"), ACCENT,
                                                _add_from_manage))
            else:
                controls.append(ft.Text(
                    t("favorite_all_added") if _all_characters() else t("no_data"),
                    size=FONT_SUB, color=SUBTEXT))
            return _page(
                f"{t('settings')} · {t('favorite_manage')}",
                controls,
                "/settings/favorites",
            )

        if view == "transfer":
            # 导出 / 导入角色数据（JSON 文件）
            default_keys = set(DEFAULT_BIRTHDAYS)
            total = len(BIRTHDAYS)
            defaults_count = sum(1 for key in BIRTHDAYS if key in default_keys)
            added_count = total - defaults_count
            controls = []
            if total == 0:
                controls.append(ft.Text(t("transfer_empty_hint"), size=FONT_SUB,
                                        color=ERROR))
            else:
                controls.append(ft.Text(
                    t("transfer_current", total=total, defaults=defaults_count,
                      added=added_count),
                    size=FONT_SUB, weight="bold", color=TEXT))
            controls.append(ft.Text(t("export_section"), size=FONT_SUB,
                                    weight="bold", color=TEXT))
            include_defaults_box = ft.Checkbox(
                label=t("export_include_defaults"),
                value=False,
                active_color=ACCENT,
                check_color="#FFFFFF",
            )
            controls.append(include_defaults_box)
            controls.append(ft.Text(t("export_scope_hint"), size=FONT_META,
                                    color=SUBTEXT))
            controls.append(_action_button(
                t("export_button"),
                lambda e: page.run_task(_export_characters, include_defaults_box),
            ))
            controls.append(ft.Text(t("import_section"), size=FONT_SUB,
                                    weight="bold", color=TEXT))
            controls.append(ft.Text(t("import_hint"), size=FONT_META, color=SUBTEXT))
            controls.append(_action_button(
                t("import_button"),
                lambda e: page.run_task(_import_characters),
            ))
            return _page(
                f"{t('settings')} · {t('transfer_data')}",
                controls,
                "/settings/transfer",
            )

        if view == "language":
            def _choose_lang(code):
                # 选定语言：切换界面，并把设置栈用新语言重建（返回时菜单也是新语言）
                if code == state["lang"]:
                    return
                _set_lang(code)
                idx = next((i for i, v in enumerate(page.views)
                            if getattr(v, "route", None) == "/settings"), None)
                if idx is not None:
                    del page.views[idx:]
                    page.views.append(_settings_view("menu"))
                    page.views.append(_settings_view("language"))
                page.update()

            entries = []
            for code in LANG_ORDER:
                is_current = code == state["lang"]
                entries.append(_settings_entry(
                    ("✓ " if is_current else "   ") + LANG_NAMES[code],
                    ACCENT if is_current else TEXT,
                    lambda e, c=code: _choose_lang(c),
                ))
            return _page(
                f"{t('settings')} · {t('language_settings')}",
                entries,
                "/settings/language",
            )

        if view == "developer":
            enabled = _clock_dev_enabled()
            controls = [
                ft.Text(t("dev_intro"), size=FONT_SUB, color=TEXT),
                ft.Text(t("dev_status_on") if enabled else t("dev_status_off"),
                        size=FONT_SUB, weight="bold",
                        color=(ACCENT if enabled else SUBTEXT)),
            ]
            if enabled:
                now = _clock_now()
                controls.append(ft.Text(
                    f"{t('dev_current_label')}  {now.year:04d}-{now.month:02d}-{now.day:02d} "
                    f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}",
                    size=FONT_META, color=SUBTEXT,
                ))
            controls.append(_settings_entry(
                t("dev_disable") if enabled else t("dev_enable"),
                ERROR if enabled else ACCENT,
                lambda e: _on_dev_toggle(e),
            ))
            return _page(
                f"{t('settings')} · {t('developer_mode')}",
                controls,
                "/settings/developer",
            )

        if view == "add":
            key_field = ft.TextField(label=t("field_key"), text_size=FONT_SUB,
                                     color=TEXT, border_color=CARD_BORDER,
                                     filled=True, fill_color=CARD_BG,
                                     autofocus=True)
            name_field = ft.TextField(label=t("field_name"), text_size=FONT_SUB,
                                      color=TEXT, border_color=CARD_BORDER,
                                      filled=True, fill_color=CARD_BG,
                                      hint_text=t("hint_name_default"))
            birthday_field = ft.TextField(label=t("field_birthday"),
                                          text_size=FONT_SUB,
                                          color=TEXT, border_color=CARD_BORDER,
                                          filled=True, fill_color=CARD_BG,
                                          hint_text=t("hint_birthday_format"))
            error_text = ft.Text("", size=FONT_META, color=ERROR)

            return _page(
                f"{t('settings')} · {t('add_character')}",
                [
                    key_field,
                    name_field,
                    birthday_field,
                    error_text,
                    _action_button(
                        t("btn_save"),
                        lambda e: page.run_task(
                            _commit_add, key_field, name_field,
                            birthday_field, error_text, lambda: None,
                        ),
                    ),
                ],
                "/settings/add",
            )

        if view == "edit":
            initial = state["selected"] if state["selected"] in state["all"] else (
                state["all"][0] if state["all"] else None
            )

            def _fill_edit_fields(en):
                # 把选中角色的当前信息填进输入框
                key_field.value = en or ""
                name_field.value = NAMES.get(en, en) if en else ""
                birthday_field.value = BIRTHDAYS.get(en, "") if en else ""
                error_text.value = ""

            edit_search_controls, get_edit_selected, refresh_edit_search = _make_character_search(
                state["all"], initial, t("edit_pick"),
                on_choose=lambda en: _fill_edit_fields(en),
            )
            key_field = ft.TextField(label=t("field_key"), text_size=FONT_SUB,
                                     color=TEXT, border_color=CARD_BORDER,
                                     filled=True, fill_color=CARD_BG)
            name_field = ft.TextField(label=t("field_name"), text_size=FONT_SUB,
                                      color=TEXT, border_color=CARD_BORDER,
                                      filled=True, fill_color=CARD_BG,
                                      hint_text=t("hint_name_default"))
            birthday_field = ft.TextField(label=t("field_birthday"),
                                          text_size=FONT_SUB,
                                          color=TEXT, border_color=CARD_BORDER,
                                          filled=True, fill_color=CARD_BG,
                                          hint_text=t("hint_birthday_format"))
            error_text = ft.Text("", size=FONT_META, color=ERROR)

            _fill_edit_fields(get_edit_selected())
            if not state["all"]:
                error_text.value = t("no_data")

            def _after_edit(new_key):
                # 保存成功：重建候选并回填修改后的信息，留在编辑页
                refresh_edit_search(state["all"], new_key)
                _fill_edit_fields(new_key)

            def _save_edit(e):
                original = get_edit_selected()
                if not original or original not in BIRTHDAYS:
                    error_text.value = t("err_no_selection")
                    page.update()
                    return
                page.run_task(_commit_edit, original, key_field, name_field,
                              birthday_field, error_text, _after_edit)

            return _page(
                f"{t('settings')} · {t('edit_character')}",
                edit_search_controls + [
                    key_field,
                    name_field,
                    birthday_field,
                    error_text,
                    _action_button(t("btn_save"), _save_edit),
                ],
                "/settings/edit",
            )

        if view == "delete":
            delete_error = ft.Text("", size=FONT_META, color=ERROR)
            initial = state["selected"] if state["selected"] in state["all"] else (
                state["all"][0] if state["all"] else None)
            delete_search_controls, get_delete_selected, refresh_delete_search = _make_character_search(
                state["all"], initial, t("delete_pick"),
                on_choose=lambda en: setattr(delete_error, "value", ""),
            )
            delete_error.value = "" if state["all"] else t("no_characters")

            def _refresh_delete_options():
                # 删除成功后重建候选，停留在删除页
                current = get_delete_selected()
                key = current if current in state["all"] else (
                    state["all"][0] if state["all"] else None)
                refresh_delete_search(state["all"], key)
                delete_error.value = "" if state["all"] else t("no_characters")

            def _delete(e):
                en = get_delete_selected()
                if not en or en not in BIRTHDAYS:
                    delete_error.value = t("err_no_selection")
                    page.update()
                    _show_result_dialog(False, t("err_no_selection"))
                    return
                _confirm_delete(en, _refresh_delete_options)

            return _page(
                f"{t('settings')} · {t('delete_character')}",
                delete_search_controls + [
                    delete_error,
                    _action_button(t("btn_delete"), _delete, ERROR),
                ],
                "/settings/delete",
            )

        # about
        return _page(
            f"{t('settings')} · {t('about')}",
            [
                ft.Row(
                    [ft.Image(src="icon.png", width=88, height=88)],
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                ft.Text(t("about_intro"), size=FONT_SUB, color=TEXT),
                ft.Row(
                    [
                        ft.Text(t("version_label"), size=FONT_META, color=SUBTEXT),
                        ft.Text(APP_VERSION, size=FONT_SUB, color=TEXT),
                    ],
                    spacing=8,
                ),
                ft.Text(f"{t('license_label')}  {t('license_text')}",
                        size=FONT_META, color=SUBTEXT),
                ft.Text(t("ai_note"), size=FONT_META, color=SUBTEXT),
                ft.Text(t("github_label"), size=FONT_META, color=SUBTEXT),
                ft.Container(
                    content=ft.Text(GITHUB_URL, size=FONT_META, color=ACCENT),
                    on_click=lambda e: page.run_task(_open_github),
                ),
            ],
            "/settings/about",
        )

    async def _open_github():
        # 打开仓库页面；没有可用浏览器时静默失败，不影响其他功能
        try:
            await ft.UrlLauncher().launch_url(GITHUB_URL)
        except Exception:
            pass

    async def _set_favorite(en, favorite):
        # 收藏 / 取消收藏：写入本地存储后重排主页；成功返回 True（失败弹提示）
        if en is None or en not in BIRTHDAYS:
            return False
        new_favorites = set(state["favorites"])
        if favorite:
            new_favorites.add(en)
        else:
            new_favorites.discard(en)
        if new_favorites == state["favorites"]:
            return True
        storage = _storage(page)
        if storage is None:
            _show_result_dialog(False, t("err_save_failed", error="storage unavailable"))
            return False
        try:
            await storage.set(FAVORITE_STORAGE_KEY,
                              json.dumps(sorted(new_favorites), ensure_ascii=False))
        except Exception as exc:
            _show_result_dialog(False, t("err_save_failed", error=str(exc)))
            return False
        state["favorites"] = new_favorites
        _build_cards()
        _apply_lang()
        if state["selected"] is not None:
            _select(state["selected"])
        page.update()
        return True

    async def _toggle_favorite(en):
        # 主页详情卡收藏按钮：切换该角色的收藏状态
        if en is None or en not in BIRTHDAYS:
            return
        await _set_favorite(en, en not in state["favorites"])

    async def _manage_toggle(en, favorite):
        # 设置 → 收藏角色管理：添加 / 取消收藏，成功后重建当前管理页
        ok = await _set_favorite(en, favorite)
        if ok and page.views and getattr(page.views[-1], "route", None) == "/settings/favorites":
            page.views[-1] = _settings_view("favorites")
            page.update()

    def _show_result_dialog(success, message):
        # 角色数据操作结束后的统一弹窗：无论成功还是失败都提示
        title = t("op_success_title") if success else t("op_fail_title")
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=CARD_BG,
                title=ft.Text(title, size=FONT_NAME, weight="bold",
                              color=(TEXT if success else ERROR)),
                content=ft.Text(message, size=FONT_SUB, color=TEXT),
                actions=[
                    ft.TextButton(
                        content=ft.Text(t("btn_ok"), size=FONT_SUB, color=ACCENT),
                        on_click=lambda e: page.pop_dialog(),
                    ),
                ],
            )
        )

    async def _commit_add(key_field, name_field, birthday_field, error_text,
                          stay_open=None):
        # 校验 → 写本地存储 → 刷新界面；无论成功还是失败都弹窗提示
        key = (key_field.value or "").strip()
        name = (name_field.value or "").strip()
        birthday = _normalize_birthday(birthday_field.value)

        def _fail(message):
            error_text.value = message
            page.update()
            _show_result_dialog(False, message)

        if not key:
            return _fail(t("err_key_required"))
        if birthday is None:
            return _fail(t("err_birthday_invalid"))
        if key in BIRTHDAYS:
            return _fail(t("err_key_exists", key=key))

        display = name or key          # 没填角色名时用键名占位
        # 先在副本上算好，存储成功后再落到内存，避免写盘失败留下半条数据
        new_custom = dict(state["custom"])
        new_custom[key] = {"name": display, "birthday": birthday}
        new_deleted = set(state["deleted"]) - {key}   # 重新添加：顺手清掉墓碑
        storage = _storage(page)
        if storage is None:
            return _fail(t("err_save_failed", error="storage unavailable"))
        try:
            await storage.set(
                CUSTOM_STORAGE_KEY,
                json.dumps(new_custom, ensure_ascii=False),
            )
            await storage.set(
                DELETED_STORAGE_KEY,
                json.dumps(sorted(new_deleted), ensure_ascii=False),
            )
        except Exception as exc:       # 存储失败则放弃，不留下半条数据
            return _fail(t("err_save_failed", error=str(exc)))

        state["custom"] = new_custom
        state["deleted"] = new_deleted
        BIRTHDAYS[key] = birthday
        NAMES[key] = display
        _build_cards()
        _apply_lang()
        _select(key)
        if stay_open is None:
            _pop_page()            # 没有回调时，保存后直接退回上一页
        else:
            # 设置面板：清空输入、刷新删除候选，保持在面板内
            key_field.value = ""
            name_field.value = ""
            birthday_field.value = ""
            error_text.value = ""
            stay_open()
        page.update()
        _show_result_dialog(True, t("add_success", name=display))
        # 新角色的生日也排进系统闹钟（保存后立刻生效，不必等下次启动）
        await _schedule_reminders([key])

    async def _commit_edit(original, key_field, name_field, birthday_field,
                           error_text, after_success=None):
        # 校验 → 写本地存储 → 刷新界面；无论成功还是失败都弹窗提示
        def _fail(message):
            error_text.value = message
            page.update()
            _show_result_dialog(False, message)

        if original not in BIRTHDAYS:
            return _fail(t("err_no_selection"))
        new_key = (key_field.value or "").strip()
        name = (name_field.value or "").strip()
        birthday = _normalize_birthday(birthday_field.value)

        if not new_key:
            return _fail(t("err_key_required"))
        if birthday is None:
            return _fail(t("err_birthday_invalid"))
        if new_key != original and new_key in BIRTHDAYS:
            return _fail(t("err_key_exists", key=new_key))

        display = name or new_key
        renamed = new_key != original
        new_custom = dict(state["custom"])
        new_deleted = set(state["deleted"])
        new_edited = dict(state["edited"])
        if not renamed and original in new_custom:
            # 应用内添加的角色、同键修改：直接更新自定义记录
            new_custom[original] = {"name": display, "birthday": birthday}
            new_edited.pop(original, None)
        else:
            # 其余情况记进「编辑覆盖」：同键修改内置角色，或任何改键名的修改
            new_edited[new_key] = {"name": display, "birthday": birthday}
            if renamed:
                new_custom.pop(original, None)
                new_edited.pop(original, None)
                new_deleted.add(original)      # 旧键不再显示（内置键即记墓碑）
                new_deleted.discard(new_key)   # 新键若曾被删（原内置键），恢复显示

        storage = _storage(page)
        if storage is None:
            return _fail(t("err_save_failed", error="storage unavailable"))
        try:
            await storage.set(CUSTOM_STORAGE_KEY,
                              json.dumps(new_custom, ensure_ascii=False))
            await storage.set(DELETED_STORAGE_KEY,
                              json.dumps(sorted(new_deleted), ensure_ascii=False))
            await storage.set(EDITED_STORAGE_KEY,
                              json.dumps(new_edited, ensure_ascii=False))
        except Exception as exc:       # 存储失败则放弃，不留下半条数据
            return _fail(t("err_save_failed", error=str(exc)))

        state["custom"] = new_custom
        state["deleted"] = new_deleted
        state["edited"] = new_edited
        if renamed:
            BIRTHDAYS.pop(original, None)
            NAMES.pop(original, None)
        # 生日可能改了、键名也可能改了：先把旧闹钟全撤掉，再按新信息重排
        await _cancel_reminders(original)
        if renamed:
            await _cancel_reminders(new_key)
        BIRTHDAYS[new_key] = birthday
        NAMES[new_key] = display
        _build_cards()
        _apply_lang()
        _select(new_key)
        await _schedule_reminders([new_key])
        if after_success is not None:
            after_success(new_key)     # 编辑页：刷新候选并回填修改后的信息
        page.update()
        _show_result_dialog(True, t("edit_success", name=display))

    # ---------- 导出 / 导入角色数据 ----------
    file_picker_holder = {"picker": None}

    def _get_file_picker():
        # 懒创建并复用 Flet FilePicker 服务：导出走系统「保存文件」，导入走系统「选择文件」
        picker = file_picker_holder["picker"]
        if picker is None:
            picker = ft.FilePicker()
            file_picker_holder["picker"] = picker
            try:
                services = getattr(page, "services", None)
                if services is not None and picker not in services:
                    services.append(picker)
            except Exception:
                pass
        return picker

    async def _export_characters(include_defaults_box):
        # 导出当前角色为 JSON 文件；不勾选「同时导出默认角色」时只导出自己添加的角色
        if not BIRTHDAYS:
            _show_result_dialog(False, t("export_empty"))
            return
        include_defaults = bool(getattr(include_defaults_box, "value", False))
        document = _build_character_export(BIRTHDAYS, NAMES, include_defaults)
        if not document["characters"]:
            _show_result_dialog(False, t("export_no_added"))
            return
        file_name = f"CharactersBirthday_{datetime.now():%Y%m%d_%H%M%S}.json"
        payload = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        try:
            picker = _get_file_picker()
            saved_path = await picker.save_file(
                dialog_title=t("export_dialog_title"),
                file_name=file_name,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                src_bytes=payload,
            )
        except Exception as exc:
            _show_result_dialog(False, t("export_failed", error=str(exc)))
            return
        if not saved_path:
            return                    # 用户取消保存
        # Android 的 save_file 返回的是文档 URI 路径（如 /document/14），对用户不直观，
        # 这里只提示导出数量与已保存成功，不展示内部路径
        _show_result_dialog(True, t("export_success_saved", n=len(document["characters"])))

    def _confirm_import(entries):
        # 导入前确认：按键名合并 / 覆盖，其余角色与收藏不变
        confirm_dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(t("import_button"), size=FONT_NAME, weight="bold",
                          color=TEXT),
            content=ft.Text(t("import_confirm", n=len(entries)),
                            size=FONT_SUB, color=TEXT),
            actions=[
                ft.TextButton(
                    content=ft.Text(t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    on_click=lambda e: page.pop_dialog(),
                ),
                ft.TextButton(
                    content=ft.Text(t("import_button"), size=FONT_SUB, color=ACCENT),
                    on_click=lambda e: page.run_task(_commit_import, entries),
                ),
            ],
        )
        page.show_dialog(confirm_dialog)

    async def _commit_import(entries):
        # 把校验后的角色合并进当前数据：内置键走 edited/清墓碑，自定义键走 custom/edited；
        # 写存储成功后再更新内存，失败则保持原状并提示；随后重建界面与闹钟
        storage = _storage(page)
        if storage is None:
            page.pop_dialog()
            _show_result_dialog(False, t("import_failed", error="storage unavailable"))
            return
        default_keys = set(DEFAULT_BIRTHDAYS)
        new_custom = dict(state["custom"])
        new_deleted = set(state["deleted"])
        new_edited = dict(state["edited"])
        new_birthdays = dict(BIRTHDAYS)
        new_names = dict(NAMES)
        added = updated = 0
        imported_keys = []
        for entry in entries:
            key = entry["key"]
            display = entry["name"]
            birthday = entry["birthday"]
            if key in new_birthdays:
                updated += 1
            else:
                added += 1
            if key in default_keys:
                # 内置默认角色：移出自定义与墓碑；与内置默认值不同则记覆盖，相同则清掉覆盖
                new_custom.pop(key, None)
                new_deleted.discard(key)
                if display == DEFAULT_NAMES.get(key, key) and birthday == DEFAULT_BIRTHDAYS[key]:
                    new_edited.pop(key, None)
                else:
                    new_edited[key] = {"name": display, "birthday": birthday}
            else:
                new_deleted.discard(key)
                if key in new_custom:
                    new_custom[key] = {"name": display, "birthday": birthday}
                elif key in new_edited:
                    new_edited[key] = {"name": display, "birthday": birthday}
                else:
                    new_custom[key] = {"name": display, "birthday": birthday}
            new_birthdays[key] = birthday
            new_names[key] = display
            imported_keys.append(key)

        keys_to_write = (
            (CUSTOM_STORAGE_KEY, json.dumps(new_custom, ensure_ascii=False)),
            (DELETED_STORAGE_KEY, json.dumps(sorted(new_deleted), ensure_ascii=False)),
            (EDITED_STORAGE_KEY, json.dumps(new_edited, ensure_ascii=False)),
        )
        previous_values = {}
        try:
            for storage_key, _ in keys_to_write:
                try:
                    previous_values[storage_key] = await storage.get(storage_key)
                except Exception:
                    previous_values[storage_key] = None
            for storage_key, value in keys_to_write:
                await storage.set(storage_key, value)
        except Exception as exc:
            # 尽力回滚已写入的键（原本不存在的键无法用 set 删除，跳过）
            for storage_key, old_value in previous_values.items():
                if old_value is not None:
                    try:
                        await storage.set(storage_key, old_value)
                    except Exception:
                        pass
            page.pop_dialog()
            _show_result_dialog(False, t("import_failed", error=str(exc)))
            return

        page.pop_dialog()          # 关掉确认框
        state["custom"] = new_custom
        state["deleted"] = new_deleted
        state["edited"] = new_edited
        BIRTHDAYS.clear()
        BIRTHDAYS.update(new_birthdays)
        NAMES.clear()
        NAMES.update(new_names)
        _build_cards()
        _apply_lang()
        keep_selected = state["selected"]
        if keep_selected not in BIRTHDAYS:
            keep_selected = state["top"][0][0] if state["top"] else (
                state["all"][0] if state["all"] else None)
        _select(keep_selected)
        page.update()
        # 重新构造「导出 / 导入角色数据」页，刷新统计与空状态提示
        idx = next((i for i, v in enumerate(page.views)
                    if getattr(v, "route", None) == "/settings/transfer"), None)
        if idx is not None:
            del page.views[idx:]
            page.views.append(_settings_view("transfer"))
            page.update()
        _show_result_dialog(True, t("import_success", added=added, updated=updated))
        # 导入/更新角色的生日提醒按新数据重新排期
        await _schedule_reminders(imported_keys)

    async def _import_characters():
        # 系统文件选择器读取 JSON（with_data 直接拿到文件内容），校验后弹出确认框
        try:
            picker = _get_file_picker()
            files = await picker.pick_files(
                dialog_title=t("import_dialog_title"),
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                allow_multiple=False,
                with_data=True,
            )
        except Exception as exc:
            _show_result_dialog(False, t("import_read_failed", error=str(exc)))
            return
        if not files:
            return                    # 用户取消选择
        picked = files[0]
        raw = getattr(picked, "bytes", None)
        if raw is None:
            path = getattr(picked, "path", None)
            if path:
                try:
                    with open(path, "rb") as file:
                        raw = file.read()
                except OSError as exc:
                    _show_result_dialog(False, t("import_read_failed", error=str(exc)))
                    return
        if raw is None:
            _show_result_dialog(False, t("import_read_failed", error="empty file content"))
            return
        try:
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            data = json.loads(bytes(raw).decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError, TypeError):
            _show_result_dialog(False, t("import_invalid_json"))
            return
        try:
            entries = _parse_character_import(data)
        except _ImportDataError as exc:
            _show_result_dialog(False, t("import_empty_file") if exc.code == "empty"
                                else t("import_invalid_format"))
            return
        _confirm_import(entries)

    # ---------- 恢复初始设置 ----------
    def _confirm_reset_settings():
        # 恢复初始设置前先确认：会删掉添加的角色、收藏与修改，并还原默认角色
        confirm_dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(t("reset_settings"), size=FONT_NAME, weight="bold",
                          color=TEXT),
            content=ft.Text(t("reset_confirm"), size=FONT_SUB, color=TEXT),
            actions=[
                ft.TextButton(
                    content=ft.Text(t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    on_click=lambda e: page.pop_dialog(),
                ),
                ft.TextButton(
                    content=ft.Text(t("reset_settings"), size=FONT_SUB, color=ERROR),
                    on_click=lambda e: page.run_task(_commit_reset_settings),
                ),
            ],
        )
        page.show_dialog(confirm_dialog)

    async def _commit_reset_settings():
        # 恢复初始状态：清空本地存储的自定义/墓碑/编辑覆盖/收藏（不包含 app_language），写回默认角色；
        # 开发者模式关闭；语言 state["lang"] 与已保存的 app_language 都保持不变；提醒按默认角色重建
        storage = _storage(page)
        if storage is None:
            page.pop_dialog()
            _show_result_dialog(False, t("reset_failed", error="storage unavailable"))
            return
        old_keys = set(BIRTHDAYS) | set(state["custom"]) | set(state["edited"])
        try:
            await storage.set(CUSTOM_STORAGE_KEY, "{}")
            await storage.set(DELETED_STORAGE_KEY, "[]")
            await storage.set(EDITED_STORAGE_KEY, "{}")
            await storage.set(FAVORITE_STORAGE_KEY, "[]")
        except Exception as exc:
            page.pop_dialog()
            _show_result_dialog(False, t("reset_failed", error=str(exc)))
            return
        page.pop_dialog()          # 关掉确认框
        state["custom"] = {}
        state["deleted"] = set()
        state["edited"] = {}
        state["favorites"] = set()
        state["notified_date"] = None
        BIRTHDAYS.clear()
        BIRTHDAYS.update(DEFAULT_BIRTHDAYS)
        NAMES.clear()
        NAMES.update(DEFAULT_NAMES)
        _clock_dev_disable()       # 开发者模式属于设置，一并回到初始关闭状态
        today = _clock_today()
        state["today"] = today
        state["today_key"] = f"{today.month:02d}-{today.day:02d}"
        _build_cards()
        _apply_lang()
        fallback = state["top"][0][0] if state["top"] else (
            state["all"][0] if state["all"] else None)
        if fallback is not None:
            _select(fallback)
        else:
            _select(None)
        _refresh_dev_bar()
        page.update()
        # 系统闹钟：撤掉已不存在的角色（自定义/改名的键），再按默认角色重新排一遍
        for old_name in old_keys - set(DEFAULT_BIRTHDAYS):
            await _cancel_reminders(old_name)
        await _schedule_reminders(list(BIRTHDAYS))
        _show_result_dialog(True, t("reset_success"))

    # ---------- 删除角色 ----------
    def _confirm_delete(en=None, after_success=None):
        # 删除指定角色（默认取当前选中的）：先弹确认框
        en = en if en is not None else state["selected"]
        if en is None or en not in BIRTHDAYS:
            _show_result_dialog(False, t("err_no_selection"))
            return
        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(t("delete_character"), size=FONT_NAME, weight="bold",
                          color=TEXT),
            content=ft.Text(t("delete_confirm", name=NAMES.get(en, en)),
                            size=FONT_SUB, color=TEXT),
            actions=[
                ft.TextButton(
                    content=ft.Text(t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    on_click=lambda e: page.pop_dialog(),
                ),
                ft.TextButton(
                    content=ft.Text(t("btn_delete"), size=FONT_SUB, color=ERROR),
                    on_click=lambda e: page.run_task(
                        _commit_delete, en, after_success),
                ),
            ],
        )
        page.show_dialog(dialog)

    async def _commit_delete(en, after_success=None):
        # 从内存和客户端存储里移除角色；内置数据在包内不可改，只能记"墓碑"
        if en not in BIRTHDAYS:
            page.pop_dialog()
            _show_result_dialog(False, t("err_no_selection"))
            return
        removed_name = NAMES.get(en, en)

        new_custom = dict(state["custom"])
        new_deleted = set(state["deleted"])
        new_edited = dict(state["edited"])
        new_favorites = set(state["favorites"]) - {en}   # 删除角色时一并取消收藏
        new_edited.pop(en, None)    # 同时清掉这个角色的编辑覆盖
        if en in new_custom:
            new_custom.pop(en)      # 应用内添加的角色：直接从自定义里去掉
        else:
            new_deleted.add(en)     # 内置角色：记墓碑，重启后不再显示

        storage = _storage(page)
        if storage is None:
            page.pop_dialog()          # 先关掉确认框，再弹失败提示
            _show_result_dialog(
                False, t("err_delete_failed", error="storage unavailable"))
            return
        try:
            await storage.set(
                CUSTOM_STORAGE_KEY,
                json.dumps(new_custom, ensure_ascii=False),
            )
            await storage.set(
                DELETED_STORAGE_KEY,
                json.dumps(sorted(new_deleted), ensure_ascii=False),
            )
            await storage.set(
                EDITED_STORAGE_KEY,
                json.dumps(new_edited, ensure_ascii=False),
            )
            await storage.set(
                FAVORITE_STORAGE_KEY,
                json.dumps(sorted(new_favorites), ensure_ascii=False),
            )
        except Exception as exc:
            page.pop_dialog()
            _show_result_dialog(False, t("err_delete_failed", error=str(exc)))
            return

        state["custom"] = new_custom
        state["deleted"] = new_deleted
        state["edited"] = new_edited
        state["favorites"] = new_favorites
        BIRTHDAYS.pop(en, None)
        NAMES.pop(en, None)
        page.pop_dialog()
        # 撤掉这个角色已经排好的闹钟，删了就不该再提醒
        await _cancel_reminders(en)
        _build_cards()
        _apply_lang()
        # 删掉的正好是当前选中项：回退到最近生日的角色，一个不剩就清空
        fallback = state["top"][0][0] if state["top"] else (
            state["all"][0] if state["all"] else None
        )
        if fallback is not None:
            _select(fallback)
        else:
            _select(None)             # 一个角色都不剩：清空下拉框与详情
        if after_success is not None:
            after_success()          # 设置面板：刷新删除候选并保持打开
        page.update()
        _show_result_dialog(True, t("delete_success", name=removed_name))

    async def _load_custom_characters():
        # 启动时读回：应用内添加的角色 + 已删除的内置角色（墓碑），并入内存后刷新界面
        changed = False
        storage = _storage(page)
        raw = None
        raw_deleted = None
        raw_edited = None
        raw_favorites = None
        raw_language = None
        if storage is not None:
            try:
                raw = await storage.get(CUSTOM_STORAGE_KEY)
            except Exception:
                raw = None
            try:
                raw_deleted = await storage.get(DELETED_STORAGE_KEY)
            except Exception:
                raw_deleted = None
            try:
                raw_edited = await storage.get(EDITED_STORAGE_KEY)
            except Exception:
                raw_edited = None
            try:
                raw_favorites = await storage.get(FAVORITE_STORAGE_KEY)
            except Exception:
                raw_favorites = None
            try:
                raw_language = await storage.get(LANGUAGE_STORAGE_KEY)
            except Exception:
                raw_language = None
        if raw:
            try:
                stored = json.loads(raw)
            except (TypeError, ValueError):
                stored = {}
            if isinstance(stored, dict):
                for key, item in stored.items():
                    if not isinstance(item, dict):
                        continue
                    birthday = _normalize_birthday(item.get("birthday", ""))
                    if birthday is None or key in BIRTHDAYS:
                        continue
                    display = (item.get("name") or key).strip() or key
                    state["custom"][key] = {"name": display, "birthday": birthday}
                    BIRTHDAYS[key] = birthday
                    NAMES[key] = display
                    changed = True
        if raw_deleted:
            try:
                deleted = json.loads(raw_deleted)
            except (TypeError, ValueError):
                deleted = []
            if isinstance(deleted, list):
                for name in deleted:
                    if not isinstance(name, str) or name in state["deleted"]:
                        continue
                    state["deleted"].add(name)
                    if BIRTHDAYS.pop(name, None) is not None:
                        NAMES.pop(name, None)
                        changed = True
        if raw_edited:
            # 读回「修改角色信息」的覆盖值：同键修改内置角色、或改过键名的角色
            try:
                edited = json.loads(raw_edited)
            except (TypeError, ValueError):
                edited = {}
            if isinstance(edited, dict):
                for key, item in edited.items():
                    if not isinstance(item, dict) or key in state["deleted"]:
                        continue
                    birthday = _normalize_birthday(item.get("birthday", ""))
                    if birthday is None:
                        continue
                    display = (item.get("name") or key).strip() or key
                    state["edited"][key] = {"name": display, "birthday": birthday}
                    BIRTHDAYS[key] = birthday
                    NAMES[key] = display
                    changed = True
        if raw_favorites:
            # 读回收藏的角色（只保留仍存在的角色；已删除/墓碑角色自动忽略）
            try:
                stored_favorites = json.loads(raw_favorites)
            except (TypeError, ValueError):
                stored_favorites = []
            if isinstance(stored_favorites, list):
                valid_favorites = {key for key in stored_favorites
                                   if isinstance(key, str) and key in BIRTHDAYS}
                if valid_favorites - state["favorites"]:
                    state["favorites"] |= valid_favorites
                    changed = True
        language_changed = False
        if isinstance(raw_language, str) and raw_language in LANG_ORDER and raw_language != state["lang"]:
            # 读回上次保存的界面语言；无效值忽略并保持默认中文
            state["lang"] = raw_language
            language_changed = True
        if changed or language_changed:
            if changed:
                _build_cards()
            _apply_lang()
            if state["selected"] not in BIRTHDAYS:
                # 启动时默认选中的角色可能已在本地被删除或改名：回退到当前最近生日的角色
                state["selected"] = state["top"][0][0] if state["top"] else (
                    state["all"][0] if state["all"] else None)
            _select(state["selected"])
            page.update()
        _maybe_notify()
        # 读回数据后再排一遍定时通知：新加/删除的角色都要跟着更新
        await _schedule_reminders(list(BIRTHDAYS))

    def _maybe_notify():
        # 当天有角色生日时在应用内弹一次提示（同一天只弹一次）。
        # 通知栏那条由系统闹钟负责（见 _schedule_reminders），这里不再重复发系统通知，
        # 否则"闹钟已经响过 + 打开 App 又响一次"会变成两条。
        now = _clock_today()
        key = now.isoformat()
        if state["notified_date"] == key:
            return
        names = [n for n in BIRTHDAYS if _remaining_days(n, today=now) == 0]
        if not names:
            return
        state["notified_date"] = key
        display = "、".join(NAMES.get(n, n) for n in names)
        page.show_dialog(
            ft.SnackBar(
                ft.Text(t("birthday_notification", name=display),
                        size=FONT_SUB, color="#FFFFFF"),
                bgcolor=ACCENT_TODAY,
            )
        )

    # ---------- 定时通知：交给系统闹钟，App 不在也能响 ----------
    async def _schedule_reminders(names):
        # 给这些角色的未来生日排 AlarmManager 闹钟。系统到点会自己拉起
        # ScheduledNotificationReceiver 发通知，与 App 进程是否存活无关。
        if notifications is None:
            return
        mode = "inexact_allow_while_idle"
        try:
            if await notifications.can_schedule_exact_notifications():
                mode = "exact_allow_while_idle"
        except Exception:
            pass
        for name in names:
            for occurrence in range(REMINDER_OCCURRENCES):
                when = _reminder_datetime(name, occurrence)
                if when is None:
                    continue
                if not await _schedule_one(name, occurrence, when, mode):
                    # 精确闹钟被系统拒（未授权/厂商限制）时退回不精确模式，
                    # 时间点会有几分钟到一小时的浮动，但照样能响。
                    if mode == "exact_allow_while_idle":
                        await _schedule_one(name, occurrence, when,
                                            "inexact_allow_while_idle")

    async def _schedule_one(name, occurrence, when, mode):
        try:
            await notifications.schedule_notification(
                notification_id=_reminder_id(name, occurrence),
                title=t("app_title"),
                body=t("birthday_notification", name=NAMES.get(name, name)),
                scheduled_time=when,
                channel_id=REMINDER_CHANNEL_ID,
                channel_name=t("app_title"),
                channel_description=t("app_title"),
                importance="high",
                schedule_mode=mode,
                payload=f"birthday:{name}",
                category="reminder",
            )
            return True
        except Exception:
            return False

    async def _cancel_reminders(name):
        # 角色被删掉后，把它已经排上的闹钟撤掉，免得删了还响
        if notifications is None:
            return
        for occurrence in range(REMINDER_OCCURRENCES):
            try:
                await notifications.cancel(
                    notification_id=_reminder_id(name, occurrence))
            except Exception:
                pass

    async def _tick():
        # 每秒刷新一次倒计时与时钟；跨天时重新排序卡片并刷新日期相关文案
        while True:
            _refresh_detail()
            _refresh_clock()
            new_today = _clock_today()
            if new_today != state["today"]:
                state["today"] = new_today
                state["today_key"] = (
                    f"{state['today'].month:02d}-{state['today'].day:02d}"
                )
                _build_cards()
                _apply_lang()
                if state["selected"] is not None:
                    _select(state["selected"])
                _maybe_notify()
            # 页面高度可能要等首帧之后才拿得到，这里兜底同步一次菜单高度（无变化时不会触发更新）
            height = _dropdown_menu_height()
            if dropdown.menu_height != height:
                dropdown.menu_height = height
            page.update()
            await asyncio.sleep(1)

    # ---------- 开发者模式：测试时间切换 ----------
    def _apply_dev_time_change(rebuild_wheels=True):
        # 开发者模式开关 / 测试时间变化后：重算“今天”，重排卡片并刷新详情与时钟
        new_today = _clock_today()
        state["today"] = new_today
        state["today_key"] = f"{new_today.month:02d}-{new_today.day:02d}"
        _build_cards()
        _apply_lang()
        if state["selected"] is not None:
            _select(state["selected"])
        _refresh_dev_bar(rebuild_wheels)
        _maybe_notify()
        page.update()

    def _on_dev_toggle(e=None):
        # 设置 → 开发者模式：开启 / 关闭；随后用新状态重建当前设置页
        if _clock_dev_enabled():
            _clock_dev_disable()
        else:
            _clock_dev_enable()
        _apply_dev_time_change()
        if len(page.views) > 1:
            page.views.pop()
            page.views.append(_settings_view("developer"))
        page.update()

    def _on_dev_shift(days=0, hours=0):
        _clock_dev_shift(days=days, hours=hours)
        _apply_dev_time_change()

    def _on_dev_reset(e=None):
        _clock_dev_reset()
        _apply_dev_time_change()

    def _on_dev_wheel_change(unit, raw_index):
        # 用户滑动某个滚轮：以「滚轮当前显示的时间」为基准，替换对应分量后立即生效。
        # 不重建滚轮控件（避免打断滑动惯性）；只有日期被收敛到月末时才重建以校正显示。
        try:
            index = int(raw_index)
        except (TypeError, ValueError):
            return
        values = dev_wheel_values[unit]
        if not (0 <= index < len(values)):
            return
        base = dict(dev_wheel_state)
        parts = {
            "year": base["year"], "month": base["month"], "day": base["day"],
            "hour": base["hour"], "minute": base["minute"], "second": base["second"],
        }
        parts[unit] = values[index]
        max_day = calendar.monthrange(parts["year"], parts["month"])[1]
        clamped = parts["day"] > max_day
        parts["day"] = min(parts["day"], max_day)
        try:
            target = datetime(parts["year"], parts["month"], parts["day"],
                              parts["hour"], parts["minute"], parts["second"])
        except ValueError:
            return
        dev_wheel_state.update(parts)
        _clock_dev_set(target)
        _apply_dev_time_change(rebuild_wheels=clamped)

    def _refresh_dev_bar(rebuild_wheels=True):
        # 开发者模式开启时显示主页面底部控制条，并刷新测试时间显示
        enabled = _clock_dev_enabled()
        dev_bar.visible = enabled
        if not enabled:
            return
        now = _clock_now()
        dev_time_text.value = (
            f"{now.year:04d}-{now.month:02d}-{now.day:02d} "
            f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}"
        )
        if rebuild_wheels:
            _rebuild_dev_wheels(now)

    # ---------- 组装界面 ----------
    page.bgcolor = BG
    page.padding = 0

    header = ft.Container(
        content=ft.Column(
            [
                ft.Row([settings_button],
                       alignment=ft.MainAxisAlignment.END),
                title_text,
                subtitle_text,
            ],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        bgcolor=HEADER_BG,
        padding=ft.Padding(0, 8, 0, 18),
    )

    select_row = ft.Container(
        content=ft.Row(
            [select_label, dropdown],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding(16, 14, 16, 0),
    )

    detail = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        detail_name,
                        ft.Row(
                            [favorite_button, detail_caption],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                detail_meta,
                detail_countdown,
            ],
            spacing=4,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        bgcolor=CARD_BG,
        border=_border(1, CARD_BORDER),
        border_radius=8,
        padding=ft.Padding(14, 12, 14, 12),
        margin=ft.Margin(16, 10, 16, 0),
    )

    # 分区标题随卡片一起放在 cards_list 内（收藏区在上，Top5 在下）
    footer_row = ft.Container(
        content=footer,
        margin=ft.Margin(0, 6, 0, 14),
    )

    # ---------- 开发者模式：主页面底部测试时间控制条（仅开启时可见） ----------
    def _dev_button(on_click):
        return ft.TextButton(
            content=ft.Text("", size=FONT_META, color=ACCENT),
            style=ft.ButtonStyle(padding=ft.Padding(8, 4, 8, 4)),
            on_click=on_click,
        )

    dev_title = ft.Text("", size=FONT_META, weight="bold", color=SUBTEXT)
    dev_time_text = ft.Text("", size=FONT_META, color=ACCENT)
    dev_minus_day_btn = _dev_button(lambda e: _on_dev_shift(days=-1))
    dev_plus_day_btn = _dev_button(lambda e: _on_dev_shift(days=1))
    dev_minus_hour_btn = _dev_button(lambda e: _on_dev_shift(hours=-1))
    dev_plus_hour_btn = _dev_button(lambda e: _on_dev_shift(hours=1))
    dev_reset_btn = _dev_button(_on_dev_reset)

    # 滚轮：年 / 月 / 日    时 : 分 : 秒（每列一个 CupertinoPicker）
    _dev_year = _clock_now().year
    dev_wheel_values = {
        "year": list(range(_dev_year - 5, _dev_year + 11)),
        "month": list(range(1, 13)),
        "day": list(range(1, 32)),
        "hour": list(range(24)),
        "minute": list(range(60)),
        "second": list(range(60)),
    }
    dev_wheel_state = {}   # 滚轮当前显示的时间各分量

    def _dev_wheel_sep(text):
        return ft.Text(text, size=FONT_SUB, color=SUBTEXT)

    dev_wheel_row = ft.Row(
        controls=[],
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=0,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    def _make_dev_wheel(unit, width, selected):
        return ft.CupertinoPicker(
            controls=[
                ft.Text(str(v), size=FONT_SUB, color=TEXT,
                        text_align=ft.TextAlign.CENTER)
                for v in dev_wheel_values[unit]
            ],
            selected_index=selected,
            item_extent=28,
            height=100,
            width=width,
            looping=False,
            use_magnifier=True,
            magnification=1.08,
            bgcolor=CARD_BG,
            on_change=lambda e, u=unit: _on_dev_wheel_change(u, e.data),
        )

    def _rebuild_dev_wheels(now):
        # Flet 的 CupertinoPicker 只在创建时采用 selected_index：外部时间变化后
        # 用新的 selected_index 重建六列滚轮，让滚轮真正滚到对应位置。
        dev_wheel_state.update({
            "year": now.year, "month": now.month, "day": now.day,
            "hour": now.hour, "minute": now.minute, "second": now.second,
        })
        idx = {
            "year": dev_wheel_values["year"].index(now.year),
            "month": now.month - 1,
            "day": now.day - 1,
            "hour": now.hour,
            "minute": now.minute,
            "second": now.second,
        }
        dev_wheel_row.controls = [
            _make_dev_wheel("year", 62, idx["year"]),
            _dev_wheel_sep("/"),
            _make_dev_wheel("month", 42, idx["month"]),
            _dev_wheel_sep("/"),
            _make_dev_wheel("day", 42, idx["day"]),
            ft.Container(width=8),
            _make_dev_wheel("hour", 42, idx["hour"]),
            _dev_wheel_sep(":"),
            _make_dev_wheel("minute", 42, idx["minute"]),
            _dev_wheel_sep(":"),
            _make_dev_wheel("second", 42, idx["second"]),
        ]

    _rebuild_dev_wheels(_clock_now())

    dev_bar = ft.Container(
        content=ft.Column(
            [
                dev_title,
                dev_time_text,
                dev_wheel_row,
                ft.Row(
                    [dev_minus_day_btn, dev_plus_day_btn,
                     dev_minus_hour_btn, dev_plus_hour_btn,
                     dev_reset_btn],
                    alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                ),
            ],
            spacing=2,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        bgcolor=CARD_BG,
        border=_border(1, CARD_BORDER),
        border_radius=8,
        padding=ft.Padding(12, 8, 12, 8),
        margin=ft.Margin(16, 0, 16, 10),
        visible=False,
    )

    page.add(
        ft.SafeArea(
            content=ft.Column(
                [header, select_row, detail, cards_list,
                 footer_row, dev_bar],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
            ),
            expand=True,
        )
    )

    # 应用文案、初始选中最近生日的角色，并启动每秒刷新
    _build_cards()
    if state["top"]:
        state["selected"] = state["top"][0][0]
    _apply_lang()
    if state["selected"] is not None:
        _select(state["selected"])
    # 首帧渲染后才知道真实窗口高度：立即算一次，之后旋转/分屏再跟着更新
    page.on_resize = lambda e: _sync_dropdown_menu_height()
    page.update()
    _sync_dropdown_menu_height()
    page.run_task(_tick)
    # 读回应用内添加过的角色（读完会刷新界面，并顺带做当天的生日通知）
    page.run_task(_load_custom_characters)
    if notifications is not None:
        # 应用在前台时尽早请求通知权限（Android 13+ 运行时权限）
        page.run_task(notifications.request_permissions)


ft.run(main)
