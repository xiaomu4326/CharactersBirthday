"""导出 / 导入角色数据页面与系统文件选择器操作。

``TransferMixin`` 提供设置中“数据传输”页面（路由 ``/settings/transfer``），负责：

- 展示当前角色总数，并按键名是否属于内置默认集合统计默认/新增数量；零角色时显示空提示。
- 导出：由 ``_build_character_export`` 生成与桌面版一致的 JSON 文档；默认不包含键名属于
  内置默认集合的角色，勾选“同时导出默认角色”后才包含这些内置键。通过 Flet
  ``FilePicker.save_file`` 交由系统“保存文件”界面写入 UTF-8 JSON 字节，文件名带本地
  时间戳。
- 导入：经 ``FilePicker.pick_files(with_data=True)`` 选择单个 JSON，必要时回退读取文件
  路径；严格解码 UTF-8（允许 BOM），经 ``json.loads`` 与 ``_parse_character_import``
  校验格式和应用标识，再弹出确认框，由用户确认后才合并数据。
- 确认合并：把导入项按键合并到副本中，区分内置默认键（写 ``edited`` 或恢复默认后清除
  覆盖）、已有自定义/编辑记录（更新对应分类）和新键（新增自定义）。先写客户端存储，
  写失败时尽力回滚本次已写键，且不提交内存状态；写成功后同步全局 ``BIRTHDAYS`` /
  ``NAMES``、重建界面并重排导入角色的系统提醒。导入不会改动现有收藏集合和未导入角色。

共享状态与依赖：

- ``self.state`` 中的 ``custom`` / ``deleted`` / ``edited`` 追踪自定义角色、已删除墓碑
  和编辑覆盖；导入合并会更新这三个映射（收藏不参与导入）。
- ``BIRTHDAYS`` / ``NAMES`` 是其他页面共同引用的全局内存字典，提交时必须原地
  ``clear/update`` 以保持对象身份；导出直接读取它们。
- ``self.file_picker_holder`` 保存懒创建的 ``ft.FilePicker``，``self.page.services`` 用于
  注册该服务；``page.run_task`` 调度异步导出/导入流程。
- 成功后调用 ``_build_cards``、``_apply_lang``、``_select``、``_schedule_reminders``，
  失败通过 ``_show_result_dialog`` 告知用户，取消文件对话框则静默返回。
"""
import json
from datetime import datetime
import flet as ft

from .data import BIRTHDAYS, NAMES
from .theme import (CARD_BG, CARD_BORDER, TEXT, SUBTEXT, ACCENT, ERROR,
                   FONT_SUB, FONT_NAME, FONT_META)
from .constants import (CUSTOM_STORAGE_KEY, DELETED_STORAGE_KEY, EDITED_STORAGE_KEY)
from .birthdayCore import DEFAULT_BIRTHDAYS, DEFAULT_NAMES
from .transfer import _ImportDataError, _build_character_export, _parse_character_import
from .storage import _storage


