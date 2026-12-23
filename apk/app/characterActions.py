"""角色数据操作：收藏、添加、修改、删除、恢复初始设置与启动读回本地存储。

``CharacterMixin`` 是 APK 端角色状态变更的核心：内存中的 ``BIRTHDAYS`` / ``NAMES`` 是可被
主页、设置页和通知模块共同读取的全局字典，而本地存储只保存相对内置数据的差异：

- ``state['custom']``（存储键 ``custom_characters``）：应用内添加的非内置角色，映射
  ``键名 -> {'name', 'birthday'}``；
- ``state['deleted']``（``deleted_characters``）：墓碑键名集合；包内默认角色无法直接
  改写数据文件，删除时靠墓碑在重启读回阶段将其从内存中剔除，重新添加或导入同键时清除；
- ``state['edited']``（``edited_characters``）：编辑覆盖表，保存同键修改的内置角色或
  改名后角色的新显示名/生日；
- ``state['favorites']``（``favorite_characters``）：收藏键集合，以排序 JSON 列表持久化，
  用于主页收藏分区与候选排序。

所有写操作都先做内存副本并规范输入，再调用异步键值存储；仅当相关存储写入成功后才提交
``state`` 和全局字典，随后重建卡片、刷新当前语言/选中详情/页面并按需弹结果对话框。
新增、修改成功后调用 ``_schedule_reminders`` 为新键或新数据排期，删除后调用
``_cancel_reminders`` 撤销旧键的全部提醒。除导入流程外，多键 ``set`` 没有事务快照或
完整回滚：若中途写入失败，内存保持旧值并弹失败提示，但先前已写入的键可能已经改变。

启动时 ``_load_custom_characters`` 依次读回自定义角色、墓碑、编辑覆盖、收藏和界面语言：
先加载自定义项，再按墓碑删除，再应用覆盖，最后过滤收藏并校验语言；对缺失键、单键读取
异常和无法解析的 JSON 都有防护，并按可用性跳过不可用记录。该函数末尾还会执行当天应用
内生日通知检查，并按最终角色集合重排系统生日提醒。

主要协作方：

- ``HomeMixin`` 的详情收藏按钮调用 ``_toggle_favorite``，语言切换/日期变动驱动界面刷新；
- ``CharacterViewMixin`` 的添加/编辑/删除页面调度 ``_commit_add``、``_commit_edit``、
  ``_confirm_delete``；
- ``SettingsMixin`` 的收藏管理调用 ``_manage_toggle``，恢复设置入口调用
  ``_confirm_reset_settings``；
- ``TransferMixin`` 直接维护同样的差异状态并调用主页/通知刷新方法。
"""
import json
import flet as ft

from .data import BIRTHDAYS, NAMES
from .theme import CARD_BG, TEXT, SUBTEXT, ERROR, ACCENT, FONT_SUB, FONT_NAME, FONT_META
from .constants import (CUSTOM_STORAGE_KEY, DELETED_STORAGE_KEY, EDITED_STORAGE_KEY,
                       FAVORITE_STORAGE_KEY, LANGUAGE_STORAGE_KEY, LANG_ORDER)
from .clock import _clock_dev_disable, _clock_today
from .birthdayCore import (DEFAULT_BIRTHDAYS, DEFAULT_NAMES, _normalize_birthday)
from .storage import _storage


