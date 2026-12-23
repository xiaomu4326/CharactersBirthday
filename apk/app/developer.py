"""开发者模式：测试时间切换与主页底部测试控制条。

``DeveloperMixin`` 在主页底部创建一条默认隐藏的测试时间控制条，由设置页的开发者模式
入口切换显示。控制条包含六列 Cupertino 滚轮（年 / 月 / 日 / 时 / 分 / 秒）、按天/小时
前后平移按钮和“恢复当前时间”按钮。测试时间通过 ``clock`` 模块的进程内偏移实现：
``_clock_now()`` 会随真实时间继续走秒，仅对当前应用进程生效，应用重启时由
``reset_dev_clock()`` 清除，不会修改系统时间。

关键属性：

- ``self.dev_bar``：主页底部控制条容器，初始 ``visible=False``，由 ``_refresh_dev_bar``
  按 ``_clock_dev_enabled()`` 显示或隐藏；
- ``self.dev_wheel_values``：各时间分量可供滚轮选择的静态值列表；年份范围在控件初始化
  时以当时的应用年份前后扩展生成；
- ``self.dev_wheel_state``：滚轮当前显示的各时间分量，用于在滑动单列时以当前显示值为
  基准替换一个分量，而不是基于真实时间重算；
- ``self.dev_title``、``self.dev_time_text`` 与 ``self.dev_*_btn``：文案/时间文本和操作
  按钮，其本地化标签由 ``HomeMixin._apply_lang`` 填写。

修改测试时间后会调用 ``_apply_dev_time_change``：重算 ``state['today']`` 与
``state['today_key']``，重建卡片与本地化文案，刷新选中详情和底部时间条，并执行
``_maybe_notify`` 检查新“今天”的应用内生日提示，最后刷新页面。该流程不写角色存储，
也不直接重排系统闹钟。
"""
import calendar
from datetime import datetime
import flet as ft

from .theme import (CARD_BG, CARD_BORDER, TEXT, SUBTEXT, ACCENT,
                   FONT_SUB, FONT_META, _border)
from .clock import (_clock_now, _clock_today, _clock_dev_enabled, _clock_dev_enable,
                   _clock_dev_disable, _clock_dev_set, _clock_dev_shift, _clock_dev_reset)


