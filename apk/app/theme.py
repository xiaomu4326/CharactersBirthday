"""APK 配色与字号（与桌面版 app/theme.py 的 Nord 配色一致）。

模块职责：集中定义 Flet 界面使用的颜色与文字大小，并提供跨页面复用的四边描边构造函数。
主要符号：BG/HEADER_*/CARD_*/TEXT/SUBTEXT/RANK_*/ACCENT*/ERROR 颜色常量、FONT_* 字号常量、
_border(width, color) 描边工具。
依赖：仅导入 flet；颜色值与桌面版同名常量一致，APK 的 FONT_* 只保存数值字号（不指定字体族），
由 Flet 在运行时配合各控件使用。
数据流/副作用：所有 *_BG、*_FG、TEXT 等均为十六进制 RGB 字符串，FONT_* 为 Flet 文本 size 数值；
导入时只绑定常量和函数，不修改控件或全局状态。_border 每次调用都会新建 Border/BorderSide 对象。
"""
import flet as ft

# ---------- 配色（Nord 色系；值均为 "#RRGGBB" 字符串） ----------
# 页面整体背景。
BG = "#ECEFF4"
# 首页顶部标题栏背景。
HEADER_BG = "#2E3440"
# 顶部栏主标题文字颜色。
HEADER_FG = "#ECEFF4"
# 顶部栏日期副标题与次要强调文字颜色。
HEADER_SUB = "#88C0D0"
# 卡片（详情、角色列表、设置条目等）背景色。
CARD_BG = "#FFFFFF"
# 卡片与输入控件边框颜色。
CARD_BORDER = "#E5E9F0"
# 正文主要文字颜色。
TEXT = "#2E3440"
# 说明、元信息等次要文字颜色。
SUBTEXT = "#7B8794"
# 排名圆形徽标默认背景色。
RANK_BG = "#88C0D0"
# 排名圆形徽标默认文字颜色。
RANK_FG = "#2E3440"
# 通用强调色：按钮、选中边框、常规剩余天数徽章等。
ACCENT = "#5E81AC"
# 今日生日强调色：今日徽章、今日倒计时、已收藏状态等。
ACCENT_TODAY = "#D08770"
# 错误与删除确认等危险操作文字颜色。
ERROR = "#BF616A"

# ---------- 字体（Flet 文本 size 数值，单位为逻辑像素） ----------
# 首页应用标题。
FONT_TITLE = 16
# 顶部日期、输入提示、普通按钮等小号文字。
FONT_SUB = 10
# 角色显示名、弹窗标题等中号加粗文字。
FONT_NAME = 13
# 说明文字、卡片元信息、搜索计数、设置条目等最小号文字。
FONT_META = 9
# 卡片右侧剩余天数徽章文字。
FONT_DAYS = 11
# 卡片排名序号文字。
FONT_RANK = 12
# 顶部详情卡片的精确倒计时文字。
FONT_COUNTDOWN = 18


def _border(width, color):
    """构造四边等宽描边（Flet 1.x 无 border.all 便捷方法）。

    参数：
    - width：描边宽度，传给 ft.BorderSide，通常为数值逻辑像素；
    - color：描边颜色，通常为 "#RRGGBB" 字符串。

    返回一个 ft.Border 对象，top/right/bottom/left 四边共用同一个 ft.BorderSide 实例。
    本函数不修改控件，也不做参数校验；非法 width/color 的类型错误由 Flet 的 BorderSide/
    Border 构造直接抛出。
    """
    side = ft.BorderSide(width, color)
    return ft.Border(top=side, right=side, bottom=side, left=side)
