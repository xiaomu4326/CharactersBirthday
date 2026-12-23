"""系统通知（flet-android-notifications / flutter_local_notifications）与生日提醒排期。

本模块负责两件彼此独立的事：

1. 创建 Android 打包环境下可用的系统通知服务。``flet_android_notifications`` 是可选
   依赖，非 Android/未打包环境导入失败时 ``_BaseNotifications`` 为 ``None``，应用内的
   ``NotificationMixin`` 会退化为只显示 SnackBar，而不会因系统通知不可用而阻塞启动。
2. 通过 ``NotificationMixin`` 计算并排期/取消生日提醒。提醒使用稳定通知 id（同一角色
   同一次生日重复排期时覆盖原通知），由底层插件交给系统闹钟机制；即使 App 进程退出，
   到点仍由系统排期的通知负责提醒。

关键状态与依赖：

- 宿主需设置 ``self.notifications``：由 ``create_notifications()`` 创建的服务或 ``None``。
- ``self.state['notified_date']``：记录当天已经展示过应用内生日横幅的 ISO 日期，避免
  同一进程内重复弹出；这里只处理应用内 ``SnackBar``，系统通知栏提醒交由定时通知。
- ``self.page`` 与 ``self.t``：分别用于显示对话框和按当前语言生成通知标题/正文。
- 排期/取消方法由角色操作、语言切换、数据导入和启动读回等流程调用：新增、修改、导入、
  恢复默认后会重新排期，删除角色时会取消其所有 occurrences 的闹钟。

模块级还包含对 Flet 1.0.5 的兼容补丁：某些插件版本未声明控件类型名，实例化前补上
``_c`` 属性以避免控件校验报错。排期能力探测、单个排期与取消调用均有异常保护，提醒层面
的失败不会中断角色数据操作。
"""
import flet as ft

from .data import BIRTHDAYS, NAMES
from .theme import ACCENT_TODAY, FONT_SUB
from .clock import _clock_today
from .birthdayCore import _remaining_days, _reminder_datetime, _reminder_id
from .constants import REMINDER_OCCURRENCES, REMINDER_CHANNEL_ID

# 系统通知（仅 Android 打包环境会安装该包；Windows 本地运行时退化为应用内 SnackBar）。
# flet-android-notifications 底层为 flutter_local_notifications。
try:
    from flet_android_notifications import FletAndroidNotifications as _BaseNotifications
except Exception:  # pragma: no cover - 包未安装（非打包环境）
    _BaseNotifications = None

if _BaseNotifications is not None and not getattr(_BaseNotifications, "_c", None):
    # 兼容 Flet 1.0.5：该包 0.12.0 未用 @control 声明 Dart 控件类型名，
    # 而 1.0.5 的控件在实例化时会校验 _c，缺失会抛 ValueError。这里补上。
    _BaseNotifications._c = "flet_android_notifications"


def create_notifications():
    """创建系统通知服务实例。

    返回:
        若导入阶段成功取得 ``FletAndroidNotifications``，返回一个新实例；否则返回
        ``None``。调用方（``BirthdayApp.__init__``）据此决定是否显示系统通知能力。

    副作用:
        在可用环境会实例化插件对象（具体注册/绑定由插件实现决定）；本函数不请求权限，
        也不立即发送通知。本函数自身不捕获构造器异常，若插件存在但实例化失败，异常会向
        调用方传播。
    """
    return _BaseNotifications() if _BaseNotifications is not None else None


