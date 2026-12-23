"""APK 常量：多语言选项、本地存储键、导出格式与系统通知参数。

本模块只定义共享配置值，不执行 I/O、不导入 Flet，也不保存运行时状态。各值按用途分组：
- 语言：LANG_ORDER 决定设置页语言顺序并用于校验已保存语言；LANG_NAMES 提供各语言的自称。
- 本地存储键：写入 Flet 客户端键值存储的键名；除语言值是普通字符串外，其余值以 JSON 文本保存。
- 导出格式：与桌面版 app/characterTransfer.py 约定的应用标识和格式版本。
- 生日提醒：通知时刻（本机时区）、每个角色预排的生日次数、通知 ID 计算参数和 Android 通知频道。

主要消费者：BirthdayApp 各 Mixin、notifications.py、transfer.py 及主题/角色视图。副作用：仅模块
加载时创建这些列表/字典/标量；LANG_ORDER、LANG_NAMES 在运行中按只读常量使用，不应原地修改。
"""

# ---------- 多语言 ----------
# 支持的语言代码及展示顺序；与 data.TRANSLATIONS 的顶层键一一对应。
LANG_ORDER = ["zh", "en", "ja"]
# 语言选择界面显示的名称（使用各语言自身写法），键必须属于 LANG_ORDER。
LANG_NAMES = {"zh": "中文", "en": "English", "ja": "日本語"}

# ---------- 本地键值存储键名 ----------
# 自定义角色（应用内添加）在客户端存储中的键名
# 值为 JSON 对象：{"角色键名": {"name": 显示名, "birthday": "MM-DD"}}
CUSTOM_STORAGE_KEY = "custom_characters"
# 已删除的内置角色（墓碑）：内置数据随包分发不能改，只能记下"别显示它"
# 值为 JSON 数组，元素为被删除的内置角色键名
# 自定义角色改名后不再显示的旧键也会用同一数组记录，加载时统一按墓碑处理。
DELETED_STORAGE_KEY = "deleted_characters"
# 内置角色被修改后的覆盖信息：键名 -> {"name", "birthday"}（包内 data.py 改不了）
# 值为 JSON 对象；键名相同的内置角色在启动时用这里的名称与生日覆盖初始数据
EDITED_STORAGE_KEY = "edited_characters"
# 收藏角色的键名列表（首页置顶显示）
# 值为 JSON 数组；加载时会过滤掉已不存在的角色
FAVORITE_STORAGE_KEY = "favorite_characters"
# 界面语言（"zh" / "en" / "ja"）：退出重进后保留；缺失或非法时默认中文
# 此键直接保存语言代码字符串，不包 JSON；恢复初始设置时特意保留该键
LANGUAGE_STORAGE_KEY = "app_language"

# ---------- 角色数据导出 / 导入格式 ----------
# 角色数据导出 / 导入的 JSON 格式标识（与桌面版 app/characterTransfer.py 保持一致）
# 导出文档的 "app" 字段与导入校验都使用这个字符串；必须完全相等。
EXPORT_APP_MARK = "CharactersBirthday"
# 导出文档的 "format" 字段（整数，当前为第 1 版）；导入只接受这一版本。
EXPORT_FORMAT_VERSION = 1

# ---------- 生日提醒（Android AlarmManager 定时通知） ----------
# 提醒时刻的小时（0~23），按设备本机时区解释；当前为上午 9 点。
NOTIFY_HOUR = 9           # 生日当天几点提醒（本机时区）
# 提醒时刻的分钟（0~59），当前为整点。
NOTIFY_MINUTE = 0
# 每个角色向后预排的未来生日提醒数量（正整数）；也是相邻 CRC32 哈希桶之间的通知 ID 步长。
REMINDER_OCCURRENCES = 2  # 每个角色往后排几次生日（排得多，长期不打开 App 也还能响）
# 定时通知 ID 的起点，避开即时通知可能使用的 id=1；最终 id 由 birthdayCore._reminder_id 计算。
REMINDER_ID_BASE = 1000   # 定时通知 id 起点，避开即时通知用的 id=1
# Android 通知频道 ID；排期时传入 schedule_notification，用于归类生日提醒通知。
REMINDER_CHANNEL_ID = "birthday_reminders"
