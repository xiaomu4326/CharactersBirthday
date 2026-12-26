"""Flet 通用控件与页面骨架：顶栏、整页、设置条目、操作按钮、角色搜索选择器和结果弹窗。

本模块提供 ``UiMixin``，由 ``BirthdayApp`` 多重继承并与其他功能 Mixin 组合。它只负责
构造可复用的界面控件和页面骨架，不直接读写角色数据或持久化存储；实际的数据校验、
写盘和通知排期由传入回调所属的宿主方法完成。

主要接口与协作关系：

- ``_page_appbar`` / ``_page``：为设置子页生成统一顶栏与可滚动整页容器；返回操作委托给
  宿主的 ``_pop_page``，页面路由字符串用于压入 Flet 的 ``page.views`` 页面栈。
- ``_settings_entry`` / ``_action_button``：生成设置菜单行和主操作按钮，点击行为完全由
  ``on_click`` 回调决定。
- ``_make_character_search``：生成可筛选的角色选择器。内部用局部字典保存候选池和当前
  选中键，通过闭包返回控件、选中值读取函数与候选刷新函数；搜索是同步的内存筛选，不会
  修改角色数据。
- ``_show_result_dialog``：以模态 ``AlertDialog`` 统一展示成功或失败结果，点击“确定”
  只关闭弹窗。

本 Mixin 依赖宿主提供 ``self.page``（Flet 页面）和 ``self.t``（按 ``self.state['lang']``
取本地化文案），并可通过 ``self._pop_page`` 参与页面栈导航。控件构造本身通常不触发
``page.update()``；交互回调在改变控件状态后会显式刷新页面。
"""
import flet as ft

from .data import NAMES
from .theme import (BG, HEADER_BG, HEADER_FG, CARD_BG, CARD_BORDER, TEXT, SUBTEXT,
                   ACCENT, ERROR, FONT_SUB, FONT_NAME, FONT_META, _border)
from .birthdayCore import _search_characters