class TransferMixin:
    """角色数据导出/导入页面构建与异步文件流程 Mixin。

    本 Mixin 不自建实例状态，依赖宿主提供 ``self.page``、``self.state``、``self.t``、
    ``self.file_picker_holder``，并与以下方法协作：

    - ``UiMixin._page`` / ``_action_button`` / ``_show_result_dialog`` 负责页面骨架、
      操作按钮和结果提示；
    - ``HomeMixin._build_cards`` / ``_apply_lang`` / ``_select``、``SettingsMixin._settings_view``
      负责导入成功后的主页刷新及当前传输页重建；
    - ``NotificationMixin._schedule_reminders`` 负责在导入后为新/更新角色重新排期；
    - ``storage._storage`` 提供异步键值存储；``transfer._build_character_export`` /
      ``_parse_character_import`` 负责导出文档与导入校验。

    导出不写本地角色数据库；导入只有在用户确认并通过存储写入后才修改内存。文件选择器
    实例第一次使用时创建并登记到页面服务，之后复用。
    """

    def _view_transfer(self):
        """构建“导出 / 导入角色数据”页面。

        统计当前 ``BIRTHDAYS`` 总数、键名属于 ``DEFAULT_BIRTHDAYS`` 的默认角色数，以及
        键名不在默认集合中的其余角色数；总数为 0 时显示错误色空提示，否则显示本地化统计
        摘要。页面依次包含：
        导出区标题、默认不勾选的“同时导出默认角色”复选框、导出范围说明和导出按钮；
        导入区标题、导入说明和导入按钮。

        返回:
            路由为 ``/settings/transfer`` 的 ``ft.View``。导出按钮点击后通过
            ``page.run_task`` 把复选框控件传给 ``_export_characters``；导入按钮调度
            ``_import_characters``。

        副作用:
            仅读取内存角色计数并创建控件与回调；不触发文件选择或数据修改。复选框初值
            ``False`` 意味着默认导出范围排除内置默认键。
        """
        default_keys = set(DEFAULT_BIRTHDAYS)
        total = len(BIRTHDAYS)
        defaults_count = sum(1 for key in BIRTHDAYS if key in default_keys)
        added_count = total - defaults_count
        controls = []
        if total == 0:
            controls.append(ft.Text(self.t("transfer_empty_hint"), size=FONT_SUB,
                                    color=ERROR))
        else:
            controls.append(ft.Text(
                self.t("transfer_current", total=total, defaults=defaults_count,
                  added=added_count),
                size=FONT_SUB, weight="bold", color=TEXT))
        controls.append(ft.Text(self.t("export_section"), size=FONT_SUB,
                                weight="bold", color=TEXT))
        include_defaults_box = ft.Checkbox(
            label=self.t("export_include_defaults"),
            value=False,
            active_color=ACCENT,
            check_color="#FFFFFF",
        )
        controls.append(include_defaults_box)
        controls.append(ft.Text(self.t("export_scope_hint"), size=FONT_META,
                                color=SUBTEXT))
        controls.append(self._action_button(
            self.t("export_button"),
            # 把复选框本身交给导出协程，由其在点击时读取最新勾选状态。
            lambda e: self.page.run_task(self._export_characters, include_defaults_box),
        ))
        controls.append(ft.Text(self.t("import_section"), size=FONT_SUB,
                                weight="bold", color=TEXT))
        controls.append(ft.Text(self.t("import_hint"), size=FONT_META, color=SUBTEXT))
        # 导入按钮只负责调度文件选择与校验协程，校验通过后还会弹出确认框。
        controls.append(self._action_button(
            self.t("import_button"),
            lambda e: self.page.run_task(self._import_characters),
        ))
        return self._page(
            f"{self.t('settings')} · {self.t('transfer_data')}",
            controls,
            "/settings/transfer",
        )

    def _get_file_picker(self):
        """懒创建并复用 Flet ``FilePicker`` 服务实例。

        从 ``self.file_picker_holder['picker']`` 读取缓存；为 ``None`` 时创建新的
        ``ft.FilePicker``，写回缓存并尽力追加到 ``self.page.services``，使页面能发现该
        服务。追加过程或缺少 ``services`` 时的异常被静默忽略，仍返回已创建的选择器。

        返回:
            当前缓存的或新创建的 ``ft.FilePicker``。

        副作用:
            首次调用会在宿主字典中保存实例，并尝试修改页面的服务列表；不弹出对话框。
        """
        # 懒创建并复用 Flet FilePicker 服务：导出走系统「保存文件」，导入走系统「选择文件」
        picker = self.file_picker_holder["picker"]
        if picker is None:
            picker = ft.FilePicker()
            self.file_picker_holder["picker"] = picker
            try:
                services = getattr(self.page, "services", None)
                if services is not None and picker not in services:
                    services.append(picker)
            except Exception:
                pass
        return picker

    async def _export_characters(self, include_defaults_box):
        """将当前角色导出为 JSON 文件并弹出结果提示。

        参数:
            include_defaults_box: 导出页复选框控件；读取其 ``value`` 决定是否包含键名属于
                ``DEFAULT_BIRTHDAYS`` 的内置角色。

        返回:
            无返回值。

        副作用与流程:
            当前没有任何角色时显示失败弹窗 ``export_empty`` 并返回；生成导出文档后若
            ``characters`` 为空（例如只有默认角色且未勾选包含默认角色）则显示失败弹窗
            ``export_no_added`` 并返回。否则以当前本地时间生成文件名，把文档序列化为
            保留非 ASCII 字符、两空格缩进并带结尾换行的 UTF-8 字节。调用系统保存文件
            对话框并将字节作为 ``src_bytes`` 传入；对话框抛异常时显示 ``export_failed``
            和错误文本，用户取消（返回空路径）则静默返回。成功只提示导出数量，不展示
            Android 内部文档 URI，也不修改应用数据或存储。
        """
        # 导出当前角色为 JSON 文件；不勾选「同时导出默认角色」时只导出自己添加的角色
        if not BIRTHDAYS:
            self._show_result_dialog(False, self.t("export_empty"))
            return
        include_defaults = bool(getattr(include_defaults_box, "value", False))
        document = _build_character_export(BIRTHDAYS, NAMES, include_defaults)
        if not document["characters"]:
            self._show_result_dialog(False, self.t("export_no_added"))
            return
        file_name = f"CharactersBirthday_{datetime.now():%Y%m%d_%H%M%S}.json"
        payload = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        try:
            picker = self._get_file_picker()
            saved_path = await picker.save_file(
                dialog_title=self.t("export_dialog_title"),
                file_name=file_name,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                src_bytes=payload,
            )
        except Exception as exc:
            self._show_result_dialog(False, self.t("export_failed", error=str(exc)))
            return
        if not saved_path:
            return                    # 用户取消保存
        # Android 的 save_file 返回的是文档 URI 路径（如 /document/14），对用户不直观，
        # 这里只提示导出数量与已保存成功，不展示内部路径
        self._show_result_dialog(True, self.t("export_success_saved", n=len(document["characters"])))

    def _confirm_import(self, entries):
        """显示导入确认对话框，说明将按键合并/覆盖多少条角色。

        参数:
            entries: 已通过 ``_parse_character_import`` 校验的条目列表，每项含
                ``key``、``name``、``birthday``。

        返回:
            无返回值。

        副作用:
            调用 ``page.show_dialog`` 显示模态 ``AlertDialog``。取消按钮只关闭弹窗；
            确认按钮通过 ``page.run_task`` 异步调用 ``_commit_import(entries)``，在
            确认前不会写存储或改动内存。
        """
        # 导入前确认：按键名合并 / 覆盖，其余角色与收藏不变
        confirm_dialog = ft.AlertDialog(
            modal=True,
            bgcolor=CARD_BG,
            title=ft.Text(self.t("import_button"), size=FONT_NAME, weight="bold",
                          color=TEXT),
            content=ft.Text(self.t("import_confirm", n=len(entries)),
                            size=FONT_SUB, color=TEXT),
            actions=[
                ft.TextButton(
                    content=ft.Text(self.t("btn_cancel"), size=FONT_SUB, color=SUBTEXT),
                    # 取消导入仅关闭确认框，不修改内存或存储。
                    on_click=lambda e: self.page.pop_dialog(),
                ),
                ft.TextButton(
                    content=ft.Text(self.t("import_button"), size=FONT_SUB, color=ACCENT),
                    # 确认后把已校验条目交给异步合并流程，由 _commit_import 关闭对话框。
                    on_click=lambda e: self.page.run_task(self._commit_import, entries),
                ),
            ],
        )
        self.page.show_dialog(confirm_dialog)

    async def _commit_import(self, entries):
        """把已校验的导入条目合并到角色数据并持久化。

        参数:
            entries: ``_parse_character_import`` 返回的条目列表；键名唯一且生日已规范化。

        返回:
            无返回值。

        流程与副作用:
            1. 获取存储；不可用时关闭确认框并弹出 ``import_failed``，不改内存。
            2. 在副本上合并：根据键此前是否已出现在当前 ``BIRTHDAYS`` 统计新增/更新数量。
               内置默认键会移出自定义和墓碑；若名称、生日与内置默认值完全一致则清除
               ``edited`` 覆盖，否则写入覆盖记录。非默认键会清除其墓碑：若已在
               ``custom`` 则更新自定义，若已在 ``edited`` 则更新覆盖，否则新增自定义项。
               合并后的名称与生日写入临时字典，未涉及的角色及收藏保持不变。
            3. 序列化自定义、墓碑（排序列表）、覆盖三个存储键；先逐个读取旧值（读取异常
               按不存在处理），再依次写入。任一写入抛异常时，对旧值不为 ``None`` 的键
               尽力回写旧值（回滚异常忽略；原来不存在的键无法用 ``set`` 删除，可能留下
               部分写入），随后关闭确认框、弹出失败提示并保持内存状态不变。
            4. 写入成功后关闭确认框，提交 ``state`` 与全局 ``BIRTHDAYS`` / ``NAMES``，
               重建卡片、应用语言并选中原选中项（若已不存在则回退到 Top 首个、全部首个或
                ``None``），刷新页面。若页面栈中存在路由为 ``/settings/transfer`` 的视图，
                则从该位置截断并重建传输页以更新统计与空提示，然后显示包含新增/更新数量
                的成功弹窗。
            5. 最后异步为本次导入的键重新排期生日提醒（同一稳定 id 会覆盖旧通知），
               不取消未导入角色的提醒。
        """
        # 把校验后的角色合并进当前数据：内置键走 edited/清墓碑，自定义键走 custom/edited；
        # 写存储成功后再更新内存，失败则保持原状并提示；随后重建界面与闹钟
        storage = _storage(self.page)
        if storage is None:
            self.page.pop_dialog()
            self._show_result_dialog(False, self.t("import_failed", error="storage unavailable"))
            return
        default_keys = set(DEFAULT_BIRTHDAYS)
        new_custom = dict(self.state["custom"])
        new_deleted = set(self.state["deleted"])
        new_edited = dict(self.state["edited"])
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
                # 保留角色键原有来源分类：自定义仍归 custom，改名或其余覆盖仍归 edited；
                # 只有从未出现过的键才新增为自定义角色。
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
            # 先快照三个将被覆盖的存储键，后续写入失败时才能尽力恢复原内容。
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
            # 存储层可能已部分更新，但内存仍保持旧数据，避免界面与持久化状态进一步分叉。
            self.page.pop_dialog()
            self._show_result_dialog(False, self.t("import_failed", error=str(exc)))
            return

        self.page.pop_dialog()          # 关掉确认框
        self.state["custom"] = new_custom
        self.state["deleted"] = new_deleted
        self.state["edited"] = new_edited
        BIRTHDAYS.clear()
        BIRTHDAYS.update(new_birthdays)
        NAMES.clear()
        NAMES.update(new_names)
        self._build_cards()
        self._apply_lang()
        keep_selected = self.state["selected"]
        if keep_selected not in BIRTHDAYS:
            keep_selected = self.state["top"][0][0] if self.state["top"] else (
                self.state["all"][0] if self.state["all"] else None)
        self._select(keep_selected)
        self.page.update()
        # 重新构造「导出 / 导入角色数据」页，刷新统计与空状态提示
        idx = next((i for i, v in enumerate(self.page.views)
                    if getattr(v, "route", None) == "/settings/transfer"), None)
        if idx is not None:
            del self.page.views[idx:]
            self.page.views.append(self._settings_view("transfer"))
            self.page.update()
        self._show_result_dialog(True, self.t("import_success", added=added, updated=updated))
        # 导入/更新角色的生日提醒按新数据重新排期
        await self._schedule_reminders(imported_keys)

    async def _import_characters(self):
        """通过系统文件选择器读取并校验 JSON，随后展示导入确认框。

        返回:
            无返回值。

        流程与副作用:
            调用懒创建的 ``FilePicker.pick_files`` 打开单选 JSON 对话框，启用
            ``with_data=True`` 优先直接取文件字节；调起选择器抛异常时弹出
            ``import_read_failed`` 和错误文本。用户取消（空列表）时静默返回。若选中的
            文件对象没有 ``bytes``，则尝试用其 ``path`` 以二进制读取，``OSError`` 会显示
            ``import_read_failed``；内容仍为空则显示同样的失败标题和“空文件内容”错误。
            字符串内容先按 UTF-8 编码，否则转为字节后以 ``utf-8-sig`` 解码（兼容 BOM）
            并解析 JSON；解码或解析异常提示 ``import_invalid_json``。格式校验由
            ``_parse_character_import`` 完成：``_ImportDataError`` 的 ``empty`` 代码提示
            ``import_empty_file``，其他格式错误提示 ``import_invalid_format``。全部通过后
            只调用 ``_confirm_import(entries)`` 等待用户确认，本方法不直接写数据或存储。
            选择器调起失败与文件读取失败均有弹窗，用户取消不弹窗。
        """
        # 系统文件选择器读取 JSON（with_data 直接拿到文件内容），校验后弹出确认框
        try:
            picker = self._get_file_picker()
            files = await picker.pick_files(
                dialog_title=self.t("import_dialog_title"),
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                allow_multiple=False,
                with_data=True,
            )
        except Exception as exc:
            self._show_result_dialog(False, self.t("import_read_failed", error=str(exc)))
            return
        if not files:
            return                    # 用户取消选择
        picked = files[0]
        raw = getattr(picked, "bytes", None)
        if raw is None:
            # 某些平台/版本不填 bytes，此时退回选择结果给出的本地路径读取。
            path = getattr(picked, "path", None)
            if path:
                try:
                    with open(path, "rb") as file:
                        raw = file.read()
                except OSError as exc:
                    self._show_result_dialog(False, self.t("import_read_failed", error=str(exc)))
                    return
        if raw is None:
            self._show_result_dialog(False, self.t("import_read_failed", error="empty file content"))
            return
        try:
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            # utf-8-sig 可去掉 Windows 编辑器可能写入的 BOM，再严格按 UTF-8 解码 JSON。
            data = json.loads(bytes(raw).decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError, TypeError):
            self._show_result_dialog(False, self.t("import_invalid_json"))
            return
        try:
            entries = _parse_character_import(data)
        except _ImportDataError as exc:
            self._show_result_dialog(False, self.t("import_empty_file") if exc.code == "empty"
                                else self.t("import_invalid_format"))
            return
        self._confirm_import(entries)
