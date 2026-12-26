"""APK 应用控制器：组装各个 Mixin，维护页面状态并启动 Flet 应用。

模块职责：
- BirthdayApp 通过多继承把主页、设置页、角色增删改、数据导入导出、通知、开发者模式等 Mixin
  的控件和事件处理器组合到同一个对象上；本模块只负责构造共享状态、初始化控件树与启动异步任务。
- main(page) 是交给 Flet 的页面回调：每个 Flet Page 创建一个 BirthdayApp 并立即调用 run()。

主要符号：
- BirthdayApp：应用控制器；__init__ 初始化 state/通知/页面控件，t() 取三语文案，run() 启动界面。
- main：Flet 页面入口回调。

依赖：asyncio（语言保存锁）、flet、data（BIRTHDAYS/NAMES/TRANSLATIONS）、theme、clock、
notifications 与各视图/动作 Mixin。注意 BIRTHDAYS、NAMES 是 data.py 中的可变字典对象，应用运行
期间的本地存储读回与用户操作会原地更新它们（data.py 源文件和 DEFAULT_* 默认快照不变）。

数据流/副作用：__init__ 会重置进程内开发者测试时钟、创建 Flet 控件并挂载首页；run() 会覆盖
page.on_resize、反复刷新页面、启动后台 tick 与异步存储读回，并在可用时请求 Android 通知权限。
"""
import asyncio

import flet as ft

from .data import BIRTHDAYS, NAMES, TRANSLATIONS
from .theme import BG
from .clock import _clock_today, reset_dev_clock
from .notifications import create_notifications, NotificationMixin
from .uiWidgets import UiMixin
from .homeView import HomeMixin
from .settingsViews import SettingsMixin
from .characterViews import CharacterViewMixin
from .transferView import TransferMixin
from .characterActions import CharacterMixin
from .developer import DeveloperMixin
from .calendarView import CalendarMixin