class UiMixin:
    """通用界面构造与交互 Mixin。

    自身不保存跨页面状态；所有控件状态都绑定到传入的控件实例或闭包内的局部字典。
    宿主（``BirthdayApp``）需提供：

    - ``self.page``：当前 Flet 页面，用于更新界面和显示对话框；
    - ``self.t(text_key, **kwargs)``：读取当前语言的文案并填充占位符；
    - ``self._pop_page()``：顶栏返回按钮触发的页面栈回退方法。

    主要协作方法包括 ``_page``、``_settings_entry``、``_action_button``、
    ``_make_character_search`` 与 ``_show_result_dialog``，分别供主页、设置页、角色管理
    页、数据传输页和角色操作结果提示复用。
    """

    def _page_appbar(self, title):
        """构造统一的整页顶栏，带返回箭头和本地化提示。

        参数:
            title: 顶栏标题控件（通常为已设置样式的 ``ft.Text``）。

        返回:
            ``ft.AppBar`` 实例。点击返回箭头时调用宿主的 ``_pop_page()``。

        副作用:
            仅创建控件并注册点击回调；实际页面更新由回调内的 ``_pop_page`` 完成。
        """
        # 每个整页统一的顶栏：返回箭头 + 标题
        return ft.AppBar(
            title=title,
            bgcolor=HEADER_BG,
            color=HEADER_FG,
            leading=ft.IconButton(
                icon=ft.Icons.ARROW_BACK,
                icon_color=HEADER_FG,
                tooltip=self.t("btn_back"),
                # 返回箭头统一交给宿主弹栈，具体更新由 _pop_page 完成。
                on_click=lambda e: self._pop_page(),
            ),
        )

    def _page(self, title, controls, route, spacing=12, scroll=True):
        """把标题和内容列表包装成带统一顶栏、背景与内边距的整页。

        参数:
            title: 页面标题文本，用于生成顶栏中的 ``ft.Text``。
            controls: 页面内容控件列表，按顺序放入可滚动列。
            route: Flet 视图路由字符串，供页面栈导航和设置页重建逻辑识别。
            spacing: 内容控件之间的垂直间距，默认 12。
            scroll: 默认 True，整页内容超出时可上下滚动；日历页传 False，
                让导航/星期栏保持固定，仅由页内的日期网格自己滚动。

        返回:
            配置好的 ``ft.View``。内容位于 ``ft.SafeArea`` 中，列横向拉伸并占满可用空间；
            视图带 ``on_confirm_pop`` 回调，配合 ``page.on_view_pop`` 处理系统返回手势。

        副作用:
            无持久化或数据修改；返回按钮的导航副作用由 ``_page_appbar`` 注册的回调触发。
        """
        # 整页骨架：顶栏 + 内容列；默认整页可滚动，日历页关闭整页滚动以固定星期栏。
        # on_confirm_pop 是 Flet 1.0.5 的必要兼容参数：不设置时，Android 返回手势遇到
        # 上层打开的对话框/菜单会把底下的整页一起弹出（同时触发 view_pop 与对话框关闭）；
        # 设置该回调后，Flet 会先交给 Navigator.maybePop 关闭最顶层对话框，再次返回才弹出
        # 本页并触发 page.on_view_pop，由宿主 _on_system_view_pop 同步移除 page.views 中的视图。
        return ft.View(
            route=route,
            on_confirm_pop=self._confirm_view_pop,
            appbar=self._page_appbar(
                ft.Text(title, size=FONT_SUB, weight="bold", color=HEADER_FG)
            ),
            controls=[
                ft.SafeArea(
                    content=ft.Column(
                        controls,
                        spacing=spacing,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        scroll=ft.ScrollMode.AUTO if scroll else None,
                        expand=True,
                    ),
                    expand=True,
                )
            ],
            bgcolor=BG,
            padding=ft.Padding(16, 12, 16, 16),
        )

    async def _confirm_view_pop(self, e):
        """允许当前整页在系统返回手势/返回键确认后正常弹出。

        参数:
            e: Flet 传给 ``View.on_confirm_pop`` 的控件事件；``e.control`` 为待弹出的
                当前 ``ft.View``（旧版本客户端可能直接传入视图对象）。

        返回:
            无返回值（异步协程由 Flet 事件循环调度）。

        副作用:
            调用当前视图的 ``confirm_pop(True)`` 向客户端确认允许弹出；实际从
            ``page.views`` 移除以及刷新页面仍由随后的 ``_on_system_view_pop`` /
            ``_pop_page`` 完成，本方法不修改业务数据或存储。若当前 Flet 客户端直接
            走 Navigator 弹出而不调用本回调，也不会影响正常返回。
        """
        view = getattr(e, "control", None) or e
        confirm = getattr(view, "confirm_pop", None)
        if confirm is not None:
            await confirm(True)

    def _settings_entry(self, text, color, on_click):
        """构造设置菜单中的一行可点击卡片。

        参数:
            text: 条目显示的本地化文字。
            color: 文字颜色（普通条目用主文字色，危险操作可用错误色）。
            on_click: 点击时调用的事件回调，接收 Flet 点击事件。

        返回:
            带卡片背景、圆角、边框和内边距的 ``ft.Container``。

        副作用:
            仅绑定回调，不主动执行操作或刷新页面。
        """
        # 设置菜单里的一行
        return ft.Container(
            content=ft.Text(text, size=FONT_SUB, color=color),
            bgcolor=CARD_BG,
            border=_border(1, CARD_BORDER),
            border_radius=8,
            padding=ft.Padding(14, 12, 14, 12),
            on_click=on_click,
        )

    def _action_button(self, text, on_click, color=ACCENT):
        """构造页面底部或表单区域使用的主操作文本按钮。

        参数:
            text: 按钮显示的本地化标签。
            on_click: 点击回调，接收 Flet 点击事件。
            color: 按钮文字颜色，默认使用强调色 ``ACCENT``。

        返回:
            带卡片色背景、圆角边框和加粗文字样式的 ``ft.TextButton``。

        副作用:
            仅创建控件并绑定回调；是否写存储、弹窗或导航由 ``on_click`` 决定。
        """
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

    def _make_character_search(self, candidates, initial_key, label_text, on_choose=None):
        """搜索式角色选择器：输入键名或显示名称实时筛选，点结果选中。

        返回 (controls, get_selected, refresh)：
        - controls: [搜索框, 匹配结果列表, 已选择提示]
        - get_selected(): 当前选中的键名（没有候选时为 None）
        - refresh(keys, select_key=None): 候选变化后重建（删除 / 改名后），并清空搜索

        参数:
            candidates: 初始可选的内部角色键名序列；内部会复制为新的列表，不修改调用方。
            initial_key: 期望初始选中的键；不在候选池时回退到首个候选或 ``None``。
            label_text: 搜索输入框的标签文案。
            on_choose: 可选的选中回调，在用户点击某条结果并更新控件后调用，参数为键名。

        返回:
            三元组：控件列表（搜索框、结果列、已选提示）、读取当前选中键的无参闭包、
            刷新候选池的 ``refresh`` 函数。

        副作用:
            搜索、选择和刷新都会修改闭包内状态和控件；搜索与点击结果会立即调用
            ``self.page.update()`` 刷新界面。无匹配时显示提示而非抛错；本函数不校验
            键对应的实际角色数据，调用方负责传入有效候选。
        """
        pool = {"keys": list(candidates)}
        # initial_key 无效时优先选第一个候选；空候选池则保持未选中，供调用方显示空数据提示。
        chosen = {"key": initial_key if initial_key in pool["keys"] else (
            pool["keys"][0] if pool["keys"] else None)}

        def _selected_text(en):
            """生成“已选/未选”提示文案。

            参数:
                en: 当前选中的键名或 ``None``。

            返回:
                ``None`` 时返回本地化未选择提示；否则返回带显示名称与键名的格式化文案。
               名称缺失时用键名本身兜底，不修改任何控件。
            """
            if en is None:
                return self.t("search_not_selected")
            return self.t("search_selected", name=NAMES.get(en, en), key=en)

        selected_text = ft.Text(_selected_text(chosen["key"]), size=FONT_META,
                                color=ACCENT)
        # 结果区：超过 5 个匹配时固定为约 5 行高并在内部上下滚动，其余匹配不会铺满页面
        results_column = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)

        def _choose(en):
            """确认用户点选的角色并更新选择器显示。

            参数:
                en: 被点击结果对应的角色键名。

            返回:
                无返回值。

            副作用:
                写入闭包中的 ``chosen``，刷新已选提示，清空搜索文字并移除结果控件、
                取消固定结果高度；若提供 ``on_choose`` 则回调以通知宿主（例如回填编辑框），
                最后调用 ``page.update()``。回调异常不会被本函数捕获。
            """
            chosen["key"] = en
            selected_text.value = _selected_text(en)
            search_field.value = ""
            results_column.controls.clear()
            results_column.height = None
            if on_choose is not None:
                on_choose(en)
            self.page.update()

        def _on_search_change(e):
            """响应搜索框变化，实时列出匹配角色并重建结果区。

            参数:
                e: Flet 输入事件；若为 ``None`` 则从搜索框当前 ``value`` 读取查询词。

            返回:
                无返回值。

            副作用:
                清空旧结果并调用 ``_search_characters`` 对当前候选池做规范化匹配；
                有结果时添加计数行和可点击结果项，超过 5 条时把结果列高度固定为 232，
                让结果区内部滚动；无结果时显示无匹配提示；最后刷新页面。不会改动当前
                已选键，也不会写存储或调用 ``on_choose``。
            """
            query = (e.control.value or "") if e is not None else (search_field.value or "")
            results_column.controls.clear()
            results_column.height = None
            if query.strip():
                found = _search_characters(query, pool["keys"], NAMES)
                if found:
                    many = len(found) > 5
                    results_column.controls.append(ft.Text(
                        self.t("search_results_more" if many else "search_results",
                          n=len(found)),
                        size=FONT_META, color=SUBTEXT))
                    for en in found:
                        # 用默认参数 k=en 固定本次循环的角色键，避免所有点击都选中最后一项。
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
                        self.t("search_no_match"), size=FONT_META, color=SUBTEXT))
            self.page.update()

        search_field = ft.TextField(
            label=label_text,
            hint_text=self.t("search_placeholder"),
            text_size=FONT_SUB,
            color=TEXT,
            border_color=CARD_BORDER,
            filled=True,
            fill_color=CARD_BG,
            on_change=_on_search_change,
        )

        def refresh(keys, select_key=None):
            """替换候选池并校正当前选中键，同时清空搜索与结果区。

            参数:
                keys: 新的候选键序列；内部复制为列表，允许外部继续修改原序列。
                select_key: 期望选中的键；仅当它存在于新候选池时生效。

            返回:
                刷新后的当前选中键（无候选时为 ``None``）。

            副作用:
                更新闭包的候选池与选中状态、已选提示文字，清空搜索框、结果控件及结果列
                固定高度。不调用 ``page.update()``，也不触发 ``on_choose``，由调用方决定
                何时刷新页面。
            """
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

        # 先用初始候选初始化提示与搜索框，随后把控件和读取/刷新闭包交给调用方。
        refresh(candidates, initial_key)
        # 无参 getter 通过闭包读取最新的 chosen["key"]，调用方拿到的不是值快照。
        return [search_field, results_column, selected_text], (lambda: chosen["key"]), refresh

    def _names_preview(self, keys, limit=4):
        """把角色键名列表压缩为适合摘要/确认框显示的显示名短串。

        参数:
            keys: 角色英文键名序列；不修改原序列。
            limit: 最多完整显示的名称数量，默认 4。
        返回:
            用 ", " 连接的显示名（名称缺失回退键名）；为空时返回空串；超过 limit
            时追加 " … (+N)" 表示未展开数量，避免多选很多角色时摘要或确认框过长。
        """
        keys = list(keys)
        text = ", ".join(NAMES.get(key, key) for key in keys[:limit])
        if len(keys) > limit:
            text += f" … (+{len(keys) - limit})"
        return text

    def _make_character_multi_picker(self, candidates, initial_keys=None, label_text=None,
                                     on_change=None):
        """搜索式角色多选器：搜索框 + 可滚动复选框列表 + 全选/清空操作。

        用于删除角色页批量选择。与 ``_make_character_search`` 的单选列表不同，这里每个
        候选是一个 ``ft.Checkbox``，已选集合独立于当前搜索结果保存，因此输入搜索词筛选
        时不会丢失被隐藏的已选项。

        参数:
            candidates: 初始候选角色键名序列；内部复制为候选池，不修改调用方列表。
            initial_keys: 初始已选键名序列；仅保留存在于候选池中的键，默认空（不预选）。
            label_text: 搜索输入框的标签文案。
            on_change: 可选无参回调；用户勾选/取消复选框、全选或清空导致已选集合变化
                后调用（不传事件参数）；搜索过滤本身不改变选择，不会调用它。

        返回:
            ``(controls, get_selected_keys, refresh, select_all, clear_selection)``：
            - controls: [搜索框, 已选摘要文本, 复选框列表 Column, 全选/清空按钮行]；
            - get_selected_keys(): 按候选池顺序返回当前已选键名列表（可能为空）；
            - refresh(keys, select_keys=None): 替换候选池、清空搜索并重建列表；
              ``select_keys`` 不为 None 时用它重置已选（仅保留新池中有效键），否则
              仅剔除已不在新池中的旧已选项；返回刷新后的已选列表；不调用 ``on_change``；
            - select_all(): 选中当前搜索过滤后的可见结果（matches），刷新摘要并触发回调；
            - clear_selection(): 清空全部已选（含被搜索隐藏的项），刷新摘要并触发回调。

        副作用:
            构建时创建控件并写入初始摘要/列表，不调用 ``page.update()``；用户交互
            （勾选、搜索、全选、清空）会刷新对应控件并调用 ``page.update()``；无磁盘 I/O。
        """
        pool = {"keys": list(candidates)}
        selected = {key for key in (initial_keys or []) if key in pool["keys"]}
        matches = {"keys": list(pool["keys"])}

        summary_text = ft.Text("", size=FONT_META, color=ACCENT)
        list_column = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, height=None)

        def _selected_keys():
            """按候选池顺序返回当前已选键名列表（只读，无副作用）。"""
            return [en for en in pool["keys"] if en in selected]

        def _summary():
            """生成已选摘要文案：未选择显示提示，否则显示数量与名称预览。"""
            keys = _selected_keys()
            if not keys:
                return self.t("delete_selected_none")
            return self.t("delete_selected_count", n=len(keys),
                          names=self._names_preview(keys))

        def _rebuild_list():
            """按当前 matches 重建复选框列表，保持每个复选框反映已选集合。

            无结果时显示“没有找到匹配的角色”（查询非空）或“没有可删除的角色”（空池），
            不固定高度；有结果时逐项创建 Checkbox 并使用默认参数绑定键名避免闭包晚绑定，
            超过 6 项时固定列表视口高度为 240 以便内部滚动。无返回值。
            """
            list_column.controls.clear()
            found = matches["keys"]
            if not found:
                query = (search_field.value or "").strip()
                list_column.controls.append(ft.Text(
                    self.t("search_no_match") if query else self.t("no_characters"),
                    size=FONT_META, color=SUBTEXT))
                list_column.height = None
                return
            for en in found:
                list_column.controls.append(ft.Checkbox(
                    label=f"{NAMES.get(en, en)} · {en}",
                    value=en in selected,
                    on_change=lambda e, k=en: _toggle(e, k),
                ))
            # 超过 6 行时限制高度并启用内部滚动，避免 31+ 个角色把整页撑得过长。
            list_column.height = 240 if len(found) > 6 else None

        def _on_search_change(e):
            """响应搜索词变化：空查询列出全部候选，否则按规范化匹配更新 matches 并重绘。"""
            query = (e.control.value or "") if e is not None else (search_field.value or "")
            matches["keys"] = (_search_characters(query, pool["keys"], NAMES)
                               if query.strip() else list(pool["keys"]))
            _rebuild_list()
            self.page.update()

        search_field = ft.TextField(
            label=label_text,
            hint_text=self.t("search_placeholder"),
            text_size=FONT_SUB,
            color=TEXT,
            border_color=CARD_BORDER,
            filled=True,
            fill_color=CARD_BG,
            on_change=_on_search_change,
        )

        def _toggle(e, key):
            """单个复选框勾选/取消：更新已选集合、摘要并通知页面。"""
            if e.control.value:
                selected.add(key)
            else:
                selected.discard(key)
            summary_text.value = _summary()
            if on_change is not None:
                on_change()
            self.page.update()

        def refresh(keys, select_keys=None):
            """替换候选池并校正已选集合，清空搜索后重建列表与摘要。

            参数:
                keys: 新候选键名序列（复制保存）。
                select_keys: 为 None 时保留仍在新池中的旧已选；否则以其中有效键重置
                    已选集合（传 [] 即清空）。
            返回:
                刷新后按新候选池顺序排列的已选键名列表。不调用 on_change/page.update。
            """
            pool["keys"] = list(keys)
            valid = set(pool["keys"])
            if select_keys is not None:
                selected.clear()
                selected.update(key for key in select_keys if key in valid)
            else:
                selected.intersection_update(valid)
            search_field.value = ""
            matches["keys"] = list(pool["keys"])
            _rebuild_list()
            summary_text.value = _summary()
            return _selected_keys()

        def select_all():
            """选中当前搜索过滤后的全部可见候选，刷新摘要并通知页面。"""
            selected.update(matches["keys"])
            _rebuild_list()
            summary_text.value = _summary()
            if on_change is not None:
                on_change()
            self.page.update()

        def clear_selection():
            """清空全部已选角色（包括搜索隐藏项），刷新摘要并通知页面。"""
            selected.clear()
            _rebuild_list()
            summary_text.value = _summary()
            if on_change is not None:
                on_change()
            self.page.update()

        # 两个操作按钮复用同一组闭包函数，保证与复选框/搜索共享同一份 selected 状态。
        selection_buttons = ft.Row(
            [
                ft.TextButton(
                    content=ft.Text(self.t("select_all"), size=FONT_META, color=ACCENT),
                    on_click=lambda e: select_all(),
                ),
                ft.TextButton(
                    content=ft.Text(self.t("clear_selection"), size=FONT_META, color=SUBTEXT),
                    on_click=lambda e: clear_selection(),
                ),
            ],
            spacing=8,
        )
        # 初始化：建立候选副本与复选框；初始选择为空时摘要显示未选择提示。
        refresh(candidates, initial_keys)
        controls = [search_field, summary_text, list_column, selection_buttons]
        return controls, _selected_keys, refresh, select_all, clear_selection

    def _show_result_dialog(self, success, message):
        """展示统一的角色数据操作结果弹窗。

        参数:
            success: 为真时使用本地化成功标题和主文字色，否则使用失败标题和错误色。
            message: 弹窗正文（通常是已完成本地化与占位符填充的结果说明）。

        返回:
            无返回值。

        副作用:
            调用 ``self.page.show_dialog`` 显示模态 ``ft.AlertDialog``；确认按钮只调用
            ``self.page.pop_dialog()`` 关闭对话框，不触发重试、回滚或导航。
        """
        # 角色数据操作结束后的统一弹窗：无论成功还是失败都提示
        title = self.t("op_success_title") if success else self.t("op_fail_title")
        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=CARD_BG,
                title=ft.Text(title, size=FONT_NAME, weight="bold",
                              color=(TEXT if success else ERROR)),
                content=ft.Text(message, size=FONT_SUB, color=TEXT),
                actions=[
                    ft.TextButton(
                        content=ft.Text(self.t("btn_ok"), size=FONT_SUB, color=ACCENT),
                        # 点击确认只关闭当前对话框，业务副作用已由调用方完成。
                        on_click=lambda e: self.page.pop_dialog(),
                    ),
                ],
            )
        )
