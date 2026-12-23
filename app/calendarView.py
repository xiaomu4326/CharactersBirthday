"""桌面版「生日日历」窗口：等大正方形日期格、可滚动日期区与固定星期栏。

职责：
- 以周一为一周第一列生成某年某月月历（固定 7 列，按自然周数生成 4~6 行）。
- 每个日期格固定为 96×96 像素的正方形（列间距 4 像素），所有月份/每一天大小
  完全一致，不会因该日有没有生日角色或月份周数改变格子尺寸。
- 最上方星期标题（一~日）独立于日期滚动区固定置顶；日期区域使用 Canvas +
  纵向滚动条，内容超过可视高度时可滚轮/拖动滚动条上下滑动；月份切换时回到顶部。
- 今天格浅蓝底 + 强调色粗边框；有生日的日期强调日号、角色名与边框；每个日期
  数字下方列出当天角色显示名（最多 3 位，超出用 calendar_more 概括）。
- 仅收录该年该月真实存在日期上的生日：8 月 32 日等「虚拟生日」永不显示；
  2 月 29 日只在闰年 2 月出现；非法/缺失生日忽略。

数据来源与边界：
- 本模块不直接读写用户数据文件，由调用方传入 birthday_data（键名 -> "MM-DD"）、
  names（键名 -> 显示名）与 order（角色展示顺序，通常为主界面 all_characters）。
- 不修改应用语言、角色数据或时钟；"今天"由调用方传入的 date 决定（主窗口传
  clock.today()，因此开发者模式测试时间也能正确高亮）。底部「关闭」按钮优先
  固定在窗口底部，窗口高度变化不会遮挡它；Esc 与关闭按钮销毁月历窗口。
"""

import calendar
import tkinter as tk

from . import theme

# 日期方块固定尺寸（像素）：宽=高=96，四周各留 2 像素内边距形成 4 像素视觉间距。
# 7 列总宽 = 7 × (96 + 2×2) = 700 像素，星期标题栏与日期网格共用此宽度以严格对齐。
_CELL_SIZE = 96
_CELL_PAD = 2
_GRID_WIDTH = 7 * (_CELL_SIZE + 2 * _CELL_PAD)
# 正方形下方留给角色名的字号（7 磅）：单行可容纳默认最长 9 字符的日文名而不换行。
_NAME_FONT = ("Microsoft YaHei UI", 7)


def _parse_month_day(raw_birthday):
    """把生日文本宽松解析为 (month, day)，仅格式不符时返回 None。

    参数:
        raw_birthday: 预期为 "MM-DD" 的字符串；也接受 "M-D" 这类不补零文本。
    返回:
        (month, day) 二元组；非字符串、分段数量不对、无法转整数或月份不在
        1..12、日不在 1..32 时返回 None。不读取文件、不依赖当前年份。
    """
    if not isinstance(raw_birthday, str):
        return None
    try:
        month, day = (int(part) for part in raw_birthday.split("-"))
    except (TypeError, ValueError):
        return None
    if not (1 <= month <= 12) or not (1 <= day <= 32):
        return None
    return month, day


def month_weeks(year, month):
    """生成某年某月的月历网格（周一为第一列）。

    参数:
        year: 公历年份整数。
        month: 月份 1..12。
    返回:
        list[list[date | None]]：每个内层列表恰好 7 项，对应周一至周日；
        属于当月的日期填入 datetime.date，前后补位格为 None。行数由
        calendar.Calendar(firstweekday=0).monthdatescalendar 决定，通常为
        4~6 行。非法年份/月份由 calendar 抛出 ValueError/IllegalMonthError。
    """
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
    return [[day if day.month == month else None for day in week] for week in weeks]