class DeveloperMixin:
    """开发者测试时间控制条的构建、滚轮交互与状态刷新 Mixin。

    依赖宿主提供 ``self.page``、``self.state``、``self.t``，以及以下协作方法/属性：

    - ``HomeMixin._build_cards``、``_apply_lang``（含其触发的详情刷新）、``_select``、
      ``_maybe_notify``，由 ``_apply_dev_time_change`` 组合调用以同步主页；
    - ``HomeMixin._apply_lang`` 会设置本 Mixin 创建的各按钮与标题的本地化文本；
    - ``SettingsMixin._view_developer`` 显示开关状态并调用 ``_on_dev_toggle``；
    - ``clock`` 模块的 ``_clock_now`` / ``_clock_today`` / ``_clock_dev_enabled`` /
      ``_clock_dev_enable`` / ``_clock_dev_disable`` / ``_clock_dev_set`` /
      ``_clock_dev_shift`` / ``_clock_dev_reset`` 管理进程内测试偏移。

    控件创建后由 ``_init_dev_widgets`` 写入 ``self.dev_*`` 属性，由
    ``HomeMixin._mount_home`` 挂载到主页底部。控件本身不持有持久化状态，测试时间随进程
    重启丢失。
    """

    def _dev_button(self, on_click):
        """创建开发者控制条上的紧凑文本按钮。

        参数:
            on_click: 点击事件回调，接收 Flet 点击事件。

        返回:
            初始文字为空、使用小号强调色文字的 ``ft.TextButton``；具体文案稍后由
            ``_apply_lang`` 按语言填入。

        副作用:
            仅创建控件并绑定回调，不主动更新时间或刷新页面。
        """
        return ft.TextButton(
            content=ft.Text("", size=FONT_META, color=ACCENT),
            style=ft.ButtonStyle(padding=ft.Padding(8, 4, 8, 4)),
            on_click=on_click,
        )

    def _init_dev_widgets(self):
        """创建开发者控制条的所有子控件、滚轮选项与容器。

        初始化标题、当前时间文本、按天/小时平移按钮和恢复按钮；根据当前应用时间生成
        年份选项（当年减 5 到加 10 年）以及月、日、时、分、秒的范围列表。记录
        ``dev_wheel_state`` 后先按当前时间重建六列滚轮，再组装带卡片背景/边框的
        ``self.dev_bar``，其初始 ``visible=False``，等待设置页开关或刷新方法显示。

        返回:
            无返回值。

        副作用:
            在 ``self`` 上创建 ``dev_title``、``dev_time_text``、``dev_wheel_values``、
            ``dev_wheel_state``、``dev_wheel_row``、五个 ``dev_*_btn`` 和 ``dev_bar``
            属性。注册的按钮回调分别调用 ``_on_dev_shift``、``_on_dev_reset`` 或滚轮处理；
            不修改时钟、不刷新页面。调用此方法前宿主需已有可用的 ``self.page`` 和 ``self.t``。
        """
        self.dev_title = ft.Text("", size=FONT_META, weight="bold", color=SUBTEXT)
        self.dev_time_text = ft.Text("", size=FONT_META, color=ACCENT)
        # 四个平移按钮把固定增量交给 _on_dev_shift，点击时相对当前测试偏移累计。
        self.dev_minus_day_btn = self._dev_button(lambda e: self._on_dev_shift(days=-1))
        self.dev_plus_day_btn = self._dev_button(lambda e: self._on_dev_shift(days=1))
        self.dev_minus_hour_btn = self._dev_button(lambda e: self._on_dev_shift(hours=-1))
        self.dev_plus_hour_btn = self._dev_button(lambda e: self._on_dev_shift(hours=1))
        self.dev_reset_btn = self._dev_button(self._on_dev_reset)

        # 滚轮：年 / 月 / 日    时 : 分 : 秒（每列一个 CupertinoPicker）
        _dev_year = _clock_now().year
        self.dev_wheel_values = {
            "year": list(range(_dev_year - 5, _dev_year + 11)),
            "month": list(range(1, 13)),
            "day": list(range(1, 32)),
            "hour": list(range(24)),
            "minute": list(range(60)),
            "second": list(range(60)),
        }
        self.dev_wheel_state = {}   # 滚轮当前显示的时间各分量
        self.dev_wheel_row = ft.Row(
            controls=[],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self._rebuild_dev_wheels(_clock_now())
        self.dev_bar = ft.Container(
            content=ft.Column(
                [
                    self.dev_title,
                    self.dev_time_text,
                    self.dev_wheel_row,
                    ft.Row(
                        [self.dev_minus_day_btn, self.dev_plus_day_btn,
                         self.dev_minus_hour_btn, self.dev_plus_hour_btn,
                         self.dev_reset_btn],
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

    def _dev_wheel_sep(self, text):
        """创建滚轮之间显示的日期/时间分隔符文本。

        参数:
            text: 分隔符字符串（如 ``"/"`` 或 ``":"``）。

        返回:
            使用副文字颜色和小号字体的 ``ft.Text``。

        副作用:
            无，仅构造控件。
        """
        return ft.Text(text, size=FONT_SUB, color=SUBTEXT)

    def _make_dev_wheel(self, unit, width, selected):
        """为指定时间分量创建一列 Cupertino 滚轮。

        参数:
            unit: 分量名，用于读取 ``self.dev_wheel_values[unit]``；应为 year/month/day/
                hour/minute/second 之一。
            width: 滚轮列宽度。
            selected: 初始选中项在值列表中的零基索引。

        返回:
            控件高度 100、单行跨度 28、不循环、带放大镜效果和卡片背景的
            ``ft.CupertinoPicker``。

        副作用:
            注册 ``on_change`` 回调，将用户滑动后的原始数据以 ``(unit, e.data)`` 转发给
            ``_on_dev_wheel_change``；不直接修改时钟或页面。若 ``unit`` 不在
            ``dev_wheel_values`` 中会抛出 ``KeyError``。
        """
        return ft.CupertinoPicker(
            controls=[
                ft.Text(str(v), size=FONT_SUB, color=TEXT,
                        text_align=ft.TextAlign.CENTER)
                for v in self.dev_wheel_values[unit]
            ],
            selected_index=selected,
            item_extent=28,
            height=100,
            width=width,
            looping=False,
            use_magnifier=True,
            magnification=1.08,
            bgcolor=CARD_BG,
            # 用默认参数 u=unit 固定该滚轮所属分量，e.data 原样交给处理器校验与解析。
            on_change=lambda e, u=unit: self._on_dev_wheel_change(u, e.data),
        )

    def _rebuild_dev_wheels(self, now):
        """按给定时间重建六列滚轮并同步 ``dev_wheel_state``。

        参数:
            now: 当前要显示的时间 ``datetime``；其各分量必须落在选项列表中（尤其年份需在
                初始化时生成的年份范围内）。

        返回:
            无返回值。

        副作用:
            更新 ``self.dev_wheel_state`` 的年月日时分秒，并把 ``self.dev_wheel_row.controls``
            整体替换为年/月/日、时:分:秒六列滚轮及分隔符。由于 Flet 的 CupertinoPicker
            只在创建时采用 ``selected_index``，外部时间变化时必须重建才能让滚轮停到正确
            位置；若年份不在列表，``list.index`` 会抛出 ``ValueError``。本方法不调用
            ``page.update()``，由调用方刷新。
        """
        # Flet 的 CupertinoPicker 只在创建时采用 selected_index：外部时间变化后
        # 用新的 selected_index 重建六列滚轮，让滚轮真正滚到对应位置。
        self.dev_wheel_state.update({
            "year": now.year, "month": now.month, "day": now.day,
            "hour": now.hour, "minute": now.minute, "second": now.second,
        })
        idx = {
            "year": self.dev_wheel_values["year"].index(now.year),
            "month": now.month - 1,
            "day": now.day - 1,
            "hour": now.hour,
            "minute": now.minute,
            "second": now.second,
        }
        self.dev_wheel_row.controls = [
            self._make_dev_wheel("year", 62, idx["year"]),
            self._dev_wheel_sep("/"),
            self._make_dev_wheel("month", 42, idx["month"]),
            self._dev_wheel_sep("/"),
            self._make_dev_wheel("day", 42, idx["day"]),
            ft.Container(width=8),
            self._make_dev_wheel("hour", 42, idx["hour"]),
            self._dev_wheel_sep(":"),
            self._make_dev_wheel("minute", 42, idx["minute"]),
            self._dev_wheel_sep(":"),
            self._make_dev_wheel("second", 42, idx["second"]),
        ]

    def _refresh_dev_bar(self, rebuild_wheels=True):
        """根据开发者模式是否开启显示/隐藏控制条并刷新当前时间文本。

        参数:
            rebuild_wheels: 为真时按当前应用时间重建六列滚轮以校正 selected_index；
                默认 ``True``。滑动滚轮触发时间修改时上层可能传 ``False``，避免打断滑动。

        返回:
            无返回值。

        副作用:
            修改 ``self.dev_bar.visible``；关闭开发者模式时直接返回，不清理文本或重建
            滚轮。开启时更新 ``self.dev_time_text.value`` 为补零的
            ``YYYY-MM-DD HH:MM:SS``（使用 ``_clock_now()`` 的测试时间），并按需重建滚轮。
            不调用 ``page.update()``。
        """
        # 开发者模式开启时显示主页面底部控制条，并刷新测试时间显示
        enabled = _clock_dev_enabled()
        self.dev_bar.visible = enabled
        if not enabled:
            return
        now = _clock_now()
        self.dev_time_text.value = (
            f"{now.year:04d}-{now.month:02d}-{now.day:02d} "
            f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}"
        )
        if rebuild_wheels:
            self._rebuild_dev_wheels(now)

    def _apply_dev_time_change(self, rebuild_wheels=True):
        """开发者时间变更后的统一主页刷新入口。

        参数:
            rebuild_wheels: 传给 ``_refresh_dev_bar``，控制是否根据新时间重建滚轮；日期被
                月末收敛时上层会传 ``True`` 以校正显示，否则保留当前滚轮控件减少跳动。

        返回:
            无返回值。

        副作用:
            通过 ``_clock_today()`` 重算“今天”，更新 ``state['today']`` 与 ``MM-DD`` 形式的
            ``state['today_key']``；随后重建主页卡片、应用当前语言文案、若有选中角色则
            重新高亮并刷新详情、刷新开发者控制条、检查应用内生日通知（可能弹 SnackBar），
            最后调用 ``page.update()``。不写本地存储，也不主动重排系统生日闹钟。
        """
        # 开发者模式开关 / 测试时间变化后：重算“今天”，重排卡片并刷新详情与时钟
        new_today = _clock_today()
        self.state["today"] = new_today
        self.state["today_key"] = f"{new_today.month:02d}-{new_today.day:02d}"
        self._build_cards()
        self._apply_lang()
        if self.state["selected"] is not None:
            self._select(self.state["selected"])
        self._refresh_dev_bar(rebuild_wheels)
        self._maybe_notify()
        self.page.update()

    def _on_dev_toggle(self, e=None):
        """切换开发者模式开关并重建当前开发者设置页。

        参数:
            e: 可选的 Flet 点击事件，仅用于接收调用方事件，不参与逻辑。

        返回:
            无返回值。

        副作用:
            根据 ``_clock_dev_enabled()`` 调用 ``_clock_dev_disable`` 或
            ``_clock_dev_enable``（启用时偏移从零开始，仍跟随真实时间走秒），然后执行
            ``_apply_dev_time_change``。若页面栈多于一层，弹出栈顶并压入新构造的
            ``/settings/developer`` 视图，使状态文字与按钮即时更新；最后刷新页面。
            开关状态只影响当前进程，重启应用会恢复关闭。
        """
        # 设置 → 开发者模式：开启 / 关闭；随后用新状态重建当前设置页
        if _clock_dev_enabled():
            _clock_dev_disable()
        else:
            _clock_dev_enable()
        self._apply_dev_time_change()
        if len(self.page.views) > 1:
            self.page.views.pop()
            self.page.views.append(self._settings_view("developer"))
        self.page.update()

    def _on_dev_shift(self, days=0, hours=0):
        """按指定天数和小时平移测试时间并刷新主页。

        参数:
            days: 相对当前测试时间增加的天数，可为负数；默认 0。
            hours: 相对当前测试时间增加的小时数，可为负数；默认 0。

        返回:
            无返回值。

        副作用:
            调用 ``_clock_dev_shift``；若开发者模式尚未开启，该函数会先启用再平移。
            随后调用 ``_apply_dev_time_change`` 重算今日、重建卡片并刷新界面，包含滚轮
            重建与应用内通知检查。
        """
        _clock_dev_shift(days=days, hours=hours)
        self._apply_dev_time_change()

    def _on_dev_reset(self, e=None):
        """把开发者测试偏移归零，恢复跟随真实当前时间。

        参数:
            e: 可选的 Flet 点击事件，不参与逻辑。

        返回:
            无返回值。

        副作用:
            调用 ``_clock_dev_reset``（保持开发者模式开启，仅将调试偏移清零），再通过
            ``_apply_dev_time_change`` 重算 UI 与滚轮；不会关闭开发者模式或隐藏控制条。
        """
        _clock_dev_reset()
        self._apply_dev_time_change()

    def _on_dev_wheel_change(self, unit, raw_index):
        """处理某一列时间滚轮的选择变化并立即应用新的测试时间。

        参数:
            unit: 被滑动的分量名（year/month/day/hour/minute/second）。
            raw_index: 滚轮事件给出的选中索引，通常是字符串；先转为整数再校验范围。

        返回:
            无返回值。

        副作用:
            输入无法转为整数、索引越界或构造的 ``datetime`` 非法时不改状态直接返回。
            否则以 ``self.dev_wheel_state`` 保存的当前显示时间为基准替换对应分量，并按
            目标年月把“日”收敛到该月最大天数（如 1 月 31 日切到 2 月会变为 2 月 28/29
            日）。更新滚轮状态后调用 ``_clock_dev_set(target)`` 设置进程内偏移，并调用
            ``_apply_dev_time_change`` 刷新主页；只有日期被月末收敛时才重建滚轮，
            其余情况保留当前控件以免打断滑动惯性。
        """
        # 用户滑动某个滚轮：以「滚轮当前显示的时间」为基准，替换对应分量后立即生效。
        # 不重建滚轮控件（避免打断滑动惯性）；只有日期被收敛到月末时才重建以校正显示。
        try:
            index = int(raw_index)
        except (TypeError, ValueError):
            return
        values = self.dev_wheel_values[unit]
        if not (0 <= index < len(values)):
            return
        base = dict(self.dev_wheel_state)
        parts = {
            "year": base["year"], "month": base["month"], "day": base["day"],
            "hour": base["hour"], "minute": base["minute"], "second": base["second"],
        }
        parts[unit] = values[index]
        # 月份/年份切换后可能不存在原来的日号，先夹到当月最后一天再构造 datetime。
        max_day = calendar.monthrange(parts["year"], parts["month"])[1]
        clamped = parts["day"] > max_day
        parts["day"] = min(parts["day"], max_day)
        try:
            target = datetime(parts["year"], parts["month"], parts["day"],
                              parts["hour"], parts["minute"], parts["second"])
        except ValueError:
            return
        self.dev_wheel_state.update(parts)
        _clock_dev_set(target)
        self._apply_dev_time_change(rebuild_wheels=clamped)
