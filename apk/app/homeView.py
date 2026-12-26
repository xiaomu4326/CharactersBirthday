"""主页视图：控件创建、布局挂载、卡片与详情刷新、语言切换与每秒时钟刷新。

``HomeMixin`` 构成应用的主界面：顶部标题与实时日期、设置入口、角色搜索式下拉框、当前
角色详情卡（收藏按钮、生日、精确到秒的倒计时）、可滚动的收藏/Top5 卡片列表、总数页脚
以及由开发者模式控制的底部测试时间条。它还负责主页与设置页之间的页面栈导航、语言
切换的即时刷新与持久化，以及后台每秒刷新循环。

关键状态与控件属性：

- ``self.state``：维护 ``lang``、``selected``、``today``、``today_key``（``MM-DD``）、
  ``all``（收藏优先排列的全部键）、``top``（全体最近生日 Top5）、``top_count``、
  ``fav_list``、各分区标题控件与空角色引导控件引用；``favorites`` 等角色差异字段由
  ``CharacterMixin`` 读写。
- ``self.card_refs``：当前渲染卡片的 ``(键名, 卡片容器, 序号容器, 序号文本)``，用于选中
  时更新边框和高亮；``self.card_badges``：``(徽章容器, 徽章文本, 键名)``，用于在语言或
  数据刷新时重算剩余天数与“今天”配色。
- 主页控件属性：``title_text``、``subtitle_text``、``calendar_button``、``settings_button``、``select_label``、
  ``dropdown``、``detail_name``、``detail_caption``、``favorite_button``、``detail_meta``、
  ``detail_countdown``、``footer``、``cards_list``；``dev_bar`` 等由 ``DeveloperMixin``
  创建并在 ``_mount_home`` 中挂载。
- ``self.language_save_lock``：异步锁，串行化连续语言切换时对客户端存储的写入。

协作关系与副作用：

- 初始化顺序由 ``BirthdayApp.__init__`` 控制：先 ``_init_home_widgets``，再
  ``_init_dev_widgets``，最后 ``_mount_home`` 把控件加入页面。
- 数据排序来自 ``birthdayCore``（``_all_characters`` / ``_top_characters`` /
  ``_favorite_characters`` / ``_remaining_days`` / ``_countdown``），时间来自 ``clock``
  （可被开发者模式调整）；数据变更后由 ``CharacterMixin`` 调用 ``_build_cards``、
  ``_apply_lang``、``_select``。
- ``_open_settings`` / ``_open_add_from_home`` 来自设置 Mixin；``_toggle_favorite`` 来自
  角色操作 Mixin；``_schedule_reminders`` / ``_maybe_notify`` 来自通知 Mixin。
- ``_tick`` 作为后台任务持续刷新选中详情与标题时钟；跨应用日期时重建卡片、重算徽章和
  语言文案并检查生日横幅；每个迭代末刷新页面，再休眠一秒。所有刷新均基于内存数据，
  不直接写存储。
"""
import asyncio
import flet as ft

from .data import BIRTHDAYS, NAMES, TRANSLATIONS
from .theme import (BG, HEADER_BG, HEADER_FG, HEADER_SUB, CARD_BG, CARD_BORDER, TEXT,
                   SUBTEXT, RANK_BG, RANK_FG, ACCENT, ACCENT_TODAY,
                   FONT_TITLE, FONT_SUB, FONT_NAME, FONT_META, FONT_DAYS, FONT_RANK, FONT_COUNTDOWN,
                   _border)
from .constants import LANGUAGE_STORAGE_KEY
from .clock import _clock_now, _clock_today, _clock_dev_enabled
from .birthdayCore import (_all_characters, _top_characters, _favorite_characters,
                           _remaining_days, _countdown)
from .storage import _storage


