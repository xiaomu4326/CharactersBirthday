"""APK 版「生日日历」页面与月历计算：按真实公历日期标注角色生日。

CalendarMixin 提供主页「日历」入口打开的整页月历：
- 周一至周日 7 列，按当月自然周数生成 4~6 行日期格；**每个日期方块都是等大的
  正方形**（边长按页面宽度计算，手机约 48dp，平板封顶 72dp），没有生日的日期与
  前后补位格也占同样大小的正方形；
- 星期标题栏独立固定在页面上方，不随日期滚动；导航/统计下方是**独立可上下滚动
  的日期网格**（Column scroll=AUTO + expand），内容超出视口时只滚动日期区域；
- 每格上方为日号，下方在对应日期格内列出当天生日的角色显示名（手机小方块最多
  展示 2 位、较宽方块最多 3 位，其余概括为 calendar_more）；今天格使用浅蓝底与
  强调色粗边框，有生日的日期使用强调色日号、名字与边框；
- 带生日的日期格可点击：当天只有 1 位角色时，点击日期格空白/日号直接返回主页面并
  自动选中该角色；当天有多位角色时，点击日期格空白/日号先弹出模态角色选择窗口
  列出当天全部角色，点选其中一位后再返回主页面并选中（同日角色超过 5 位时角色
  列表可上下滑动）；点击具体角色名仍直接选中被点击的那位角色。选中后主页下拉框、
  卡片高亮和详情倒计时同步到该角色；
- 顶部可切换上个月 / 下个月，或「回到本月」；页面只读取当前内存角色数据
  （BIRTHDAYS / NAMES / state['all']），不写存储、不改语言。

真实日期过滤（与桌面版 app/calendarView.py 同一规则）：
- 只收录月份等于当前显示月份、且日号在 calendar.monthrange(year, month)[1]
  之内的生日；因此 08-32 等设定上的「虚拟生日」永不显示，02-29 只在闰年 2 月
  出现（平年 2 月只有 28 天）；非法/缺失生日自动忽略。
- 「今天」高亮使用 clock._clock_today()（开发者模式测试时间下会随测试时间变化）。
"""

import calendar

import flet as ft

from .clock import _clock_today
from .data import BIRTHDAYS, NAMES
from .theme import (BG, HEADER_BG, HEADER_FG, CARD_BG, CARD_BORDER, TEXT, SUBTEXT,
                    ACCENT, ACCENT_TODAY, FONT_NAME, FONT_SUB, FONT_META, _border)


