"""桌面版「角色生日倒计时」的 Tkinter 主界面。

职责与主要界面：
- build_window() 组装并初始化唯一的主窗口：顶部标题栏与“设置”入口、角色选择下拉框、
  选中角色详情与精确到秒的倒计时、可滚动的收藏区和全体角色“最近生日 Top 5”卡片、
  底部角色统计，以及按需显示的开发者模式“测试时间”控制条。
- 主页面交互：通过下拉框或点击卡片切换选中角色；详情卡上的「☆ 收藏 / ★ 已收藏」按钮
  切换收藏；角色数据为空时显示提示与直达“添加角色”的按钮。_tick 每秒刷新顶部时钟与
  选中角色倒计时，跨天后重新读取并排序卡片，开发者模式拨动时间也复用同一套重建流程。
- 设置窗口（_open_settings）以 Toplevel 弹出，通过 view["name"] 和一组 _render_* 函数
  在同一个内容区内切换页面：设置菜单 -> 角色设置（添加角色 / 修改角色信息 / 收藏角色管理 /
  导出与导入角色数据 / 删除角色）、语言设置、开发者模式、关于、恢复初始设置。返回按钮与
  Esc 按层级退回；窗口关闭后释放 grab。

运行期状态（均在 build_window 的闭包内，属于本次运行的内存态）：
- selected["en"] 记录当前选中角色键名；favorites 是有效收藏键名集合；names 为键名到显示名
  的缓存，characters（Top 5）、all_characters（下拉顺序）、favorite_characters（收藏列表）
  和 top_count 由 _build_cards/_reload_characters 读取文件后重算；today/today_key 缓存应用
  时钟的当日日期，用于判定“今天生日”和触发跨天重建。
- card_refs 保存每张卡片的控件引用以同步选中高亮（同一角色可能同时在收藏区与 Top 5 出现），
  card_badges 保存徽章引用供 _refresh_badges 更新，section_labels/empty_add_widgets 供语言切换更新文案；
  设置窗口的 view["name"] 表示当前子页，搜索选择器用 pool/chosen/matches 闭包保存候选、
  当前选择和当前匹配结果。以上状态不落盘，真实数据仍以用户数据目录内的 JSON 为准。

状态与后端依赖：
- appInfo：关于页的版本号与 GitHub 仓库地址。
- characterTransfer：角色数据导出/导入的统计、格式校验、文档序列化与按角色键名合并写入。
- clock：本次运行统一时钟；开发者模式只在内存中保存相对真实时间的偏移，重启即恢复。
- fileOperations：读写用户数据目录下的 characters_birthday_data.json（键名 -> 生日）、
  characters_name.json（键名 -> 显示名）与 favorites.json（收藏键名集合），以及恢复默认。
- paths：定位程序目录、只读资源目录与当前用户可写数据目录。
- remainDays：按应用时钟计算剩余天数、下一次生日时刻与秒级倒计时（包括 08-32 等设定日期）。
- settings：把界面语言保存到 settings.json；读取失败时由本模块回退中文。
- theme：窗口、卡片、按钮配色与字体常量（字体面向 Windows 的 Microsoft YaHei UI）。
- userData：首次启动初始化用户数据目录，并从旧版便携 data/ 按规则一次性迁移旧数据。
- mitLicense：关于页中默认收起、可展开为只读滚动文本框的 MIT License 全文。
- 另使用 translator.Translator 读取只读 data/lang/<lang>.json 的 zh/en/ja 文案，
  wheelPicker.WheelColumn 实现开发者模式的年/月/日/时/分/秒滚轮。

持久化位置与平台注意：
- 可写数据目录由 paths.user_data_dir() 决定：Windows 默认是
  %APPDATA%\\CharactersBirthday，环境变量 CHARACTERSBIRTHDAY_DATA_DIR 可覆盖，
  非 Windows 开发环境回退到 ~/.config/CharactersBirthday。程序目录 data/ 只放只读资源；
  角色、收藏、设置都不写安装目录，因此安装在 Program Files 下也能工作。
- settings.json 只保存语言；fileOperations.reset_to_defaults() 重置角色与收藏但不会改动它，
  所以“恢复初始设置”保留语言；开发者模式也不落盘，重置时会显式关闭并恢复真实时间。
- 写盘失败的处理：语言保存失败会在本次运行保持切换并弹错；收藏写失败回滚内存集合并弹错；
  添加/修改/删除/导出/导入/恢复失败会弹系统消息框或页面错误标签；后端对恢复与导入会尽力回滚。
- DPI 适配通过 ctypes.windll.shcore 仅在 Windows 生效，其他平台异常静默跳过；界面字体、
  鼠标滚轮 <MouseWheel> 的 ±120 增量语义均以 Windows 桌面为主要目标。所有 Tk 控件更新
  都在主线程事件循环中执行，_tick 通过 root.after 每秒重入。
"""
import os
import calendar
import json
import re
import unicodedata
import tkinter as tk
import tkinter.ttk as ttk
import webbrowser
from datetime import date, datetime
from tkinter import filedialog, messagebox

from . import appInfo, calendarView, characterTransfer, clock, fileOperations, paths, remainDays, settings, theme, userData
from .mitLicense import MIT_LICENSE
from .wheelPicker import WheelColumn
from .translator import Translator

# 让 Windows 高分屏显示更清晰
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass


LANG_ORDER = ["zh", "en", "ja"]
LANG_NAMES = {"zh": "中文", "en": "English", "ja": "日本語"}


def _load_app_icon(size=96):
    """加载只读资源 data/icon.png，并按约 size 像素进行缩放。

    参数:
        size: 期望图标边长（像素）；通过整数倍 subsample 缩小，实际尺寸取决于原图，
            可能不等于 size。
    返回:
        tk.PhotoImage 图像对象；资源缺失、无法解码或当前 Tk 不支持该格式时返回 None。
    副作用:
        创建 Tk 图像对象；调用方需保留引用，否则垃圾回收后界面图标会消失。
    """
    path = os.path.join(paths.resource_dir(), "icon.png")
    try:
        image = tk.PhotoImage(file=path)
    except Exception:
        return None
    factor = max(1, round(image.width() / size))
    if factor > 1:
        image = image.subsample(factor, factor)
    return image


def _normalize_birthday(text):
    """把生日文本规范成 "MM-DD"（允许 4-1、04/01、4.1 这类写法）。

    参数:
        text: 用户输入的生日字符串；None 或空串按不匹配处理。
    返回:
        两位月份和两位日期的 "MM-DD" 字符串；格式不匹配，或月份不在 1~12、日期不在 1~32
        时返回 None。
    说明:
        按产品设定只检查 1~12 月与 1~32 日，不校验当月实际天数；日期超过当月天数时按
        「设定日期」处理（例如 08-32 会按 9 月 1 日那一刻倒计时，且永远不会真正到达），
        具体由 remainDays 计算。
    """
    match = re.fullmatch(r"\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*", text or "")
    if match is None:
        return None
    month, day = int(match.group(1)), int(match.group(2))
    if not (1 <= month <= 12 and 1 <= day <= 32):
        return None
    return f"{month:02d}-{day:02d}"


def _top_characters(limit=5):
    """计算全体角色中的最近生日 Top N（与收藏无关）。

    参数:
        limit: 最多返回的条数，默认 5。
    返回:
        [(英文键名, 剩余天数), ...]，按剩余天数升序；缺少生日或生日无法解析（剩余天数为
        None）的角色会被忽略。始终基于全体角色，收藏不会占用 Top N 名额。
    副作用:
        通过 remainDays 读取角色生日数据。
    """
    remaining = remainDays.get_all_characters_remaining_days()
    items = [(name, days) for name, days in remaining.items() if days is not None]
    # key 函数：只取 (键名, 天数) 元组中的剩余天数，升序即由近到远。
    items.sort(key=lambda item: item[1])
    return items[:limit]


def _favorite_characters(favorites=None):
    """整理收藏分区所需的角色及其剩余天数。

    参数:
        favorites: 收藏角色的键名集合；为 None 时按空集处理。
    返回:
        [(英文键名, 剩余天数), ...]，只包含已收藏且剩余天数可计算的角色，按剩余天数升序。
    副作用:
        读取角色生日数据。
    """
    favorites = favorites or set()
    remaining = remainDays.get_all_characters_remaining_days()
    items = [(name, days) for name, days in remaining.items()
             if name in favorites and days is not None]
    # key 函数：按剩余天数升序排列收藏项。
    items.sort(key=lambda item: item[1])
    return items


def _all_characters(favorites=None):
    """生成下拉框和搜索选择器使用的全部角色键名顺序。

    参数:
        favorites: 收藏角色的键名集合；为 None 时按空集处理。
    返回:
        英文键名列表：收藏角色在前，收藏与非收藏各自按剩余天数升序；无法计算生日的角色
        排在同组末尾，并保留原数据顺序（利用 Python 稳定排序）。
    副作用:
        读取角色生日数据。
    """
    favorites = favorites or set()
    remaining = remainDays.get_all_characters_remaining_days()
    items = [(name, days) for name, days in remaining.items()]
    # key 函数：先分收藏/非收藏（0 在前），再让无生日的排后，最后按剩余天数升序。
    items.sort(key=lambda item: (
        0 if item[0] in favorites else 1,
        item[1] is None,
        item[1] if item[1] is not None else 0,
    ))
    return [name for name, _ in items]


def _search_norm(text):
    """生成角色搜索用的规范化文本。

    参数:
        text: 待规范化的显示名或键名，可为 None。
    返回:
        经 NFKD 兼容分解、去除组合变音符号、转为小写并去掉首尾空白的字符串；这样全角/半角、
        大小写以及带长音等组合字符的输入更容易互相匹配。
    """
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().strip()


def _search_characters(query, keys, names):
    """按键名或显示名称搜索角色。

    参数:
        query: 用户输入的搜索关键字，使用 _search_norm 规范化；空白查询不匹配任何角色。
        keys: 候选角色键名序列，决定返回结果的相对顺序。
        names: 键名到显示名的映射；缺少某个键时回退为键名本身。
    返回:
        规范化后的键名或显示名包含查询串的键名列表，保持 keys 中的顺序；无匹配或空查询
        返回空列表。
    """
    q = _search_norm(query)
    if not q:
        return []
    return [en for en in keys
            if q in _search_norm(en) or q in _search_norm(names.get(en, en))]


def _preview_names(keys, names, limit=4):
    """把角色键名列表压缩成适合摘要/确认框显示的显示名短串。

    参数:
        keys: 角色英文键名序列；函数不修改原序列。
        names: 键名到显示名的映射；缺少某个键时用键名本身兜底。
        limit: 最多完整显示的名称数量，默认 4；超出部分仅以“…”和数量概括，
            避免多选删除 30 多位角色时摘要或确认框过长。
    返回:
        用 ", " 连接的显示名文本；为空时返回空串；超出 limit 时追加
        " … (+N)"，其中 N 是未展开的角色数量。
    """
    keys = list(keys)
    names_text = ", ".join(names.get(key, key) for key in keys[:limit])
    if len(keys) > limit:
        names_text += f" … (+{len(keys) - limit})"
    return names_text


def _bind_click(widget, callback):
    """给控件及其全部后代控件递归绑定鼠标左键单击，并显示手型光标。

    参数:
        widget: 要绑定事件的 Tk 控件；函数会递归处理其 winfo_children()。
        callback: 鼠标左键单击回调，原样传给 widget.bind("<Button-1>", ...)。
    副作用:
        修改控件的事件绑定和光标；部分 Tk 控件不支持 cursor 配置时忽略 TclError。
    """
    widget.bind("<Button-1>", callback)
    try:
        widget.config(cursor="hand2")
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        _bind_click(child, callback)


