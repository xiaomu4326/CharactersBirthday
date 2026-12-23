"""设置页视图：菜单、角色设置入口、收藏管理、语言、开发者模式与关于。

``SettingsMixin`` 负责按视图名称构造设置页并管理其页面栈路由。每个视图都是即时构建的
``ft.View``，通过 ``UiMixin._page`` 包装统一顶栏和滚动容器，路由以 ``/settings`` 开头：

- ``/settings``：设置主菜单，提供角色设置、语言、开发者模式、关于和恢复初始设置入口；
- ``/settings/characters``：角色设置的二级菜单，串联添加、编辑、收藏管理、数据传输和删除；
- ``/settings/favorites``：展示已收藏角色并允许移除或搜索添加收藏；
- ``/settings/language``：显示可用语言，切换后刷新设置页面栈并持久化；
- ``/settings/developer``：显示开发者模式状态、当前测试时间以及开启/关闭入口；
- ``/settings/about``：应用图标、简介、版本、许可证说明、可折叠 MIT License 全文、
  AI 注释与 GitHub 仓库链接；
- ``/settings/add``、``/settings/edit``、``/settings/delete`` 与 ``/settings/transfer``
  分别委托给其他 Mixin 的视图构建方法。

关键共享状态与协作：

- ``self.state['lang']``：当前语言，语言页通过与 ``LANG_ORDER`` 对比标记当前项；
- ``self.state['favorites']``：收藏角色键集合，用于收藏管理页的已收藏/可添加分区；
- ``self.page.views``：Flet 页面栈，``_open_settings`` / ``_push_page`` 负责压栈，
  语言切换和开发者开关会重建栈顶相关视图；
- ``self._make_character_search``、``_manage_toggle``、``_confirm_reset_settings``、
  ``_set_lang``、``_on_dev_toggle``、``_open_github`` 等宿主方法承担实际交互；
- 数据来源 ``BIRTHDAYS``、``NAMES``、``APP_VERSION``、``MIT_LICENSE``、``GITHUB_URL``
  与多语言表均为只读读取，本模块不直接写存储或修改角色数据（语言与收藏操作委托其他
  Mixin，恢复设置也只弹出确认框）。
"""
import flet as ft

from .data import APP_VERSION, BIRTHDAYS, GITHUB_URL, MIT_LICENSE, NAMES, TRANSLATIONS
from .theme import (BG, HEADER_BG, HEADER_FG, CARD_BG, CARD_BORDER, TEXT, SUBTEXT,
                   ACCENT, ACCENT_TODAY, ERROR, FONT_SUB, FONT_NAME, FONT_META, _border)
from .constants import LANG_ORDER, LANG_NAMES
from .clock import _clock_dev_enabled, _clock_now
from .birthdayCore import _favorite_characters, _all_characters, _remaining_days