class BirthdayApp(UiMixin, HomeMixin, SettingsMixin, CharacterViewMixin,
                  TransferMixin, CharacterMixin, NotificationMixin, DeveloperMixin,
                  CalendarMixin):
    """Flet 版角色生日倒计时应用。

    继承顺序把通用控件、主页、设置、角色视图、导入导出、角色动作、通知和开发者模式的 Mixin
    组合成同一命名空间：所有 Mixin 都通过 self.page、self.state、self.t(...) 以及 homeView
    创建的控件引用协作。类自身只实现初始化、文案格式化与启动流程，其余行为来自各 Mixin。
    """

    def __init__(self, page: ft.Page):
        """创建控制器并挂载首页控件。

        参数 page：Flet 根页面对象；保存为 self.page，后续所有控件、异步任务、导航和存储
        访问都复用它。

        返回 None。初始化顺序有依赖：先关闭上次可能残留的开发者测试时钟并读取真实日期，
        再建立共享 state 与系统通知服务；随后创建主页控件（_init_home_widgets）、开发者控制
        条（_init_dev_widgets），最后把两者一起挂到页面（_mount_home 使用 self.dev_bar）。
        同时清零 Flet 根 View 默认的 10dp 内边距、设置统一背景色与透明系统栏样式，避免
        主页四周出现默认留白边框，并让状态栏/导航栏图标在深色顶部与浅色底部背景上清晰可见。

        此刻尚未调用 _build_cards/_apply_lang，列表与卡片为空，界面文案和持久化数据由 run()
        及随后启动的 _load_custom_characters 补齐。失败路径：Flet 控件构造、通知服务构造或
        page.add 权限/环境错误会直接向外传播，本方法不捕获。副作用：改写 clock 模块全局偏移，
        创建并注册控件、初始化锁和若干可变容器。
        """
        self.page = page
        # Flet 根 Page 的默认 root View 自带四周 10dp 内边距且背景透明（显示为系统白底），
        # 在全面屏手机上会形成一圈边框，顶部还会叠加状态栏高度显得留白更大。这里把根 View
        # 内边距清零并使用应用底色，让主页的深色标题栏与浅色内容区铺满整个屏幕；同时在
        # Android 14 及以下通过 MainActivity 开启 edge-to-edge，Android 15+ 沿用系统强制
        # 全屏行为。状态栏透明并配浅色图标（顶部为深色标题栏），导航栏透明并配深色图标
        # （底部为浅色应用背景），关闭系统自动对比度遮罩以保持配色一致；原生 MainActivity
        # 先设置首帧前的系统栏外观，这里再通过 Flet Theme 覆盖 Flutter 首帧后的默认样式。
        self.page.padding = 0
        self.page.bgcolor = BG
        self.page.theme = ft.Theme(
            system_overlay_style=ft.SystemOverlayStyle(
                status_bar_color=ft.Colors.TRANSPARENT,
                status_bar_icon_brightness=ft.Brightness.LIGHT,
                system_navigation_bar_color=ft.Colors.TRANSPARENT,
                system_navigation_bar_divider_color=ft.Colors.TRANSPARENT,
                system_navigation_bar_icon_brightness=ft.Brightness.DARK,
                enforce_system_status_bar_contrast=False,
                enforce_system_navigation_bar_contrast=False,
            )
        )
        reset_dev_clock()   # 每次启动应用：开发者测试时间从真实时间开始
        # 可变状态：语言、当前选中角色、今天日期、全部角色列表、Top 数量等
        # 先重置时钟再取 today，确保启动时的「今天」一定是系统真实日期而不是上次测试时间。
        today = _clock_today()
        self.state = {
            # 当前界面语言代码（zh/en/ja）；启动后在 _load_custom_characters 中按已存值更新。
            "lang": "zh",
            # 当前选中角色的键名；run() 初始化为最近生日的第一位，无角色时为 None。
            "selected": None,
            # 应用时钟的「今天」（date）及用于匹配生日的两位月日键（"MM-DD"）。
            "today": today,
            "today_key": f"{today.month:02d}-{today.day:02d}",
            # 全部角色的显示顺序（收藏在前，各自按剩余天数排序）；Top 列表及其长度。
            "all": [],
            "top": [],
            "top_count": 0,
            # 应用内生日提示当天是否已弹出过：保存 ISO 日期字符串用于同日去重。
            "notified_date": None,
            "custom": {},        # 应用内添加的角色：键名 -> {"name", "birthday"}
            "deleted": set(),    # 已删除的内置角色键名（墓碑；改名后不再显示的旧键也可能记于此）
            "edited": {},        # 修改角色信息后的覆盖值：键名 -> {"name", "birthday"}
            "favorites": set(),  # 收藏的角色键名（独立分区显示在 Top5 上方）
            "fav_list": [],      # 收藏分区当前显示的角色 [(键名, 剩余天数)]，按生日临近排序
            "fav_header": None,  # 收藏分区标题控件
            "top_header": None,  # Top5 分区标题控件
            "empty_hint_text": None,        # 零角色引导：提示行控件
            "empty_add_button_text": None,  # 零角色引导：添加入口按钮文字控件
        }
        # 系统通知服务（仅 Android 打包环境可用）；本地运行时为 None，退化为 SnackBar
        # 这里只创建服务对象；排期、请求权限和取消由 notifications/characterActions Mixin 调用。
        self.notifications = create_notifications()
        # 卡片控件引用缓存：_build_cards 重建后填充，_select/_refresh_badges 按角色键更新高亮与文案。
        self.card_refs = []      # [(en, card, rank_box, rank_text)]
        self.card_badges = []    # (badge_box, badge_text, en)
        # 连续切换语言时把异步持久化写入串行化，避免并发写入互相覆盖或乱序。
        self.language_save_lock = asyncio.Lock()   # 连续切换语言时保证写入顺序
        # 文件选择器按需创建并跨导入/导出页面复用；用可变字典保存，便于懒初始化后回写。
        self.file_picker_holder = {"picker": None}
        # 先创建主页与开发者控件，再把包含 self.dev_bar 的整棵树挂载到页面。
        self._init_home_widgets()
        self._init_dev_widgets()
        self._mount_home()

    def t(self, text_key, **kwargs):
        """取 text_key 对应的文案，可用关键字参数填充占位符（如 {n}）。

        参数名不用 key，是为了让文案占位符可以直接叫 {key}。

        参数：
        - text_key：翻译字典中的键；若当前语言缺少该键，直接把 text_key 本身作为文案返回。
        - **kwargs：用于填充文案中 {占位符} 的关键字参数；为空时跳过 str.format，原样返回模板。

        返回：当前语言的文案字符串，或在提供 kwargs 时格式化后的字符串。状态依赖
        self.state["lang"]。失败路径：lang 不在 TRANSLATIONS 中会抛 KeyError；格式化时缺少
        对应关键字、占位符格式错误等由 str.format 抛 KeyError/ValueError 等，均不在此捕获。
        副作用：只读翻译表和 state，不修改界面。
        """
        text = TRANSLATIONS[self.state["lang"]].get(text_key, text_key)
        if kwargs:
            return text.format(**kwargs)
        return text

    def run(self):
        """填充首页数据、应用语言并启动每秒刷新、读回本地数据与通知权限请求。

        无参数，返回 None。执行顺序：
        1. _build_cards() 按 state["favorites"] 重建下拉与卡片，填充 all/top/top_count 等；
        2. 若存在有效生日角色，默认选中最近生日的第一位（top[0][0]）；
        3. _apply_lang() 刷新界面文案，再对选中项调用 _select() 同步高亮与详情卡；
        4. 注册 page.on_resize 菜单高度回调与 page.on_view_pop 系统返回处理回调，强制
           page.update()，并同步下拉菜单高度；
        5. 通过 page.run_task 非阻塞启动 _tick()（永不结束的每秒刷新）、_load_custom_characters()
           （读回客户端存储、刷新界面、弹应用内生日提示并排期系统提醒）；
        6. 若 notifications 非 None，再启动 request_permissions() 请求通知权限（Android 13+）。

        这里的异步任务只被调度、不在 run() 内 await，因此 run() 会立即返回；任务中的异常由
        Flet 的任务运行机制处理，本方法不捕获。副作用包括修改选中状态、设置 page 回调、刷新
        控件和触发存储/通知异步操作。
        """
        # 构建首页卡片；首次启动尚未从存储读回 favorites（为空），Top 来自初始 BIRTHDAYS。
        self._build_cards()
        if self.state["top"]:
            self.state["selected"] = self.state["top"][0][0]
        self._apply_lang()
        if self.state["selected"] is not None:
            self._select(self.state["selected"])
        # 首帧渲染后才知道真实窗口高度：立即算一次，之后旋转/分屏再跟着更新
        # 事件对象未被使用，lambda 只负责把 resize 通知转成菜单高度同步。
        self.page.on_resize = lambda e: self._sync_dropdown_menu_height()
        # 系统返回键 / 两侧向内滑动的返回手势统一交给 _on_system_view_pop 弹栈，
        # 避免 Flutter 路由已退回主页而 Python 的 page.views 仍残留旧页导致按钮失效。
        self.page.on_view_pop = self._on_system_view_pop
        self.page.update()
        self._sync_dropdown_menu_height()
        # run_task 返回后协程仍在页面事件循环中运行；_tick 内是 while True 循环。
        self.page.run_task(self._tick)
        # 读回应用内添加过的角色（读完会刷新界面，并顺带做当天的生日通知）
        self.page.run_task(self._load_custom_characters)
        if self.notifications is not None:
            # 应用在前台时尽早请求通知权限（Android 13+ 运行时权限）
            self.page.run_task(self.notifications.request_permissions)


def main(page: ft.Page):
    """Flet 页面入口：为一个页面创建控制器并启动应用。

    参数 page：Flet 传给页面回调的根 Page 对象。返回 None。该函数创建新的 BirthdayApp，
    立即调用 run() 完成首页构建并调度异步任务；未捕获的构造或启动异常会向外传播给 Flet。
    副作用均由 BirthdayApp.__init__ 与 run() 产生（重置测试时钟、构建控件、启动后台任务等）。
    """
    BirthdayApp(page).run()