def month_birthdays(year, month, birthday_data, names, order=None):
    """收集某年某月真实日期上的生日角色。

    参数:
        year: 正在显示的公历年份，用于判定 2 月天数等真实日期边界。
        month: 正在显示的月份 1..12。
        birthday_data: 角色键名到生日文本 "MM-DD" 的映射（只读）。
        names: 角色键名到显示名的映射；缺失时用键名本身兜底。
        order: 可选角色键名顺序（如主界面 all_characters）；为 None 时按
            birthday_data 的插入顺序遍历。只处理在 birthday_data 中的键。
    返回:
        dict[int, list[str]]：日号 -> 当天生日的显示名列表（保持 order 顺序）。
        只收录 month 与显示月份相同且 1 <= day <= 当月真实天数
        （calendar.monthrange(year, month)[1]）的条目；因此 08-32 等不存在的
        日期永远被跳过，02-29 只在闰年 2 月（当月 29 天）出现。非法/缺失
        生日忽略。纯函数，不修改输入、不访问文件或时钟。
    """
    days_in_month = calendar.monthrange(year, month)[1]
    keys = list(order) if order is not None else list(birthday_data.keys())
    grouped = {}
    seen = set()
    for key in keys:
        if key in seen:
            continue
        seen.add(key)
        parsed = _parse_month_day(birthday_data.get(key))
        if parsed is None:
            continue
        birth_month, birth_day = parsed
        if birth_month != month or birth_day > days_in_month:
            continue
        grouped.setdefault(birth_day, []).append(names.get(key, key))
    return grouped


def month_title(year, month, lang="zh"):
    """生成月历标题文案：中文/日文用「YYYY年M月」，英文用英文月名 + 年份。"""
    if lang == "en":
        return f"{calendar.month_name[month]} {year}"
    return f"{year}年{month}月"


def _shorten_name(name, limit=9):
    """把过长的自定义角色名截断成单行短名，确保 96×96 正方形内不挤占其他行。

    参数:
        name: 角色显示名文本。
        limit: 保留的最大字符数（默认 9，恰好覆盖内置最长名「クレア・フランソワ」）。
    返回:
        不超过 limit 个字符的文本；更长时保留前 limit-1 个字符并加省略号「…」。
    """
    name = str(name)
    return name if len(name) <= limit else name[:limit - 1] + "…"