class SettingsMixin:
    """设置菜单及其子页面构造与路由分发的 Mixin。

    依赖宿主提供 ``self.page``、``self.state``、``self.t``，以及其它 Mixin 提供的：

    - ``_page``、``_settings_entry``、``_make_character_search``（``UiMixin``）；
    - ``_view_add``、``_view_edit``、``_view_delete``（``CharacterViewMixin``）；
    - ``_view_transfer``（``TransferMixin``）；
    - ``_set_lang``、``_days_text``、``_push_page``（``HomeMixin``）；
    - ``_manage_toggle``、``_confirm_reset_settings``（``CharacterMixin``）；
    - ``_on_dev_toggle`` 与 ``_clock_dev_enabled`` / ``_clock_now``（``DeveloperMixin`` /
      ``clock`` 模块）。

    构造视图时会读取最新状态与语言；交互回调再调用对应协作方法。``self.page.views``
    决定返回键逐层回退的路径，设置子页本身不保存额外持久化字段。
    """

    def _open_settings(self, view="menu"):
        """压入指定的设置子页。

        参数:
            view: ``_settings_view`` 识别的视图名称，默认 ``"menu"``（设置主菜单）。

        返回:
            无返回值。

        副作用:
            调用 ``_push_page(self._settings_view(view))`` 构造新视图并压入页面栈，
            随后刷新页面；按返回键会弹出该层。
        """
        # 设置：菜单 / 添加 / 删除 / 关于，各自压一层整页
        self._push_page(self._settings_view(view))

    def _open_add_from_home(self):
        """从主页零角色引导按钮直达“设置 → 角色设置 → 添加角色”。

        返回:
            无返回值。

        副作用:
            依次向 ``page.views`` 追加设置主菜单、角色设置菜单和添加角色页三层视图，
            使返回键能逐层退回，而不只是直接跳到添加页后无处返回。仅追加视图并刷新
            页面，不修改角色数据。
        """
        # 主页零角色引导按钮：直接进入 设置 → 角色设置 → 添加角色；返回键逐层退回
        self.page.views.append(self._settings_view("menu"))
        self.page.views.append(self._settings_view("characters"))
        self.page.views.append(self._settings_view("add"))
        self.page.update()

    def _settings_view(self, view):
        """按名称分发并构造一个全新的设置视图。

        参数:
            view: 视图名称；识别 ``menu``、``characters``、``favorites``、``transfer``、
                ``language``、``developer``、``add``、``edit``、``delete``。其他任意值
                回退到 ``_view_about()``。

        返回:
            对应页面的 ``ft.View``。每次调用都会重新构造，因此本地化文案、候选列表和
            状态显示均为当前最新值。

        副作用:
            取决于目标视图构造方法（读取共享状态并创建控件），本身不压栈、不刷新页面，
            也不写存储。非预期名称不会报错，而是显示关于页。
        """
        # 按名称构造设置页（每次打开重新构造，文案与候选都是最新的）
        if view == "menu": return self._view_menu()
        if view == "characters": return self._view_characters()
        if view == "favorites": return self._view_favorites()
        if view == "transfer": return self._view_transfer()
        if view == "language": return self._view_language()
        if view == "developer": return self._view_developer()
        if view == "add": return self._view_add()
        if view == "edit": return self._view_edit()
        if view == "delete": return self._view_delete()
        return self._view_about()

    def _view_menu(self):
        """构建设置主菜单页（路由 ``/settings``）。

        返回:
            包含“角色设置”“语言设置”“开发者模式”“关于”四个普通入口，以及使用
            错误色强调的“恢复初始设置”入口的 ``ft.View``。

        副作用:
            前四项点击后调用 ``_open_settings`` 压入对应子页；恢复初始设置直接调用
            ``_confirm_reset_settings`` 弹出确认框，不先导航。仅构造函数与回调。
        """
        # 菜单项统一使用同步回调：前四项压入子页，恢复设置直接弹确认框。
        return self._page(
            self.t("settings"),
            [
                self._settings_entry(
                    self.t("character_settings"), TEXT,
                    lambda e: self._open_settings("characters"),
                ),
                self._settings_entry(
                    self.t("language_settings"), TEXT,
                    lambda e: self._open_settings("language"),
                ),
                self._settings_entry(
                    self.t("developer_mode"), TEXT,
                    lambda e: self._open_settings("developer"),
                ),
                self._settings_entry(
                    self.t("about"), TEXT,
                    lambda e: self._open_settings("about"),
                ),
                self._settings_entry(
                    self.t("reset_settings"), ERROR,
                    lambda e: self._confirm_reset_settings(),
                ),
            ],
            "/settings",
        )

    def _view_characters(self):
        """构建“角色设置”二级菜单页（路由 ``/settings/characters``）。

        返回:
            按顺序提供添加角色、编辑角色、收藏管理、数据传输和删除角色入口的
            ``ft.View``；添加和删除分别带 ``＋`` / ``－`` 前缀并以普通/错误色区分。

        副作用:
            各入口均调用 ``_open_settings(名称)`` 压入对应子页，不直接执行增删改或传输。
        """
        # 角色设置二级菜单的每个入口都通过 _open_settings 追加一层独立视图。
        return self._page(
            f"{self.t('settings')} · {self.t('character_settings')}",
            [
                self._settings_entry(
                    f"＋ {self.t('add_character')}", TEXT,
                    lambda e: self._open_settings("add"),
                ),
                self._settings_entry(
                    self.t("edit_character"), TEXT,
                    lambda e: self._open_settings("edit"),
                ),
                self._settings_entry(
                    self.t("favorite_manage"), TEXT,
                    lambda e: self._open_settings("favorites"),
                ),
                self._settings_entry(
                    self.t("transfer_data"), TEXT,
                    lambda e: self._open_settings("transfer"),
                ),
                self._settings_entry(
                    f"－ {self.t('delete_character')}", ERROR,
                    lambda e: self._open_settings("delete"),
                ),
            ],
            "/settings/characters",
        )

    def _view_favorites(self):
        """构建“收藏角色管理”页（路由 ``/settings/favorites``）。

        页面分两部分：

        - 已收藏列表：通过 ``_favorite_characters(state['favorites'])`` 得到按生日临近排序
          的有效收藏（仅含当前仍存在且日期可解析的角色）。每项展示带星号的显示名、生日和
          剩余天数文案，右侧“移除”按钮通过 ``page.run_task`` 异步调用
          ``_manage_toggle(k, False)``；成功后会重建本页。
        - 添加收藏区：从 ``_all_characters()`` 中排除已收藏键，得到候选；有候选时构造
          搜索选择器并附“添加收藏”按钮，点击时异步调用
          ``_manage_toggle(get_add_selected(), True)``。没有候选时根据是否还有其他角色显示
          “全部已收藏”或“无数据”提示。

        返回:
            路由为 ``/settings/favorites`` 的 ``ft.View``。

        副作用:
            读取 ``state['favorites']``、``BIRTHDAYS``、``NAMES`` 和当前语言；按钮回调
            的收藏写入、主页重排与失败弹窗全部委托给 ``_manage_toggle`` /
            ``_set_favorite``。本方法不直接改收藏集合。
        """
        fav_items = _favorite_characters(self.state["favorites"])
        controls = [
            ft.Text(self.t("favorite_manage_hint"), size=FONT_META, color=SUBTEXT),
            ft.Text(self.t("favorite_list_label", n=len(fav_items)),
                    size=FONT_SUB, weight="bold", color=TEXT),
        ]
        if not fav_items:
            controls.append(ft.Text(self.t("favorite_none"), size=FONT_SUB,
                                    color=SUBTEXT))
        else:
            for en, days in fav_items:
                info = ft.Column(
                    [
                        ft.Text(f"★ {NAMES.get(en, en)}", size=FONT_SUB,
                                weight="bold", color=TEXT),
                        ft.Text(f"{BIRTHDAYS.get(en, '')} · {self._days_text(days)[0]}",
                                size=FONT_META, color=SUBTEXT),
                    ],
                    spacing=2,
                    expand=True,
                )
                remove_button = ft.TextButton(
                    content=ft.Text(self.t("favorite_remove"), size=FONT_META,
                                    color=ERROR),
                    # 默认参数 k=en 绑定当前行键名，避免循环闭包捕获最后一次迭代值。
                    on_click=lambda e, k=en: self.page.run_task(self._manage_toggle, k, False),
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
        controls.append(ft.Text(self.t("favorite_add_section"), size=FONT_SUB,
                                weight="bold", color=TEXT))
        non_favorites = [en for en in _all_characters()
                         if en not in self.state["favorites"]]
        if non_favorites:
            # 只为尚未收藏的角色建立选择器；回调中的 _refresh_add_search 暂不参与本页状态，
            # 添加成功后会由 _manage_toggle 重新构造整个收藏管理页。
            add_search_controls, get_add_selected, _refresh_add_search = self._make_character_search(
                non_favorites, non_favorites[0], self.t("favorite_pick"))

            def _add_from_manage(e):
                """收藏管理页“添加收藏”按钮的点击回调。

                参数:
                    e: Flet 点击事件，不参与逻辑。

                返回:
                    无返回值。

                副作用:
                    通过 ``page.run_task`` 异步调用 ``_manage_toggle``，传入搜索器当前
                    选中的键和 ``favorite=True``；实际写存储、刷新主页和重建管理页由该
                    方法完成，本回调不等待也不检查当前键是否为 ``None``。
                """
                self.page.run_task(self._manage_toggle, get_add_selected(), True)

            controls.extend(add_search_controls)
            controls.append(self._settings_entry(self.t("favorite_add"), ACCENT,
                                            _add_from_manage))
        else:
            controls.append(ft.Text(
                self.t("favorite_all_added") if _all_characters() else self.t("no_data"),
                size=FONT_SUB, color=SUBTEXT))
        return self._page(
            f"{self.t('settings')} · {self.t('favorite_manage')}",
            controls,
            "/settings/favorites",
        )

    def _view_language(self):
        """构建语言选择页（路由 ``/settings/language``）。

        按 ``LANG_ORDER`` 为每种语言生成一个设置条目：当前语言前加 ``✓`` 并使用强调色，
        其余语言前留空白并使用普通文字色。点击不同语言时调用 ``_set_lang`` 切换内存
        状态、刷新文案，并触发提醒重排与语言持久化后台任务；随后从页面栈中找到
        ``/settings`` 所在层，删除它及其后的所有视图并重建为“新语言主菜单 + 新语言
        语言页”，保证返回时上一页也是新语言。若未找到设置主菜单层则只刷新当前页。

        返回:
            对应路由的 ``ft.View``。

        副作用:
            条目构造仅读取 ``state['lang']``；点击回调会修改语言并重建页面栈，可能的
            持久化失败提示由 ``_persist_language`` 负责，本方法不直接写存储。
        """
        def _choose_lang(code):
            """切换到指定语言并重建设置页栈以同步全部文案。

            参数:
                code: 目标语言代码（来自 ``LANG_ORDER``）。

            返回:
                无返回值；若 ``code`` 与当前 ``state['lang']`` 相同则立即返回，不做任何
                更新。

            副作用:
                调用 ``_set_lang(code)`` 刷新主页并启动通知重排、语言持久化异步任务；
                若页面栈存在路由为 ``/settings`` 的视图，截断该位置及之后的所有视图，再
                追加新语言的主菜单和语言页，最后刷新页面。不会等待后台任务完成。
            """
            # 选定语言：切换界面，并把设置栈用新语言重建（返回时菜单也是新语言）
            if code == self.state["lang"]:
                return
            self._set_lang(code)
            idx = next((i for i, v in enumerate(self.page.views)
                        if getattr(v, "route", None) == "/settings"), None)
            if idx is not None:
                del self.page.views[idx:]
                self.page.views.append(self._settings_view("menu"))
                self.page.views.append(self._settings_view("language"))
            self.page.update()

        entries = []
        for code in LANG_ORDER:
            is_current = code == self.state["lang"]
            entries.append(self._settings_entry(
                ("✓ " if is_current else "   ") + LANG_NAMES[code],
                ACCENT if is_current else TEXT,
                # 用默认参数 c=code 绑定当前语言代码，避免闭包引用循环结束后的最后一个值。
                lambda e, c=code: _choose_lang(c),
            ))
        return self._page(
            f"{self.t('settings')} · {self.t('language_settings')}",
            entries,
            "/settings/language",
        )

    def _view_developer(self):
        """构建开发者模式设置页（路由 ``/settings/developer``）。

        根据 ``_clock_dev_enabled()`` 显示开启/关闭状态文本；开启时追加一行补零格式的
        当前应用测试时间（来自 ``_clock_now()``）。末尾生成一个切换条目：已开启时用错误
        色显示“关闭”，未开启时用强调色显示“开启”，点击调用 ``_on_dev_toggle(e)``。

        返回:
            对应路由的 ``ft.View``，包含说明文字、状态、可选当前测试时间和开关入口。

        副作用:
            仅读取时钟与本地化文案；点击开关会修改进程内测试时钟并重建该设置页、刷新
            主页，但不写持久化存储。
        """
        enabled = _clock_dev_enabled()
        controls = [
            ft.Text(self.t("dev_intro"), size=FONT_SUB, color=TEXT),
            ft.Text(self.t("dev_status_on") if enabled else self.t("dev_status_off"),
                    size=FONT_SUB, weight="bold",
                    color=(ACCENT if enabled else SUBTEXT)),
        ]
        if enabled:
            now = _clock_now()
            controls.append(ft.Text(
                f"{self.t('dev_current_label')}  {now.year:04d}-{now.month:02d}-{now.day:02d} "
                f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}",
                size=FONT_META, color=SUBTEXT,
            ))
        controls.append(self._settings_entry(
            self.t("dev_disable") if enabled else self.t("dev_enable"),
            ERROR if enabled else ACCENT,
            # 点击交给 DeveloperMixin 切换测试时钟并重建当前开发者设置页。
            lambda e: self._on_dev_toggle(e),
        ))
        return self._page(
            f"{self.t('settings')} · {self.t('developer_mode')}",
            controls,
            "/settings/developer",
        )

    def _view_about(self):
        """构建“关于”页（路由 ``/settings/about``）。

        从上到下展示应用图标（``icon.png``，居中 88×88）、应用简介、版本标签与
        ``APP_VERSION``、许可证标签与说明、可展开的 MIT License 全文、AI 使用注释以及
        GitHub 仓库链接。许可证区域使用默认折叠的 ``ft.ExpansionTile``，展开后正文为
        可选择复制的 ``MIT_LICENSE`` 完整文本。GitHub 地址使用强调色，点击容器时通过
        ``page.run_task`` 调用 ``_open_github``。

        返回:
            路由为 ``/settings/about`` 的 ``ft.View``。

        副作用:
            仅构造控件和回调；许可证展开是控件自身交互，打开浏览器链接的捕获异常行为在
            ``_open_github`` 中处理，本方法不主动发起网络请求或修改存储。
        """
        return self._page(
            f"{self.t('settings')} · {self.t('about')}",
            [
                ft.Row(
                    [ft.Image(src="icon.png", width=88, height=88)],
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                ft.Text(self.t("about_intro"), size=FONT_SUB, color=TEXT),
                ft.Row(
                    [
                        ft.Text(self.t("version_label"), size=FONT_META, color=SUBTEXT),
                        ft.Text(APP_VERSION, size=FONT_SUB, color=TEXT),
                    ],
                    spacing=8,
                ),
                ft.Text(f"{self.t('license_label')}  {self.t('license_text')}",
                        size=FONT_META, color=SUBTEXT),
                # 许可证全文默认折叠，展开后容器内使用可选中的多行文本展示完整 MIT 条款。
                ft.ExpansionTile(
                    title=ft.Text("MIT License", size=FONT_SUB, weight="bold",
                                  color=TEXT),
                    subtitle=ft.Text(self.t("mit_license_hint"), size=FONT_META,
                                     color=SUBTEXT),
                    controls=[
                        ft.Container(
                            content=ft.Text(MIT_LICENSE, size=FONT_META,
                                            color=TEXT, selectable=True),
                            padding=ft.Padding(4, 0, 4, 10),
                        ),
                    ],
                    expanded=False,
                    bgcolor=CARD_BG,
                    collapsed_bgcolor=CARD_BG,
                    text_color=TEXT,
                    collapsed_text_color=TEXT,
                    icon_color=ACCENT,
                    collapsed_icon_color=ACCENT,
                    shape=ft.RoundedRectangleBorder(radius=8),
                    collapsed_shape=ft.RoundedRectangleBorder(radius=8),
                    tile_padding=ft.Padding(14, 2, 8, 2),
                    controls_padding=ft.Padding(14, 0, 14, 12),
                ),
                ft.Text(self.t("ai_note"), size=FONT_META, color=SUBTEXT),
                ft.Text(self.t("github_label"), size=FONT_META, color=SUBTEXT),
                # 整行地址容器可点击，点击后调度异步打开外部仓库页面。
                ft.Container(
                    content=ft.Text(GITHUB_URL, size=FONT_META, color=ACCENT),
                    on_click=lambda e: self.page.run_task(self._open_github),
                ),
            ],
            "/settings/about",
        )

    async def _open_github(self):
        """在系统可用浏览器中打开项目的 GitHub 仓库地址。

        异步创建 ``ft.UrlLauncher`` 并调用 ``launch_url(GITHUB_URL)``。任何异常（例如
        平台没有可用浏览器或插件不可用）都被静默忽略，不向用户弹窗，也不影响其他功能。

        返回:
            无返回值（成功与否均不返回状态）。

        副作用:
            可能唤起外部浏览器打开 ``GITHUB_URL``；不修改应用状态或存储。
        """
        # 打开仓库页面；没有可用浏览器时静默失败，不影响其他功能
        try:
            await ft.UrlLauncher().launch_url(GITHUB_URL)
        except Exception:
            pass