def _parse_month_day(raw_birthday):
    """把 "MM-DD" 生日文本宽松解析成 (month, day)；格式不符返回 None。

    参数:
        raw_birthday: 预期为 "MM-DD" 的字符串（允许 "M-D" 这类不补零形式）。
    返回:
        (month, day) 或 None；非字符串、拆分段数不是 2、含非整数或月份不在
        1..12、日不在 1..32 时返回 None。纯函数，不访问状态/存储。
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
    """生成某年某月的月历网格（周一为第一列，7 列/行）。

    参数:
        year: 公历年份整数。
        month: 月份 1..12。
    返回:
        list[list[date | None]]：内层每行 7 项依次为周一..周日；属于当月的
        日期为 datetime.date，前后补位为 None。通常 4~6 行；非法年月由
        calendar 抛出异常。纯计算，无副作用。
    """
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
    return [[day if day.month == month else None for day in week] for week in weeks]


def month_birthday_entries(year, month, birthday_data, names, order=None):
    """收集某年某月真实日期上的生日角色，保留键名与显示名（按角色顺序分组）。

    参数:
        year: 当前显示的公历年份，用于判断该年 2 月是否有 29 日。
        month: 当前显示的月份 1..12。
        birthday_data: 键名 -> "MM-DD" 生日文本的映射（只读）。
        names: 键名 -> 显示名映射；缺键时回退键名。
        order: 可选角色键名顺序（APK 使用 state['all']）；None 时按
            birthday_data 的插入顺序。只遍历 birthday_data 中存在的键。
    返回:
        dict[int, list[tuple[str, str]]]：日号 -> 当天角色的 (键名, 显示名) 列表
        （保持 order 顺序、键去重）。仅保留 birth_month == month 且
        birth_day <= 当月真实天数（calendar.monthrange(year, month)[1]）的条目；
        所以 08-32 等不存在的日期不会被收录，02-29 只在闰年 2 月（29 天）被收录；
        非法/缺失生日忽略。键名用于点击日历后回主页定位并选中角色，显示名用于标注。
    """
    days_in_month = calendar.monthrange(year, month)[1]
    keys = list(order) if order is not None else list(birthday_data.keys())
    grouped = {}
    seen = set()
    for key in keys:
        if key in seen or key not in birthday_data:
            continue
        seen.add(key)
        parsed = _parse_month_day(birthday_data.get(key))
        if parsed is None:
            continue
        birth_month, birth_day = parsed
        if birth_month != month or birth_day > days_in_month:
            continue
        grouped.setdefault(birth_day, []).append((key, names.get(key, key)))
    return grouped


def month_birthdays(year, month, birthday_data, names, order=None):
    """收集某年某月真实日期上的生日角色显示名（month_birthday_entries 的简版）。

    参数与 month_birthday_entries 相同；返回 dict[int, list[str]]：日号 -> 显示名
    列表。只返回名字、不暴露键名，供统计/显示或测试使用；日期过滤规则完全一致。
    """
    entries = month_birthday_entries(year, month, birthday_data, names, order)
    return {day: [name for _key, name in items] for day, items in entries.items()}


class CalendarMixin:
    """APK 生日日历页的导航、月历渲染与翻月交互 Mixin。

    依赖宿主提供 ``self.page``、``self.state['all']``、``self.state['lang']``、
    ``self.t``、``self._push_page`` 与 ``self._page``（HomeMixin/UiMixin）。
    本 Mixin 不写客户端存储，也不修改角色数据或页面栈已有根视图；日历页只通过
    ``page.views`` 入栈/替换最顶层页面，返回时由 HomeMixin._pop_page 弹回主页。
    """

    def _month_title(self, year, month):
        """返回当前语言的年月标题（英文用月份英文名，中日文用 ``YYYY年M月``）。"""
        if self.state.get("lang") == "en":
            return f"{calendar.month_name[month]} {year}"
        return f"{year}年{month}月"

    def _open_calendar(self):
        """主页「日历」按钮入口：按应用当前时钟打开本月生日日历整页。

        无参数、无返回值。读取 _clock_today()（受开发者模式测试时间影响）获取
        当前年月，调用 ``_view_calendar`` 构建整页并通过 ``_push_page`` 压栈；
        不修改角色数据/存储；重复打开会再压入一页日历（由返回键逐层弹出）。
        """
        today = _clock_today()
        self._push_page(self._view_calendar(today.year, today.month))

    def _pick_character_from_calendar(self, key):
        """从日历点击生日日期/角色名后返回主页面并自动选中该角色。

        参数:
            key: 要选中的角色键名。若键已不在 ``state['all']``（当前有效角色列表）
                中则直接返回，不弹错也不改变页面栈。

        返回:
            无返回值。

        副作用:
            从 ``page.views`` 栈顶连续弹出所有 route 为 ``/calendar`` 的日历页
            （翻月时日历页是原地替换的，因此通常只弹出一层，最终回到主页根视图）；
            随后调用 HomeMixin._select(key) 同步 state['selected']、下拉框值、卡片
            高亮与详情倒计时，最后调用 ``page.update()`` 刷新页面。不写任何存储、
            不修改角色数据、生日或收藏。
        """
        if key not in self.state["all"]:
            return
        # 只弹出日历页，保留主页根视图；若异常地没有日历页则仍会选中并刷新当前页。
        while len(self.page.views) > 1 and getattr(self.page.views[-1], "route", None) == "/calendar":
            self.page.views.pop()
        self._select(key)
        self.page.update()

    def _show_calendar_character_chooser(self, entries, year, month, day):
        """当天有多位生日角色时，在日历页上弹出模态角色选择窗口。

        参数:
            entries: 当天的 (角色键名, 显示名) 列表（按角色顺序），包含因方块
                大小被折叠显示的角色，保证当天所有寿星都可选。
            year/month/day: 被点击日期，仅用于生成提示语。

        返回:
            无返回值。

        副作用:
            通过 ``page.show_dialog`` 显示一个 ``ft.AlertDialog``：标题为
            calendar_choose_title，正文为带日期和人数占位符的 calendar_choose_prompt，
            随后每个当天角色一个按钮（点击调用 _choose_calendar_character）与一个
            「取消」按钮（只关闭弹窗，仍停留在日历页）。弹窗正文为紧凑的外层
            Column（tight=True、宽 280dp）：提示语固定在上方；当日角色超过 5 位时，
            角色按钮单独放进固定高度 240dp（约 5 行）的内层 Column(scroll=AUTO)，
            可用手指上下滑动查看其余角色，避免弹窗超出屏幕；5 位及以内角色按钮直接
            跟在外层 Column 中，不出现滚动区域。标题、提示语与取消按钮均不随角色
            列表滚动。不修改任何角色数据、选中状态或页面栈。
        """
        option_buttons = []
        for char_key, display_name in entries:
            option_buttons.append(ft.TextButton(
                content=ft.Text(display_name, size=FONT_SUB, color=ACCENT),
                # 默认参数捕获角色键名，避免循环结束后所有按钮都指向最后一位角色。
                on_click=lambda e, _key=char_key: self._choose_calendar_character(_key),
            ))
        prompt_text = ft.Text(self.t("calendar_choose_prompt", year=year, month=month,
                                      day=day, n=len(entries)),
                              size=FONT_SUB, color=TEXT)
        # 外层正文始终紧凑（tight=True 防止 Flet 默认撑满弹窗高度造成大片空白），固定宽度
        # 280dp 让提示语换行和角色按钮宽度一致；提示语永远位于滚动列表之外保持固定。
        if len(entries) > 5:
            # 超过 5 位角色：仅角色按钮进入内层固定高度滚动区（240dp 约容纳 5 行），
            # 滚动区域不含提示语，因此滑动列表时提示语、标题与取消按钮都不会移动。
            options_column = ft.Column(
                option_buttons, spacing=4, scroll=ft.ScrollMode.AUTO, height=240,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
            content_controls = [prompt_text, options_column]
            content_spacing = 6
        else:
            # 5 位及以内：角色按钮直接跟随提示语排列，无需滚动，弹窗按内容自然收缩。
            content_controls = [prompt_text] + option_buttons
            content_spacing = 4
        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(self.t("calendar_choose_title"), size=FONT_NAME,
                          weight="bold", color=TEXT),
            content=ft.Column(
                content_controls, spacing=content_spacing,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                tight=True, width=280,
            ),
            actions=[
                ft.TextButton(
                    content=ft.Text(self.t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    # 取消只关闭选择弹窗并留在日历页面，不改变选中角色或页面栈。
                    on_click=lambda e: self.page.pop_dialog(),
                ),
            ],
        )
        self.page.show_dialog(dialog)

    def _choose_calendar_character(self, key):
        """在日历多角色选择弹窗中点选角色：关闭弹窗后按标准流程回主页选中。

        参数:
            key: 选中的角色键名。无返回值。先调用 ``page.pop_dialog()`` 关闭选择
            弹窗，再委托 ``_pick_character_from_calendar`` 弹出日历页、同步主页
            选中状态（下拉框/卡片/详情）并刷新页面；不写存储、不修改角色数据。
        """
        self.page.pop_dialog()
        self._pick_character_from_calendar(key)

    def _activate_calendar_day(self, entries, year, month, day):
        """点击日期格空白或日号时的统一入口：1 位直接选中，多位弹选择窗口。

        参数:
            entries: 当天全部 (角色键名, 显示名) 列表；空列表直接返回。
            year/month/day: 被点击日期，供多角色选择窗口显示提示。
        副作用:
            len(entries) == 1 时调用 _pick_character_from_calendar 直接回主页并选中；
            大于 1 时调用 _show_calendar_character_chooser 弹选择窗口；不写存储。
        """
        if not entries:
            return
        if len(entries) == 1:
            self._pick_character_from_calendar(entries[0][0])
        else:
            self._show_calendar_character_chooser(entries, year, month, day)

    def _show_calendar_month(self, year, month):
        """切换到指定年月：重建日历页并替换栈顶（若栈顶不是日历则压栈）。

        参数:
            year: 目标公历年份。
            month: 目标月份 1..12。
        副作用:
            新建 ``_view_calendar(year, month)``；当前最上层页面 route 为
            ``/calendar`` 时原地替换它，避免翻月无限堆栈；否则压入新页；最后调用
            ``page.update()`` 刷新。不写存储、不改变选中角色。
        """
        view = self._view_calendar(year, month)
        if self.page.views and getattr(self.page.views[-1], "route", None) == "/calendar":
            self.page.views[-1] = view
        else:
            self._push_page(view)
        self.page.update()

    def _shift_calendar_month(self, year, month, delta):
        """按 delta（-1 上个月 / +1 下个月）计算跨年后的目标月份并切换。

        通过 ``year * 12 + (month - 1) + delta`` 做进位/借位，再 divmod 拆回
        年份与 0 基月份；随后委托 ``_show_calendar_month`` 重建页面。
        """
        total = year * 12 + (month - 1) + delta
        new_year, zero_based_month = divmod(total, 12)
        self._show_calendar_month(new_year, zero_based_month + 1)

    def _view_calendar(self, year, month):
        """构建某年某月的生日日历整页（route ``/calendar``）。

        参数:
            year: 要显示的年份。
            month: 要显示的月份 1..12。

        返回:
            由 ``UiMixin._page(scroll=False)`` 包装的 ``ft.View``，顶部为返回箭头 +
            日历标题；内容从上到下依次为：上月/年月标题/下月导航行、本月生日计数 +
            回到本月按钮、**固定不滚动的星期标题栏**、**独立可上下滚动的日期网格**。
            日期网格每格固定为 ``cell_size × cell_size`` 正方形：边长按 page.width
            计算并限制在 40~72 dp，确保手机、平板以及月份切换时方块大小一致；空补位
            格也是同边长透明方块。每个日期格显示日号与当天角色显示名（小方块最多 2 位、
            较宽方块最多 3 位，其余显示 calendar_more）。带生日的日期格可点击：单角色
            日期点击日期格本体/日号直接回主页选中；多角色日期点击日期格本体/日号会先
            弹出 _show_calendar_character_chooser 选择窗口列出当天全部角色，点选后再
            回主页选中；具体角色名用 GestureDetector 单独响应并直接选中被点击的那一位。

        副作用:
            仅读取当前内存 BIRTHDAYS / NAMES / state['all']、page.width 与
            _clock_today()；不修改任何数据。按钮回调通过 _shift_calendar_month /
            _show_calendar_month 重建日历页。今天格浅蓝底 + ACCENT 粗边框；有生日
            日期用强调色日号、名字与边框；日期网格的滚动不会移动星期栏。
        """
        today = _clock_today()
        weeks = month_weeks(year, month)
        birthday_entries = month_birthday_entries(year, month, BIRTHDAYS, NAMES, self.state["all"])
        total = sum(len(v) for v in birthday_entries.values())

        # 正方形边长：页面内容宽度 = page.width - 左右各 16 内边距；7 列之间共 6 个 4dp 间距。
        # 下限 40dp 保证极小窗口仍可读，上限 72dp 防止平板/横屏方块过大；同一次页面构建
        # 内所有日期格（含空补位）共用同一 cell_size，所以始终等大且为 1:1 正方形。
        try:
            page_width = float(self.page.width or 400)
        except (TypeError, ValueError):
            page_width = 400.0
        cell_size = max(40, min(72, int((page_width - 32 - 6 * 4) // 7)))
        # 手机小方块（<56dp）只放 2 个角色名 + 折叠计数，避免日号与文字撑出正方形；
        # 较宽方块（平板/横屏）可显示 3 个名字。
        max_names = 2 if cell_size < 56 else 3
        name_size = 8 if cell_size >= 44 else 7

        weekdays = self.t("calendar_weekdays").split()
        # 防御性兜底：语言资源异常/缺键时仍保证 7 列星期头可显示。
        if len(weekdays) != 7:
            weekdays = ["一", "二", "三", "四", "五", "六", "日"]
        # 固定星期标题：每格宽度与下方日期方块完全相同（cell_size），居中排列严格对齐。
        weekday_row = ft.Row(
            [
                ft.Container(
                    content=ft.Text(label, size=FONT_META, weight="bold",
                                    color=HEADER_FG, text_align=ft.TextAlign.CENTER),
                    width=cell_size, height=28, alignment=ft.Alignment.CENTER,
                    bgcolor=HEADER_BG, border_radius=6,
                    padding=ft.Padding(0, 2, 0, 2),
                )
                for label in weekdays
            ],
            spacing=4, alignment=ft.MainAxisAlignment.CENTER,
        )

        rows = []
        for week in weeks:
            cells = []
            for day in week:
                if day is None:
                    # 前后补位格：与日期格同为 cell_size×cell_size 的透明正方形，保持七列对齐。
                    cells.append(ft.Container(width=cell_size, height=cell_size))
                    continue
                day_entries = birthday_entries.get(day.day, [])
                names_here = [name for _key, name in day_entries]
                first_key = day_entries[0][0] if day_entries else None
                is_today = day == today
                cell_bg = "#EAF0F7" if is_today else CARD_BG
                border_color = ACCENT if (is_today or names_here) else CARD_BORDER
                day_color = ACCENT_TODAY if is_today else (
                    ACCENT if names_here else TEXT)
                cell_items = [
                    ft.Text(str(day.day), size=FONT_SUB if cell_size >= 54 else FONT_META,
                            weight="bold" if (is_today or names_here) else "normal",
                            color=day_color, text_align=ft.TextAlign.CENTER,
                            max_lines=1),
                ]
                # 日号下方标注角色显示名：强制单行 + 省略号，竖屏手机最多 2 位、宽屏最多 3 位。
                # 每个名字包在 GestureDetector 中：同一天有多位角色时点具体名字就选中该角色；
                # 点名字以外区域（日号/空白/折叠计数）由外层 Container 选中当天第一位角色。
                for char_key, display_name in day_entries[:max_names]:
                    name_content = ft.Text(
                        display_name, size=name_size, color=ACCENT, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER,
                    )
                    cell_items.append(ft.GestureDetector(
                        content=name_content,
                        on_tap=lambda e, _key=char_key: self._pick_character_from_calendar(_key),
                    ))
                if len(names_here) > max_names:
                    cell_items.append(ft.Text(
                        self.t("calendar_more", n=len(names_here) - max_names),
                        size=max(7, name_size - 1), color=SUBTEXT,
                        max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                        text_align=ft.TextAlign.CENTER,
                    ))
                cell_kwargs = dict(
                    content=ft.Column(cell_items, spacing=0,
                                      horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    width=cell_size, height=cell_size, bgcolor=cell_bg,
                    border=_border(2 if is_today else 1, border_color),
                    border_radius=8, padding=ft.Padding(2, 2, 2, 2),
                    alignment=ft.Alignment.TOP_CENTER,
                )
                # 只有带生日的日期可点击；默认参数捕获当天全部角色元组与日期，翻月
                # 重建后仍指向正确角色：1 位直接回主页选中，多位弹出角色选择窗口。
                if first_key is not None:
                    cell_kwargs["on_click"] = (
                        lambda e, _entries=tuple(day_entries), _y=year, _m=month, _d=day.day:
                            self._activate_calendar_day(_entries, _y, _m, _d)
                    )
                cells.append(ft.Container(**cell_kwargs))
            rows.append(ft.Row(cells, spacing=4, alignment=ft.MainAxisAlignment.CENTER,
                               vertical_alignment=ft.CrossAxisAlignment.START))

        nav_row = ft.Row(
            [
                ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, icon_color=ACCENT,
                              tooltip=self.t("calendar_prev"),
                              on_click=lambda e: self._shift_calendar_month(year, month, -1)),
                ft.Text(self._month_title(year, month), size=FONT_NAME, weight="bold",
                        color=TEXT, expand=True, text_align=ft.TextAlign.CENTER),
                ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, icon_color=ACCENT,
                              tooltip=self.t("calendar_next"),
                              on_click=lambda e: self._shift_calendar_month(year, month, 1)),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4,
        )
        summary_row = ft.Row(
            [
                ft.Text(self.t("calendar_summary", n=total), size=FONT_SUB,
                        color=SUBTEXT, expand=True),
                ft.TextButton(
                    content=ft.Text(self.t("calendar_today"), size=FONT_META, color=ACCENT),
                    on_click=lambda e: self._show_calendar_month(today.year, today.month),
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        # 只有日期网格可滚动并占满剩余高度：Column(expand=True, scroll=AUTO) 放在
        # _page(scroll=False) 的固定列中，星期栏在它上方保持置顶，翻月时新页面回到顶部。
        date_grid = ft.Column(
            rows, spacing=4, scroll=ft.ScrollMode.AUTO, expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

        return self._page(
            self.t("calendar_title"),
            [
                nav_row,
                summary_row,
                weekday_row,
                date_grid,
            ],
            "/calendar",
            scroll=False,
        )