class NotificationMixin:
    """生日提醒（应用内横幅 + 系统定时通知）相关的 Mixin。

    宿主属性：

    - ``self.notifications``：系统通知服务或 ``None``；为 ``None`` 时系统排期/取消方法
      直接返回，应用内 ``_maybe_notify`` 仍可正常使用。
    - ``self.state``：读取 ``state['notified_date']`` 并用作当天横幅去重标记。
    - ``self.page``、``self.t``：显示 SnackBar 与生成当前语言的通知文案。

    核心协作方法：

    - ``_maybe_notify``：按应用时钟（可由开发者模式调整）判断当天生日并弹一次应用内提示。
    - ``_schedule_reminders``：为给定角色键批量安排未来 ``REMINDER_OCCURRENCES`` 次生日
      提醒，优先申请精确闹钟，失败/不允许时退回不精确模式。
    - ``_schedule_one``：调用插件排期单个通知，异常转为 ``False`` 供上层决定是否降级。
    - ``_cancel_reminders``：逐次尝试取消指定角色的全部已排通知，异常被忽略。

    本 Mixin 不定义额外实例字段，状态均由应用控制器和其他 Mixin 维护。
    """

    def _maybe_notify(self):
        """在当天有角色生日时弹出一次应用内 SnackBar 提示。

        使用 ``_clock_today()`` 取得“应用今天”（受开发者测试时间影响），并以 ISO 日期
        字符串写入 ``self.state['notified_date']`` 去重：同一日期已经弹过就直接返回。
        从 ``BIRTHDAYS`` 中筛选 ``_remaining_days(name, today=now) == 0`` 的角色；若没有
        角色过生日则不改变状态。若有多位角色，用中文顿号连接其显示名称合并为一条提示。

        参数:
            无。

        返回:
            无返回值。

        副作用:
            有生日角色时更新 ``state['notified_date']`` 并调用 ``page.show_dialog`` 显示
            带当天强调色的 ``ft.SnackBar``。不会发送系统通知栏通知，也不写本地存储。
        """
        # 当天有角色生日时在应用内弹一次提示（同一天只弹一次）。
        # 通知栏那条由系统闹钟负责（见 _schedule_reminders），这里不再重复发系统通知，
        # 否则"闹钟已经响过 + 打开 App 又响一次"会变成两条。
        now = _clock_today()
        key = now.isoformat()
        if self.state["notified_date"] == key:
            return
        names = [n for n in BIRTHDAYS if _remaining_days(n, today=now) == 0]
        if not names:
            return
        self.state["notified_date"] = key
        display = "、".join(NAMES.get(n, n) for n in names)
        self.page.show_dialog(
            ft.SnackBar(
                ft.Text(self.t("birthday_notification", name=display),
                        size=FONT_SUB, color="#FFFFFF"),
                bgcolor=ACCENT_TODAY,
            )
        )

    async def _schedule_reminders(self, names):
        """为一批角色排期未来的生日提醒。

        先确认系统通知服务可用，再尝试调用插件的 ``can_schedule_exact_notifications()``；
        返回真时使用 ``exact_allow_while_idle``，否则或检测异常时使用
        ``inexact_allow_while_idle``。对 ``names`` 中每个键、每个
        ``range(REMINDER_OCCURRENCES)`` 次序调用 ``_reminder_datetime`` 计算具体时间点，
        无法排期（角色不存在、日期非法或该次序无未来日期）则跳过。时间点按真实系统时间
        计算，不受开发者模式的应用内测试时钟影响。

        参数:
            names: 角色键名可迭代对象；通常会传入 ``BIRTHDAYS`` 的键或单个新键列表。

        返回:
            无返回值。

        副作用:
            通过 ``_schedule_one`` 向系统安排或覆盖通知。若精确模式排期失败，则对同一
            键和次序再次尝试不精确模式；不检查第二次的返回值，也没有用户提示。能力
            探测中的异常被静默忽略，不会阻断后续排期。
        """
        # 给这些角色的未来生日排 AlarmManager 闹钟。系统到点会自己拉起
        # ScheduledNotificationReceiver 发通知，与 App 进程是否存活无关。
        if self.notifications is None:
            return
        mode = "inexact_allow_while_idle"
        try:
            if await self.notifications.can_schedule_exact_notifications():
                mode = "exact_allow_while_idle"
        except Exception:
            pass
        for name in names:
            for occurrence in range(REMINDER_OCCURRENCES):
                when = _reminder_datetime(name, occurrence)
                if when is None:
                    continue
                if not await self._schedule_one(name, occurrence, when, mode):
                    # 精确闹钟被系统拒（未授权/厂商限制）时退回不精确模式，
                    # 时间点会有几分钟到一小时的浮动，但照样能响。
                    if mode == "exact_allow_while_idle":
                        await self._schedule_one(name, occurrence, when,
                                            "inexact_allow_while_idle")

    async def _schedule_one(self, name, occurrence, when, mode):
        """排期一个具体生日提醒，并把插件异常转换为布尔结果。

        参数:
            name: 角色键名，用于生成稳定通知 id 与正文中的显示名称。
            occurrence: 第几次未来生日（从 0 开始），与 ``name`` 一起决定通知 id。
            when: 目标提醒时间（本机时区的 naive ``datetime``，由上层计算）。
            mode: 系统排期模式，例如 ``exact_allow_while_idle`` 或
                ``inexact_allow_while_idle``。

        返回:
            插件调用完成返回 ``True``；任意异常被捕获时返回 ``False``，供上层决定是否
            退回到不精确模式。

        副作用:
            以当前语言构造通知标题、正文、频道名称/描述，指定高重要性、提醒分类和
            ``birthday:<name>`` payload，调用
            ``self.notifications.schedule_notification``。不直接弹窗或记录日志。
        """
        try:
            await self.notifications.schedule_notification(
                notification_id=_reminder_id(name, occurrence),
                title=self.t("app_title"),
                body=self.t("birthday_notification", name=NAMES.get(name, name)),
                scheduled_time=when,
                channel_id=REMINDER_CHANNEL_ID,
                channel_name=self.t("app_title"),
                channel_description=self.t("app_title"),
                importance="high",
                schedule_mode=mode,
                payload=f"birthday:{name}",
                category="reminder",
            )
            return True
        except Exception:
            return False

    async def _cancel_reminders(self, name):
        """取消指定角色已经排期的全部系统生日提醒。

        参数:
            name: 角色键名；按其稳定 id 规则依次计算每个 occurrence 的通知 id。

        返回:
            无返回值。

        副作用:
            ``self.notifications`` 为 ``None`` 时直接返回；否则对
            ``range(REMINDER_OCCURRENCES)`` 逐个调用插件 ``cancel(notification_id=...)``。
            每次取消失败的异常都被忽略，继续处理下一个 id，因此可能只取消成功一部分。
        """
        # 角色被删掉后，把它已经排上的闹钟撤掉，免得删了还响
        if self.notifications is None:
            return
        for occurrence in range(REMINDER_OCCURRENCES):
            try:
                await self.notifications.cancel(
                    notification_id=_reminder_id(name, occurrence))
            except Exception:
                pass
