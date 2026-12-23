"""角色管理的设置子页：添加、修改、删除。

``CharacterViewMixin`` 只负责构建设置菜单下的三个角色管理页面及其输入控件、候选搜索器
和点击回调；真正的字段规范化、存储写入、内存数据更新、失败提示和系统提醒调整
由 ``CharacterMixin`` 的 ``_commit_add``、``_commit_edit``、``_confirm_delete`` /
``_commit_delete`` 完成。

视图依赖的共享状态：

- ``self.state['all']``：当前全部角色键名（含收藏优先排序），用于生成编辑/删除候选；
- ``self.state['selected']``：主页当前选中的角色，用作编辑/删除页的初始候选（若仍存在）；
- ``BIRTHDAYS`` / ``NAMES``：当前内存角色生日与显示名；编辑页回填字段时直接读取它们。

三个页面的路由分别是 ``/settings/add``、``/settings/edit``、``/settings/delete``，均通过
``UiMixin._page`` 生成标准顶栏和可滚动内容。按钮回调通过 ``page.run_task`` 调度异步保存
或删除确认，不自行执行持久化。保存/删除成功后会重建主页卡片并按需刷新当前页控件或候选。
"""
import flet as ft

from .data import BIRTHDAYS, NAMES
from .theme import TEXT, SUBTEXT, ACCENT, ERROR, CARD_BG, CARD_BORDER, FONT_SUB, FONT_META
from .birthdayCore import _all_characters


