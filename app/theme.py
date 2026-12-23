"""界面配色与字体常量。

集中定义桌面版 Tkinter 界面的视觉参数，供 app/window.py 等界面代码统一
引用，避免颜色和字号散落在各个控件创建位置。本模块不导入 Tk、不创建
字体对象、不读写设置或资源文件，导入时只绑定字符串和元组常量，无副作用。

约定：
- 颜色值均为 "#RRGGBB" 形式的 Tk 颜色字符串，不含透明度；只影响界面
  外观，与角色数据、语言文案或许可证文本无关。
- 字体值是 Tk 字体描述元组：(字体族, 字号[, 字重])。正字号按 Tk 约定以
  点（pt）为单位而非像素；"Microsoft YaHei UI" 是 Windows 常见字体，
  本模块不检测其安装情况，缺失时的替换策略由 Tk/操作系统决定。
- 这些名称是公开常量，改值会改变界面样式，改名则会影响引用它们的界面代码。
"""

# ---------- 配色（北欧柔和配色，不刺眼） ----------
# 以下均为不透明的 "#RRGGBB" 字符串，可直接赋给 Tk 控件的 bg、fg、
# activebackground、highlightbackground 等颜色选项。
BG = "#ECEFF4"          # 窗口背景（根窗口及普通区域底色）
HEADER_BG = "#2E3440"   # 顶部栏背景（深色底）
HEADER_FG = "#ECEFF4"   # 顶部标题文字（与 HEADER_BG 搭配的浅色）
HEADER_SUB = "#88C0D0"  # 顶部日期/次级文字及部分顶部按钮强调色
CARD_BG = "#FFFFFF"     # 卡片、详情面板和输入类控件背景
CARD_BORDER = "#E5E9F0" # 卡片描边与控件默认边框
TEXT = "#2E3440"        # 主要文字（正文、名称、列表文字）
SUBTEXT = "#7B8794"     # 次要文字（提示、弱化状态、辅助标签）
RANK_BG = "#88C0D0"     # 序号底色（部分控件的选中底色也复用它）
RANK_FG = "#2E3440"     # 序号文字
ACCENT = "#5E81AC"      # 强调色 / 剩余天数徽章（常规）、主要按钮与链接
ACCENT_TODAY = "#D08770"  # 剩余天数徽章（今天生日）及相应高亮
ERROR = "#BF616A"       # 表单错误提示文字、错误/危险状态提示

# ---------- 字体 ----------
# Tk 字体描述元组格式为 (字体族, 字号_in_pt[, 字重])；省略第三项即常规字重。
# 这里只声明字体参数，不检查字体是否已安装，也不缓存 Tk font 对象。
FONT_TITLE = ("Microsoft YaHei UI", 16, "bold")     # 页面主标题：16 磅粗体
FONT_SUB = ("Microsoft YaHei UI", 10)               # 副标题、普通说明与输入控件：10 磅
FONT_NAME = ("Microsoft YaHei UI", 13, "bold")      # 角色名称等主要条目：13 磅粗体
FONT_META = ("Microsoft YaHei UI", 9)               # 日期、标签、辅助说明：9 磅
FONT_DAYS = ("Microsoft YaHei UI", 11, "bold")      # 剩余天数徽章等强调文字：11 磅粗体
FONT_RANK = ("Microsoft YaHei UI", 12, "bold")      # 排名序号：12 磅粗体
FONT_COUNTDOWN = ("Microsoft YaHei UI", 18, "bold") # 详情区倒计时：18 磅粗体