def build_window():
    """创建并初始化桌面版主窗口，返回可直接进入 mainloop 的 Tk 根窗口。

    启动流程：
        1. 调用 clock.disable_dev_mode()，每次启动都从真实时间开始（测试时间不持久化）；
        2. 调用 userData.ensure_initialized() 初始化用户数据目录（首次启动会迁移旧数据或
           写入内置默认角色）；
        3. 读取上次保存的语言（异常回退 zh），创建 Translator 与 Tk 根窗口，设置配色、
           窗口尺寸/最小尺寸、屏幕居中和 ttk Combobox 样式（DPI 感知已在模块导入时设置）；
        4. 读取收藏与角色数据，构建顶部标题栏、角色下拉框、详情倒计时、可滚动卡片区、
           底部统计与默认隐藏的开发者控制条，并注册所有交互回调；
        5. 应用界面语言、选中最近生日的角色、启动每秒一次的 _tick。

    返回:
        tk.Tk 根窗口对象；调用方运行 mainloop()。关闭窗口沿用 Tk 默认销毁行为。
    副作用:
        创建全部桌面控件并读取用户数据；_tick 会持续用 root.after 调度自身。除启动时
        userData.ensure_initialized() 可能迁移旧数据或创建初始数据外，函数体不直接写盘；
        后续只有用户交互触发添加/修改/收藏/设置等回调时才写角色、收藏或设置文件。
    """
    # 每次启动都从真实时间开始（开发者模式 / 测试时间只保留在本次运行中）
    clock.disable_dev_mode()
    # 首次启动：迁移旧版 data/ 用户数据到 %APPDATA%\CharactersBirthday，或初始化默认角色
    userData.ensure_initialized()
    # 读取上次保存的界面语言（%APPDATA%\CharactersBirthday\settings.json）；缺失/损坏回退中文
    try:
        translator = Translator(settings.load_language())
    except (OSError, ValueError):
        translator = Translator("zh")
    t = translator.translate

    root = tk.Tk()
    root.configure(bg=theme.BG)

    # 设置窗口尺寸，并使其在屏幕居中显示
    width, height = 380, 640
    root.update_idletasks()
    x = (root.winfo_screenwidth() - width) // 2
    y = (root.winfo_screenheight() - height) // 2
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.minsize(340, 520)

    # 让下拉框（Combobox）贴合现有配色
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        "TCombobox",
        fieldbackground=theme.CARD_BG,
        background=theme.CARD_BG,
        foreground=theme.TEXT,
        arrowcolor=theme.SUBTEXT,
        bordercolor=theme.CARD_BORDER,
        lightcolor=theme.CARD_BG,
        darkcolor=theme.CARD_BG,
        padding=5,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", theme.CARD_BG)],
        selectbackground=[("readonly", theme.CARD_BG)],
        selectforeground=[("readonly", theme.TEXT)],
        foreground=[("readonly", theme.TEXT)],
    )
    root.option_add("*TCombobox*Listbox.font", theme.FONT_SUB)
    root.option_add("*TCombobox*Listbox.background", theme.CARD_BG)
    root.option_add("*TCombobox*Listbox.foreground", theme.TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", theme.RANK_BG)
    root.option_add("*TCombobox*Listbox.selectForeground", theme.TEXT)

    # 收藏角色的键名集合（data/favorites.json；只保留仍存在于数据里的键）
    # 实际读取用户数据目录（Windows 默认 %APPDATA%\CharactersBirthday）下的 favorites.json。
    favorites = {key for key in fileOperations.read_favorites()
                 if key in fileOperations.read_all_characters_birthday()}

    # 读取角色数据：日文名、最近生日 Top5、以及全部角色列表（下拉框收藏优先）
    names = fileOperations.read_all_characters_names()
    characters = _top_characters(5)
    all_characters = _all_characters(favorites)
    favorite_characters = _favorite_characters(favorites)
    top_count = len(characters)
    # 当前选中的角色（默认最近生日的角色）
    selected = {"en": characters[0][0] if characters else None}
    card_refs = []           # [(en, card, rank_frame, rank_label)]：同一角色可能同时在收藏区与 Top5 各有一张卡片
    card_badges = []
    section_labels = {"fav": None, "top": None}
    empty_add_widgets = {"hint": None, "button": None}

    # 今天日期：用于判断“今天生日”以及生成日期文案
    today = clock.today()
    today_key = f"{today.month:02d}-{today.day:02d}"

    def _days_text(days):
        """把剩余天数转换成当前语言的徽章文案，并标记是否为今天生日。

        参数:
            days: 距下一次生日的天数（整数，通常 >= 0）。
        返回:
            (显示文本, 是否为今天生日)：0 天使用 t("today") 且第二项为 True；1 天使用
            t("tomorrow")；其余显示 "<天数> <days_unit>"。第二项供卡片徽章判断是否使用暖色。
        """
        if days == 0:
            return t("today"), True
        if days == 1:
            return t("tomorrow"), False
        return f"{days} {t('days_unit')}", False

    def _refresh_detail():
        """按当前选中角色刷新详情区的名称、生日、倒计时和收藏按钮。

        无参数、无返回值。先调用 _refresh_favorite_button；若 selected["en"] 为 None，
        显示 t("no_data")、清空附加信息，并把倒计时置为 "--"。否则读取该角色的生日与显示名，
        写入详情标签；今天生日时直接显示 t("today") 并使用暖色；其余通过 remainDays 计算
        精确到秒的倒计时并显示。生日字段存在但对应设定日期无法计算时显示
        t("no_such_date")；生日为空且倒计时为 None 时显示 "--"。

        副作用:
            每次选中角色非空时都会读取生日 JSON，并更新多个 Tk Label 的文本和前景色。
        """
        # 根据当前选中的角色刷新详情区的名字、生日和秒级倒计时
        _refresh_favorite_button()
        en_name = selected["en"]
        if en_name is None:
            detail_name.config(text=t("no_data"))
            detail_meta.config(text="")
            detail_countdown.config(text="--", fg=theme.ACCENT)
            return

        birthday = fileOperations.read_selected_character_birthday(en_name)
        detail_name.config(text=names.get(en_name, en_name))
        detail_meta.config(text=f"{t('birthday')} {birthday} · {en_name}")

        if birthday == today_key:
            detail_countdown.config(text=t("today"), fg=theme.ACCENT_TODAY)
            return

        countdown = remainDays.get_selected_character_countdown(en_name)
        if countdown is None:
            # 生日写在那里、但现实中没有这一天（例如 8 月 32 日）：给个明确说法
            detail_countdown.config(
                text=t("no_such_date") if birthday else "--",
                fg=theme.SUBTEXT if birthday else theme.ACCENT,
            )
            return
        days, hours, minutes, seconds = countdown
        detail_countdown.config(
            text=f"{days}{t('days_unit')} {hours:02d}:{minutes:02d}:{seconds:02d}",
            fg=theme.ACCENT,
        )

    def _select(en_name):
        """切换当前选中的角色，并同步下拉框、所有卡片高亮和详情区。

        参数:
            en_name: 角色英文键名；可为 None（表示没有选中角色）。
        副作用:
            写入 selected["en"]；若该键名在当前 all_characters 中，将 Combobox 当前项同步到
            对应索引；遍历 card_refs（同一角色可能同时在收藏区与 Top5 各有一张卡片），命中的
            卡片边框、序号底色改为强调色，其余恢复默认色；最后调用 _refresh_detail 刷新
            详情内容和收藏按钮。无返回值。
        """
        # 切换选中角色：同步下拉框显示、高亮对应卡片，并刷新详情
        selected["en"] = en_name
        if en_name in all_characters:
            combobox.current(all_characters.index(en_name))
        for en, card, rank_frame, rank_label in card_refs:
            if en == en_name:
                card.config(highlightbackground=theme.ACCENT)
                rank_frame.config(bg=theme.ACCENT)
                rank_label.config(bg=theme.ACCENT, fg="white")
            else:
                card.config(highlightbackground=theme.CARD_BORDER)
                rank_frame.config(bg=theme.RANK_BG)
                rank_label.config(bg=theme.RANK_BG, fg=theme.RANK_FG)
        _refresh_detail()

    def _refresh_badges():
        """重新计算所有角色卡片的剩余天数徽章并刷新其文案与配色。

        无参数、无返回值。从 remainDays 取得全体角色剩余天数后，遍历 card_badges；跳过
        无法计算天数（None）的角色，其余调用 _days_text 更新文字，今天生日用
        ACCENT_TODAY 背景，其余用 ACCENT。不重建卡片，也不重新排序。

        副作用:
            读取角色生日数据，并更新卡片徽章 Label。
        """
        # 重新计算各卡片徽章的剩余天数，刷新文案与“今天生日”配色
        remaining = remainDays.get_all_characters_remaining_days()
        for badge, en_name in card_badges:
            days = remaining.get(en_name)
            if days is None:
                continue
            days_text, is_today = _days_text(days)
            badge.config(
                text=days_text,
                bg=theme.ACCENT_TODAY if is_today else theme.ACCENT,
            )

    def _refresh_clock():
        """刷新顶部显示的应用当前日期与时间（精确到秒）。

        无参数、无返回值。读取 clock.now()（开发者模式下为测试时间），按当前语言的
        date_format 更新 subtitle；若开发者模式开启，同时用 clock.format_now 更新底部
        控制条的 dev_time_label。滚轮位置不在此同步。

        副作用:
            更新顶部 subtitle 标签以及开启开发者模式时的底部测试时间标签。
        """
        # 顶部显示应用当前日期与时间，精确到秒（开发者模式下显示测试时间）
        now = clock.now()
        subtitle.config(text=t("date_format",
                               year=now.year, month=now.month, day=now.day,
                               hour=now.hour, minute=now.minute, second=now.second))
        if clock.is_dev_mode():
            dev_time_label.config(text=clock.format_now(now))

    def _tick():
        """每秒一次的定时刷新：更新倒计时/时钟，并在跨天时重排卡片。

        无参数、无返回值。先刷新选中角色详情与顶部时钟；再比较 clock.today() 与缓存的
        today，若日期变化则更新 today/today_key，调用 _build_cards 重建卡片、_apply_lang
        刷新文案，并在存在选中角色时用 _select 重新应用选中态。最后通过
        root.after(1000, _tick) 安排下一秒；开发者模式改变日期也复用 _dev_time_changed。

        副作用:
            更新界面；跨天时重新读取数据并销毁/重建卡片；持续注册定时回调。
        """
        # 每秒刷新一次倒计时与时钟；跨天时重新排序卡片并刷新日期相关文案
        nonlocal today, today_key
        _refresh_detail()
        _refresh_clock()
        new_today = clock.today()
        if new_today != today:
            today = new_today
            today_key = f"{today.month:02d}-{today.day:02d}"
            _build_cards()
            _apply_lang()
            if selected["en"] is not None:
                _select(selected["en"])
        root.after(1000, _tick)

    def _apply_lang():
        """按 translator.lang 刷新主窗口所有静态文案及徽章/详情。

        无参数、无返回值。更新窗口标题、顶部标题与时间、下拉提示、详情标题、底部角色统计、
        已创建的收藏区和 Top 区标题、空状态提示与添加按钮、日历与设置按钮、开发者控制条标题及
        各快捷按钮文字；最后调用 _refresh_badges 和 _refresh_detail。本函数不重建卡片，
        也不写 settings.json。

        副作用:
            使用当前语言文案更新主界面上的一系列 Tk 控件。
        """
        # 按当前语言刷新所有静态文案与徽章
        root.title(t("app_title"))
        title.config(text=t("app_title"))
        _refresh_clock()
        select_label.config(text=t("select_character"))
        detail_caption.config(text=t("until_next_birthday"))
        footer.config(text=t("total_count", n=len(all_characters), top=top_count))
        if section_labels["fav"] is not None:
            section_labels["fav"].config(
                text=t("favorites_title", n=len(favorite_characters)))
        if section_labels["top"] is not None:
            section_labels["top"].config(text=t("preview_title", top=top_count))
        if empty_add_widgets["hint"] is not None:
            empty_add_widgets["hint"].config(text=t("empty_add_hint"))
            empty_add_widgets["button"].config(text=f"＋ {t('add_character')}")
        settings_button.config(text=t("settings"))
        calendar_button.config(text=t("calendar_button"))
        # 开发者模式控制条上的文案
        dev_title_label.config(text=t("dev_title"))
        for key, button in dev_shift_buttons.items():
            button.config(text=t(key))
        _refresh_badges()
        _refresh_detail()

    def _set_lang(lang, parent=None):
        """切换界面语言、立即刷新主界面，并尝试持久化到 settings.json。

        参数:
            lang: 目标语言代码（zh / en / ja）。
            parent: 保存失败时系统消息框的父窗口；为 None 时使用主窗口 root。
        副作用:
            调用 translator.set_lang(lang) 重新加载语言资源，_apply_lang() 刷新主窗口；
            随后调用 settings.save_language(lang) 原子写入 settings.json。若写盘抛出 OSError，
            不撤销本次内存切换，而是弹出“操作失败”消息框，说明本次生效但退出后不会保留。
            无返回值。
        """
        # 在设置 → 语言设置里选定语言后，刷新整个界面，并把选择持久化到 data/settings.json
        # 实际保存位置是用户数据目录（Windows 默认 %APPDATA%\CharactersBirthday）下的 settings.json。
        translator.set_lang(lang)
        _apply_lang()
        try:
            settings.save_language(lang)
        except OSError as exc:
            # 写盘失败不阻止本次切换；提示用户本次生效但退出后不会保留
            messagebox.showerror(t("op_fail_title"),
                                 t("lang_save_failed", error=exc),
                                 parent=parent or root)

    def _refresh_favorite_button():
        """根据当前选中角色和 favorites 集合刷新详情卡的收藏按钮。

        无参数、无返回值。没有选中角色时把按钮设为禁用并显示可收藏文案、次要文字色；
        有选中角色时，按是否收藏显示「★ 已收藏」或「☆ 收藏」，已收藏使用今天生日的暖色，
        未收藏使用次要文字色，并确保按钮可用。

        副作用:
            更新 fav_button 的 text、fg 和 state。
        """
        # 刷新详情卡上的收藏按钮：☆ 收藏 / ★ 已收藏
        en = selected["en"]
        if en is None:
            fav_button.config(text=t("favorite_add"), fg=theme.SUBTEXT, state="disabled")
            return
        is_fav = en in favorites
        fav_button.config(text=t("favorite_added") if is_fav else t("favorite_add"),
                          fg=(theme.ACCENT_TODAY if is_fav else theme.SUBTEXT),
                          state="normal")

    def _set_favorite(en, favorite):
        """设置指定角色的收藏状态、写入 favorites.json 并同步主界面。

        参数:
            en: 角色英文键名；必须存在于当前 all_characters，否则不处理。
            favorite: True 表示加入收藏，False 表示取消收藏。
        返回:
            False：角色无效，或写盘出现 OSError（已回滚内存并弹错）时；
            True：目标状态与当前一致（不写盘），或实际修改并成功保存时。
        副作用:
            状态有变化时调用 fileOperations.write_favorites(favorites) 原子写入排序去重后的
            JSON；写失败会恢复原集合且不刷新界面，并通过消息框提示。保存成功后调用
            _build_cards 重建卡片、_apply_lang 刷新文案，并在仍有选中角色时 _select 保持
            高亮与详情同步；取消收藏后收藏分区可能消失，收藏按钮等由详情刷新更新。
        """
        # 收藏 / 取消收藏指定角色，写入本地文件并立即刷新主页；成功返回 True
        if en is None or en not in all_characters:
            return False
        previous = set(favorites)
        if favorite:
            favorites.add(en)
        else:
            favorites.discard(en)
        if favorites == previous:
            return True
        try:
            fileOperations.write_favorites(favorites)
        except OSError as exc:
            favorites.clear()
            favorites.update(previous)
            messagebox.showerror(t("op_fail_title"),
                                 t("err_save_failed", error=exc))
            return False
        _build_cards()
        _apply_lang()
        if selected["en"] is not None:
            _select(selected["en"])
        return True

    def _toggle_favorite():
        """切换当前选中角色的收藏状态。

        无参数、无返回值。selected["en"] 为 None 或不在 all_characters 中时直接忽略；
        否则以 en not in favorites 为目标状态调用 _set_favorite，由后者负责写盘、失败回滚、
        弹窗和界面刷新。

        副作用:
            可能写 favorites.json 并重建主界面卡片与详情。
        """
        # 详情卡收藏按钮：切换当前选中角色的收藏状态
        en = selected["en"]
        if en is None or en not in all_characters:
            return
        _set_favorite(en, en not in favorites)

    # ---------- 设置：添加 / 删除角色 ----------
    # ---- 设置窗口区域说明：同一 Toplevel 内用 view["name"] 做页面栈，承载角色增删改、
    # ---- 收藏管理、导入导出、语言、开发者模式、关于与恢复初始设置。 ----
    def _open_settings(start_view="menu"):
        """打开模态设置窗口，并在同一个 Toplevel 内切换各功能子页。

        参数:
            start_view: 初始页面，默认 "menu"；"add" 直接打开“添加角色”子页（主界面零角色
                引导按钮使用），"characters" 直接打开“角色设置”子页。
        实现:
            创建不可调整大小的 Toplevel（transient 于主窗口），顶部 heading 固定，下方
            content 由各页面函数 _clear 后整体重建；view["name"] 记录当前页供 Esc 分层返回。
            内部定义通用控件工厂、搜索选择器、恢复初始设置以及各 render_* 页面函数。
        副作用:
            创建 Toplevel 并读取角色/收藏数据供页面显示（用户操作时再由各回调写盘）；结束时
            调用 dialog.grab_set() 使设置窗口捕获输入，但不调用 wait_window 阻塞主事件循环；
            窗口销毁后抓取自动释放。无返回值。
        """
        # 设置窗口：先选功能（添加 / 删除），选中后再进入各自的子页；
        # start_view="add" 时（主页零角色引导按钮）直接打开「添加角色」子页
        dialog = tk.Toplevel(root)
        dialog.title(t("settings"))
        dialog.configure(bg=theme.BG)
        dialog.transient(root)
        dialog.resizable(False, False)
        dialog.minsize(300, 0)   # 设置菜单里的按钮按文字宽度会很窄，这里兜住最小宽度

        body = tk.Frame(dialog, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=18, pady=16)
        view = {"name": "menu"}

        # 固定在顶部的标题（「设置」/「设置 · 添加角色」…）；切换视图时只重建下面的内容区
        heading = tk.Label(body, text=t("settings"), bg=theme.BG, fg=theme.TEXT,
                           font=theme.FONT_TITLE, anchor="w")
        heading.pack(fill="x", pady=(0, 12))

        content = tk.Frame(body, bg=theme.BG)
        content.pack(fill="both", expand=True)

        def _clear():
            """销毁设置窗口 content 内的全部子控件，以便重建当前页面。

            无参数、无返回值。只清理 content 的子控件，不影响顶部 heading、窗口本身或
            各闭包持有的状态字典；各 render_* 页面切换前调用。
            """
            for child in content.winfo_children():
                child.destroy()

        def _center():
            """根据主窗口位置和设置窗口的请求尺寸重新居中设置窗口。

            无参数、无返回值。先 update_idletasks 让刚重建的控件完成尺寸计算，再以主窗口
            左上角加上“主窗口尺寸与设置窗请求尺寸之差的一半”计算坐标，最后用
            geometry("+x+y") 移动设置窗口；坐标下限钳制为 0，不修改窗口宽高。
            """
            dialog.update_idletasks()
            x = root.winfo_rootx() + (root.winfo_width() - dialog.winfo_reqwidth()) // 2
            y = root.winfo_rooty() + (root.winfo_height() - dialog.winfo_reqheight()) // 2
            dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")

        def _hint(text):
            """在设置窗口 content 中加入一行次要颜色、左对齐的说明标签。

            参数:
                text: 要显示的已翻译提示文本。
            副作用:
                直接创建并 pack  Label 到当前 content，无返回值。
            """
            tk.Label(content, text=text, bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_META, anchor="w").pack(fill="x", pady=(2, 0))

        def _field(label_text, hint_text=None):
            """创建“字段标题 + 单行输入框（+ 可选灰色提示行）”表单控件。

            参数:
                label_text: 输入框上方左对齐的字段标题。
                hint_text: 可选，输入框下方的灰色辅助说明；为 None 时不创建提示行。
            返回:
                新建的 tk.Entry 控件（已 pack 到当前 content），供调用方读取、清空或聚焦。
            """
            # 一个字段 = 标题 + 输入框（+ 灰色提示行）
            tk.Label(content, text=label_text, bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_SUB, anchor="w").pack(fill="x", pady=(10, 0))
            entry = tk.Entry(content, font=theme.FONT_SUB, bg=theme.CARD_BG,
                             fg=theme.TEXT, relief="flat", width=28,
                             highlightthickness=1,
                             highlightbackground=theme.CARD_BORDER,
                             highlightcolor=theme.ACCENT,
                             insertbackground=theme.TEXT)
            entry.pack(fill="x", ipady=5, pady=(3, 0))
            if hint_text:
                _hint(hint_text)
            return entry

        def _error_label():
            """在 content 中创建并返回一个红色、可换行的空错误提示 Label。

            无参数。初始文本为空，宽度按 wraplength=260 自动换行；各表单提交回调在
            校验或写盘失败时向其写入文案。控件已 pack 到当前 content。
            """
            label = tk.Label(content, text="", bg=theme.BG, fg=theme.ERROR,
                             font=theme.FONT_META, anchor="w", justify="left",
                             wraplength=260)
            label.pack(fill="x", pady=(4, 0))
            return label

        def _button_row():
            """在 content 中创建并返回一个横向按钮容器 Frame（已 pack）。

            无参数。容器底部留有间距，供调用方在左右侧 pack 返回/保存等按钮；无其他副作用。
            """
            row = tk.Frame(content, bg=theme.BG)
            row.pack(fill="x", pady=(14, 0))
            return row

        def _plain_button(parent, text, command):
            """创建浅色次要操作按钮（不自动布局）。

            参数:
                parent: 按钮所属的父容器。
                text: 按钮显示的已翻译文案。
                command: 点击时调用的无参回调。
            返回:
                tk.Button 对象，卡片底色、次要文字色、扁平细边框、手型光标；由调用方 pack。
            """
            return tk.Button(parent, text=text, command=command,
                             bg=theme.CARD_BG, fg=theme.SUBTEXT,
                             activebackground=theme.CARD_BORDER,
                             activeforeground=theme.TEXT,
                             relief="flat", bd=0, font=theme.FONT_SUB,
                             cursor="hand2", padx=16, pady=5,
                             highlightthickness=1,
                             highlightbackground=theme.CARD_BORDER)

        def _primary_button(parent, text, command, danger=False):
            """创建强调色主要操作按钮（不自动布局）。

            参数:
                parent: 按钮所属的父容器。
                text: 按钮显示的已翻译文案。
                command: 点击时调用的无参回调。
                danger: True 时使用 ERROR 红色背景（删除、取消收藏等危险操作），否则用
                    ACCENT 强调蓝。
            返回:
                tk.Button 对象，白色文字、扁平无边框、手型光标；由调用方 pack。
            """
            color = theme.ERROR if danger else theme.ACCENT
            return tk.Button(parent, text=text, command=command,
                             bg=color, fg="white",
                             activebackground=color, activeforeground="white",
                             relief="flat", bd=0, font=theme.FONT_SUB,
                             cursor="hand2", padx=16, pady=5)

        # ---------- 菜单项样式 ----------
        def _menu_button(text, command, danger=False, accent=False):
            """在设置窗口 content 中追加一个占满整行、左对齐的菜单按钮。

            参数:
                text: 按钮文案。
                command: 点击回调。
                danger: 为 True 时文字使用错误红色（恢复初始设置、删除等）；否则视 accent。
                accent: 为 True 时用强调色文字（语言页当前项），否则用正文色。
            副作用:
                创建并直接 pack  Button 到当前 content，底部留 8 像素间距；无返回值。
            """
            fg = theme.ERROR if danger else (theme.ACCENT if accent else theme.TEXT)
            tk.Button(content, text=text, command=command, anchor="w",
                      bg=theme.CARD_BG,
                      fg=fg,
                      activebackground=theme.CARD_BORDER,
                      activeforeground=fg,
                      relief="flat", bd=0, font=theme.FONT_SUB,
                      cursor="hand2", padx=14, pady=10,
                      highlightthickness=1,
                      highlightbackground=theme.CARD_BORDER).pack(
                          fill="x", pady=(0, 8))

        def _notify(success, message):
            """以设置窗口为父级显示统一的操作结果系统消息框。

            参数:
                success: True 使用 messagebox.showinfo（标题取 op_success_title）；
                    False 使用 messagebox.showerror（标题取 op_fail_title）。
                message: 已翻译、可含具体错误/数量/路径的提示正文。
            副作用:
                弹出阻塞式消息框，直到用户确认；无返回值。
            """
            # 角色数据操作结束后的统一弹窗：无论成功还是失败都提示
            title = t("op_success_title") if success else t("op_fail_title")
            if success:
                messagebox.showinfo(title, message, parent=dialog)
            else:
                messagebox.showerror(title, message, parent=dialog)

        # ---------- 搜索式角色选择器（设置内选择角色用） ----------
        def _character_search_picker(candidates, initial_key, on_choose=None):
            """在 content 当前位置创建搜索式角色选择器，并返回状态访问函数。

            参数:
                candidates: 候选角色英文键名序列；初始填入内部候选池，之后可由 refresh 更换。
                initial_key: 初始优先选中的键名；不在候选池中时回退到池中第一项（空池为 None）。
                on_choose: 可选回调；用户点击列表结果或按回车选定角色后，以键名调用。
            行为:
                搜索框通过 StringVar trace 实时筛选（_search_characters 同时匹配显示名和键名，
                保留候选顺序），有输入时显示最多 5 行可滚动结果；点击结果或按回车选第一条会
                更新“已选择”标签、清空搜索框并通知 on_choose；空查询隐藏结果区，无匹配显示
                提示。refresh 供候选集合变化（删除、改名等）后重建状态。
            返回:
                (get_selected, refresh) 二元组：
                - get_selected()：返回当前已选键名（可能为 None）；
                - refresh(keys, select_key=None)：替换候选池。select_key 有效时选中它，否则
                  保留仍有效的原选择，再否则选新池首项/None；同时清空搜索并隐藏结果区，
                  返回刷新后的已选键名。
            副作用:
                创建搜索输入框、结果 Listbox、滚动条、“没有找到”标签和已选提示标签，并把
                它们挂到当前 content；闭包状态保存在 pool/chosen/matches 字典中。
            """
            pool = {"keys": list(candidates)}
            chosen = {"key": None}
            matches = {"keys": []}

            search_var = tk.StringVar()
            search_entry = tk.Entry(
                content, textvariable=search_var, font=theme.FONT_SUB,
                bg=theme.CARD_BG, fg=theme.TEXT, relief="flat", width=28,
                highlightthickness=1, highlightbackground=theme.CARD_BORDER,
                highlightcolor=theme.ACCENT, insertbackground=theme.TEXT,
            )
            search_entry.pack(fill="x", ipady=5, pady=(4, 0))

            results_frame = tk.Frame(content, bg=theme.BG)
            result_list = tk.Frame(results_frame, bg=theme.BG)
            result_listbox = tk.Listbox(
                result_list, height=4, font=theme.FONT_SUB, bg=theme.CARD_BG,
                fg=theme.TEXT, selectbackground=theme.RANK_BG,
                selectforeground=theme.TEXT, relief="flat", highlightthickness=1,
                highlightbackground=theme.CARD_BORDER, activestyle="none",
                exportselection=False,
            )
            result_scroll = tk.Scrollbar(result_list, orient="vertical",
                                         command=result_listbox.yview)
            result_listbox.configure(yscrollcommand=result_scroll.set)
            result_scroll.pack(side="right", fill="y")
            result_listbox.pack(side="left", fill="both", expand=True)
            no_match_label = tk.Label(results_frame, text=t("search_no_match"),
                                      bg=theme.BG, fg=theme.SUBTEXT,
                                      font=theme.FONT_META, anchor="w")

            selected_label = tk.Label(content, bg=theme.BG, fg=theme.ACCENT,
                                      font=theme.FONT_META, anchor="w",
                                      justify="left", wraplength=260)
            selected_label.pack(fill="x", pady=(4, 0))

            def _selected_text(en):
                """生成“当前已选角色”的提示文本。

                参数:
                    en: 已选角色英文键名；None 表示尚未选择。
                返回:
                    en 为 None 时返回 t("search_not_selected")；否则返回格式化后的
                    t("search_selected")，同时包含显示名（缺失回退键名）与键名。
                """
                if en is None:
                    return t("search_not_selected")
                return t("search_selected", name=names.get(en, en), key=en)

            def _choose(en):
                """确认搜索选择器中的角色作为当前选择并通知外部。

                参数:
                    en: 要选中的角色英文键名。
                副作用:
                    写入 chosen["key"]，刷新“已选择”标签，清空搜索框；若构造选择器时提供
                    on_choose，则立即以 en 调用它（编辑页据此回填输入框）。无返回值。
                """
                chosen["key"] = en
                selected_label.config(text=_selected_text(en))
                search_var.set("")
                if on_choose is not None:
                    on_choose(en)

            def _on_listbox_select(_event=None):
                """处理结果 Listbox 的 <<ListboxSelect>> 选择事件。

                参数:
                    _event: Tk 事件对象，可省略；函数不使用事件内容。
                副作用:
                    读取 curselection() 的首个索引；索引在 matches["keys"] 范围内时调用
                    _choose 选中对应角色，否则忽略。无返回值。
                """
                picked = result_listbox.curselection()
                if picked:
                    idx = picked[0]
                    if 0 <= idx < len(matches["keys"]):
                        _choose(matches["keys"][idx])

            result_listbox.bind("<<ListboxSelect>>", _on_listbox_select)

            def _update_results(*_args):
                """响应搜索文本变化，重新计算并绘制匹配结果列表。

                参数:
                    *_args: StringVar.trace_add 回调传入的参数，函数不直接使用。
                副作用:
                    查询为空时清空 matches 并隐藏整个结果区；否则调用 _search_characters
                    筛选 pool["keys"]，更新 matches，清空并重建 result_listbox（每行显示
                    “显示名 · 键名”）；有结果时隐藏“无匹配”标签、显示列表并把高度设为
                    最多 5 行；无结果时隐藏列表并显示“无匹配”标签。结果区始终在搜索框之后
                    重新 pack。无返回值。
                """
                query = search_var.get().strip()
                if not query:
                    matches["keys"] = []
                    results_frame.pack_forget()
                    return
                found = _search_characters(query, pool["keys"], names)
                matches["keys"] = found
                result_listbox.delete(0, "end")
                if found:
                    no_match_label.pack_forget()
                    for en in found:
                        result_listbox.insert("end", f"{names.get(en, en)} · {en}")
                    result_listbox.config(height=min(len(found), 5))
                    result_listbox.selection_clear(0, "end")
                    result_list.pack(fill="x")
                else:
                    result_list.pack_forget()
                    no_match_label.pack(fill="x")
                results_frame.pack(fill="x", pady=(4, 0), after=search_entry)

            search_var.trace_add("write", _update_results)

            def _on_search_return(_event=None):
                """处理搜索框回车事件：有匹配时选取第一条结果。

                参数:
                    _event: Tk 键盘事件对象，可省略。
                返回:
                    固定返回 "break"，阻止 Entry 默认回车处理继续传播；无匹配时不选择。
                """
                if matches["keys"]:
                    _choose(matches["keys"][0])
                return "break"

            search_entry.bind("<Return>", _on_search_return)

            def _refresh(keys, select_key=None):
                """更换搜索选择器的候选池，并重置搜索框与结果区状态。

                参数:
                    keys: 新的候选角色英文键名序列。
                    select_key: 可选，优先选中的键名；不在新池中时保留仍在池中的旧选择。
                副作用:
                    更新 pool["keys"]；按 select_key -> 原 chosen -> 新池首项/None 的优先级
                    更新 chosen["key"]，刷新“已选择”标签，清空 matches 和搜索框，隐藏结果区。
                返回:
                    刷新后实际选中的键名（可能为 None）。
                """
                pool["keys"] = list(keys)
                if select_key in pool["keys"]:
                    chosen["key"] = select_key
                elif chosen["key"] in pool["keys"]:
                    pass
                else:
                    chosen["key"] = pool["keys"][0] if pool["keys"] else None
                selected_label.config(text=_selected_text(chosen["key"]))
                matches["keys"] = []
                search_var.set("")
                results_frame.pack_forget()
                return chosen["key"]

            _refresh(candidates, initial_key)
            # 返回只读当前选择的访问器；lambda 不修改状态，供页面在点击保存/删除时查询。
            return (lambda: chosen["key"]), _refresh

        # ---------- 搜索式角色多选器（删除角色页使用） ----------
        def _character_multi_picker(candidates, initial_keys=None, on_change=None):
            """在 content 当前位置创建带搜索的多选列表，用于批量删除角色。

            参数:
                candidates: 候选角色键名序列；内部复制为候选池，后续可由 refresh 替换。
                initial_keys: 初始已选键名序列（默认空，不自动选中，避免误删）；不在候选池
                    中的键会被忽略。
                on_change: 可选无参回调；用户点击列表项、全选或清空导致选择集合变化后调用。

            界面与交互:
                搜索框实时按显示名或键名筛选（复用 _search_characters 的规范化匹配；
                空查询列出全部候选）；下方 Listbox 使用 selectmode="multiple"，点击条目
                即可勾选/取消，支持 Ctrl/Shift 多选；搜索过滤时已选集合保持不变，重新列出
                时自动恢复高亮。摘要标签显示已选数量与名称预览；下方提供「全选」和「清空选择」
                按钮（全选只作用于当前筛选结果，清空则清空全部已选）。

            返回:
                (get_selected, refresh, select_all, clear_selection) 四元组：
                - get_selected()：按候选池顺序返回当前已选键名列表（可能为空列表）；
                - refresh(keys, select_keys=None)：替换候选池并清空搜索；select_keys 不为
                  None 时用它重置已选集合，否则仅保留仍存在于新池中的已选项；返回刷新后的
                  已选列表；
                - select_all()：选中当前 matches（搜索过滤后的可见结果）；
                - clear_selection()：清空全部已选角色。

            副作用:
                创建搜索框、结果 Listbox/滚动条、无匹配提示、摘要标签和选择操作按钮并 pack
                到当前 content；闭包内 pool/chosen/matches/rendering 保存候选、已选、当前可见
                键与重绘保护标志。refresh 不主动调用外部回调，其余改变选择的入口调用 on_change。
            """
            pool = {"keys": list(candidates)}
            chosen = {"keys": {key for key in (initial_keys or []) if key in pool["keys"]}}
            matches = {"keys": list(pool["keys"])}
            # 程序化 selection_set 时会先置 True，避免把临时重绘状态误当成用户操作。
            rendering = {"active": False}

            search_var = tk.StringVar()
            search_entry = tk.Entry(
                content, textvariable=search_var, font=theme.FONT_SUB,
                bg=theme.CARD_BG, fg=theme.TEXT, relief="flat", width=28,
                highlightthickness=1, highlightbackground=theme.CARD_BORDER,
                highlightcolor=theme.ACCENT, insertbackground=theme.TEXT,
            )
            search_entry.pack(fill="x", ipady=5, pady=(4, 0))

            # 可多选列表：始终显示当前筛选结果（空查询即全部候选），高度最多约 6 行。
            result_frame = tk.Frame(content, bg=theme.BG)
            result_listbox = tk.Listbox(
                result_frame, selectmode="multiple", height=6,
                font=theme.FONT_SUB, bg=theme.CARD_BG, fg=theme.TEXT,
                selectbackground=theme.RANK_BG, selectforeground=theme.TEXT,
                relief="flat", highlightthickness=1,
                highlightbackground=theme.CARD_BORDER, activestyle="none",
                exportselection=False,
            )
            result_scroll = tk.Scrollbar(result_frame, orient="vertical",
                                         command=result_listbox.yview)
            result_listbox.configure(yscrollcommand=result_scroll.set)
            result_scroll.pack(side="right", fill="y")
            result_listbox.pack(side="left", fill="both", expand=True)
            no_match_label = tk.Label(content, text=t("search_no_match"),
                                      bg=theme.BG, fg=theme.SUBTEXT,
                                      font=theme.FONT_META, anchor="w")

            summary_label = tk.Label(content, bg=theme.BG, fg=theme.ACCENT,
                                     font=theme.FONT_META, anchor="w",
                                     justify="left", wraplength=260)
            summary_label.pack(fill="x", pady=(4, 0))
            selection_actions = tk.Frame(content, bg=theme.BG)
            selection_actions.pack(fill="x", pady=(4, 0))

            def _selected_keys():
                """按候选池当前顺序返回已选角色键名列表（只读，不排序）。"""
                return [en for en in pool["keys"] if en in chosen["keys"]]

            def _update_summary():
                """刷新已选摘要：空集合显示未选择提示，否则显示数量与名称预览。"""
                keys = _selected_keys()
                if not keys:
                    summary_label.config(text=t("delete_selected_none"))
                    return
                summary_label.config(text=t(
                    "delete_selected_count", n=len(keys),
                    names=_preview_names(keys, names)))

            def _render_list():
                """用 matches["keys"] 重建 Listbox 文本并恢复已选高亮。

                重建期间置 rendering 标志抑制虚拟选择事件；结果为空时隐藏列表并仅在
                有候选且搜索词非空时显示“没有找到匹配的角色”。无返回值。
                """
                rendering["active"] = True
                try:
                    result_listbox.delete(0, "end")
                    found = matches["keys"]
                    for en in found:
                        result_listbox.insert("end", f"{names.get(en, en)} · {en}")
                    for idx, en in enumerate(found):
                        if en in chosen["keys"]:
                            result_listbox.selection_set(idx)
                    result_listbox.config(height=min(max(len(found), 2), 6))
                finally:
                    rendering["active"] = False
                if not found:
                    result_frame.pack_forget()
                    if pool["keys"] and search_var.get().strip():
                        no_match_label.pack(fill="x", pady=(4, 0))
                    else:
                        no_match_label.pack_forget()
                else:
                    no_match_label.pack_forget()
                    result_frame.pack(fill="x", pady=(4, 0))

            def _notify():
                """选择集合变化后通知页面（例如清除旧的校验错误）。"""
                if on_change is not None:
                    on_change()

            def _on_listbox_select(_event=None):
                """把 Listbox 当前可见结果的选中状态同步进 chosen 集合。

                参数:
                    _event: Tk <<ListboxSelect>> 事件对象，可省略且不使用。
                行为:
                    rendering 为真时直接返回（正在程序化重绘）；否则先移除 matches 中
                    所有键，再根据 curselection 的索引把选中项加回，保留被搜索隐藏的
                    已选项，然后刷新摘要并通知页面。无返回值。
                """
                if rendering["active"]:
                    return
                current = set()
                for idx in result_listbox.curselection():
                    idx = int(idx)
                    if 0 <= idx < len(matches["keys"]):
                        current.add(matches["keys"][idx])
                chosen["keys"] -= set(matches["keys"])
                chosen["keys"] |= current
                _update_summary()
                _notify()

            result_listbox.bind("<<ListboxSelect>>", _on_listbox_select)

            def _update_results(*_args):
                """响应搜索框变化：空查询显示全部候选，否则按查询词过滤并重绘列表。"""
                query = search_var.get().strip()
                matches["keys"] = (_search_characters(query, pool["keys"], names)
                                   if query else list(pool["keys"]))
                _render_list()

            search_var.trace_add("write", _update_results)

            def _select_all():
                """选中当前 matches（当前搜索过滤后的可见结果），刷新摘要并通知页面。"""
                chosen["keys"].update(matches["keys"])
                _render_list()
                _update_summary()
                _notify()

            def _clear_selection():
                """清空全部已选角色（包括被当前搜索隐藏的项），刷新摘要并通知页面。"""
                chosen["keys"].clear()
                _render_list()
                _update_summary()
                _notify()

            def _refresh(keys, select_keys=None):
                """替换候选池、校正已选集合、清空搜索并重建列表。

                参数:
                    keys: 新候选键名序列（会被复制成新列表）。
                    select_keys: 为 None 时保留仍在新池中的旧已选项；否则用其中有效键
                        重置已选集合（传空列表即清空选择）。
                返回:
                    刷新后按新池顺序排列的已选键名列表。副作用同模块说明，不调用 on_change。
                """
                pool["keys"] = list(keys)
                valid_pool = set(pool["keys"])
                if select_keys is not None:
                    chosen["keys"] = {k for k in select_keys if k in valid_pool}
                else:
                    chosen["keys"] &= valid_pool
                search_var.set("")
                matches["keys"] = list(pool["keys"])
                _render_list()
                _update_summary()
                return _selected_keys()

            _plain_button(selection_actions, t("select_all"), _select_all).pack(side="left")
            _plain_button(selection_actions, t("clear_selection"),
                          _clear_selection).pack(side="left", padx=(8, 0))
            _refresh(candidates, initial_keys)
            # getter 每次从闭包读取最新已选集合，调用方拿到的是函数而不是值快照。
            return _selected_keys, _refresh, _select_all, _clear_selection

        # ---------- 恢复初始设置：默认角色 + 空收藏；保留当前语言，关闭开发者模式 ----------
        def _confirm_reset_settings():
            """询问并执行“恢复初始设置”，将角色与收藏还原到内置默认状态。

            无参数、无返回值。先弹出父级为 dialog 的警告确认框（默认按钮为“否”，取消即
            返回）；确认后调用 fileOperations.reset_to_defaults() 覆写默认角色 JSON 并清空
            收藏（不会修改 settings.json，因此保留语言）。若写盘抛出 OSError，通过 _notify
            提示 reset_failed 后返回，不修改界面内存状态。成功后清空内存 favorites、
            clock.disable_dev_mode() 关闭开发者模式，调用 _dev_time_changed 恢复真实日期并
            隐藏测试时间控制条，再 _reload_characters() 重读角色/收藏、重建卡片并选中最近
            生日的角色，最后提示 reset_success。该操作不可撤销。

            副作用:
                可能写入角色与收藏 JSON、修改开发者时钟状态、重建主界面和开发者控制条。
            """
            if not messagebox.askyesno(t("reset_settings"), t("reset_confirm"),
                                       parent=dialog, icon="warning",
                                       default="no"):
                return
            try:
                fileOperations.reset_to_defaults()
            except OSError as exc:
                _notify(False, t("reset_failed", error=exc))
                return
            favorites.clear()
            clock.disable_dev_mode()
            _dev_time_changed()    # 回到真实今天并隐藏底部测试时间控制条
            _reload_characters()   # 重读默认角色与空收藏、重建卡片并选中最近生日的角色
            _notify(True, t("reset_success"))

        # ---------- 设置菜单：角色设置 / 语言设置 / 关于 ----------
        def _render_menu():
            """渲染设置窗口首页菜单，并绑定各功能子页与恢复/关闭操作。

            无参数、无返回值。将 view["name"] 设为 "menu"，清空 content，恢复 dialog 标题与
            heading 为“设置”，依次创建角色设置、语言设置、开发者模式、关于、危险色的恢复
            初始设置菜单按钮，并在按钮行右侧放置“关闭”按钮（销毁 dialog）；最后调用
            _center 居中窗口。
            """
            view["name"] = "menu"
            _clear()
            dialog.title(t("settings"))
            heading.config(text=t("settings"))
            _menu_button(t("character_settings"), _render_character_settings)
            _menu_button(t("language_settings"), _render_language)
            _menu_button(t("developer_mode"), _render_developer)
            _menu_button(t("about"), _render_about)
            _menu_button(t("reset_settings"), _confirm_reset_settings, danger=True)
            _plain_button(_button_row(), t("btn_close"), dialog.destroy).pack(side="right")
            _center()

        # ---------- 角色设置：添加 / 删除角色 ----------
        def _render_character_settings():
            """渲染“角色设置”子页，提供角色增删改、收藏管理与数据导入导出入口。

            无参数、无返回值。将 view["name"] 设为 "characters"，清空 content 并设置带子页名
            的 dialog 标题和 heading；依次加入添加角色、修改角色信息、收藏角色管理、导出/导入
            角色数据、危险色的删除角色按钮，以及返回设置菜单的按钮；最后居中窗口。
            """
            view["name"] = "characters"
            _clear()
            dialog.title(f"{t('settings')} · {t('character_settings')}")
            heading.config(text=f"{t('settings')} · {t('character_settings')}")
            _menu_button(f"＋ {t('add_character')}", _render_add)
            _menu_button(t("edit_character"), _render_edit)
            _menu_button(t("favorite_manage"), _render_favorites)
            _menu_button(t("transfer_data"), _render_transfer)
            _menu_button(f"－ {t('delete_character')}", _render_delete, danger=True)
            _plain_button(_button_row(), t("btn_back"), _render_menu).pack(side="right")
            _center()

        # ---------- 收藏角色管理：查看 / 取消收藏 / 添加收藏 ----------
        def _render_favorites():
            """渲染收藏角色管理页：管理已有收藏并搜索添加新的收藏角色。

            无参数、无返回值。将 view["name"] 设为 "favorites" 并重建内容区；通过
            _favorite_characters(favorites) 获取按剩余天数排序的收藏项（最多 7 行可滚动，
            默认选中第一项），无收藏时显示提示；下方为未收藏角色提供搜索选择器，选定后
            加入收藏。收藏增删成功后通过 _set_favorite 同步主界面并重新调用本函数刷新页面。
            最后居中窗口。内部按条件定义 _remove_selected 与 _add_selected 两个按钮回调。
            """
            view["name"] = "favorites"
            _clear()
            dialog.title(f"{t('settings')} · {t('favorite_manage')}")
            heading.config(text=f"{t('settings')} · {t('favorite_manage')}")
            fav_items = _favorite_characters(favorites)
            fav_keys = [en for en, _ in fav_items]

            _hint(t("favorite_manage_hint"))
            tk.Label(content, text=t("favorite_list_label", n=len(fav_items)),
                     bg=theme.BG, fg=theme.TEXT, font=theme.FONT_SUB,
                     anchor="w").pack(fill="x", pady=(12, 0))

            fav_error = tk.Label(content, text="", bg=theme.BG, fg=theme.ERROR,
                                 font=theme.FONT_META, anchor="w")
            if fav_items:
                list_frame = tk.Frame(content, bg=theme.BG)
                list_frame.pack(fill="x", pady=(4, 0))
                listbox = tk.Listbox(
                    list_frame, height=min(len(fav_items), 7),
                    font=theme.FONT_SUB, bg=theme.CARD_BG, fg=theme.TEXT,
                    selectbackground=theme.RANK_BG, selectforeground=theme.TEXT,
                    relief="flat", highlightthickness=1,
                    highlightbackground=theme.CARD_BORDER,
                    activestyle="none", exportselection=False,
                )
                scrollbar = tk.Scrollbar(list_frame, orient="vertical",
                                         command=listbox.yview)
                listbox.configure(yscrollcommand=scrollbar.set)
                scrollbar.pack(side="right", fill="y")
                listbox.pack(side="left", fill="both", expand=True)
                for en, days in fav_items:
                    birthday = fileOperations.read_selected_character_birthday(en)
                    listbox.insert(
                        "end",
                        f"★ {names.get(en, en)} · {birthday} · {_days_text(days)[0]}",
                    )
                listbox.selection_set(0)   # 默认选中第一位，方便直接取消

                fav_error.pack(fill="x", pady=(4, 0))

                def _remove_selected():
                    """取消收藏列表中当前选中的角色并刷新收藏管理页。

                    无参数、无返回值。读取 listbox.curselection()；为空时在 fav_error 显示
                    t("favorite_select_first") 后返回。否则从与列表同序的 fav_keys 取键名，
                    `_set_favorite(en, False)` 保存并重建主界面；返回 True 时再调用
                    `_render_favorites()` 刷新本页列表和按钮，写盘失败已由 _set_favorite 提示。
                    """
                    picked = listbox.curselection()
                    if not picked:
                        fav_error.config(text=t("favorite_select_first"))
                        return
                    en = fav_keys[picked[0]]
                    if _set_favorite(en, False):
                        _render_favorites()

                remove_row = _button_row()
                _primary_button(remove_row, t("favorite_remove"),
                                _remove_selected, danger=True).pack(side="right")
            else:
                _hint(t("favorite_none"))

            tk.Label(content, text=t("favorite_add_section"),
                     bg=theme.BG, fg=theme.TEXT, font=theme.FONT_SUB,
                     anchor="w").pack(fill="x", pady=(14, 0))
            non_favorites = [en for en in all_characters if en not in favorites]
            if non_favorites:
                _hint(t("favorite_pick"))
                get_add_selected, _refresh_add_search = _character_search_picker(
                    non_favorites, non_favorites[0])

                def _add_selected():
                    """将搜索选择器当前选定的非收藏角色加入收藏并刷新页面。

                    无参数、无返回值。通过 get_add_selected() 取得键名；为 None 或不在创建
                    本页时的 non_favorites 列表内则直接返回。否则调用
                    `_set_favorite(en, True)` 写盘并重建主界面；成功时重新渲染收藏管理页。
                    """
                    en = get_add_selected()
                    if en is None or en not in non_favorites:
                        return
                    if _set_favorite(en, True):
                        _render_favorites()

                add_row = tk.Frame(content, bg=theme.BG)
                add_row.pack(fill="x", pady=(8, 0))
                _primary_button(add_row, t("favorite_add"),
                                _add_selected).pack(side="right")
            else:
                _hint(t("favorite_all_added") if all_characters else t("no_data"))

            _plain_button(_button_row(), t("btn_back"),
                          _render_character_settings).pack(side="right")
            _center()

        # ---------- 导出 / 导入角色数据（JSON 文件） ----------
        def _render_transfer():
            """渲染角色数据导出/导入页，并绑定文件选择与合并写盘流程。

            无参数、无返回值。将 view["name"] 设为 "transfer"，清空 content 并用
            characterTransfer.summarize() 取得（总数、默认角色数、自定义角色数）后显示统计
            或零角色警示；创建默认不勾选的“同时导出默认角色”复选框、导出按钮和导入按钮，
            分别绑定 _do_export 与 _do_import；说明导出范围和导入覆盖规则，并提供返回角色
            设置页的按钮。最后居中窗口。
            """
            view["name"] = "transfer"
            _clear()
            dialog.title(f"{t('settings')} · {t('transfer_data')}")
            heading.config(text=f"{t('settings')} · {t('transfer_data')}")
            total, defaults_count, added_count = characterTransfer.summarize()

            def _wrap_label(text, fg=theme.SUBTEXT, font=theme.FONT_META):
                """在导出/导入页 content 中追加一条左对齐、限宽换行的说明标签。

                参数:
                    text: 要显示的文字。
                    fg: 文字颜色，默认次要文字色。
                    font: Tk 字体元组，默认 FONT_META。
                副作用:
                    直接创建并 pack Label，无返回值。
                """
                tk.Label(content, text=text, bg=theme.BG, fg=fg, font=font,
                         anchor="w", justify="left", wraplength=260).pack(
                             fill="x", pady=(3, 0))

            if total == 0:
                _wrap_label(t("transfer_empty_hint"), fg=theme.ERROR,
                            font=theme.FONT_SUB)
            else:
                _wrap_label(t("transfer_current", total=total,
                              defaults=defaults_count, added=added_count),
                            fg=theme.TEXT, font=theme.FONT_SUB)

            # ---- 导出 ----
            tk.Label(content, text=t("export_section"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w").pack(fill="x", pady=(14, 0))
            include_defaults = tk.BooleanVar(value=False)
            tk.Checkbutton(
                content, text=t("export_include_defaults"),
                variable=include_defaults, bg=theme.BG, fg=theme.TEXT,
                activebackground=theme.BG, activeforeground=theme.TEXT,
                selectcolor=theme.CARD_BG, highlightthickness=0, bd=0,
                font=theme.FONT_SUB, anchor="w", cursor="hand2",
            ).pack(fill="x", pady=(6, 0))
            _wrap_label(t("export_scope_hint"))

            def _do_export():
                """把角色数据按格式 1 导出为用户选择的 UTF-8 JSON 文件。

                无参数、无返回值。若当前没有任何角色，提示 export_empty 并返回；读取
                include_defaults 复选值，调用 characterTransfer.build_document(include) 构造
                文档；若 document["characters"] 为空（未勾选默认且没有自定义角色）则提示
                export_no_added，不弹保存框。使用真实系统时间 datetime.now() 生成默认文件名
                CharactersBirthday_YYYYMMDD_HHMMSS.json，弹出 asksaveasfilename；用户取消
                直接返回。使用 encoding="utf-8"、newline="\\n" 写入 dumps_document 的 JSON；
                OSError 提示 export_failed，成功提示导出角色数与保存路径。只写用户选择的外部
                文件，不修改应用用户数据。

                副作用:
                    可能弹出保存与结果消息框，并向用户选择的外部文件写入 JSON。
                """
                if not fileOperations.read_all_characters_birthday():
                    _notify(False, t("export_empty"))
                    return
                include = bool(include_defaults.get())
                document = characterTransfer.build_document(include)
                if not document["characters"]:
                    _notify(False, t("export_no_added"))
                    return
                default_name = f"CharactersBirthday_{datetime.now():%Y%m%d_%H%M%S}.json"
                path = filedialog.asksaveasfilename(
                    parent=dialog, title=t("export_dialog_title"),
                    defaultextension=".json", initialfile=default_name,
                    filetypes=[(t("json_filetype"), "*.json"),
                               (t("all_files"), "*.*")],
                )
                if not path:
                    return
                try:
                    with open(path, "w", encoding="utf-8", newline="\n") as file:
                        file.write(characterTransfer.dumps_document(document))
                except OSError as exc:
                    _notify(False, t("export_failed", error=exc))
                    return
                _notify(True, t("export_success", n=len(document["characters"]),
                                path=path))

            export_row = tk.Frame(content, bg=theme.BG)
            export_row.pack(fill="x", pady=(10, 0))
            _primary_button(export_row, t("export_button"),
                            _do_export).pack(side="right")

            # ---- 导入 ----
            tk.Label(content, text=t("import_section"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w").pack(fill="x", pady=(18, 0))
            _wrap_label(t("import_hint"))

            def _do_import():
                """从用户选择的 JSON 文件校验并合并导入角色数据。

                无参数、无返回值。askopenfilename 打开文件对话框取消时直接返回；以二进制
                读取文件，失败提示 import_read_failed。用 utf-8-sig 解码并 json.loads，捕获
                UnicodeDecodeError/ValueError 后提示 import_invalid_json。随后调用
                characterTransfer.parse_document 严格校验（应用标记、格式版本 1、全部条目
                合法且键不重复），CharacterTransferError 的 code=="empty" 提示 import_empty_file，
                其余提示 import_invalid_format。通过后显示确认框；调用 apply_import 按角色键名合并
                （同名覆盖名称与生日，其余角色/收藏保持不变，后端写失败会尽力回滚并抛 OSError）。
                成功后以 entries[0]["key"] 调用 _reload_characters 让主界面选中首个导入角色，
                重建本页刷新统计，并提示新增与更新数量。

                副作用:
                    读取外部文件、可能修改角色 JSON、重建主界面和当前页、弹出多个消息框。
                """
                path = filedialog.askopenfilename(
                    parent=dialog, title=t("import_dialog_title"),
                    filetypes=[(t("json_filetype"), "*.json"),
                               (t("all_files"), "*.*")],
                )
                if not path:
                    return
                try:
                    with open(path, "rb") as file:
                        raw = file.read()
                except OSError as exc:
                    _notify(False, t("import_read_failed", error=exc))
                    return
                try:
                    data = json.loads(raw.decode("utf-8-sig"))
                except (UnicodeDecodeError, ValueError):
                    _notify(False, t("import_invalid_json"))
                    return
                try:
                    entries = characterTransfer.parse_document(data)
                except characterTransfer.CharacterTransferError as exc:
                    _notify(False, t("import_empty_file") if exc.code == "empty"
                            else t("import_invalid_format"))
                    return
                if not messagebox.askyesno(
                        t("import_button"),
                        t("import_confirm", n=len(entries)),
                        parent=dialog, icon="question"):
                    return
                try:
                    added, updated = characterTransfer.apply_import(entries)
                except OSError as exc:
                    _notify(False, t("import_failed", error=exc))
                    return
                _reload_characters(entries[0]["key"])
                _render_transfer()
                _notify(True, t("import_success", added=added, updated=updated))

            import_row = tk.Frame(content, bg=theme.BG)
            import_row.pack(fill="x", pady=(10, 0))
            _primary_button(import_row, t("import_button"),
                            _do_import).pack(side="right")

            _plain_button(_button_row(), t("btn_back"),
                          _render_character_settings).pack(side="right")
            _center()

        # ---------- 语言设置：直接选择语言 ----------
        def _render_language():
            """渲染语言设置页：按固定顺序显示三种语言并标记当前语言。

            无参数、无返回值。将 view["name"] 设为 "language" 并清空 content；遍历
            LANG_ORDER（zh、en、ja），当前 translator.lang 对应按钮前加“✓ ”并使用强调色，
            其余前留空白；每个按钮的 lambda 通过默认参数 c=code 固定当前循环值，避免晚绑定。
            返回按钮回设置菜单，最后居中窗口。
            """
            view["name"] = "language"
            _clear()
            dialog.title(f"{t('settings')} · {t('language_settings')}")
            heading.config(text=f"{t('settings')} · {t('language_settings')}")
            for code in LANG_ORDER:
                is_current = code == translator.lang
                # 回调参数 c 用默认参数绑定当轮 code，点击时切换并重建语言页。
                _menu_button(("✓ " if is_current else "   ") + LANG_NAMES[code],
                             lambda c=code: _choose_lang(c), accent=is_current)
            _plain_button(_button_row(), t("btn_back"), _render_menu).pack(side="right")
            _center()

        def _choose_lang(code):
            """选择界面语言并刷新语言设置页。

            参数:
                code: 目标语言代码（zh / en / ja）。
            副作用:
                以当前设置窗口为父级调用 _set_lang(code)：切换内存语言、刷新主界面并尝试
                原子保存 settings.json（保存失败会在此前弹错，但保留本次切换）；随后重新调用
                _render_language 更新勾选标记。无返回值。
            """
            _set_lang(code, parent=dialog)
            _render_language()

        # ---------- 开发者模式 ----------
        def _render_developer():
            """渲染开发者模式页，显示状态/当前测试时间并提供开关与返回按钮。

            无参数、无返回值。将 view["name"] 设为 "developer" 并清空 content，显示功能说明；
            通过 clock.is_dev_mode() 决定状态文案与配色，并在已开启时显示
            clock.format_now() 的当前测试时间；主按钮绑定 _toggle_dev（文案按状态在
            开启/关闭间切换），返回按钮回设置菜单，最后居中窗口。
            """
            view["name"] = "developer"
            _clear()
            dialog.title(f"{t('settings')} · {t('developer_mode')}")
            heading.config(text=f"{t('settings')} · {t('developer_mode')}")

            tk.Label(content, text=t("dev_intro"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w", justify="left",
                     wraplength=250).pack(fill="x")

            enabled = clock.is_dev_mode()
            tk.Label(content,
                     text=t("dev_status_on") if enabled else t("dev_status_off"),
                     bg=theme.BG, fg=(theme.ACCENT if enabled else theme.SUBTEXT),
                     font=theme.FONT_SUB, anchor="w", justify="left",
                     wraplength=250).pack(fill="x", pady=(10, 0))
            if enabled:
                tk.Label(content,
                         text=f"{t('dev_current_label')}  {clock.format_now()}",
                         bg=theme.BG, fg=theme.SUBTEXT,
                         font=theme.FONT_META, anchor="w").pack(fill="x", pady=(4, 0))

            def _toggle_dev():
                """切换开发者模式并同步控制条、卡片与当前设置页。

                无参数、无返回值。若当前已开启则 clock.disable_dev_mode() 关闭并恢复真实
                时间；否则 clock.enable_dev_mode() 开启（初始偏移为 0，仍显示真实时间）。
                随后调用 _dev_time_changed 重排日期/卡片/控制条，再重新渲染开发者页以刷新
                状态文本和按钮。
                """
                # 切换开发者模式；测试时间只在本次运行内有效
                if clock.is_dev_mode():
                    clock.disable_dev_mode()
                else:
                    clock.enable_dev_mode()
                _dev_time_changed()
                _render_developer()

            row = _button_row()
            _primary_button(row, t("dev_disable") if enabled else t("dev_enable"),
                            _toggle_dev).pack(side="right")
            _plain_button(row, t("btn_back"), _render_menu).pack(side="right", padx=(0, 8))
            _center()

        # ---------- 添加子页 ----------
        def _render_add():
            """渲染“添加角色”子页，创建三字段表单并处理保存。

            无参数、无返回值。将 view["name"] 设为 "add" 并清空 content；调用 _field 创建
            键名、角色名（提示留空用键名）、生日（提示 MM-DD）输入框和错误标签；三个输入框
            都绑定回车触发 _commit_add；保存按钮调用 _commit_add，返回按钮回角色设置页；
            最后居中并把焦点放在键名输入框。保存成功后页面保持打开且清空输入，便于连续添加。
            """
            view["name"] = "add"
            _clear()
            dialog.title(f"{t('settings')} · {t('add_character')}")
            heading.config(text=f"{t('settings')} · {t('add_character')}")

            key_entry = _field(t("field_key"))
            name_entry = _field(t("field_name"), t("hint_name_default"))
            birthday_entry = _field(t("field_birthday"), t("hint_birthday_format"))
            add_error = _error_label()

            def _commit_add():
                """校验添加表单、写入角色 JSON 并刷新主界面。

                无参数、无返回值。读取并 strip 键名、角色名，使用 _normalize_birthday 规范化
                生日。依次校验键名非空、生日有效、键名尚不存在；失败时把错误写入 add_error，
                聚焦键名或生日框，并 _notify(False, ...) 弹错。调用
                fileOperations.add_character(key, name, birthday)，捕获 OSError/ValueError 后
                显示 err_save_failed 并弹错。成功后清空错误和三个输入框，调用
                _reload_characters(key) 重读数据并选中新角色，聚焦键名框，并弹出添加成功
                （name 为空时提示使用 key；实际写入的显示名由后端回退为键名）。

                副作用:
                    可能写两份角色 JSON、重建卡片/下拉框、修改焦点并弹消息框。
                """
                # 校验 → 写盘 → 刷新主界面；成功/失败都弹出提示
                key = key_entry.get().strip()
                name = name_entry.get().strip()
                birthday = _normalize_birthday(birthday_entry.get())

                if not key:
                    add_error.config(text=t("err_key_required"))
                    key_entry.focus_set()
                    _notify(False, t("err_key_required"))
                    return
                if birthday is None:
                    add_error.config(text=t("err_birthday_invalid"))
                    birthday_entry.focus_set()
                    _notify(False, t("err_birthday_invalid"))
                    return
                if fileOperations.character_exists(key):
                    msg = t("err_key_exists", key=key)
                    add_error.config(text=msg)
                    key_entry.focus_set()
                    _notify(False, msg)
                    return
                try:
                    fileOperations.add_character(key, name, birthday)
                except (OSError, ValueError) as exc:
                    msg = t("err_save_failed", error=exc)
                    add_error.config(text=msg)
                    _notify(False, msg)
                    return

                add_error.config(text="")
                for entry in (key_entry, name_entry, birthday_entry):
                    entry.delete(0, "end")
                _reload_characters(key)
                key_entry.focus_set()
                _notify(True, t("add_success", name=name or key))

            for entry in (key_entry, name_entry, birthday_entry):
                # 三个输入框内按回车均等同点击“保存”，事件对象不参与提交逻辑。
                entry.bind("<Return>", lambda event: _commit_add())

            row = _button_row()
            _primary_button(row, t("btn_save"), _commit_add).pack(side="right")
            _plain_button(row, t("btn_back"), _render_character_settings).pack(side="right", padx=(0, 8))
            _center()
            key_entry.focus_set()

        # ---------- 修改角色信息子页 ----------
        def _render_edit():
            """渲染“修改角色信息”子页：搜索角色并编辑键名、角色名和生日。

            无参数、无返回值。将 view["name"] 设为 "edit" 并清空 content；顶部提示搜索，
            创建搜索选择器，候选为 all_characters，初始优先主界面选中角色（否则首位），
            on_choose 绑定 _on_pick 以自动回填；随后创建键名/角色名/生日输入框与错误标签，
            三个输入框回车触发 _commit_edit；保存与返回按钮分别调用 _commit_edit 和回角色
            设置页；最后调用 _refresh_edit_picker(selected["en"]) 初始化表单与选择器，并居中。
            保存成功后保持本页打开，选择器与输入框同步成修改后的新键名/信息。
            """
            view["name"] = "edit"
            _clear()
            dialog.title(f"{t('settings')} · {t('edit_character')}")
            heading.config(text=f"{t('settings')} · {t('edit_character')}")

            _hint(t("edit_pick"))
            target = {"key": None}
            get_edit_selected, refresh_edit_search = _character_search_picker(
                all_characters,
                selected["en"] if selected["en"] in all_characters else (
                    all_characters[0] if all_characters else None),
                # 选择器回调：用户选定候选后调用 _on_pick 清错并回填。
                lambda en: _on_pick(en),
            )
            key_entry = _field(t("field_key"))
            name_entry = _field(t("field_name"), t("hint_name_default"))
            birthday_entry = _field(t("field_birthday"), t("hint_birthday_format"))
            edit_error = _error_label()

            def _fill_fields(en):
                """将指定角色的当前信息填入编辑表单。

                参数:
                    en: 角色英文键名；None 表示无角色，仅清空表单。
                副作用:
                    写入 target["key"]；清空三个 Entry；en 非 None 时依次填入键名、显示名
                    （names 缺失回退键名）和生日（不存在时填空串）。无返回值。
                """
                # 把选中角色的当前信息填进输入框
                target["key"] = en
                for entry in (key_entry, name_entry, birthday_entry):
                    entry.delete(0, "end")
                if en is None:
                    return
                key_entry.insert(0, en)
                name_entry.insert(0, names.get(en, en))
                birthday_entry.insert(0, fileOperations.read_selected_character_birthday(en) or "")

            def _on_pick(en):
                """搜索选择器选中角色后的回调：清空错误提示并回填信息。

                参数:
                    en: 被选中的角色英文键名。
                副作用:
                    清空 edit_error 文本并调用 _fill_fields(en) 更新 target 与三个输入框。
                    无返回值。
                """
                edit_error.config(text="")
                _fill_fields(en)

            def _refresh_edit_picker(select_key=None):
                """在角色数据变化后重建编辑页搜索器，并回填当前应编辑的角色。

                参数:
                    select_key: 可选，优先选中的角色键名；无效时沿用 target["key"]，再无效时
                        用主界面当前选中角色（有效）或 all_characters 首位。
                副作用:
                    清空 edit_error；若当前已无角色，刷新搜索器为空、_fill_fields(None) 并
                    显示 t("no_data") 后返回；否则以最新 all_characters 刷新搜索器，并
                    _fill_fields(最终键名) 回填表单。无返回值。
                """
                # 重建候选并把选中角色的当前信息填进输入框
                edit_error.config(text="")
                if not all_characters:
                    refresh_edit_search([], None)
                    _fill_fields(None)
                    edit_error.config(text=t("no_data"))
                    return
                if select_key in all_characters:
                    key = select_key
                elif target["key"] in all_characters:
                    key = target["key"]
                else:
                    key = selected["en"] if selected["en"] in all_characters else all_characters[0]
                refresh_edit_search(all_characters, key)
                _fill_fields(key)

            def _commit_edit():
                """校验编辑表单，调用后端更新角色（支持改键名）并刷新界面。

                无参数、无返回值。检查 target["key"] 存在且仍有效，否则显示/弹出
                err_no_selection；读取并 strip 新键名、角色名，规范化生日。依次校验键名非空、
                生日合法；只有键名改变且新键名已存在时才报冲突。调用
                fileOperations.update_character(original, key, name, birthday)，捕获
                OSError/ValueError 后显示 err_save_failed 并弹错；后端会在改名时同步收藏键。
                成功后以返回的 new_key 调用 _reload_characters 刷新主界面并选中它，再调用
                _refresh_edit_picker(new_key) 更新候选与表单，重新居中设置窗口，并提示
                使用最终显示名 display 的 edit_success。

                副作用:
                    可能写角色 JSON 和 favorites.json、重建主界面与本页选择器、移动窗口并弹框。
                """
                original = target["key"]
                if original is None or original not in all_characters:
                    edit_error.config(text=t("err_no_selection"))
                    _notify(False, t("err_no_selection"))
                    return
                key = key_entry.get().strip()
                name = name_entry.get().strip()
                birthday = _normalize_birthday(birthday_entry.get())
                if not key:
                    edit_error.config(text=t("err_key_required"))
                    key_entry.focus_set()
                    _notify(False, t("err_key_required"))
                    return
                if birthday is None:
                    edit_error.config(text=t("err_birthday_invalid"))
                    birthday_entry.focus_set()
                    _notify(False, t("err_birthday_invalid"))
                    return
                if key != original and fileOperations.character_exists(key):
                    msg = t("err_key_exists", key=key)
                    edit_error.config(text=msg)
                    key_entry.focus_set()
                    _notify(False, msg)
                    return
                try:
                    new_key, display, _birthday = fileOperations.update_character(
                        original, key, name, birthday)
                except (OSError, ValueError) as exc:
                    msg = t("err_save_failed", error=exc)
                    edit_error.config(text=msg)
                    _notify(False, msg)
                    return
                _reload_characters(new_key)
                _refresh_edit_picker(new_key)
                _center()
                _notify(True, t("edit_success", name=display))

            for entry in (key_entry, name_entry, birthday_entry):
                # 三字段内按回车均触发保存；事件对象未使用。
                entry.bind("<Return>", lambda event: _commit_edit())

            row = _button_row()
            _primary_button(row, t("btn_save"), _commit_edit).pack(side="right")
            _plain_button(row, t("btn_back"), _render_character_settings).pack(side="right", padx=(0, 8))
            _refresh_edit_picker(selected["en"])
            _center()

        # ---------- 删除子页 ----------
        def _render_delete():
            """渲染“删除角色”子页，支持搜索、多选后经一次确认批量删除。

            无参数、无返回值。将 view["name"] 设为 "delete" 并清空 content；创建候选为
            all_characters 的多选搜索器（初始不预选任何角色，避免误删），选择变化时清除
            旧错误提示；添加错误标签并调用 _refresh_picker 初始化列表。底部放置危险色
            “删除”按钮（_commit_delete）和“返回”按钮（角色设置页），最后居中窗口。
            多选列表支持逐项点击、Ctrl/Shift 多选、搜索时保留已选、全选当前筛选结果
            与清空选择，摘要标签实时显示已选数量及名称预览。
            """
            view["name"] = "delete"
            _clear()
            dialog.title(f"{t('settings')} · {t('delete_character')}")
            heading.config(text=f"{t('settings')} · {t('delete_character')}")

            _hint(t("delete_pick_multi"))
            # 初始不预选角色（传 []）；用户点选列表项、全选或清空时清除旧校验错误。
            get_delete_selected, refresh_delete_search, _select_all_delete, _clear_delete = (
                _character_multi_picker(
                    all_characters, [],
                    on_change=lambda: delete_error.config(text=""),
                )
            )
            delete_error = _error_label()

            def _refresh_picker(select_keys=None):
                """重建删除页的搜索候选与多选列表，并尽量保留有效已选角色。

                参数:
                    select_keys: 可选的期望已选键名序列；只保留仍存在于最新
                        all_characters 中的键，其余丢弃（传 None 或 [] 即保持空选择）。
                副作用:
                    清空 delete_error；若已无任何角色，把多选器刷新为空并显示
                    t("no_characters")；否则调用 refresh_delete_search(最新 all_characters,
                    有效已选列表) 重建列表、清空搜索框并刷新摘要。无返回值。
                """
                # 重建候选；角色被删除后调用
                delete_error.config(text="")
                if not all_characters:
                    refresh_delete_search([], [])
                    delete_error.config(text=t("no_characters"))
                    return
                valid_keys = [key for key in (select_keys or []) if key in all_characters]
                refresh_delete_search(all_characters, valid_keys)

            def _commit_delete():
                """确认并批量删除删除页所有已选角色，然后刷新主页与删除页。

                无参数、无返回值。从多选器读取当前已选键名列表；为空或包含已不存在于
                all_characters 的键时，在页面和消息框提示 err_no_selection。否则在删除前
                记录显示名映射：仅选 1 位时使用原 delete_confirm 文案，多选时使用
                delete_confirm_batch 列出数量与名称预览（最多展示 5 个），随后弹出
                askyesno 二次确认，取消即返回且不改动任何数据。

                确认后调用 fileOperations.remove_characters(keys)，一次写入完成多角色
                删除并清理收藏（后端失败时尽力回滚）；捕获 OSError 写入/读取异常并提示
                err_delete_failed，返回空列表时提示 err_no_selection。成功后清空错误、
                调用 _reload_characters() 重读数据并让主界面回退到最近生日角色（或清空），
                用删除后仍有效的已选键调用 _refresh_picker 更新本页候选/摘要，最后按实际
                删除数量弹出 delete_success 或 delete_success_batch 结果提示。

                副作用:
                    可能写入角色生日、名称与收藏 JSON 删除记录；重建主界面和删除页多选器；
                    弹出确认框与成功/失败消息框。
                """
                keys = get_delete_selected()
                if not keys or any(key not in all_characters for key in keys):
                    delete_error.config(text=t("err_no_selection"))
                    _notify(False, t("err_no_selection"))
                    return
                display_names = {key: names.get(key, key) for key in keys}
                if len(keys) == 1:
                    confirm_text = t("delete_confirm", name=display_names[keys[0]])
                else:
                    confirm_text = t(
                        "delete_confirm_batch", n=len(keys),
                        names=_preview_names(keys, display_names, limit=5))
                if not messagebox.askyesno(t("delete_character"), confirm_text,
                                           parent=dialog):
                    return
                try:
                    removed = fileOperations.remove_characters(keys)
                except OSError as exc:
                    msg = t("err_delete_failed", error=exc)
                    delete_error.config(text=msg)
                    _notify(False, msg)
                    return
                if not removed:
                    msg = t("err_no_selection")
                    delete_error.config(text=msg)
                    _notify(False, msg)
                    return
                delete_error.config(text="")
                _reload_characters()
                # 删除后保留仍有剩余的角色选择（通常全被删光，已选集合为空）。
                _refresh_picker(get_delete_selected())
                if len(removed) == 1:
                    message = t("delete_success", name=display_names[removed[0]])
                else:
                    message = t(
                        "delete_success_batch", n=len(removed),
                        names=_preview_names(removed, display_names, limit=5))
                _notify(True, message)

            _refresh_picker()

            row = _button_row()
            _primary_button(row, t("btn_delete"), _commit_delete,
                            danger=True).pack(side="right")
            _plain_button(row, t("btn_back"), _render_character_settings).pack(side="right", padx=(0, 8))
            _center()

        # ---------- 关于子页 ----------
        def _render_about():
            """渲染“关于”页：图标、简介、版本/许可证、可折叠 MIT 全文及 GitHub 链接。

            无参数、无返回值。将 view["name"] 设为 "about" 并清空 content；尝试通过
            _load_app_icon(96) 加载图标，成功时保存到 dialog._icon_image 保持引用并显示；
            随后显示 about_intro、appInfo.APP_VERSION、许可证摘要，以及默认收起、展开后只读
            可滚动的 MIT_LICENSE 文本框和 _toggle_license 切换按钮；note_label 保存 AI 说明，
            作为展开插件的定位参照；GitHub 地址标签绑定 webbrowser.open(appInfo.GITHUB_URL)。
            最后创建返回设置菜单按钮并居中窗口。
            """
            view["name"] = "about"
            _clear()
            dialog.title(f"{t('settings')} · {t('about')}")
            heading.config(text=f"{t('settings')} · {t('about')}")

            icon = _load_app_icon(96)
            if icon is not None:
                dialog._icon_image = icon    # 保持引用，避免被垃圾回收后图标消失
                tk.Label(content, image=icon, bg=theme.BG, bd=0,
                         highlightthickness=0).pack(pady=(0, 10))

            tk.Label(content, text=t("about_intro"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w", justify="left",
                     wraplength=250).pack(fill="x")

            version_row = tk.Frame(content, bg=theme.BG)
            version_row.pack(fill="x", pady=(14, 0))
            tk.Label(version_row, text=t("version_label"), bg=theme.BG,
                     fg=theme.SUBTEXT, font=theme.FONT_META,
                     anchor="w").pack(side="left")
            tk.Label(version_row, text=appInfo.APP_VERSION, bg=theme.BG,
                     fg=theme.TEXT, font=theme.FONT_SUB,
                     anchor="w").pack(side="left", padx=(8, 0))

            license_row = tk.Frame(content, bg=theme.BG)
            license_row.pack(fill="x", pady=(6, 0))
            tk.Label(license_row, text=t("license_label"), bg=theme.BG,
                     fg=theme.SUBTEXT, font=theme.FONT_META,
                     anchor="w").pack(side="left")
            tk.Label(license_row, text=t("license_text"), bg=theme.BG,
                     fg=theme.TEXT, font=theme.FONT_META, anchor="w",
                     justify="left", wraplength=200).pack(side="left", padx=(8, 0))

            # 可折叠的 MIT License 全文：默认收起；展开后为只读可滚动的文本框
            toggle_state = {"expanded": False}
            license_box = tk.Frame(content, bg=theme.BG)
            license_view = tk.Text(
                license_box, height=11, width=34, wrap="word",
                bg=theme.CARD_BG, fg=theme.TEXT, font=theme.FONT_META,
                relief="flat", bd=0, padx=10, pady=8,
                highlightthickness=1, highlightbackground=theme.CARD_BORDER,
                highlightcolor=theme.CARD_BORDER,
                insertbackground=theme.TEXT, selectbackground=theme.ACCENT,
                selectforeground="white", cursor="arrow",
            )
            license_scroll = tk.Scrollbar(
                license_box, orient="vertical", command=license_view.yview)
            license_view.configure(yscrollcommand=license_scroll.set)
            license_view.insert("1.0", MIT_LICENSE)
            license_view.configure(state="disabled")
            license_scroll.pack(side="right", fill="y")
            license_view.pack(side="left", fill="both", expand=True)

            def _toggle_license():
                """展开或收起关于页的 MIT License 只读文本框并重新居中窗口。

                无参数、无返回值。若 toggle_state["expanded"] 为真，则 pack_forget 隐藏
                license_box、标记收起并把按钮文案改为带“▶”的 mit_license_show；否则把
                license_box 插到 note_label 之前显示、标记展开并把按钮文案改为带“▼”的
                mit_license_hide。每次切换后调用 _center 按新高度重新居中。
                """
                if toggle_state["expanded"]:
                    license_box.pack_forget()
                    toggle_state["expanded"] = False
                    license_toggle.config(text=f"▶ {t('mit_license_show')}")
                else:
                    license_box.pack(fill="x", pady=(8, 0), before=note_label)
                    toggle_state["expanded"] = True
                    license_toggle.config(text=f"▼ {t('mit_license_hide')}")
                _center()

            license_toggle = _plain_button(
                content, f"▶ {t('mit_license_show')}", _toggle_license)
            license_toggle.pack(anchor="w", pady=(8, 0))

            note_label = tk.Label(content, text=t("ai_note"), bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_META, anchor="w", justify="left",
                     wraplength=250)
            note_label.pack(fill="x", pady=(10, 0))

            tk.Label(content, text=t("github_label"), bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_META, anchor="w").pack(fill="x", pady=(10, 0))
            link = tk.Label(content, text=appInfo.GITHUB_URL, bg=theme.BG,
                            fg=theme.ACCENT, font=theme.FONT_META, anchor="w",
                            justify="left", wraplength=250, cursor="hand2")
            link.pack(fill="x", pady=(2, 0))
            # 点击仓库链接时交给系统默认浏览器打开，不修改应用状态。
            link.bind("<Button-1>", lambda event: webbrowser.open(appInfo.GITHUB_URL))

            row = _button_row()
            _plain_button(row, t("btn_back"), _render_menu).pack(side="right")
            _center()

        # Esc：逐层返回（添加/删除 → 角色设置 → 菜单），在菜单里关闭窗口
        def _on_escape(event):
            """设置窗口按 Esc 时逐层返回上一级（菜单页则关闭窗口）。

            参数:
                event: Tk 键盘事件对象，函数不读取其内容。
            行为:
                view["name"] 为 "menu" 时销毁 dialog；为 add/edit/delete/favorites/transfer
                时重建角色设置页；其余 language/developer/about 等页面回到设置菜单。
            无返回值，也不阻止事件继续传播。
            """
            if view["name"] == "menu":
                dialog.destroy()
            elif view["name"] in ("add", "delete", "edit", "favorites", "transfer"):
                _render_character_settings()
            else:
                _render_menu()

        dialog.bind("<Escape>", _on_escape)
        # 按入口决定初始页面；各 render_* 会设置 view["name"] 并重建 content。
        if start_view == "add":
            _render_add()
        elif start_view == "characters":
            _render_character_settings()
        else:
            _render_menu()
        # 让设置窗口独占输入，避免操作期间误触主窗口；销毁 dialog 时 Tk 自动释放 grab。
        dialog.grab_set()

    def _open_calendar():
        """打开当前月份的生日日历窗口（周一列起、只显示真实公历日期）。

        无参数、无返回值。从用户数据目录读取当前生日映射并复制当前显示名缓存，
        连同主界面角色顺序与 clock.today()（受开发者模式测试时间影响）交给
        calendarView.open_calendar 构建独立 Toplevel 窗口。读盘失败时弹出错误框
        并返回；打开过程不修改角色、收藏、设置或时钟，关闭窗口后主界面状态不变。
        传入 on_select_character 回调后，点击日历里有生日的日期/角色名会关闭日历，
        回到主窗口并自动选中对应角色（下拉框、卡片高亮与详情倒计时同步更新）。
        """
        try:
            birthday_data = fileOperations.read_all_characters_birthday()
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("op_fail_title"), str(exc), parent=root)
            return
        name_data = dict(names)
        # 若生日表里存在名称缓存未覆盖的键，用键名兜底，保证日历不丢角色。
        for key in birthday_data:
            name_data.setdefault(key, key)
        # 保持主界面 all_characters 顺序（收藏优先/生日临近），末尾补上未在其中的键。
        order = list(dict.fromkeys(list(all_characters) + list(birthday_data)))

        def _select_from_calendar(key):
            """从日历点击生日角色后回到主窗口并选中该角色。

            参数:
                key: 日历回调传入的角色键名。若该键不在当前 all_characters 中
                    （例如数据刚被其他窗口改动）则忽略，避免选中已不存在的角色。
            副作用:
                把主窗口取消图标化并提到前台、聚焦；调用 _select(key) 同步下拉框、
                卡片高亮与详情倒计时，让主页自动显示该角色的生日信息。不修改角色
                数据、收藏或设置。无返回值。
            """
            if key not in all_characters:
                return
            root.deiconify()
            root.lift()
            _select(key)
            root.focus_force()

        calendarView.open_calendar(root, translator, birthday_data, name_data,
                                   order=order, today=clock.today(),
                                   on_select_character=_select_from_calendar)

    # ---------- 顶部标题栏 ----------
    # 顶部深色背景区：上排右侧为日历与设置按钮；下方居中放应用标题和精确到秒的日期时间。
    header = tk.Frame(root, bg=theme.HEADER_BG)
    header.pack(fill="x")

    topbar = tk.Frame(header, bg=theme.HEADER_BG)
    topbar.pack(fill="x")
    settings_button = tk.Button(topbar, command=_open_settings,
                                bg=theme.HEADER_BG, fg=theme.HEADER_SUB,
                                activebackground=theme.HEADER_BG,
                                activeforeground=theme.HEADER_FG,
                                relief="flat", bd=0, font=theme.FONT_META,
                                cursor="hand2", padx=8, pady=2)
    settings_button.pack(side="right", padx=(12, 0), pady=(10, 0))

    calendar_button = tk.Button(topbar, command=_open_calendar,
                                bg=theme.HEADER_BG, fg=theme.HEADER_SUB,
                                activebackground=theme.HEADER_BG,
                                activeforeground=theme.HEADER_FG,
                                relief="flat", bd=0, font=theme.FONT_META,
                                cursor="hand2", padx=8, pady=2)
    calendar_button.pack(side="right", padx=(12, 0), pady=(10, 0))

    title = tk.Label(header, bg=theme.HEADER_BG, fg=theme.HEADER_FG,
                     font=theme.FONT_TITLE)
    title.pack(pady=(4, 2))

    subtitle = tk.Label(header, bg=theme.HEADER_BG, fg=theme.HEADER_SUB,
                        font=theme.FONT_SUB)
    subtitle.pack(pady=(0, 20))

    # ---------- 角色选择下拉框（可滚动） ----------
    # 左列是“选择角色”标签，右侧只读 Combobox 填满剩余宽度，选项按收藏优先且生日临近排序。
    select_row = tk.Frame(root, bg=theme.BG)
    select_row.pack(fill="x", padx=16, pady=(14, 0))

    select_label = tk.Label(select_row, bg=theme.BG, fg=theme.SUBTEXT,
                            font=theme.FONT_SUB)
    select_label.pack(side="left")

    char_labels = [f"{names.get(en, en)} · {en}" for en in all_characters]
    combobox = ttk.Combobox(select_row, values=char_labels, state="readonly",
                            font=theme.FONT_SUB)
    combobox.pack(side="left", fill="x", expand=True, padx=(8, 0))

    def _on_select_character(event):
        """主窗口角色下拉框 <<ComboboxSelected>> 事件回调。

        参数:
            event: Tk 事件对象，函数不使用其内容。
        副作用:
            读取 combobox.current() 的选中索引；索引有效时调用 _select 选中 all_characters
            中同索引的角色，进而同步卡片高亮与详情倒计时。无返回值。
        """
        # 用户在下拉框中选择后，切换到对应角色
        index = combobox.current()
        if 0 <= index < len(all_characters):
            _select(all_characters[index])

    combobox.bind("<<ComboboxSelected>>", _on_select_character)

    # ---------- 选中角色详情（精确到秒的倒计时） ----------
    # 详情卡第一行：左侧角色名，右侧依次 pack 收藏按钮与“距下次生日”说明；
    # 第二行显示“生日 MM-DD · 英文键名”，第三行显示大字号秒级倒计时。
    detail = tk.Frame(root, bg=theme.CARD_BG,
                      highlightbackground=theme.CARD_BORDER, highlightthickness=1)
    detail.pack(fill="x", padx=16, pady=(10, 0))

    top = tk.Frame(detail, bg=theme.CARD_BG)
    top.pack(fill="x", padx=14, pady=(12, 0))
    detail_name = tk.Label(top, bg=theme.CARD_BG, fg=theme.TEXT,
                           font=theme.FONT_NAME, anchor="w")
    detail_name.pack(side="left")
    detail_caption = tk.Label(top, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                              font=theme.FONT_META, anchor="e")
    detail_caption.pack(side="right")
    fav_button = tk.Button(top, command=_toggle_favorite, bg=theme.CARD_BG,
                           fg=theme.SUBTEXT, activebackground=theme.CARD_BG,
                           activeforeground=theme.ACCENT_TODAY,
                           relief="flat", bd=0, font=theme.FONT_META,
                           cursor="hand2", padx=4, pady=0)
    fav_button.pack(side="right", padx=(0, 8))

    detail_meta = tk.Label(detail, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                           font=theme.FONT_META, anchor="w")
    detail_meta.pack(fill="x", padx=14)

    detail_countdown = tk.Label(detail, bg=theme.CARD_BG, fg=theme.ACCENT,
                                font=theme.FONT_COUNTDOWN, anchor="center")
    detail_countdown.pack(fill="x", padx=14, pady=(2, 12))

    # ---------- 可滚动的卡片区域（收藏分区在顶部，下方是最近生日 Top5） ----------
    # 用 Canvas + 内部 Frame 实现纵向滚动：右侧滚动条，鼠标位于画布/卡片上时由 _on_mousewheel 滚动。
    scroll_frame = tk.Frame(root, bg=theme.BG)
    scroll_frame.pack(fill="both", expand=True)

    # height 给一个较小的请求值：窗口整体只有 640 高，卡片区靠 expand 占满剩余空间；
    # 这样开启开发者模式后在底部加控制条时，卡片区自动让出高度而不会把控制条挤出窗口。
    canvas = tk.Canvas(scroll_frame, bg=theme.BG, highlightthickness=0, bd=0, height=80)
    scrollbar = tk.Scrollbar(scroll_frame, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)

    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    # 卡片容器放在画布内，锚定左上角
    card_container = tk.Frame(canvas, bg=theme.BG)
    canvas_window = canvas.create_window((0, 0), window=card_container, anchor="nw")

    # 内容尺寸变化时，更新画布的可滚动范围
    card_container.bind(
        "<Configure>",
        # 回调：卡片容器尺寸变化后，以其包围盒重设画布 scrollregion。
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    # 画布宽度变化时，让卡片容器同步撑满宽度
    canvas.bind(
        "<Configure>",
        # 回调：画布宽度变化时同步内部窗口宽度，使卡片横向撑满。
        lambda e: canvas.itemconfigure(canvas_window, width=e.width),
    )

    def _on_mousewheel(event):
        """卡片滚动区的鼠标滚轮事件回调。

        参数:
            event: Tk 鼠标滚轮事件；读取 event.delta，Windows 下每格通常为 ±120。
        副作用:
            计算 int(-event.delta / 120) 个单位并调用 canvas.yview_scroll 垂直滚动；
            没有返回值。
        """
        canvas.yview_scroll(int(-event.delta / 120), "units")

    def _bind_wheel(widget):
        """递归给卡片区域内的控件绑定鼠标滚轮事件。

        参数:
            widget: 起始 Tk 控件；函数会绑定自身并递归处理其全部 winfo_children()。
        副作用:
            将各控件的 <MouseWheel> 绑定到 _on_mousewheel；仅绑定该事件（Windows 的
            wheel delta 语义），没有额外绑定 X11 的 Button-4/5。无返回值。
        """
        widget.bind("<MouseWheel>", _on_mousewheel)
        for child in widget.winfo_children():
            _bind_wheel(child)

    canvas.bind("<MouseWheel>", _on_mousewheel)

    # ---------- 卡片 ----------
    def _build_cards():
        """重建主界面可滚动区域中的收藏分区、最近生日 Top 5 与空状态。

        无参数、无返回值。先销毁 card_container 的全部旧子控件，并清空卡片引用、徽章、
        分区标题和空状态控件的引用；通过 _top_characters(5)、_favorite_characters、
        _all_characters 重新读取/排序数据并刷新 Combobox 的 values。先按剩余天数渲染收藏
        分区（存在收藏时：标题+带 ★ 的卡片，独立从 1 编号），再始终渲染全体角色最近生日
        Top 5（收藏不占名额，同一角色可能两区各一张）；每个卡片绑定点击选中并登记引用。
        所有角色都为空时，显示“点我添加角色”提示和直达添加子页的按钮。最后递归为卡片
        容器及子控件绑定滚轮。

        副作用:
            读取角色生日/名称数据，销毁并创建大量 Tk 控件，更新卡片缓存与 Combobox 列表。
        """
        # 重建预览区：收藏角色单独成区放在最上方（按生日临近排序）；
        # 下方始终是全体角色的最近生日 Top5（收藏不占 Top5 的名额）。
        nonlocal characters, all_characters, favorite_characters, top_count

        for child in card_container.winfo_children():
            child.destroy()
        card_refs.clear()
        card_badges.clear()
        section_labels["fav"] = None
        section_labels["top"] = None
        empty_add_widgets["hint"] = None
        empty_add_widgets["button"] = None

        characters = _top_characters(5)
        favorite_characters = _favorite_characters(favorites)
        all_characters = _all_characters(favorites)
        top_count = len(characters)

        combobox.config(
            values=[f"{names.get(en, en)} · {en}" for en in all_characters],
        )

        # ---- 卡片区构建辅助：分区标题、单张卡片（序号/信息/天数徽章/点击选中） ----
        def _add_section_header(text, key):
            """在卡片容器内创建分区标题，并记录到 section_labels 以便语言切换时更新。

            参数:
                text: 已翻译的标题文字。
                key: 分区键 "fav"（收藏）或 "top"（Top 5）。
            副作用:
                创建并 pack 标题 Label，写入 section_labels[key]；无返回值。
            """
            label = tk.Label(card_container, text=text, bg=theme.BG,
                             fg=theme.SUBTEXT, font=theme.FONT_META, anchor="w")
            label.pack(fill="x", padx=18, pady=(10, 0))
            section_labels[key] = label

        def _add_card(en_name, days, index, starred=False):
            """创建一张角色卡片，并登记选中高亮与剩余天数徽章所需的引用。

            参数:
                en_name: 角色英文键名。
                days: 已计算的剩余天数，用于右侧徽章文字与是否今天生日的配色。
                index: 当前分区内从 1 开始的序号。
                starred: True 时在角色名前加“★”（收藏分区使用）。
            副作用:
                在 card_container 中构建带 2 像素描边的卡片：左侧序号块、右侧浅蓝/暖色
                剩余天数徽章、中间显示名（缺失回退键名，收藏加 ★）及“生日 · 键名”。
                向 card_badges 追加 (badge, en_name)、向 card_refs 追加卡片/序号控件元组，
                并用 _bind_click 给整张卡片及所有子控件绑定左键选择该角色。无返回值。
            """
            # 每张卡片一个 Frame，2 像素描边（选中时改为强调色）
            card = tk.Frame(card_container, bg=theme.CARD_BG,
                            highlightbackground=theme.CARD_BORDER, highlightthickness=2)
            card.pack(fill="x", padx=16, pady=6)

            # 左侧序号徽章（每个分区各自从 1 开始编号）
            rank = tk.Frame(card, bg=theme.RANK_BG, width=28, height=28)
            rank.pack_propagate(False)
            rank.pack(side="left", padx=(12, 10), pady=12)
            rank_label = tk.Label(rank, text=str(index), bg=theme.RANK_BG,
                                  fg=theme.RANK_FG, font=theme.FONT_RANK)
            rank_label.pack(expand=True)

            # 右侧剩余天数徽章（今天生日用暖色）
            days_text, is_today = _days_text(days)
            badge_bg = theme.ACCENT_TODAY if is_today else theme.ACCENT
            badge = tk.Label(card, text=days_text, bg=badge_bg, fg="white",
                             font=theme.FONT_DAYS, padx=12, pady=5)
            badge.pack(side="right", padx=(0, 12))
            card_badges.append((badge, en_name))

            # 中间名字与生日信息
            name_block = tk.Frame(card, bg=theme.CARD_BG)
            name_block.pack(side="left", fill="x", expand=True, pady=10)

            ja_name = names.get(en_name, en_name)
            if starred:
                ja_name = f"★ {ja_name}"
            tk.Label(name_block, text=ja_name, bg=theme.CARD_BG, fg=theme.TEXT,
                     font=theme.FONT_NAME, anchor="w").pack(anchor="w")

            birthday = fileOperations.read_selected_character_birthday(en_name)
            tk.Label(name_block, text=f"{birthday} · {en_name}", bg=theme.CARD_BG,
                     fg=theme.SUBTEXT, font=theme.FONT_META, anchor="w").pack(anchor="w")

            # 记录卡片与序号控件，便于切换选中时更新颜色；并绑定点击选中
            # （同一角色可能同时在收藏分区与 Top5 各有一张卡片，所以用列表保存）
            card_refs.append((en_name, card, rank, rank_label))
            # 点击回调：默认参数 en 固定当前卡片角色，避免循环变量晚绑定。
            _bind_click(card, lambda e, en=en_name: _select(en))

        # 收藏分区（仅当有收藏时显示）：全部收藏按生日临近排序，独立编号
        if favorite_characters:
            _add_section_header(
                t("favorites_title", n=len(favorite_characters)), "fav")
            for index, (en_name, days) in enumerate(favorite_characters, start=1):
                _add_card(en_name, days, index, starred=True)

        # 最近生日 Top5：始终是全体角色里生日最近的 5 位，不受收藏影响
        _add_section_header(t("preview_title", top=top_count), "top")
        for index, (en_name, days) in enumerate(characters, start=1):
            _add_card(en_name, days, index)

        if not favorite_characters and not characters:
            # 一个角色都没有：显示一行提示 + 一个直达「添加角色」页的按钮
            hint = tk.Label(card_container, text=t("empty_add_hint"),
                            bg=theme.BG, fg=theme.TEXT,
                            font=theme.FONT_SUB, anchor="center")
            hint.pack(fill="x", padx=18, pady=(30, 0))
            add_button = tk.Button(
                card_container, text=f"＋ {t('add_character')}",
                # 空状态按钮回调：直接打开设置窗口的“添加角色”子页。
                command=lambda: _open_settings("add"),
                bg=theme.ACCENT, fg="white", activebackground=theme.ACCENT,
                activeforeground="white", relief="flat", bd=0,
                font=theme.FONT_SUB, cursor="hand2", padx=24, pady=8,
            )
            add_button.pack(pady=(10, 24))
            empty_add_widgets["hint"] = hint
            empty_add_widgets["button"] = add_button

        # 卡片构建完成后，给整个卡片容器及其子控件绑定滚轮
        _bind_wheel(card_container)

    def _reload_characters(select_key=None):
        """重新读取用户数据中的角色名、收藏并重建主界面；增删改/导入/恢复后调用。

        参数:
            select_key: 可选，完成后优先选中的角色英文键名（例如新增、改名、首个导入角色）。
        副作用:
            重读 characters_name.json；重读 favorites.json 并仅保留生日数据中仍存在的键，
            更新内存 names 与 favorites；调用 _build_cards 重算 Top5/全部角色/收藏和下拉框，
            再调用 _apply_lang 刷新语言文案与徽章。若 select_key 有效则 _select 它并返回；
            否则退回 characters 首位（最近生日角色）；一个角色都没有时清空 selected["en"]
            并刷新详情。无返回值。
        """
        nonlocal names
        names = fileOperations.read_all_characters_names()
        favorites.clear()
        favorites.update(key for key in fileOperations.read_favorites()
                         if key in fileOperations.read_all_characters_birthday())
        _build_cards()   # 内部会重算 characters / all_characters / top_count，并刷新下拉框
        _apply_lang()    # 刷新日期、统计与徽章文案
        if select_key is not None and select_key in all_characters:
            _select(select_key)
            return
        # 选中的角色已不存在（刚被删除）：退回最近生日的角色；一个都不剩就清空
        fallback = characters[0][0] if characters else None
        if fallback is None:
            selected["en"] = None
            _refresh_detail()
        else:
            _select(fallback)

    # 初次构建卡片
    _build_cards()

    # ---------- 底部说明 ----------
    # 底栏显示角色总数与当前展示的 Top 数量；_apply_lang 刷新文案。
    footer = tk.Label(root, bg=theme.BG, fg=theme.SUBTEXT, font=theme.FONT_META)
    footer.pack(pady=(6, 14))

    # ---------- 开发者模式：主页面下方的「测试时间」控制条（默认隐藏） ----------
    # dev_frame 此时只创建不 pack；开启开发者模式后由 _refresh_dev_bar 插到 footer 之前。
    dev_frame = tk.Frame(root, bg=theme.CARD_BG,
                         highlightbackground=theme.CARD_BORDER, highlightthickness=1)

    dev_title_label = tk.Label(dev_frame, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                               font=theme.FONT_META, anchor="w")
    dev_title_label.pack(fill="x", padx=10, pady=(8, 0))
    dev_time_label = tk.Label(dev_frame, bg=theme.CARD_BG, fg=theme.ACCENT,
                              font=theme.FONT_META, anchor="w")
    dev_time_label.pack(fill="x", padx=10)

    # 滚轮：年 / 月 / 日    时 : 分 : 秒
    # 滚轮候选范围：年份以创建窗口时真实年份为基准取前 5 年到后 10 年，
    # 月 1~12、日 1~31、时 0~23、分/秒 0~59；用户拨动后由 _dev_wheel_changed 约束合法日期。
    _dev_year = clock.now().year
    dev_year_values = list(range(_dev_year - 5, _dev_year + 11))
    dev_wheel_values = {
        "year": dev_year_values,
        "month": list(range(1, 13)),
        "day": list(range(1, 32)),
        "hour": list(range(24)),
        "minute": list(range(60)),
        "second": list(range(60)),
    }
    dev_wheels = {}

    dev_wheel_row = tk.Frame(dev_frame, bg=theme.CARD_BG)
    dev_wheel_row.pack(fill="x", padx=6, pady=(4, 0))

    def _dev_wheel(unit, width):
        """创建一个测试时间滚轮控件并登记到 dev_wheels。

        参数:
            unit: year/month/day/hour/minute/second 之一，决定候选值列表与回调单位。
            width: 滚轮控件宽度（像素）。
        返回:
            新建的 WheelColumn 对象；已 pack 到 dev_wheel_row 并记入 dev_wheels[unit]。
        副作用:
            传入 on_change 包装回调（默认参数 u=unit 固定单位），用户滚动/拖动滚轮时
            调用 _dev_wheel_changed(u, idx)。
        """
        wheel = WheelColumn(dev_wheel_row, dev_wheel_values[unit],
                            width=width, height=72,
                            bg=theme.CARD_BG, accent=theme.ACCENT,
                            dim=theme.SUBTEXT, font=theme.FONT_META,
                            bold_font=theme.FONT_DAYS,
                            # 滚轮回调：把本次变化的单位与索引转发给 _dev_wheel_changed。
                            on_change=lambda idx, u=unit: _dev_wheel_changed(u, idx))
        dev_wheels[unit] = wheel
        wheel.pack(side="left")
        return wheel

    def _dev_sep(text):
        """在测试时间滚轮行中 pack 一个分隔符标签（如 "/" 或 ":"）。

        参数:
            text: 分隔符文本。副作用为创建 Label，无返回值。
        """
        tk.Label(dev_wheel_row, text=text, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                 font=theme.FONT_META, width=1).pack(side="left")

    _dev_wheel("year", 56)
    _dev_sep("/")
    _dev_wheel("month", 34)
    _dev_sep("/")
    _dev_wheel("day", 34)
    tk.Frame(dev_wheel_row, bg=theme.CARD_BG, width=12, height=1).pack(side="left")
    _dev_wheel("hour", 34)
    _dev_sep(":")
    _dev_wheel("minute", 34)
    _dev_sep(":")
    _dev_wheel("second", 34)

    # 快捷拨动区：五个小按钮横向排列并设 expand=True 分配剩余宽度，文字由 _apply_lang 设置。
    dev_shift_row = tk.Frame(dev_frame, bg=theme.CARD_BG)
    dev_shift_row.pack(fill="x", padx=8, pady=(4, 6))
    dev_shift_buttons = {}

    def _dev_small_button(text_key, command):
        """创建开发者控制条的快捷拨动按钮，并登记翻译键以便语言切换时更新文案。

        参数:
            text_key: 文案键（dev_minus_day 等）；这里先不设 text，由 _apply_lang 统一填入。
            command: 点击无参回调。
        返回:
            新建的 tk.Button；已记录到 dev_shift_buttons[text_key] 并 pack 到 dev_shift_row，
            通过 expand=True 与其他小按钮均分横向空间。
        """
        button = tk.Button(dev_shift_row, command=command, bg=theme.BG, fg=theme.ACCENT,
                           activebackground=theme.CARD_BORDER, activeforeground=theme.TEXT,
                           relief="flat", bd=0, font=theme.FONT_META, cursor="hand2",
                           padx=6, pady=3)
        button.pack(side="left", expand=True)
        dev_shift_buttons[text_key] = button
        return button

    def _dev_shift_click(days=0, hours=0):
        """将应用测试时钟按天/小时平移，并刷新主界面。

        参数:
            days: 平移天数，默认 0。
            hours: 平移小时数，默认 0。
        副作用:
            调用 clock.shift(days=days, hours=hours) 修改内存测试偏移（必要时先启用零偏移），
            再调用 _dev_time_changed 重算日期、重建卡片、刷新详情和控制条。无返回值。
        """
        clock.shift(days=days, hours=hours)
        _dev_time_changed()

    def _dev_reset():
        """将测试时钟归零到真实当前时间，同时保持开发者模式开启。

        无参数、无返回值。调用 clock.reset_to_real() 后执行 _dev_time_changed 刷新日期、
        卡片排序、详情和控制条。
        """
        clock.reset_to_real()
        _dev_time_changed()

    # 小按钮回调：分别将测试时间平移 -1/+1 天、-1/+1 小时，或归零到真实当前时间。
    _dev_small_button("dev_minus_day", lambda: _dev_shift_click(days=-1))
    _dev_small_button("dev_plus_day", lambda: _dev_shift_click(days=1))
    _dev_small_button("dev_minus_hour", lambda: _dev_shift_click(hours=-1))
    _dev_small_button("dev_plus_hour", lambda: _dev_shift_click(hours=1))
    _dev_small_button("dev_reset_now", _dev_reset)

    def _dev_time_changed():
        """开发者模式开关或测试时间变化后统一刷新主界面。

        无参数、无返回值。读取 clock.today() 更新缓存的 today 与 today_key；调用 _build_cards
        重排卡片、_apply_lang 刷新文案；存在选中角色时用 _select 恢复选中态与详情；最后
        调用 _refresh_dev_bar 同步底部控制条的显示/隐藏、时间文本和滚轮位置。

        副作用:
            更新日期缓存、重建卡片并刷新多个控件，但不会写角色文件或设置文件。
        """
        # 开发者模式开关或测试时间变化后：重算“今天”，重排卡片并刷新整个界面
        nonlocal today, today_key
        today = clock.today()
        today_key = f"{today.month:02d}-{today.day:02d}"
        _build_cards()
        _apply_lang()
        if selected["en"] is not None:
            _select(selected["en"])
        _refresh_dev_bar()

    def _dev_sync_wheels(now=None):
        """把六个测试时间滚轮静默定位到指定时刻的对应分量。

        参数:
            now: 要同步的 datetime；None 时读取 clock.now()。
        副作用:
            对年、月、日、时、分、秒逐个在候选列表中查找索引，并用
            WheelColumn.set_index(index, notify=False) 更新显示，不触发 on_change；
            某个分量不在候选范围内（ValueError）时跳过。无返回值。
        """
        # 把滚轮位置同步到当前测试时间（静默设置，不反向触发 on_change）
        now = now or clock.now()
        for unit, value in (("year", now.year), ("month", now.month), ("day", now.day),
                            ("hour", now.hour), ("minute", now.minute),
                            ("second", now.second)):
            try:
                index = dev_wheel_values[unit].index(value)
            except ValueError:
                continue
            dev_wheels[unit].set_index(index, notify=False)

    def _dev_wheel_changed(unit, index):
        """用户操作测试时间滚轮时，组合新 datetime 并立即写入应用时钟。

        参数:
            unit: 被改动的分量名（year/month/day/hour/minute/second）。
            index: 该分量滚轮选中的索引。
        行为/副作用:
            索引越界立即返回；读取 clock.now() 的全部现有分量，仅把 unit 替换为候选值；
            使用 calendar.monthrange 限制日期不超过目标年月最大天数；datetime 构造抛出
            ValueError 时返回。成功后调用 clock.set_now(target) 保存新偏移，并调用
            _dev_time_changed 刷新界面。无返回值。
        """
        # 用户滑动滚轮：把当前测试时间的对应分量换成滚轮选中的值后立即生效
        values = dev_wheel_values[unit]
        if not (0 <= index < len(values)):
            return
        now = clock.now()
        parts = {
            "year": now.year, "month": now.month, "day": now.day,
            "hour": now.hour, "minute": now.minute, "second": now.second,
        }
        parts[unit] = values[index]
        max_day = calendar.monthrange(parts["year"], parts["month"])[1]
        parts["day"] = min(parts["day"], max_day)
        try:
            target = datetime(parts["year"], parts["month"], parts["day"],
                              parts["hour"], parts["minute"], parts["second"])
        except ValueError:
            return
        clock.set_now(target)
        _dev_time_changed()

    def _refresh_dev_bar():
        """按开发者模式状态显示或隐藏底部控制条，并同步其时间文本与滚轮。

        无参数、无返回值。开启时读取 clock.now() 更新 dev_time_label，调用 _dev_sync_wheels
        静默同步滚轮，把 dev_frame 以 side="bottom"、before=footer 重新 pack 到页面底部；
        关闭时仅 pack_forget 隐藏，不修改时钟模式本身。

        副作用:
            改变 dev_frame 的布局可见性并更新测试时间标签与滚轮位置。
        """
        # 按开发者模式开关显示 / 隐藏底部控制条，并把滚轮同步到当前测试时间
        if clock.is_dev_mode():
            now = clock.now()
            dev_time_label.config(text=clock.format_now(now))
            _dev_sync_wheels(now)
            dev_frame.pack(side="bottom", fill="x", padx=16, pady=(0, 10),
                           before=footer)
        else:
            dev_frame.pack_forget()

    """# ===== 以下为测试代码：每次点击模拟日期 +1 天，可整体删除 =====
    import datetime as _dt

    class _SimDate(_dt.date):
        offset = 0
        @classmethod
        def today(cls):
            return _dt.date.today() + _dt.timedelta(days=cls.offset)

    def _test_rollover():
        # 每点一次让模拟日期前进 1 天，重建卡片观察跨天重排效果
        _SimDate.offset += 1
        real_date = remainDays.date
        remainDays.date = _SimDate
        try:
            _build_cards()
        finally:
            remainDays.date = real_date
        if selected["en"] is not None:
            _select(selected["en"])
        test_button.config(text=f"测试：+{_SimDate.offset}天")

    test_button = tk.Button(
        root, text="测试：+0天", command=_test_rollover,
        bg=theme.CARD_BG, fg=theme.SUBTEXT,
        activebackground=theme.CARD_BG, activeforeground=theme.TEXT,
        relief="flat", bd=0, font=theme.FONT_META, cursor="hand2", padx=8, pady=2,
    )
    test_button.pack(pady=(0, 6))
    # ===== 测试代码结束 ====="""

    # 应用文案、初始选中最近生日的角色，并启动每秒刷新
    _apply_lang()
    if selected["en"] is not None:
        _select(selected["en"])
    _tick()

    return root


if __name__ == "__main__":
    build_window().mainloop()