class HomeMixin:
    """主页控件、卡片/详情刷新、语言切换与每秒时钟循环的 Mixin。

    依赖宿主提供 ``self.page``、``self.state``、``self.t``，并期望
    ``self._init_dev_widgets`` 已创建 ``dev_bar`` 及各开发者文本/按钮控件，以及：

    - ``UiMixin`` 的页面构造/弹窗能力与 ``CharacterMixin`` 的数据操作能力；
    - ``_open_settings``、``_open_add_from_home``、``_sync_dropdown_menu_height`` 由本类
      或设置 Mixin 提供；``_toggle_favorite``、``_schedule_reminders``、``_maybe_notify``
      由角色操作/通知 Mixin 提供；
    - ``BIRTHDAYS``、``NAMES``、``TRANSLATIONS`` 与 ``birthdayCore`` 的排序/倒计时函数，
      以及 ``storage._storage`` 读取客户端存储。

    关键可变字段为 ``self.state``（语言、选中项、今日日期、排序后的列表与分区控件引用）、
    ``self.card_refs``、``self.card_badges`` 和 ``self.language_save_lock``。多数刷新方法
    只改控件字段，不自行调用 ``page.update()``，由调用方或 ``_tick`` 统一刷新页面。
    """

    def _init_home_widgets(self):
        """创建主页所有可复用控件属性，供布局和回调共享引用。

        初始化标题/日期文本、设置按钮、角色选择标签与支持输入过滤的下拉框、详情卡中的
        名称/收藏按钮/说明/生日信息/倒计时、页脚以及可扩展的卡片 ``ListView``。下拉框
        初始无选项，选中事件调用 ``_select(e.control.value)``，菜单高度按当前页面高度
        动态限制；收藏按钮点击时把当前 ``state['selected']`` 传给 ``_toggle_favorite``。

        返回:
            无返回值。

        副作用:
            在 ``self`` 上创建各 UI 控件属性并绑定回调，不向页面添加控件、不修改数据或
            刷新页面；调用前需已有 ``self.page`` 与可用的 ``self.t``/``state``。
        """
        # ---------- 控件（先创建，供回调与布局共同引用） ----------
        self.title_text = ft.Text("", size=FONT_TITLE, weight="bold", color=HEADER_FG,
                             text_align=ft.TextAlign.CENTER)
        self.subtitle_text = ft.Text("", size=FONT_SUB, color=HEADER_SUB,
                                text_align=ft.TextAlign.CENTER)

        self.settings_button = ft.TextButton(
            content=ft.Text("", size=FONT_META, color=HEADER_SUB),
            # 主页设置入口默认打开设置主菜单；_open_settings 负责压栈和刷新。
            on_click=lambda e: self._open_settings(),
            style=ft.ButtonStyle(color=HEADER_SUB),
        )
        # 顶部「日历」入口：由日历 Mixin 的 _open_calendar 压入生日日历整页。
        self.calendar_button = ft.TextButton(
            content=ft.Text(self.t("calendar_button"), size=FONT_META, color=HEADER_SUB),
            on_click=lambda e: self._open_calendar(),
            style=ft.ButtonStyle(color=HEADER_SUB),
        )

        self.select_label = ft.Text("", size=FONT_SUB, color=SUBTEXT)

        self.dropdown = ft.Dropdown(
            options=[],
            # 选中某行时把其键名交给 _select，由后者同步高亮与详情。
            on_select=lambda e: self._select(e.control.value),
            text_size=FONT_SUB,
            fill_color=CARD_BG,
            border_color=CARD_BORDER,
            color=TEXT,
            expand=True,
            menu_height=self._dropdown_menu_height(),
            # 角色很多时可以直接输入名字筛选，不用在长列表里翻
            enable_filter=True,
        )
        self.detail_name = ft.Text("", size=FONT_NAME, weight="bold", color=TEXT)
        self.detail_caption = ft.Text("", size=FONT_META, color=SUBTEXT)
        self.favorite_button = ft.TextButton(
            content=ft.Text(self.t("favorite_add"), size=FONT_META, color=SUBTEXT),
            style=ft.ButtonStyle(padding=ft.Padding(4, 0, 4, 0)),
            # 点击时读取最新选中角色；_toggle_favorite 会自行忽略 None/无效键。
            on_click=lambda e: self.page.run_task(self._toggle_favorite, self.state["selected"]),
        )
        self.detail_meta = ft.Text("", size=FONT_META, color=SUBTEXT)
        self.detail_countdown = ft.Text("--", size=FONT_COUNTDOWN, weight="bold",
                                   color=ACCENT, text_align=ft.TextAlign.CENTER)

        self.footer = ft.Text("", size=FONT_META, color=SUBTEXT,
                         text_align=ft.TextAlign.CENTER)

        self.cards_list = ft.ListView(controls=[], spacing=0, expand=True,
                                 padding=ft.Padding(0, 4, 0, 4))

    def _mount_home(self):
        """把主页控件组装为分区布局并挂载到 Flet 页面。

        构造顶部栏（右上设置按钮、标题、实时日期）、角色选择行、详情卡片、页脚容器，然后
        调用 ``page.add`` 添加一个占满可用空间的 ``SafeArea`` + ``Column``。列顺序为
        顶部栏、选择行、详情卡、``cards_list``（其内部再渲染收藏区和 Top5 分区标题与
        卡片）、页脚以及默认隐藏的 ``self.dev_bar``。顶部栏 Container 的深色背景延伸到
        状态栏后方，其内容用内嵌 SafeArea(avoid_intrusions_top=True) 避开状态栏图标；
        外层 SafeArea 只保留底部导航栏安全边距（仅 avoid_intrusions_bottom=True），
        配合根 View 零内边距实现全屏铺满。

        返回:
            无返回值。

        副作用:
            通过 ``page.add`` 挂载界面，使控件开始在页面上显示；不重新创建控件，不主动
            调用 ``page.update()`` 或修改业务数据。依赖 ``_init_home_widgets`` 与
            ``_init_dev_widgets`` 已先执行。
        """
        # 顶部深色背景必须铺到屏幕最上沿（状态栏后方）而不是被 SafeArea 推到下方：
        # 因此把 SafeArea(avoid_intrusions_top=True) 放进 Container 内部，只让按钮/标题避开状态栏图标区域，
        # 外层 Container 的 HEADER_BG 背景负责覆盖整个状态栏区域，彻底消除顶部白边。
        header = ft.Container(
            content=ft.SafeArea(
                avoid_intrusions_top=True,
                avoid_intrusions_left=False,
                avoid_intrusions_right=False,
                avoid_intrusions_bottom=False,
                content=ft.Column(
                    [
                        ft.Row([self.calendar_button, self.settings_button],
                               alignment=ft.MainAxisAlignment.END),
                        self.title_text,
                        self.subtitle_text,
                    ],
                    spacing=0,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            ),
            bgcolor=HEADER_BG,
            padding=ft.Padding(0, 8, 0, 18),
        )

        select_row = ft.Container(
            content=ft.Row(
                [self.select_label, self.dropdown],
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
                            self.detail_name,
                            ft.Row(
                                [self.favorite_button, self.detail_caption],
                                spacing=4,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    self.detail_meta,
                    self.detail_countdown,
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
            content=self.footer,
            margin=ft.Margin(0, 6, 0, 14),
        )

        # 根 Page 已清零内边距：外层不再用默认四周 SafeArea（否则左右/顶部仍留系统背景边框），
        # 只把 avoid_intrusions_bottom 设为 True 避开手势导航条，其余方向 False，
        # 让深色顶部栏与浅色内容背景真正铺满左右与上方屏幕边缘。
        self.page.add(
            ft.SafeArea(
                avoid_intrusions_top=False,
                avoid_intrusions_left=False,
                avoid_intrusions_right=False,
                avoid_intrusions_bottom=True,
                content=ft.Column(
                    [header, select_row, detail, self.cards_list,
                     footer_row, self.dev_bar],
                    spacing=0,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    expand=True,
                ),
                expand=True,
            )
        )

    def _days_text(self, days):
        """把剩余天数转成显示文案，并标记是否为今天生日。

        参数:
            days: 由生日计算得到的剩余天数；``0`` 返回“今天”，``1`` 返回“明天”，其他值
                返回“天数 + 单位”的形式。

        返回:
            ``(文案, 是否为今天)`` 二元组；只有 ``days == 0`` 时第二项为真。

        副作用:
            无，仅读取当前语言文案并构造字符串。
        """
        if days == 0:
            return self.t("today"), True
        if days == 1:
            return self.t("tomorrow"), False
        return f"{days} {self.t('days_unit')}", False

    def _dropdown_menu_height(self):
        """按当前页面高度计算下拉菜单的最大高度（dp）。

        取 ``self.page.height``，缺失/为假时回退 800；将页面高度的 40% 截断为整数后限制
        在 140 到 420 之间。这样角色很多时菜单不会铺满并超出屏幕，显式高度使菜单内部
        可滚动，底部条目仍可访问。

        返回:
            计算出的菜单高度整数。

        副作用:
            无，仅读取页面尺寸。
        """
        # 菜单最多占屏幕高度的 40%（夹在 140~420 dp 之间）。
        # 不限制时，角色一多菜单会往下铺满并超出屏幕，最下面的条目既看不到也点不到；
        # 显式给高度后，菜单内部可滚动。
        screen_height = self.page.height or 800
        return max(140, min(int(screen_height * 0.4), 420))

    def _sync_dropdown_menu_height(self):
        """同步下拉菜单高度到当前窗口尺寸。

        首次布局完成、旋转或分屏触发尺寸变化时重新调用 ``_dropdown_menu_height``；仅当
        结果与 ``dropdown.menu_height`` 不同时更新属性并刷新页面，避免无变化时重复刷新。

        返回:
            无返回值。

        副作用:
            可能修改 ``self.dropdown.menu_height`` 并调用 ``page.update()``；不修改数据。
        """
        # 屏幕尺寸变化（首次布局完成 / 旋转 / 分屏）后重新计算菜单高度
        height = self._dropdown_menu_height()
        if self.dropdown.menu_height != height:
            self.dropdown.menu_height = height
            self.page.update()

    def _refresh_favorite_button(self):
        """根据当前选中项及收藏集合刷新详情卡收藏按钮的文字与颜色。

        未选中角色时显示“收藏”文案并使用副文字色；选中角色在收藏集合中显示已收藏文案和
        当天强调色，否则显示收藏文案和副文字色。

        返回:
            无返回值。

        副作用:
            修改 ``favorite_button.content.value`` 与 ``color``；不调用页面刷新、不写存储。
        """
        # 刷新详情卡上的收藏按钮：☆ 收藏 / ★ 已收藏
        en = self.state["selected"]
        if en is None:
            self.favorite_button.content.value = self.t("favorite_add")
            self.favorite_button.content.color = SUBTEXT
            return
        is_fav = en in self.state["favorites"]
        self.favorite_button.content.value = (self.t("favorite_added") if is_fav
                                         else self.t("favorite_add"))
        self.favorite_button.content.color = ACCENT_TODAY if is_fav else SUBTEXT

    def _refresh_detail(self):
        """根据当前选中角色刷新详情区的名称、生日信息和秒级倒计时。

        先刷新收藏按钮；若 ``state['selected']`` 为 ``None``，显示无数据提示、清空生日
        信息、倒计时置为 ``--`` 并返回。否则用 ``NAMES`` / ``BIRTHDAYS`` 填充显示名和
        “生日 + 键名”信息。若角色生日（规范化后的 ``MM-DD``）等于应用今天的
        ``state['today_key']``，直接显示“今天”并使用当天强调色。

        其他情况调用 ``_countdown(en)`` 取得 ``(天, 时, 分, 秒)`` 并格式化为
        ``N天 HH:MM:SS``；若返回 ``None``，生日字段非空时显示“不存在的日期”，为空则
        显示 ``--``，颜色相应使用副文字色或强调色。倒计时计算使用应用时钟（受开发者
        测试时间影响）。

        返回:
            无返回值。

        副作用:
            仅更新详情区控件文本与颜色，不调用 ``page.update()``，不读写存储。
        """
        # 根据当前选中的角色刷新详情区的名字、生日和秒级倒计时
        self._refresh_favorite_button()
        en = self.state["selected"]
        if en is None:
            self.detail_name.value = self.t("no_data")
            self.detail_meta.value = ""
            self.detail_countdown.value = "--"
            self.detail_countdown.color = ACCENT
            return

        birthday = BIRTHDAYS.get(en)
        self.detail_name.value = NAMES.get(en, en)
        self.detail_meta.value = f"{self.t('birthday')} {birthday} · {en}"

        if birthday == self.state["today_key"]:
            self.detail_countdown.value = self.t("today")
            self.detail_countdown.color = ACCENT_TODAY
            return

        countdown = _countdown(en)
        if countdown is None:
            # 生日写在那里、但现实中没有这一天（例如 8 月 32 日）：给个明确说法
            self.detail_countdown.value = self.t("no_such_date") if birthday else "--"
            self.detail_countdown.color = SUBTEXT if birthday else ACCENT
            return
        days, hours, minutes, seconds = countdown
        self.detail_countdown.value = (
            f"{days}{self.t('days_unit')} {hours:02d}:{minutes:02d}:{seconds:02d}"
        )
        self.detail_countdown.color = ACCENT

    def _refresh_badges(self):
        """重新计算每张已渲染卡片徽章的剩余天数文案与配色。

        遍历 ``self.card_badges`` 中的 ``(徽章容器, 徽章文本, 键名)``：通过
        ``_remaining_days`` 取当前应用日期下的剩余天数；返回 ``None``（角色/日期不可解析）
        时跳过该卡片、保留旧显示。否则用 ``_days_text`` 得到文案和今天标记，更新徽章文本
        并让今天生日使用当天强调色背景，其余用普通强调色；徽章文字颜色保持创建时的白色。

        返回:
            无返回值。

        副作用:
            更新现有徽章控件属性；不改变卡片排序、不重建列表，也不调用页面刷新。
        """
        # 重新计算各卡片徽章的剩余天数，刷新文案与“今天生日”配色
        for badge_box, badge_text, en in self.card_badges:
            days = _remaining_days(en)
            if days is None:
                continue
            days_text, is_today = self._days_text(days)
            badge_text.value = days_text
            badge_box.bgcolor = ACCENT_TODAY if is_today else ACCENT

    def _select(self, en):
        """切换当前选中角色并同步下拉框、卡片高亮和详情卡。

        参数:
            en: 角色键名；也可为 ``None`` 表示无选中（清空下拉值与高亮并显示无数据详情）。

        返回:
            无返回值。

        副作用:
            写入 ``state['selected']`` 与 ``dropdown.value``；遍历 ``card_refs``，将匹配
            卡片的边框、序号圆底和序号文字设为选中强调样式，其余恢复普通样式；随后调用
            ``_refresh_detail`` 更新详情内容。不调用 ``page.update()``、不写存储；若
            ``en`` 不在当前卡片引用中则没有任何卡片高亮。
        """
        # 切换选中角色：同步下拉框显示、高亮对应卡片，并刷新详情卡片
        self.state["selected"] = en
        self.dropdown.value = en
        for key, card, rank_box, rank_text in self.card_refs:
            if key == en:
                card.border = _border(2, ACCENT)
                rank_box.bgcolor = ACCENT
                rank_text.color = "#FFFFFF"
            else:
                card.border = _border(2, CARD_BORDER)
                rank_box.bgcolor = RANK_BG
                rank_text.color = RANK_FG
        self._refresh_detail()

    def _build_cards(self):
        """重建主页角色排序状态、下拉选项和收藏/Top5 卡片列表。

        每次角色数据、收藏或应用日期变化后调用。首先从 ``BIRTHDAYS`` 与当前收藏集合计算：

        - ``state['all'] = _all_characters(favorites)``：全部键名，收藏优先，再按生日临近
          排序（无法计算生日者靠后），用于下拉选项；
        - ``state['top'] = _top_characters(5)``：全体角色（包括收藏）中最近生日的至多 5 位，
          不受收藏影响；``top_count`` 保存其长度；
        - ``state['fav_list'] = _favorite_characters(favorites)``：收藏角色按生日临近排序。

        随后重置分区标题/空态文本引用，重建下拉选项（显示为“显示名 · 键名”），清空
        ``card_refs``、``card_badges`` 和 ``cards_list.controls``。内部辅助函数构造：

        1. 收藏分区：仅当 ``fav_list`` 非空时添加标题和带星号、独立从 1 编号的卡片；
        2. Top5 分区：无论是否有角色都先添加标题（数量为 ``top_count``），再为每项添加
           普通编号卡片；同一角色若既收藏又进入 Top5，会同时出现在两个分区；
        3. 空状态：仅当既无收藏又无 Top5 时添加提示文字和蓝色“添加角色”按钮，按钮直达
           设置→角色设置→添加页，并保存文本控件引用以支持语言切换刷新。

        返回:
            无返回值。

        副作用:
            修改上述 ``state`` 字段、下拉选项和列表控件，保存供高亮/徽章/多语言刷新使用的
            控件引用。不调用 ``page.update()``；调用方负责在完成后刷新页面。
        """
        # 重建预览区：收藏角色单独成区放在最上方（按生日临近排序）；
        # 下方始终是全体角色的最近生日 Top5（收藏不占 Top5 的名额）。
        self.state["all"] = _all_characters(self.state["favorites"])
        self.state["top"] = _top_characters(5)
        self.state["top_count"] = len(self.state["top"])
        fav_list = _favorite_characters(self.state["favorites"])
        self.state["fav_list"] = fav_list
        self.state["fav_header"] = None
        self.state["top_header"] = None
        self.state["empty_hint_text"] = None
        self.state["empty_add_button_text"] = None

        self.dropdown.options = [
            ft.dropdown.Option(key=en, text=f"{NAMES.get(en, en)} · {en}")
            for en in self.state["all"]
        ]

        self.card_refs.clear()
        self.card_badges.clear()
        self.cards_list.controls.clear()

        def _add_section_header(text):
            """向卡片列表追加分区标题并返回标题文本控件。

            参数:
                text: 已本地化的分区标题文字。

            返回:
                新建的 ``ft.Text`` 控件；调用方把它存入 ``state`` 以便语言切换时就地更新。

            副作用:
                在 ``self.cards_list.controls`` 追加带边距的标题容器；不刷新页面。
            """
            header = ft.Text(text, size=FONT_META, color=SUBTEXT)
            self.cards_list.controls.append(ft.Container(
                content=header, margin=ft.Margin(18, 10, 18, 0)))
            return header

        def _add_card(en, days, index, starred=False):
            """为角色构造一张可点击卡片并登记引用。

            参数:
                en: 角色键名；用于读取显示名/生日和绑定点击选中。
                days: 剩余天数，决定徽章文案与是否使用“今天”强调色。
                index: 该卡片在所属分区中的显示序号（从 1 开始）。
                starred: 是否位于收藏分区；真时在显示名前加星号。

            返回:
                无返回值。

            副作用:
                创建序号、名称/生日、徽章和卡片容器；用默认参数绑定点击回调
                ``_select(en)``，防止循环闭包捕获错误项；把卡片加入列表并分别登记到
                ``card_refs`` 与 ``card_badges``，供选中高亮和每日徽章刷新使用。
            """
            days_text, is_today = self._days_text(days)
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
                # 默认参数 en=en 固定当前卡片键名，点击时选中这张卡片对应的角色。
                on_click=lambda e, en=en: self._select(en),
            )

            self.card_refs.append((en, card, rank_box, rank_text))
            self.card_badges.append((badge_box, badge_text, en))
            self.cards_list.controls.append(card)

        # 收藏分区（仅当有收藏时显示）：全部收藏按生日临近排序，独立编号
        if fav_list:
            self.state["fav_header"] = _add_section_header(
                self.t("favorites_title", n=len(fav_list)))
            for index, (en, days) in enumerate(fav_list, start=1):
                _add_card(en, days, index, starred=True)

        # 最近生日 Top5：始终是全体角色里生日最近的 5 位，不受收藏影响
        self.state["top_header"] = _add_section_header(
            self.t("preview_title", top=self.state["top_count"]))
        for index, (en, days) in enumerate(self.state["top"], start=1):
            _add_card(en, days, index)

        if not fav_list and not self.state["top"]:
            # 一个角色都没有：一行提示 + 一个按钮，点击直达「设置 → 角色设置 → 添加角色」
            empty_hint_text = ft.Text(self.t("empty_add_hint"), size=FONT_SUB, color=TEXT,
                                      text_align=ft.TextAlign.CENTER)
            empty_add_button_text = ft.Text(f"＋ {self.t('add_character')}", size=FONT_SUB,
                                            weight="bold", color="#FFFFFF")
            add_button = ft.Container(
                content=empty_add_button_text,
                bgcolor=ACCENT,
                border_radius=8,
                padding=ft.Padding(24, 12, 24, 12),
                # 空角色引导按钮一次压入设置菜单/角色设置/添加页三层，返回可逐级退出。
                on_click=lambda e: self._open_add_from_home(),
            )
            self.cards_list.controls.append(ft.Container(
                content=empty_hint_text, alignment=ft.Alignment.CENTER,
                margin=ft.Margin(18, 34, 18, 0)))
            self.cards_list.controls.append(ft.Container(
                content=ft.Row([add_button], alignment=ft.MainAxisAlignment.CENTER),
                margin=ft.Margin(18, 12, 18, 24)))
            self.state["empty_hint_text"] = empty_hint_text
            self.state["empty_add_button_text"] = empty_add_button_text

    def _refresh_clock(self):
        """刷新顶部日期时间文本，并在开发者模式开启时同步底部测试时间文本。

        通过 ``_clock_now()`` 取应用当前时间（开发者模式下为真实时间加测试偏移），按
        ``date_format`` 本地化模板填入年、月、日、时、分、秒并更新 ``subtitle_text``。
        若 ``_clock_dev_enabled()`` 为真，同时把 ``dev_time_text`` 更新为补零格式的
        ``YYYY-MM-DD HH:MM:SS``；不会调整开发者控制条可见性或重建滚轮。

        返回:
            无返回值。

        副作用:
            更新文本控件值，不调用 ``page.update()``、不修改时钟或存储。
        """
        # 顶部显示应用当前日期与时间，精确到秒（开发者模式下显示测试时间）
        now = _clock_now()
        self.subtitle_text.value = self.t(
            "date_format",
            year=now.year, month=now.month, day=now.day,
            hour=now.hour, minute=now.minute, second=now.second,
        )
        if _clock_dev_enabled():
            self.dev_time_text.value = (
                f"{now.year:04d}-{now.month:02d}-{now.day:02d} "
                f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}"
            )

    def _apply_lang(self):
        """按当前语言刷新主页所有静态文案、分区标题、徽章和详情。

        依次更新页面/顶部标题、实时日期格式、选择标签、详情说明、已有收藏/Top5 分区
        标题（使用当前数量重新格式化）、空角色提示与按钮文案、角色总数页脚、设置按钮
        以及开发者控制条上的标题和各按钮标签（即使控制条隐藏也预先填好）。最后调用
        ``_refresh_badges`` 与 ``_refresh_detail`` 刷新动态天数与收藏/倒计时文本。

        返回:
            无返回值。

        副作用:
            就地更新各类文本控件；不重建卡片或下拉选项，不修改数据或存储，也不自行调用
            ``page.update()``（调用方统一刷新页面）。依赖 ``state`` 中保存的分区/空态
            标题引用非 ``None`` 时才更新对应控件。
        """
        # 按当前语言刷新所有静态文案与徽章
        self.page.title = self.t("app_title")
        self.title_text.value = self.t("app_title")
        self._refresh_clock()
        self.select_label.value = self.t("select_character")
        self.detail_caption.value = self.t("until_next_birthday")
        if self.state.get("fav_header") is not None:
            self.state["fav_header"].value = self.t("favorites_title", n=len(self.state["fav_list"]))
        if self.state.get("top_header") is not None:
            self.state["top_header"].value = self.t("preview_title", top=self.state["top_count"])
        if self.state.get("empty_hint_text") is not None:
            self.state["empty_hint_text"].value = self.t("empty_add_hint")
            self.state["empty_add_button_text"].value = f"＋ {self.t('add_character')}"
        self.footer.value = self.t("total_count", n=len(self.state["all"]), top=self.state["top_count"])
        self.calendar_button.content.value = self.t("calendar_button")
        self.settings_button.content.value = self.t("settings")
        # 开发者模式控制条上的文案
        self.dev_title.value = self.t("dev_title")
        self.dev_reset_btn.content.value = self.t("dev_reset_now")
        self.dev_minus_day_btn.content.value = self.t("dev_minus_day")
        self.dev_plus_day_btn.content.value = self.t("dev_plus_day")
        self.dev_minus_hour_btn.content.value = self.t("dev_minus_hour")
        self.dev_plus_hour_btn.content.value = self.t("dev_plus_hour")
        self._refresh_badges()
        self._refresh_detail()

    async def _persist_language(self, lang):
        """把选定语言写入客户端持久化存储，并串行化并发保存。

        参数:
            lang: 要保存的语言代码字符串（调用方保证来自受支持的语言列表）。

        返回:
            无返回值。

        副作用:
            获取存储失败时弹出 ``lang_save_failed``（错误为 ``storage unavailable``）并
            返回。否则在 ``async with self.language_save_lock`` 保护下等待
            ``storage.set(LANGUAGE_STORAGE_KEY, lang)``，避免连续切换时并发写入相互穿插；
            写入异常被捕获并弹出带异常文本的 ``lang_save_failed``。失败不会回滚内存中已
            切换的语言，只表示退出重进后可能不会保留。
        """
        # 把界面语言写入客户端存储（SharedPreferences）；
        # 写失败不阻止本次切换，只提示退出重进后不会保留
        storage = _storage(self.page)
        if storage is None:
            self._show_result_dialog(False, self.t("lang_save_failed", error="storage unavailable"))
            return
        try:
            async with self.language_save_lock:
                await storage.set(LANGUAGE_STORAGE_KEY, lang)
        except Exception as exc:
            self._show_result_dialog(False, self.t("lang_save_failed", error=str(exc)))

    def _set_lang(self, lang):
        """切换界面语言，刷新主页文案并异步重排通知、保存语言。

        参数:
            lang: 目标语言代码（如 ``zh`` / ``en`` / ``ja``）；若是当前语言则直接返回，
                不做任何更新或保存。

        返回:
            无返回值。

        副作用:
            更新 ``state['lang']``，立即执行 ``_apply_lang`` 并刷新页面；随后通过
            ``page.run_task`` 在后台为全部当前 ``BIRTHDAYS`` 重排系统生日提醒，使通知
            标题/正文同步新语言（稳定 id 覆盖旧排期）；同时后台调用
            ``_persist_language(lang)`` 写入存储。两个任务不等待结果，存储失败的提示由
            ``_persist_language`` 负责；本方法不校验语言代码、不重建角色卡片。
        """
        # 在 设置 → 语言设置 里选定语言后切换并刷新界面文案，同时保存选择
        if lang == self.state["lang"]:
            return
        self.state["lang"] = lang
        self._apply_lang()
        self.page.update()
        # 文案变了，已排的闹钟正文也要跟着换成新语言
        self.page.run_task(self._schedule_reminders, list(BIRTHDAYS))
        # 记住语言：退出重进后从客户端存储读回
        self.page.run_task(self._persist_language, lang)

    def _push_page(self, view):
        """把新视图压入 Flet 页面栈并刷新。

        参数:
            view: 已构造好的 ``ft.View``。

        返回:
            无返回值。

        副作用:
            ``page.views.append(view)`` 后调用 ``page.update()``；Android 返回键会触发
            ``page.on_view_pop``，最终由 ``_pop_page`` 弹出当前页。不写存储或业务数据。
        """
        # 压入一层整页；安卓返回键会触发 page.on_view_pop
        self.page.views.append(view)
        self.page.update()

    def _pop_page(self, view=None):
        """弹出当前页面，返回页面栈中的上一层。

        参数:
            view: 可选的被系统返回键弹出的视图；如果它仍在 ``page.views`` 中则精确移除，
                否则（包括未传入或已不在栈中）退化为弹出最后一个视图。

        返回:
            无返回值。

        副作用:
            当页面栈只有一个根视图时不执行任何操作；否则修改 ``page.views`` 并调用
            ``page.update()``。该保护避免把主页根视图弹掉，也不修改业务数据或存储。
        """
        # 返回上一页：系统返回键会把被弹出的页传进来
        if len(self.page.views) <= 1:
            return
        if view is not None and view in self.page.views:
            self.page.views.remove(view)
        else:
            self.page.views.pop()
        self.page.update()

    def _on_system_view_pop(self, e):
        """响应系统返回键 / 边缘返回手势触发的页面弹出事件（Flet ``ViewPopEvent``）。

        参数:
            e: Flet 传入的事件对象；``e.view`` 为本次请求弹出的视图，可能为 ``None``。

        返回:
            无返回值。

        副作用:
            仅当页面栈中还有上层视图时，调用 ``_pop_page`` 精确移除该视图并
            ``page.update()``，使 Python 的 ``page.views`` 与 Flutter 侧路由保持同步；
            不写存储或业务数据。若只有主页根视图则直接返回，把返回动作留给系统处理应用
            退出/最小化。未注册此处理器时，系统返回手势可能只让 Flutter 侧退场而
            Python 页面栈仍残留旧视图，返回主页后再次点击入口会压入错位路由或留下不可见
            的遮罩，表现为按钮全部无法点击、只能强行退出应用恢复。上层对话框由 Flet
            的 Navigator 先关闭（见 ``UiMixin._page`` 的 ``on_confirm_pop`` 兼容处理），
            到达这里的 view_pop 表示整页已经实际弹出，因此必须同步移除，不能因对话框
            列表非空而跳过。
        """
        # 根视图不允许被弹掉；此时不处理，让 Android 按默认行为退到桌面。
        if len(self.page.views) <= 1:
            return
        self._pop_page(getattr(e, "view", None))

    async def _tick(self):
        """主页每秒刷新循环：更新倒计时/时钟，跨应用日期时重排卡片和文案。

        返回:
            正常情况下永不返回；任务被取消时由 ``asyncio.sleep(1)`` 传播取消异常。

        每轮流程与副作用:
            调用 ``_refresh_detail`` 刷新选中角色详情和收藏按钮，调用 ``_refresh_clock``
            更新顶部实时日期与开发者时间文本；通过 ``_clock_today()`` 检测应用日期是否
            不同（自然跨午夜或开发者模式修改测试时间）。若跨日，则写入新的 ``today`` 与
            ``today_key``，重建卡片以重新按新日期排序、刷新全部语言相关文案，若有选中项
            重新高亮并更新详情，再调用 ``_maybe_notify`` 检查当天生日横幅（可能弹一次
            SnackBar）。随后重新计算下拉菜单高度，仅在变化时写入属性；最后统一刷新页面并
            休眠约一秒。循环没有异常捕获或退出条件；本循环本身不写角色存储或重排系统闹钟。
        """
        # 每秒刷新一次倒计时与时钟；跨天时重新排序卡片并刷新日期相关文案
        while True:
            self._refresh_detail()
            self._refresh_clock()
            new_today = _clock_today()
            if new_today != self.state["today"]:
                # 日期变化会改变每个角色的剩余天数与排序，也会改变“今天”徽章和详情分支。
                self.state["today"] = new_today
                self.state["today_key"] = (
                    f"{self.state['today'].month:02d}-{self.state['today'].day:02d}"
                )
                self._build_cards()
                self._apply_lang()
                if self.state["selected"] is not None:
                    self._select(self.state["selected"])
                self._maybe_notify()
            # 页面高度可能要等首帧之后才拿得到，这里兜底同步一次菜单高度（无变化时不会触发更新）
            height = self._dropdown_menu_height()
            if self.dropdown.menu_height != height:
                self.dropdown.menu_height = height
            # 上面各步骤只改控件属性和内存状态，这里统一提交一帧，然后等待下一秒刷新。
            self.page.update()
            await asyncio.sleep(1)