def open_calendar(parent, translator, birthday_data, names, order=None, today=None):
    """打开桌面版生日日历窗口并返回其 Toplevel 控件。

    窗口布局（从上到下）：
        标题栏（生日日历）→ 月份导航（上个月 / 年月标题 / 回到本月 + 下个月）
        → 本月生日统计 → **固定的星期标题栏（一~日）** → **可滚动日期网格**
        （每格固定 96×96 正方形）→ 固定底部的「关闭」按钮。日期区独立滚动，
        星期标题不随日期移动；窗口高度变化只会改变滚动视口大小，不影响方块尺寸。

    参数:
        parent: 父 Tk 窗口（主窗口 root），月历据此居中。
        translator: 已加载当前语言的 Translator 对象，使用其 translate() 与 lang。
        birthday_data: 当前角色生日映射（键名 -> "MM-DD"）；不修改该映射。
        names: 当前显示名映射；缺少键时用键名兜底。
        order: 可选角色键名顺序；为 None 时使用 birthday_data 的顺序。
        today: 可选的当前日期 date 对象（主窗口传 clock.today()，便于测试
            指定日期）；为 None 时使用系统本地日期。
    返回:
        新建的 tk.Toplevel 窗口对象；关闭后该窗口销毁。
    副作用:
        创建 Tk 顶层窗口、月历控件与滚动条，并调用 grab_set 捕获输入；关闭时
        释放 grab。翻月/回到本月只重建固定正方形网格并重置滚动位置，不写磁盘、
        不改变主窗口状态与语言。鼠标滚轮可上下滚动日期区；Esc 与关闭按钮销毁窗口。
    """
    from datetime import date as _date

    t = translator.translate
    if today is None:
        today = _date.today()
    win = tk.Toplevel(parent)
    win.title(t("calendar_title"))
    win.configure(bg=theme.BG)
    try:
        win.transient(parent)
    except tk.TclError:
        pass
    # 固定宽度足够容纳 7 列 96px 方块 + 间距 + 滚动条；高度默认 760，可按屏幕缩小。
    win.minsize(760, 560)
    state = {"year": today.year, "month": today.month}

    # 顶部深色标题栏与主窗口标题栏风格一致。
    header = tk.Frame(win, bg=theme.HEADER_BG)
    header.pack(fill="x")
    tk.Label(header, text=t("calendar_title"), bg=theme.HEADER_BG,
             fg=theme.HEADER_FG, font=theme.FONT_TITLE).pack(pady=12)

    # 底部「关闭」按钮先以 side="bottom" 预占窗口底部空间：Tk 的 pack 在空间不足时
    # 会先裁掉后布局伸出的控件，因此必须先于可伸展的 body 布局，保证任意缩放下按钮都可见。
    footer = tk.Frame(win, bg=theme.BG)
    footer.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
    tk.Button(footer, text=t("btn_close"), command=win.destroy,
              bg=theme.CARD_BG, fg=theme.ACCENT, activebackground=theme.CARD_BORDER,
              activeforeground=theme.ACCENT, relief="flat", bd=1,
              highlightthickness=1, highlightbackground=theme.CARD_BORDER,
              font=theme.FONT_SUB, cursor="hand2", padx=16, pady=5).pack(side="right")

    # 主体占据标题栏与底部按钮之间的剩余空间；窗口变矮时由日期滚动区缩小视口。
    body = tk.Frame(win, bg=theme.BG)
    body.pack(fill="both", expand=True, padx=16, pady=(12, 6))

    def _nav_button(parent_widget, text, command):
        """创建与主界面配色一致的扁平导航按钮并返回控件。"""
        return tk.Button(
            parent_widget, text=text, command=command,
            bg=theme.CARD_BG, fg=theme.ACCENT, activebackground=theme.CARD_BORDER,
            activeforeground=theme.ACCENT, relief="flat", bd=1,
            highlightthickness=1, highlightbackground=theme.CARD_BORDER,
            font=theme.FONT_SUB, cursor="hand2", padx=12, pady=5,
        )

    # 导航行：左=上个月，中=当前年月标题，右=回到本月 + 下个月。
    nav = tk.Frame(body, bg=theme.BG)
    nav.pack(fill="x")
    prev_button = _nav_button(nav, f"◀ {t('calendar_prev')}", lambda: _shift(-1))
    prev_button.pack(side="left")
    next_button = _nav_button(nav, f"{t('calendar_next')} ▶", lambda: _shift(1))
    next_button.pack(side="right")
    # 用 lambda 延迟按名查找：_go_today 定义在下方，创建按钮时还不能直接引用函数对象。
    today_button = _nav_button(nav, t("calendar_today"), lambda: _go_today())
    today_button.pack(side="right", padx=(0, 8))
    month_label = tk.Label(nav, bg=theme.BG, fg=theme.TEXT, font=theme.FONT_NAME)
    month_label.pack(side="left", fill="x", expand=True)

    summary_label = tk.Label(body, bg=theme.BG, fg=theme.SUBTEXT, font=theme.FONT_META)
    summary_label.pack(fill="x", pady=(8, 0))

    # 固定星期栏与滚动日期区放入同一列容器 calendar_frame：容器宽度 = 日期网格 700px
    # + 滚动条实际宽度，整体在 body 中水平居中；星期栏靠左占 700px、Canvas 可用宽度
    # 同样是 700px，因此星期标题与下方日期列在像素级严格对齐（不会因滚动条宽度偏移）。
    calendar_frame = tk.Frame(body, bg=theme.BG)
    calendar_frame.pack(anchor="center", fill="y", expand=True, pady=(8, 0))

    # 星期标题栏独立于滚动区之外，固定置顶；宽度与日期网格完全一致（700 像素）。
    weekday_host = tk.Frame(calendar_frame, bg=theme.BG, width=_GRID_WIDTH, height=30)
    # 子控件由 grid 管理，必须关闭 grid 几何传播，否则外层 Frame 会被压缩到 672×23，
    # 导致星期标题比下方 700 像素宽的日期列窄、列位置错位。
    weekday_host.grid_propagate(False)
    weekday_host.pack(side="top", anchor="w", pady=(0, 4))

    # 日期滚动区：Canvas 承载一个内部 Frame（日期网格）；右侧纵向滚动条始终可见。
    scroll_host = tk.Frame(calendar_frame, bg=theme.BG)
    scroll_host.pack(side="top", fill="both", expand=True)
    grid_canvas = tk.Canvas(scroll_host, bg=theme.BG, highlightthickness=0, bd=0,
                            width=_GRID_WIDTH)
    grid_scrollbar = tk.Scrollbar(scroll_host, orient="vertical", command=grid_canvas.yview)
    grid_canvas.configure(yscrollcommand=grid_scrollbar.set)
    grid_scrollbar.pack(side="right", fill="y")
    grid_canvas.pack(side="left", fill="both", expand=True)
    grid_inner = tk.Frame(grid_canvas, bg=theme.BG)
    grid_window = grid_canvas.create_window((0, 0), window=grid_inner, anchor="nw")

    def _center_grid(_event=None):
        """把 700 像素宽的日期网格在 Canvas 中线水平居中（响应画布尺寸变化）。"""
        canvas_width = grid_canvas.winfo_width()
        offset_x = max(0, (canvas_width - _GRID_WIDTH) // 2)
        grid_canvas.coords(grid_window, offset_x, 0)

    grid_canvas.bind("<Configure>", _center_grid)

    def _shift(delta):
        """切换到相邻月份：delta 为 -1（上个月）或 +1（下个月）。

        通过总月数 year*12 + (month-1) + delta 做进位/借位，正确处理跨年；
        随后只调用 _render_month 重绘并重置滚动到顶部，不自动改变窗口尺寸。
        """
        total = state["year"] * 12 + (state["month"] - 1) + delta
        new_year, zero_based_month = divmod(total, 12)
        state["year"] = new_year
        state["month"] = zero_based_month + 1
        _render_month()

    def _go_today():
        """回到 today 所在月份（不改变 today 值，仅更新当前显示年月）。"""
        state["year"] = today.year
        state["month"] = today.month
        _render_month()

    def _render_month():
        """按 state 中的年月重建固定星期栏与正方形日期网格，并重置滚动位置。

        无参数、无返回值。副作用：销毁并重建 weekday_host 与 grid_inner 的子控件；
        每个日期格固定为 96×96 像素（不随内容/月份变化）；更新滚动区域高度并把
        Canvas 滚回顶部；今天格浅蓝底 + 强调边框，有生日日期强调日号、名字与边框。
        """
        year, month = state["year"], state["month"]
        month_label.config(text=month_title(year, month, translator.lang))
        for child in weekday_host.winfo_children():
            child.destroy()
        for child in grid_inner.winfo_children():
            child.destroy()

        weekdays = t("calendar_weekdays").split()
        # 防御性兜底：若语言资源缺失或格式损坏，仍保证 7 列星期头可显示。
        if len(weekdays) != 7:
            weekdays = ["一", "二", "三", "四", "五", "六", "日"]
        # 固定星期标题：每格与下方日期方块同宽（96 像素）并同样左右各留 2 像素间距，
        # 因此 7 个标题与 7 列日期方块在像素级严格对齐。
        for col, weekday_name in enumerate(weekdays):
            weekday_box = tk.Frame(weekday_host, bg=theme.HEADER_BG,
                                   width=_CELL_SIZE, height=28)
            # 标题框内部用 pack 放文字，关闭 pack 传播才能固定为 96×28 的方块宽度。
            weekday_box.pack_propagate(False)
            weekday_box.grid(row=0, column=col, padx=_CELL_PAD, pady=0, sticky="nsew")
            tk.Label(weekday_box, text=weekday_name, bg=theme.HEADER_BG,
                     fg=theme.HEADER_FG, font=theme.FONT_META).pack(fill="both", expand=True)
        for col in range(7):
            weekday_host.columnconfigure(col, weight=0, minsize=_CELL_SIZE)

        weeks = month_weeks(year, month)
        birthdays = month_birthdays(year, month, birthday_data, names, order)
        total = sum(len(v) for v in birthdays.values())
        summary_label.config(text=t("calendar_summary", n=total))
        for row_index, week in enumerate(weeks):
            for col_index, day in enumerate(week):
                if day is None:
                    # 补位格同样保持 96×96 正方形占位，只是背景透明无内容。
                    empty = tk.Frame(grid_inner, bg=theme.BG,
                                     width=_CELL_SIZE, height=_CELL_SIZE)
                    empty.grid(row=row_index, column=col_index, padx=_CELL_PAD,
                               pady=_CELL_PAD, sticky="nsew")
                    continue
                day_names = birthdays.get(day.day, [])
                is_today = day == today
                # 今天：浅蓝底 + ACCENT 粗边框（2 像素）；有生日：强调色边框。
                cell_bg = "#EAF0F7" if is_today else theme.CARD_BG
                border_color = theme.ACCENT if (is_today or day_names) else theme.CARD_BORDER
                cell = tk.Frame(grid_inner, bg=cell_bg, width=_CELL_SIZE, height=_CELL_SIZE,
                                highlightthickness=2 if is_today else 1,
                                highlightbackground=border_color, highlightcolor=border_color,
                                bd=0)
                # 禁止子控件撑大 Date Frame，保证每一天、每一月都是 96×96 正方形。
                cell.pack_propagate(False)
                cell.grid(row=row_index, column=col_index, padx=_CELL_PAD,
                          pady=_CELL_PAD, sticky="nsew")
                day_color = theme.ACCENT_TODAY if is_today else (
                    theme.ACCENT if day_names else theme.TEXT)
                tk.Label(cell, text=str(day.day), bg=cell_bg, fg=day_color,
                         font=theme.FONT_META, anchor="w").pack(
                             fill="x", padx=5, pady=(3, 0))
                # 日期数字下方逐行列出当天角色名：最多 3 位，超出概括为 calendar_more。
                # 使用较小字号并截断过长自定义名，确保单行显示、不撑破正方形。
                for display_name in day_names[:3]:
                    tk.Label(cell, text=_shorten_name(display_name), bg=cell_bg,
                             fg=theme.ACCENT, font=_NAME_FONT, anchor="w").pack(
                                 fill="x", padx=5, pady=(1, 0))
                if len(day_names) > 3:
                    tk.Label(cell, text=t("calendar_more", n=len(day_names) - 3),
                             bg=cell_bg, fg=theme.SUBTEXT, font=_NAME_FONT,
                             anchor="w").pack(fill="x", padx=5, pady=(1, 0))

        for col in range(7):
            grid_inner.columnconfigure(col, weight=0, minsize=_CELL_SIZE)
        # 网格尺寸由行数固定为 rows × (96+4)，超出视口高度时通过 Canvas 滚动查看。
        grid_height = len(weeks) * (_CELL_SIZE + 2 * _CELL_PAD)
        grid_inner.update_idletasks()
        grid_canvas.itemconfigure(grid_window, width=_GRID_WIDTH, height=grid_height)
        grid_canvas.configure(scrollregion=(0, 0, _GRID_WIDTH, grid_height))
        # 每次翻月/回到本月都回到当月顶部，避免保留上一个月的滚动位置。
        grid_canvas.yview_moveto(0.0)
        _center_grid()

    def _on_mousewheel(event):
        """鼠标滚轮上下滚动日期网格（星期栏与底部按钮保持不动）。"""
        delta = getattr(event, "delta", 0)
        if delta:
            grid_canvas.yview_scroll(int(-delta / 120), "units")

    _render_month()

    # 固定窗口宽度 760、默认高度 760（小屏自动封顶）；日期区独立滚动，月份切换不改变窗口尺寸。
    win.update_idletasks()
    width = 760
    screen_w, screen_h = win.winfo_screenwidth(), win.winfo_screenheight()
    height = min(760, max(560, screen_h - 90))
    x = max(0, min(parent.winfo_rootx() + (parent.winfo_width() - width) // 2,
                   screen_w - width))
    y = max(0, min(parent.winfo_rooty() + (parent.winfo_height() - height) // 2,
                   screen_h - height - 50))
    win.geometry(f"{width}x{height}+{x}+{y}")
    # Esc 关闭与点击关闭按钮等价；鼠标滚轮在窗口任意位置滚动日期区。
    win.bind("<Escape>", lambda event: win.destroy())
    win.bind("<MouseWheel>", _on_mousewheel)
    try:
        win.grab_set()
    except tk.TclError:
        pass
    return win