class CharacterMixin:
    """角色收藏与增删改、恢复初始设置、启动数据恢复的 Mixin。

    宿主需提供 ``self.page``、``self.state``、``self.t`` 以及 ``_storage(self.page)``、
    ``_show_result_dialog``、``_build_cards``、``_apply_lang``、``_select``、
    ``_refresh_dev_bar``、``_schedule_reminders``、``_cancel_reminders`` 等协作方法。

    本 Mixin 直接修改的关键共享字段：

    - ``state['favorites']`` / ``state['custom']`` / ``state['deleted']`` /
      ``state['edited']``：内存中的收藏与持久化差异表；
    - ``state['selected']``、``state['today']``、``state['today_key']``、
      ``state['notified_date']``：在增删改、重置、启动读回时的选中回退与日期/通知去重；
    - ``BIRTHDAYS``、``NAMES``：全局角色生日与名称，增删改时原地修改，重置时原地
      ``clear/update`` 为内置默认快照。

    方法通常不自行调用 ``page.update()`` 之外的页面栈管理：``_commit_add`` 在
    ``stay_open is None`` 时通过 ``_pop_page`` 返回上一页；UI 面板则传入回调以清空字段
    并保持页面打开。系统通知服务不可用时，排期/取消调用由通知 Mixin 自身安全返回。
    """

    async def _set_favorite(self, en, favorite):
        """设置指定角色的收藏状态并持久化。

        参数:
            en: 角色键名；为 ``None`` 或不在当前 ``BIRTHDAYS`` 中时直接返回 ``False``，
                不弹窗也不写存储。
            favorite: 真值表示收藏，假值表示取消收藏。

        返回:
            状态未变化或保存成功返回 ``True``；键无效、存储不可用或写入异常返回
            ``False``。

        副作用:
            先在集合副本上计算新收藏集；若与现有集合相同则直接返回，不触发存储或刷新。
            获取存储失败或 ``storage.set`` 抛异常时，显示 ``err_save_failed`` 失败对话框并
            返回 ``False``，内存保持旧收藏集。写入成功后提交 ``state['favorites']``，重建
            卡片（收藏分区、下拉顺序随之更新）、应用语言文案、在已有选中角色时重新高亮
            并刷新详情，最后刷新页面。本操作不调整系统生日提醒。
        """
        # 收藏 / 取消收藏：写入本地存储后重排主页；成功返回 True（失败弹提示）
        if en is None or en not in BIRTHDAYS:
            return False
        new_favorites = set(self.state["favorites"])
        if favorite:
            new_favorites.add(en)
        else:
            new_favorites.discard(en)
        if new_favorites == self.state["favorites"]:
            return True
        storage = _storage(self.page)
        if storage is None:
            self._show_result_dialog(False, self.t("err_save_failed", error="storage unavailable"))
            return False
        try:
            await storage.set(FAVORITE_STORAGE_KEY,
                              json.dumps(sorted(new_favorites), ensure_ascii=False))
        except Exception as exc:
            self._show_result_dialog(False, self.t("err_save_failed", error=str(exc)))
            return False
        self.state["favorites"] = new_favorites
        self._build_cards()
        self._apply_lang()
        if self.state["selected"] is not None:
            self._select(self.state["selected"])
        self.page.update()
        return True

    async def _toggle_favorite(self, en):
        """切换当前角色的收藏状态。

        参数:
            en: 角色键名；为 ``None`` 或不在 ``BIRTHDAYS`` 中时静默返回。

        返回:
            无返回值。

        副作用:
            根据 ``en in self.state['favorites']`` 决定目标状态，并等待 ``_set_favorite``
            完成存储写入、主页重建与可能的失败提示；失败时不会抛异常给调用方。
        """
        # 主页详情卡收藏按钮：切换该角色的收藏状态
        if en is None or en not in BIRTHDAYS:
            return
        await self._set_favorite(en, en not in self.state["favorites"])

    async def _manage_toggle(self, en, favorite):
        """在收藏管理页添加或移除收藏，成功后重建该设置页。

        参数:
            en: 目标角色键名。
            favorite: ``True`` 收藏，``False`` 取消收藏。

        返回:
            无返回值。

        副作用:
            等待 ``_set_favorite`` 得到成功标志 ``ok``；仅当成功且当前最上层视图路由为
            ``/settings/favorites`` 时，用新构造的收藏管理视图替换栈顶并刷新页面，以更新
            已收藏列表和可选候选。若保存失败，失败弹窗已由 ``_set_favorite`` 显示，此处
            不重建页面。
        """
        # 设置 → 收藏角色管理：添加 / 取消收藏，成功后重建当前管理页
        ok = await self._set_favorite(en, favorite)
        if ok and self.page.views and getattr(self.page.views[-1], "route", None) == "/settings/favorites":
            self.page.views[-1] = self._settings_view("favorites")
            self.page.update()

    async def _commit_add(self, key_field, name_field, birthday_field, error_text,
                          stay_open=None):
        """校验添加表单、写入自定义角色存储并刷新界面。

        参数:
            key_field: 键名输入框；读取其 ``value`` 后去除首尾空白，空值报
                ``err_key_required``。
            name_field: 显示名称输入框；留空时以键名作为显示名。
            birthday_field: 生日输入框；经 ``_normalize_birthday`` 规范为 ``MM-DD``，非法
                返回 ``None`` 并报 ``err_birthday_invalid``。
            error_text: 页面内错误提示控件，失败时写入对应提示。
            stay_open: 成功后的页面行为开关。为 ``None`` 时调用 ``_pop_page`` 返回上一页；
                非 ``None`` 时清空三个输入框和错误提示并调用该回调（添加页传入
                ``lambda: None`` 以留在页面继续添加）。

        返回:
            无返回值；所有失败路径通过 ``_fail`` 返回 ``None``。

        流程与副作用:
            先检查必填键、生日合法性及键名是否已存在于 ``BIRTHDAYS``。同时在副本上构造
            自定义项、从墓碑集合移除该键（允许删除后重新添加）。存储不可用或两次
            ``storage.set``（自定义表、墓碑表）任一抛异常时，在页面内写入错误、刷新页面并
            弹出失败结果框；内存不提交，但前一个存储键可能已经写入。成功则更新
            ``state`` 与 ``BIRTHDAYS``/``NAMES``，重建卡片、应用语言、选中新角色，按
            ``stay_open`` 处理导航/字段，刷新页面并弹添加成功框，最后为该角色排期生日
            提醒。
        """
        # 校验 → 写本地存储 → 刷新界面；无论成功还是失败都弹窗提示
        key = (key_field.value or "").strip()
        name = (name_field.value or "").strip()
        birthday = _normalize_birthday(birthday_field.value)

        def _fail(message):
            """在添加页标记错误并显示统一的失败弹窗。

            参数:
                message: 已本地化的错误说明。

            返回:
                无返回值；``_commit_add`` 使用 ``return _fail(...)`` 提前结束。

            副作用:
                设置 ``error_text.value``、刷新页面并调用 ``_show_result_dialog(False, message)``。
            """
            error_text.value = message
            self.page.update()
            self._show_result_dialog(False, message)

        if not key:
            return _fail(self.t("err_key_required"))
        if birthday is None:
            return _fail(self.t("err_birthday_invalid"))
        if key in BIRTHDAYS:
            return _fail(self.t("err_key_exists", key=key))

        display = name or key          # 没填角色名时用键名占位
        # 先在副本上算好，存储成功后再落到内存，避免写盘失败留下半条数据
        new_custom = dict(self.state["custom"])
        new_custom[key] = {"name": display, "birthday": birthday}
        new_deleted = set(self.state["deleted"]) - {key}   # 重新添加：顺手清掉墓碑
        storage = _storage(self.page)
        if storage is None:
            return _fail(self.t("err_save_failed", error="storage unavailable"))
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
            return _fail(self.t("err_save_failed", error=str(exc)))

        self.state["custom"] = new_custom
        self.state["deleted"] = new_deleted
        BIRTHDAYS[key] = birthday
        NAMES[key] = display
        self._build_cards()
        self._apply_lang()
        self._select(key)
        if stay_open is None:
            self._pop_page()            # 没有回调时，保存后直接退回上一页
        else:
            # 设置面板：清空输入、刷新删除候选，保持在面板内
            key_field.value = ""
            name_field.value = ""
            birthday_field.value = ""
            error_text.value = ""
            stay_open()
        self.page.update()
        self._show_result_dialog(True, self.t("add_success", name=display))
        # 新角色的生日也排进系统闹钟（保存后立刻生效，不必等下次启动）
        await self._schedule_reminders([key])

    async def _commit_edit(self, original, key_field, name_field, birthday_field,
                           error_text, after_success=None):
        """校验编辑表单、处理改名/覆盖并持久化，再刷新页面与提醒。

        参数:
            original: 保存前选中的原角色键名；必须仍在 ``BIRTHDAYS`` 中，否则失败提示
                ``err_no_selection``。
            key_field: 新键名输入框；去除首尾空白，不能为空，改名为已存在键会被拒绝。
            name_field: 显示名称输入框；留空时使用最终键名 ``new_key``。
            birthday_field: 生日输入框；经 ``_normalize_birthday`` 规范化，非法则失败。
            error_text: 页面内错误提示文本控件。
            after_success: 可选回调，接收最终 ``new_key``，在数据/UI/提醒更新后调用，用于
                编辑页刷新候选和回填字段。

        返回:
            无返回值。

        流程与副作用:
            校验失败时通过内部 ``_fail`` 写入错误、刷新页面并弹失败框；存储不可用或任意
            ``storage.set`` 失败同样失败，内存保持原样（但三键写入无回滚，可能部分落盘）。
            成功后按来源分类写副本：同键修改自定义角色时更新 ``custom`` 并清除该键的旧
            ``edited``；其余情况（同键修改内置/已编辑角色，或任何改名）写入
            ``edited[new_key]``。改名时移除原键的自定义和覆盖记录、把原键加入墓碑，并从
            墓碑移除新键，以便复用曾被删除的内置键。随后提交 ``state`` 与全局字典；改名
            时删除旧键的生日/名称。无论是否改名都先取消原键提醒，改名时还取消新键可能
            残留的提醒，再写入新数据、重建卡片/语言/选中项，为新键排期提醒，调用
            ``after_success``，刷新页面并弹编辑成功框。
        """
        # 校验 → 写本地存储 → 刷新界面；无论成功还是失败都弹窗提示
        def _fail(message):
            """在编辑页标记错误并显示统一的失败弹窗。

            参数:
                message: 已本地化的错误说明。

            返回:
                无返回值；调用方以 ``return _fail(...)`` 提前结束。

            副作用:
                设置 ``error_text.value``、刷新页面并显示失败结果对话框。
            """
            error_text.value = message
            self.page.update()
            self._show_result_dialog(False, message)

        if original not in BIRTHDAYS:
            return _fail(self.t("err_no_selection"))
        new_key = (key_field.value or "").strip()
        name = (name_field.value or "").strip()
        birthday = _normalize_birthday(birthday_field.value)

        if not new_key:
            return _fail(self.t("err_key_required"))
        if birthday is None:
            return _fail(self.t("err_birthday_invalid"))
        if new_key != original and new_key in BIRTHDAYS:
            return _fail(self.t("err_key_exists", key=new_key))

        display = name or new_key
        renamed = new_key != original
        new_custom = dict(self.state["custom"])
        new_deleted = set(self.state["deleted"])
        new_edited = dict(self.state["edited"])
        if not renamed and original in new_custom:
            # 应用内添加的角色、同键修改：直接更新自定义记录
            new_custom[original] = {"name": display, "birthday": birthday}
            new_edited.pop(original, None)
        else:
            # 其余情况记进「编辑覆盖」：同键修改内置角色，或任何改键名的修改
            new_edited[new_key] = {"name": display, "birthday": birthday}
            if renamed:
                # 改名等价于把旧键从可见集合移走、让新键承载新信息；墓碑/覆盖表共同保证
                # 重启读回时旧键消失且新键按覆盖值显示。
                new_custom.pop(original, None)
                new_edited.pop(original, None)
                new_deleted.add(original)      # 旧键不再显示（内置键即记墓碑）
                new_deleted.discard(new_key)   # 新键若曾被删（原内置键），恢复显示

        storage = _storage(self.page)
        if storage is None:
            return _fail(self.t("err_save_failed", error="storage unavailable"))
        try:
            await storage.set(CUSTOM_STORAGE_KEY,
                              json.dumps(new_custom, ensure_ascii=False))
            await storage.set(DELETED_STORAGE_KEY,
                              json.dumps(sorted(new_deleted), ensure_ascii=False))
            await storage.set(EDITED_STORAGE_KEY,
                              json.dumps(new_edited, ensure_ascii=False))
        except Exception as exc:       # 存储失败则放弃，不留下半条数据
            return _fail(self.t("err_save_failed", error=str(exc)))

        self.state["custom"] = new_custom
        self.state["deleted"] = new_deleted
        self.state["edited"] = new_edited
        if renamed:
            BIRTHDAYS.pop(original, None)
            NAMES.pop(original, None)
        # 生日可能改了、键名也可能改了：先把旧闹钟全撤掉，再按新信息重排
        await self._cancel_reminders(original)
        if renamed:
            # 新键可能是曾经删除/改名留下的键，先清理其旧通知，避免沿用过期文案或时间。
            await self._cancel_reminders(new_key)
        BIRTHDAYS[new_key] = birthday
        NAMES[new_key] = display
        self._build_cards()
        self._apply_lang()
        self._select(new_key)
        await self._schedule_reminders([new_key])
        if after_success is not None:
            after_success(new_key)     # 编辑页：刷新候选并回填修改后的信息
        self.page.update()
        self._show_result_dialog(True, self.t("edit_success", name=display))

    def _normalize_delete_keys(self, en):
        """把删除接口的单个键名/键名序列规范为去重后的键名列表（不查是否存在）。

        参数:
            en: 单个角色键名字符串、键名可迭代对象或 ``None``；字符串按一个键处理，
                避免被误拆成单个字符。
        返回:
            按首次出现顺序去重的字符串键名列表；忽略空字符串与非字符串元素，
            ``None`` 或不可迭代对象返回空列表。纯函数，不访问状态、存储或页面。
        """
        if isinstance(en, str):
            raw_keys = [en]
        else:
            try:
                raw_keys = list(en) if en is not None else []
            except TypeError:
                raw_keys = []
        keys = []
        seen = set()
        for key in raw_keys:
            if not isinstance(key, str) or not key or key in seen:
                continue
            seen.add(key)
            keys.append(key)
        return keys

    def _confirm_delete(self, en=None, after_success=None):
        """显示删除角色前的模态确认对话框，支持单个或批量删除。

        参数:
            en: 要删除的角色键名；也可传键名列表/可迭代对象进行多选批量删除。
                为 ``None`` 时回退到 ``state['selected']``（保持旧版单删调用兼容）。
                规范去重后为空，或任一键名已不在 ``BIRTHDAYS`` 中，则直接弹出失败结果框
                ``err_no_selection`` 并返回，不显示确认框。
            after_success: 删除成功后的可选无参回调，原样传给 ``_commit_delete``，用于
                删除页刷新候选与清空已选。

        返回:
            无返回值。

        文案与副作用:
            仅选 1 位时沿用 ``delete_confirm``（角色显示名）；选 2 位及以上时使用
            ``delete_confirm_batch``，展示数量与最多 5 个显示名的预览（``_names_preview``）。
            有效时调用 ``page.show_dialog`` 显示模态确认框；取消按钮只关闭对话框，确认
            删除按钮通过 ``page.run_task`` 调度 ``_commit_delete(keys, after_success)``。
            此时尚未修改任何数据、收藏或通知提醒。
        """
        # 删除指定角色或角色列表（默认取当前选中的单个角色）：先弹确认框。
        if en is None:
            en = self.state["selected"]
        keys = self._normalize_delete_keys(en)
        if not keys or any(key not in BIRTHDAYS for key in keys):
            self._show_result_dialog(False, self.t("err_no_selection"))
            return
        if len(keys) == 1:
            confirm_text = self.t("delete_confirm", name=NAMES.get(keys[0], keys[0]))
        else:
            confirm_text = self.t(
                "delete_confirm_batch", n=len(keys),
                names=self._names_preview(keys, limit=5))
        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(self.t("delete_character"), size=FONT_NAME, weight="bold",
                          color=TEXT),
            content=ft.Text(confirm_text, size=FONT_SUB, color=TEXT),
            actions=[
                ft.TextButton(
                    content=ft.Text(self.t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    # 取消删除只关闭确认弹窗，不修改任何数据或提醒。
                    on_click=lambda e: self.page.pop_dialog(),
                ),
                ft.TextButton(
                    content=ft.Text(self.t("btn_delete"), size=FONT_SUB, color=ERROR),
                    # 确认后异步执行批量删除；成功或失败时由 _commit_delete 关闭确认框并弹结果。
                    on_click=lambda e: self.page.run_task(
                        self._commit_delete, keys, after_success),
                ),
            ],
        )
        self.page.show_dialog(dialog)

    async def _commit_delete(self, en, after_success=None):
        """从内存与本地存储删除一个或多个角色，并清理收藏、覆盖和已排提醒。

        参数:
            en: 待删除角色键名，或键名列表/可迭代对象（单键字符串按一位角色处理）。
                规范去重后为空，或任一键名已不在 ``BIRTHDAYS`` 中，则关闭确认框并弹
                ``err_no_selection`` 后返回，内存与存储不变（不会部分删除）。
            after_success: 成功提交后的可选无参回调，例如删除页的候选刷新函数。

        返回:
            无返回值。

        流程与副作用:
            在内存副本上逐个处理所选键：从收藏集合 discard、从 ``edited`` 覆盖表 pop；
            若键存在于 ``custom`` 则从自定义表删除，否则加入 ``deleted`` 墓碑（内置键
            与由覆盖/改名产生的键走此分支）。``storage.set`` 依次保存自定义、墓碑（排序
            列表）、覆盖、收藏四个键；存储不可用或任一次写入异常时关闭确认框并弹
            ``err_delete_failed``，不提交内存更改（跨键写入没有完整回滚，前面已写的键
            可能已变化）。全部写入成功后提交 ``state``，从 ``BIRTHDAYS``/``NAMES`` 删除
            所选角色，关闭确认框，并逐个 ``await _cancel_reminders(key)`` 取消所有已排
            提醒；随后重建卡片与应用语言，选中最近生日角色（Top 首个，否则全部首个，若
            一个不剩则 ``None`` 清空详情），调用 ``after_success``、刷新页面，最后按实际
            删除数量弹 ``delete_success``（1 位）或 ``delete_success_batch``（多位）结果框。
        """
        # 支持单键与批量列表；先规范并验证全部键仍存在，避免删到一半才发现无效键。
        keys = self._normalize_delete_keys(en)
        if not keys or any(key not in BIRTHDAYS for key in keys):
            self.page.pop_dialog()
            self._show_result_dialog(False, self.t("err_no_selection"))
            return
        # 删除前记录显示名快照，后续 NAMES 被清空后仍可用于结果提示。
        removed_names = {key: NAMES.get(key, key) for key in keys}
        # 成功文案必须在从 NAMES 移除角色之前生成：_names_preview 读取全局 NAMES
        # 取显示名，若等到删除后再格式化会退化成显示键名。
        if len(keys) == 1:
            success_message = self.t("delete_success", name=removed_names[keys[0]])
        else:
            success_message = self.t(
                "delete_success_batch", n=len(keys),
                names=self._names_preview(keys, limit=5))

        new_custom = dict(self.state["custom"])
        new_deleted = set(self.state["deleted"])
        new_edited = dict(self.state["edited"])
        new_favorites = set(self.state["favorites"])
        for key in keys:
            new_favorites.discard(key)      # 删除角色时一并取消收藏
            new_edited.pop(key, None)       # 同时清掉这个角色的编辑覆盖
            if key in new_custom:
                new_custom.pop(key, None)   # 应用内添加的角色：直接从自定义里去掉
            else:
                # 非自定义记录（内置键、改名键等）：记墓碑，重启读回时不再显示；
                # set.add 幂等，重复删除不会产生重复墓碑。
                new_deleted.add(key)

        storage = _storage(self.page)
        if storage is None:
            self.page.pop_dialog()          # 先关掉确认框，再弹失败提示
            self._show_result_dialog(
                False, self.t("err_delete_failed", error="storage unavailable"))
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
            self.page.pop_dialog()
            self._show_result_dialog(False, self.t("err_delete_failed", error=str(exc)))
            return

        # 存储写入全部成功后才提交内存状态，随后清理全局角色表与通知提醒。
        self.state["custom"] = new_custom
        self.state["deleted"] = new_deleted
        self.state["edited"] = new_edited
        self.state["favorites"] = new_favorites
        for key in keys:
            BIRTHDAYS.pop(key, None)
            NAMES.pop(key, None)
        self.page.pop_dialog()
        # 逐个撤掉已删除角色排好的闹钟，删了就不该再提醒。
        for key in keys:
            await self._cancel_reminders(key)
        self._build_cards()
        self._apply_lang()
        # 删掉的正好是当前选中项：回退到最近生日的角色，一个不剩就清空。
        fallback = self.state["top"][0][0] if self.state["top"] else (
            self.state["all"][0] if self.state["all"] else None
        )
        if fallback is not None:
            self._select(fallback)
        else:
            self._select(None)             # 一个角色都不剩：清空下拉框与详情
        if after_success is not None:
            after_success()          # 设置面板：刷新删除候选、清空已选并保持打开
        self.page.update()
        self._show_result_dialog(True, success_message)

    def _confirm_reset_settings(self):
        """显示“恢复初始设置”的模态确认框。

        返回:
            无返回值。

        副作用:
            通过 ``page.show_dialog`` 展示警告文案与“取消/恢复初始设置”按钮；取消仅关闭
            对话框，确认按钮通过 ``page.run_task`` 调度异步的 ``_commit_reset_settings``。
            在用户确认前不修改存储、设置或角色数据。
        """
        # 恢复初始设置前先确认：会删掉添加的角色、收藏与修改，并还原默认角色
        confirm_dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(self.t("reset_settings"), size=FONT_NAME, weight="bold",
                          color=TEXT),
            content=ft.Text(self.t("reset_confirm"), size=FONT_SUB, color=TEXT),
            actions=[
                ft.TextButton(
                    content=ft.Text(self.t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    # 取消恢复只关闭确认弹窗，当前角色、设置和存储保持原样。
                    on_click=lambda e: self.page.pop_dialog(),
                ),
                ft.TextButton(
                    content=ft.Text(self.t("reset_settings"), size=FONT_SUB, color=ERROR),
                    # 确认后调度异步重置；写存储失败时由 _commit_reset_settings 提示并保留内存状态。
                    on_click=lambda e: self.page.run_task(self._commit_reset_settings),
                ),
            ],
        )
        self.page.show_dialog(confirm_dialog)

    async def _commit_reset_settings(self):
        """清空用户差异数据并恢复内置默认角色、默认设置相关状态。

        返回:
            无返回值。

        流程与副作用:
            先获取存储；不可用时关闭确认框、弹出 ``reset_failed`` 并返回。记录当前
            ``BIRTHDAYS`` 以及 ``state['custom']`` / ``state['edited']`` 中出现过的键为
            ``old_keys``，用于之后撤销已删除/改名角色的提醒。随后依次把自定义表写为
            ``{}``、墓碑写为 ``[]``、覆盖表写为 ``{}``、收藏写为 ``[]``；不修改
            ``app_language`` 存储键。任一次写入抛异常都关闭确认框并弹失败提示，内存保持
            原状；已成功写入的前置键不会回滚，因此存储层可能已部分重置。
            成功后关闭确认框，清空内存差异表与收藏，把 ``state['notified_date']`` 置空，
            原地用 ``DEFAULT_BIRTHDAYS`` / ``DEFAULT_NAMES`` 覆盖全局字典；关闭开发者
            测试时钟（仍保留当前界面语言及已保存的 ``app_language``），重算应用今日与
            ``today_key``，重建卡片、应用语言、回退选中项并刷新开发者控制条与页面。
            最后取消不在默认集合中的旧键（自定义/改名键）的提醒，并为全部默认角色重排
            提醒（相同稳定 id 会覆盖原有默认角色通知），再展示恢复成功弹窗。
        """
        # 恢复初始状态：清空本地存储的自定义/墓碑/编辑覆盖/收藏（不包含 app_language），写回默认角色；
        # 开发者模式关闭；语言 state["lang"] 与已保存的 app_language 都保持不变；提醒按默认角色重建
        storage = _storage(self.page)
        if storage is None:
            self.page.pop_dialog()
            self._show_result_dialog(False, self.t("reset_failed", error="storage unavailable"))
            return
        old_keys = set(BIRTHDAYS) | set(self.state["custom"]) | set(self.state["edited"])
        try:
            # 只重置角色差异与收藏；语言存储键 app_language 有意不在此列表中。
            await storage.set(CUSTOM_STORAGE_KEY, "{}")
            await storage.set(DELETED_STORAGE_KEY, "[]")
            await storage.set(EDITED_STORAGE_KEY, "{}")
            await storage.set(FAVORITE_STORAGE_KEY, "[]")
        except Exception as exc:
            # 失败时保留内存里的当前角色/设置，并明确提示存储错误；已写存储键不做跨键回滚。
            self.page.pop_dialog()
            self._show_result_dialog(False, self.t("reset_failed", error=str(exc)))
            return
        self.page.pop_dialog()          # 关掉确认框
        self.state["custom"] = {}
        self.state["deleted"] = set()
        self.state["edited"] = {}
        self.state["favorites"] = set()
        # 重置后如果今天恰有默认角色生日，允许重新显示一次应用内提示。
        self.state["notified_date"] = None
        BIRTHDAYS.clear()
        BIRTHDAYS.update(DEFAULT_BIRTHDAYS)
        NAMES.clear()
        NAMES.update(DEFAULT_NAMES)
        _clock_dev_disable()       # 开发者模式属于设置，一并回到初始关闭状态
        today = _clock_today()
        self.state["today"] = today
        self.state["today_key"] = f"{today.month:02d}-{today.day:02d}"
        self._build_cards()
        self._apply_lang()
        fallback = self.state["top"][0][0] if self.state["top"] else (
            self.state["all"][0] if self.state["all"] else None)
        if fallback is not None:
            self._select(fallback)
        else:
            self._select(None)
        self._refresh_dev_bar()
        self.page.update()
        # 系统闹钟：撤掉已不存在的角色（自定义/改名的键），再按默认角色重新排一遍
        for old_name in old_keys - set(DEFAULT_BIRTHDAYS):
            await self._cancel_reminders(old_name)
        await self._schedule_reminders(list(BIRTHDAYS))
        self._show_result_dialog(True, self.t("reset_success"))

    async def _load_custom_characters(self):
        """应用启动时从客户端存储读回用户差异、收藏和界面语言，并刷新状态。

        返回:
            无返回值。

        流程与副作用:
            先获取存储；不可用时把各原始值保持为 ``None``，后续仍执行语言/提醒步骤。
            分别读取自定义角色、墓碑、编辑覆盖、收藏、语言五个键，每个读取单独捕获异常，
            失败视为未保存以免单键异常阻断其余数据。之后逐类解析；JSON 无法解析或顶层
            类型不符时回退为空，各段再按下列条件下跳过不合格记录：

            - 自定义表：仅接受字典条目，生日必须可通过规范化、键名不能已存在于当前
              ``BIRTHDAYS``（包内默认优先）；名称空白时回退键名，写入 ``state['custom']``
              及全局字典。
            - 墓碑列表：仅接受未重复的字符串，加入 ``state['deleted']``；若当前角色表中
              存在该键则同时从 ``BIRTHDAYS`` / ``NAMES`` 删除。墓碑先于覆盖应用。
            - 覆盖表：仅接受字典条目、跳过处于墓碑中的键，生日规范化合法后写入
              ``state['edited']``，并用覆盖的名称/生日写入全局表对应项（支持改名产生的新键）。
            - 收藏列表：只保留字符串且在完成上述步骤后仍存在于 ``BIRTHDAYS`` 的键，并集
              合并入 ``state['favorites']``；已删除或无效收藏被自动忽略。
            - 语言：仅当值为 ``LANG_ORDER`` 中受支持的代码且不同于当前语言时更新
              ``state['lang']``；无效值保持默认语言。

            若角色差异或语言发生有效变化：有角色变化时先重建卡片，随后应用本地化；若原先
            选中的角色已不在角色表，回退到 Top 首个、全部首个或 ``None``；再刷新选中高亮
            与详情并刷新页面。最后无论是否有变化都会检查当天应用内生日提示，并按最终
            ``BIRTHDAYS`` 重新排期全部系统提醒。读取/解析失败不弹用户对话框。
        """
        # 启动时读回：应用内添加的角色 + 已删除的内置角色（墓碑），并入内存后刷新界面
        changed = False
        storage = _storage(self.page)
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
                    self.state["custom"][key] = {"name": display, "birthday": birthday}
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
                    if not isinstance(name, str) or name in self.state["deleted"]:
                        continue
                    self.state["deleted"].add(name)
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
                    # 墓碑优先于覆盖：用户删除过的键不能再被旧覆盖记录复活。
                    if not isinstance(item, dict) or key in self.state["deleted"]:
                        continue
                    birthday = _normalize_birthday(item.get("birthday", ""))
                    if birthday is None:
                        continue
                    display = (item.get("name") or key).strip() or key
                    self.state["edited"][key] = {"name": display, "birthday": birthday}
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
                if valid_favorites - self.state["favorites"]:
                    self.state["favorites"] |= valid_favorites
                    changed = True
        language_changed = False
        if isinstance(raw_language, str) and raw_language in LANG_ORDER and raw_language != self.state["lang"]:
            # 读回上次保存的界面语言；无效值忽略并保持默认中文
            self.state["lang"] = raw_language
            language_changed = True
        if changed or language_changed:
            if changed:
                self._build_cards()
            self._apply_lang()
            if self.state["selected"] not in BIRTHDAYS:
                # 启动时默认选中的角色可能已在本地被删除或改名：回退到当前最近生日的角色
                self.state["selected"] = self.state["top"][0][0] if self.state["top"] else (
                    self.state["all"][0] if self.state["all"] else None)
            self._select(self.state["selected"])
            self.page.update()
        self._maybe_notify()
        # 读回数据后再排一遍定时通知：新加/删除的角色都要跟着更新
        await self._schedule_reminders(list(BIRTHDAYS))