class CharacterViewMixin:
    """添加、修改、删除角色设置子页的界面构建 Mixin。

    本 Mixin 不维护自己的实例状态，页面中的输入框、错误提示和搜索选择器均是局部变量，
    由闭包在回调期间保持引用。宿主需提供：

    - ``self.page`` 与 ``self.state``：分别用于页面更新/任务调度和读取角色候选状态；
    - ``self.t``：按当前语言取字段标签、按钮文字与校验提示；
    - ``UiMixin`` 的 ``_page``、``_action_button``、``_make_character_search``、
      ``_show_result_dialog``；
    - ``CharacterMixin`` 的 ``_commit_add``、``_commit_edit``、``_confirm_delete``，
      分别完成校验、写存储、刷新界面、弹窗和通知排期；
    - ``self.page.run_task``：将异步保存/删除逻辑交给 Flet 事件循环执行。

    三个视图方法均返回新的 ``ft.View``，每次打开设置子页都会重新构造以反映最新语言和候选。
    """

    def _view_add(self):
        """构造“添加角色”页面及保存按钮。

        创建键名、显示名称、生日三个输入框和错误提示文本；键名输入框自动聚焦，生日框
        显示格式提示。点击保存时通过 ``page.run_task`` 调用 ``_commit_add``，并把
        ``stay_open=lambda: None`` 传入，使其成功后清空输入并留在当前添加页（而非退回
        上一页）；校验失败或存储异常由 ``_commit_add`` 在页面内标记错误并弹窗。

        返回:
            路由为 ``/settings/add`` 的 ``ft.View``。

        副作用:
            仅创建控件和注册回调；不会立即读取/修改数据，也不等待异步保存任务。
        """
        key_field = ft.TextField(label=self.t("field_key"), text_size=FONT_SUB,
                                 color=TEXT, border_color=CARD_BORDER,
                                 filled=True, fill_color=CARD_BG,
                                 autofocus=True)
        name_field = ft.TextField(label=self.t("field_name"), text_size=FONT_SUB,
                                  color=TEXT, border_color=CARD_BORDER,
                                  filled=True, fill_color=CARD_BG,
                                  hint_text=self.t("hint_name_default"))
        birthday_field = ft.TextField(label=self.t("field_birthday"),
                                      text_size=FONT_SUB,
                                      color=TEXT, border_color=CARD_BORDER,
                                      filled=True, fill_color=CARD_BG,
                                      hint_text=self.t("hint_birthday_format"))
        error_text = ft.Text("", size=FONT_META, color=ERROR)

        return self._page(
            f"{self.t('settings')} · {self.t('add_character')}",
            [
                key_field,
                name_field,
                birthday_field,
                error_text,
                self._action_button(
                    self.t("btn_save"),
                    # 保存按钮只调度异步新增；空操作 stay_open 让成功后清空表单并留在本页。
                    lambda e: self.page.run_task(
                        self._commit_add, key_field, name_field,
                        birthday_field, error_text, lambda: None,
                    ),
                ),
            ],
            "/settings/add",
        )

    def _view_edit(self):
        """构造“编辑角色”页面，支持搜索选人、回填字段并保存修改。

        先确定初始候选：沿用主页当前选中的角色（仅当其仍在 ``state['all']`` 中），否则
        取候选列表第一项，列表为空时为 ``None``。搜索器选择角色后调用嵌套的
        ``_fill_edit_fields`` 将当前键名、显示名、生日填入输入框并清除旧错误提示；
        初始也会按同一初始候选回填一次。

        点击保存时先确认存在有效的原角色且在 ``BIRTHDAYS`` 中，再由
        ``page.run_task`` 调度 ``_commit_edit``。保存成功后会调用嵌套的 ``_after_edit``：
        用 ``state['all']`` 重建候选并回填修改后的新键与字段，停留在编辑页。若当前没有
        任何角色，页面显示“无数据”提示，保存时也会给出未选择提示。

        返回:
            路由为 ``/settings/edit`` 的 ``ft.View``，包含搜索选择器、三个字段、错误提示
            与保存按钮。

        副作用:
            构造时读取 ``state['all']``、``state['selected']``、``BIRTHDAYS``、``NAMES``；
            回调中的实际保存、存储与系统提醒由 ``_commit_edit`` 负责，本方法不直接写数据。
        """
        initial = self.state["selected"] if self.state["selected"] in self.state["all"] else (
            self.state["all"][0] if self.state["all"] else None
        )

        def _fill_edit_fields(en):
            """把指定角色的当前数据填入编辑表单并清空错误提示。

            参数:
                en: 角色键名；为假值时三个字段都置空字符串。

            返回:
                无返回值。

            副作用:
                修改闭包捕获的 ``key_field``、``name_field``、``birthday_field`` 和
                ``error_text`` 的 ``value``；名称按 ``NAMES.get(en, en)`` 兜底，生日读取
                ``BIRTHDAYS.get(en, '')``。不调用 ``page.update()``。
            """
            # 把选中角色的当前信息填进输入框
            key_field.value = en or ""
            name_field.value = NAMES.get(en, en) if en else ""
            birthday_field.value = BIRTHDAYS.get(en, "") if en else ""
            error_text.value = ""

        edit_search_controls, get_edit_selected, refresh_edit_search = self._make_character_search(
            self.state["all"], initial, self.t("edit_pick"),
            # 选择搜索结果即回填对应角色的键名、名称与生日。
            on_choose=lambda en: _fill_edit_fields(en),
        )
        key_field = ft.TextField(label=self.t("field_key"), text_size=FONT_SUB,
                                 color=TEXT, border_color=CARD_BORDER,
                                 filled=True, fill_color=CARD_BG)
        name_field = ft.TextField(label=self.t("field_name"), text_size=FONT_SUB,
                                  color=TEXT, border_color=CARD_BORDER,
                                  filled=True, fill_color=CARD_BG,
                                  hint_text=self.t("hint_name_default"))
        birthday_field = ft.TextField(label=self.t("field_birthday"),
                                      text_size=FONT_SUB,
                                      color=TEXT, border_color=CARD_BORDER,
                                      filled=True, fill_color=CARD_BG,
                                      hint_text=self.t("hint_birthday_format"))
        error_text = ft.Text("", size=FONT_META, color=ERROR)

        _fill_edit_fields(get_edit_selected())
        if not self.state["all"]:
            error_text.value = self.t("no_data")

        def _after_edit(new_key):
            """编辑保存成功后刷新选择器候选并回填修改后的角色信息。

            参数:
                new_key: 保存后的角色键名（可能是改名后的新键）。

            返回:
                无返回值。

            副作用:
                调用搜索器的 ``refresh_edit_search`` 替换候选池并选中 ``new_key``，再调用
                ``_fill_edit_fields`` 更新输入框与已选提示。由 ``_commit_edit`` 在数据与
                存储均已更新后调用，之后由调用方统一刷新页面。
            """
            # 保存成功：重建候选并回填修改后的信息，留在编辑页
            refresh_edit_search(self.state["all"], new_key)
            _fill_edit_fields(new_key)

        def _save_edit(e):
            """编辑页保存按钮的事件处理函数。

            参数:
                e: Flet 点击事件（本函数不使用其内容）。

            返回:
                无返回值。

            副作用:
                若搜索器当前没有有效选择或该键不在 ``BIRTHDAYS``，把错误提示设为
                ``err_no_selection`` 并刷新页面后返回（此处不弹结果框）；否则通过
                ``page.run_task`` 调度 ``_commit_edit``，传入原键、三个输入框、错误文本与
                ``_after_edit`` 回调。真正的保存失败提示和存储操作在 ``_commit_edit`` 中完成。
            """
            original = get_edit_selected()
            if not original or original not in BIRTHDAYS:
                error_text.value = self.t("err_no_selection")
                self.page.update()
                return
            self.page.run_task(self._commit_edit, original, key_field, name_field,
                          birthday_field, error_text, _after_edit)

        return self._page(
            f"{self.t('settings')} · {self.t('edit_character')}",
            edit_search_controls + [
                key_field,
                name_field,
                birthday_field,
                error_text,
                self._action_button(self.t("btn_save"), _save_edit),
            ],
            "/settings/edit",
        )

    def _view_delete(self):
        """构造“删除角色”页面，支持搜索、多选复选框后经一次确认批量删除。

        使用 ``_make_character_multi_picker`` 构建候选列表：初始不预选任何角色，避免
        误删；每个候选显示为复选框并按显示名称/键名实时搜索；已选集合在搜索过滤时保持
        不变，摘要显示已选数量与名称预览；提供“全选”（当前筛选结果）与“清空选择”。
        候选列表为空时页面显示 ``no_characters`` 提示。勾选/取消、全选、清空都会清空
        页面内旧的删除校验错误。

        点击删除按钮：若未选任何角色或所选键已不在 ``BIRTHDAYS`` 中，先在页面内显示
        ``err_no_selection`` 并弹出失败结果框；否则调用 ``_confirm_delete(keys,
        _refresh_delete_options)``，其中 ``_confirm_delete`` 根据 1 位/多位选用单删或
        批量确认文案，实际持久化由 ``_commit_delete`` 完成。删除成功后
        ``_refresh_delete_options`` 用剩余角色刷新候选池（已选清空）并在全部删光时显示
        ``no_characters``，页面继续停留。

        返回:
            路由为 ``/settings/delete`` 的 ``ft.View``，包含搜索/多选控件、已选摘要、
            错误提示与红色删除按钮。

        副作用:
            构造时读取共享状态并注册回调；有效删除由角色操作 Mixin 修改数据、清理收藏
            与提醒并弹窗。本方法不直接写存储。
        """
        delete_error = ft.Text("", size=FONT_META, color=ERROR)
        picker_controls, get_delete_selected, refresh_delete_search, _, _ = (
            self._make_character_multi_picker(
                self.state["all"], [], self.t("delete_pick_multi"),
                # 用户改变选择后先清除上一次点击留下的校验错误。
                on_change=lambda: setattr(delete_error, "value", ""),
            )
        )
        delete_error.value = "" if self.state["all"] else self.t("no_characters")

        def _refresh_delete_options():
            """删除成功后重建删除页的多选候选、复选框与空状态提示。

            参数/返回:
                无参数、无返回值。
            副作用:
                调用 ``refresh_delete_search(state['all'], [])``：候选更新为当前剩余角色，
                已选集合清空（被删角色不再存在），搜索框清空，列表与摘要重新生成；随后
                根据是否仍有角色设置/清空 ``delete_error``。不调用 ``page.update()``，
                由 ``_commit_delete`` 在提交后统一刷新页面。
            """
            # 删除成功后重建候选并清空已选；停留在删除页。
            refresh_delete_search(self.state["all"], [])
            delete_error.value = "" if self.state["all"] else self.t("no_characters")

        def _delete(e):
            """删除页删除按钮的事件处理函数。

            参数:
                e: Flet 点击事件（本函数不使用其内容）。
            返回:
                无返回值。
            副作用:
                读取多选器当前已选键名：空选或包含已不存在角色时设置页面错误文本、刷新
                页面并弹出失败结果对话框后返回；有效时调用 ``_confirm_delete``，传入所选
                键名列表与 ``_refresh_delete_options`` 成功回调，由确认框决定是否继续。
            """
            keys = get_delete_selected()
            valid_keys = [key for key in keys if key in BIRTHDAYS]
            if not keys or len(valid_keys) != len(keys):
                delete_error.value = self.t("err_no_selection")
                self.page.update()
                self._show_result_dialog(False, self.t("err_no_selection"))
                return
            self._confirm_delete(keys, _refresh_delete_options)

        return self._page(
            f"{self.t('settings')} · {self.t('delete_character')}",
            picker_controls + [
                delete_error,
                self._action_button(self.t("btn_delete"), _delete, ERROR),
            ],
            "/settings/delete",
        )
