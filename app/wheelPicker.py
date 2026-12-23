"""滚轮式数值选择控件（Tkinter Canvas 实现）。

职责与用法：
- WheelColumn 是可复用的单列滚轮：构造时传入候选值 values、初始下标 index
  与可选回调 on_change(index)。控件只管理下标、绘制和输入事件，不解释
  年/月/日等业务含义；下标对应的实际值由持有者根据回调参数读取 values。
- 竖向的"滚轮"：中间一行高亮显示当前值，上下各露出一个相邻值；
  支持鼠标滚轮、按住上下拖动、点击上/下半行来切换。
- 桌面版开发者模式的时间选择条用多个 WheelColumn 选择年月日时分秒，并通过
  set_index(..., notify=False) 把外部变化静默同步回滚轮（window.py）。
- 仅依赖标准库 tkinter；不读写文件，不持久化状态，也不提供键盘方向键绑定。

绘制与状态约定：
- 控件高度 height 被三等分为每格 _item_h，选中项居中，上、下相邻项分别位于
  cy - _item_h、cy + _item_h；中间高亮矩形固定使用 #EDF1F7 填充。
- 选中项文字用 bold_font 与 accent 色，非选中相邻项用普通 font 与 dim 色；
  每个存在的槽位都以 str(值) 创建文字，首尾缺少相邻值时不画该项。
- values 在构造时复制为列表；index 被夹紧到 0..len(values)-1。values 为空时
  index 为 -1，绘制只画背景高亮矩形、不画文字，交互不会抛越界异常。
- index 实际变化时先完成重绘，再调用 on_change(index)（若提供）；默认下标设
  置与用户步进/拖动/点击会触发回调，set_index 默认 notify=False 用于静默同步。
  回调的返回值被忽略，回调异常不被控件捕获，会作为普通异常抛给直接调用者
  或 Tk 的事件分发层。

事件与平台差异：
- 绑定 <MouseWheel>：event.delta 为负则 _step(+1)、为正则 _step(-1)，为 0
  则忽略，只看符号不看绝对值。tkinter 在 Windows/macOS 等平台通常向上滚为
  正 delta，因此正值切到上一项；另绑定 X11 风格的 <Button-4>/<Button-5>，
  分别执行上一步/下一步。
- 左键按下记录起始 y 与起始下标并调用 focus_set()；按住拖动时用
  round(-dy / 每格高度) 得到步数并相对起始下标定位，向上拖增加下标（下一项），
  向下拖减少下标（上一项）。松开时纵向位移不足 4 像素才按点击处理：上三分之
  一减 1，下三分之一加 1，中三分之一及恰好落在两条分界线的位置不切换；位移
  达到 4 像素视为拖动结束，不再额外步进。
"""
import tkinter as tk


class WheelColumn(tk.Canvas):
    """基于 Tkinter Canvas 的单列竖向滚轮选择控件。

    维护候选值快照 values 与当前下标 index，绘制上/中/下三个槽位，并把鼠标
    滚轮、左键拖动和上下区域点击转换为夹紧后的下标变更。值变化后通过
    on_change(index) 通知外部，也可由外部调用 set_index 静默同步。

    状态仅存在于当前控件实例；对空序列、越界初始下标和非默认配置均采用确定性
    处理，不持久化、不访问业务数据。父类为 tk.Canvas，构造时需传入父容器。
    """

    def __init__(self, master, values, index=0, on_change=None,
                 width=40, height=72, bg="#FFFFFF", accent="#5E81AC",
                 dim="#7B8794", font=("Microsoft YaHei UI", 9),
                 bold_font=("Microsoft YaHei UI", 11, "bold")):
        """初始化画布配置、值和拖动状态，绑定输入事件并完成首次绘制。

        参数:
            master: 父 Tk 容器。
            values: 候选值序列，转成独立浅拷贝列表；元素只在绘制时经 str()
                转成显示文本，之后修改调用方原序列不会自动更新控件。
            index: 初始选中下标，夹紧到 0..len(values)-1；空序列得到 -1。
            on_change: 可选回调，接收变化后的整数下标；初始化时不调用。
            width / height: Canvas 像素尺寸；每格高度是 height / 3.0。
            bg / accent / dim: 背景色、选中项文字色、相邻项文字色。注意中间行
                高亮底色在 _redraw 中固定，不受 bg 控制。
            font / bold_font: 非选中项与选中项的 Tk 字体规格。

        副作用:
            调用 tk.Canvas 构造器，设置手型光标、无边框与可接收焦点，绑定
            <MouseWheel>、<Button-4>/<Button-5> 和左键按下/移动/释放，然后
            立即调用 _redraw()。不触发 on_change，返回值按 Python 约定为 None。
        """
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2",
                         takefocus=1)
        # ---- 值与回调状态：values 是独立列表，后续是否增删不影响外部原对象 ----
        self.values = list(values)
        # 初始下标同样夹紧；空列表时 len(values) - 1 为 -1，表示无任何选中项。
        self.index = min(max(index, 0), len(self.values) - 1)
        self.on_change = on_change
        # ---- 绘制配置：尺寸、每格高度、配色与两套字体在生命周期内固定 ----
        self._cw, self._ch = width, height
        self._item_h = height / 3.0
        self._bg, self._accent, self._dim = bg, accent, dim
        self._font, self._bold_font = font, bold_font
        # ---- 拖动状态：按下时记录起点与当时下标，释放后把起点清为 None ----
        self._drag_start_y = None
        self._drag_start_index = self.index
        # 通用滚轮事件负责 Windows/macOS 等，X11 专用 Button-4/5 用 lambda 转成单步。
        self.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<Button-4>", lambda e: self._step(-1))
        self.bind("<Button-5>", lambda e: self._step(1))
        # 左键三个事件配合实现“按下记录起点 → 拖动实时定位 → 释放判定点击”。
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._redraw()

    def _redraw(self):
        """按当前配置和 index 重绘整个 Canvas，不触发回调。

        先 delete("all") 清空本控件旧图元，再画一条固定底色（#EDF1F7）的中间
        行高亮矩形，随后按偏移 -1、0、1 依次尝试绘制上一项、当前项、下一项：
        只有 i = index + offset 落在 values 范围内才 create_text，所以首尾缺
        相邻值或空序列不会越界；文字用 str(values[i])，水平居中、垂直相距
        一个 _item_h。当前项用 _bold_font 与 _accent，相邻项用 _font 与 _dim。

        返回 None；副作用仅限本控件上的 Canvas 图元变更（包括删除调用方自行
        添加的同 Canvas 图元）。
        """
        self.delete("all")
        cx = self._cw / 2
        cy = self._ch / 2
        ih = self._item_h
        # 中间选中行的高亮底
        # 高亮填充色固定，不随构造参数的 bg 或主题变化。
        self.create_rectangle(1, cy - ih / 2 + 1, self._cw - 1, cy + ih / 2 - 1,
                              fill="#EDF1F7", outline="")
        for offset, font, color in ((-1, self._font, self._dim),
                                    (0, self._bold_font, self._accent),
                                    (1, self._font, self._dim)):
            i = self.index + offset
            # 边界/空列表检查：越界槽位直接跳过，不创建占位文字。
            if 0 <= i < len(self.values):
                self.create_text(cx, cy + offset * ih, text=str(self.values[i]),
                                 fill=color, font=font)

    def set_index(self, index, notify=False):
        """从外部设置选中下标并在变化时重绘。

        参数:
            index: 目标下标，先夹紧到 0..len(values)-1；空序列得到 -1。
            notify: 默认 False，只更新显示而不触发 on_change，适合外部静默同步；
                设为 True 且下标确实变化时，会在重绘后调用 on_change(index)。

        返回:
            None。下标未变化时不重绘、不回调；回调返回值被忽略，回调内抛出的
            异常直接向调用方传播。
        """
        index = min(max(index, 0), len(self.values) - 1)
        if index == self.index:
            return
        self.index = index
        self._redraw()
        if notify and self.on_change is not None:
            self.on_change(index)

    def _step(self, delta):
        """相对当前下标移动 delta 格，边界截断，变化时重绘并通知。

        参数:
            delta: 整数偏移；正数向列表后方（下一项）移动，负数向前（上一项）。

        目标下标夹紧到 0..len(values)-1；与当前下标相同（含越界尝试、空列表）
        时直接结束。否则先写回 self.index 并 _redraw()，再按需调用
        on_change(self.index)。返回 None；回调异常会向外传播。
        """
        new_index = min(max(self.index + delta, 0), len(self.values) - 1)
        if new_index != self.index:
            self.index = new_index
            self._redraw()
            if self.on_change is not None:
                self.on_change(self.index)

    def _on_mousewheel(self, event):
        """处理通用 <MouseWheel> 事件，把滚动方向转换成单步切换。

        参数:
            event: Tk 事件对象，只读取 event.delta。
        delta 为 0 时直接返回；delta > 0 调 _step(-1)（上一项），delta < 0 调
        _step(1)（下一项），不使用滚动量绝对值。返回 None；边界判断、重绘与
        回调均由 _step 负责。
        """
        if event.delta == 0:
            return
        self._step(-1 if event.delta > 0 else 1)

    def _on_press(self, event):
        """处理鼠标左键按下：记录拖动起点并让控件取得焦点。

        参数:
            event: Tk 事件对象，读取 event.y 作为按下位置。
        把 event.y 保存到 _drag_start_y，把当前 self.index 保存到
        _drag_start_index，然后调用 focus_set()。此时不改变选中项也不调用回调。
        返回 None。未经过本事件而直接收到拖动时，_on_drag 会因起始位置为 None
        直接忽略。
        """
        self._drag_start_y = event.y
        self._drag_start_index = self.index
        self.focus_set()

    def _on_drag(self, event):
        """处理按住左键的拖动，按位移换算下标并实时通知。

        参数:
            event: Tk 事件对象，读取当前 event.y。
        若 _drag_start_y 为 None（没有对应按下）直接返回。否则设斜向位移
        dy = event.y - _drag_start_y，用 round(-dy / _item_h) 得到步数（Python
        内置 round 取最接近整数）：向上拖使 dy 为负、步数为正，下标向后增加；
        向下拖则减小。new_index 始终从按下时保存的 _drag_start_index 加上步数
        后夹紧得到，而不是相对 self.index 累加，因此拖回起点附近会恢复起始项。
        新下标与当前不同时更新、重绘并按需调用 on_change(self.index)。返回 None；
        回调异常不被本方法捕获，会向外传播。
        """
        if self._drag_start_y is None:
            return
        dy = event.y - self._drag_start_y
        # 向上拖 → 内容上移 → 显示更大的值（与滚动方向一致）
        steps = int(round(-dy / self._item_h))
        new_index = min(max(self._drag_start_index + steps, 0),
                        len(self.values) - 1)
        if new_index != self.index:
            self.index = new_index
            self._redraw()
            if self.on_change is not None:
                self.on_change(self.index)

    def _on_release(self, event):
        """处理左键释放：区分拖动结束与点击上下区域切换。

        参数:
            event: Tk 事件对象，读取释放位置 event.y。
        若没有按下起点直接返回。先计算纵坐标位移绝对值，并立即把
        _drag_start_y 清为 None（拖动状态不跨手势保留）；位移达到 4 像素时视为
        拖动结束，不再触发点击步进（拖动期间的下标变化已由 _on_drag 完成）。
        位移不足 4 像素视为点击：event.y 小于高度/3 时调用 _step(-1)，大于
        高度*2/3 时调用 _step(1)；中间区域以及恰好等于分界线的位置不切换。
        返回 None；_step 可能重绘并触发 on_change，其异常不被本方法捕获。
        """
        if self._drag_start_y is None:
            return
        moved = abs(event.y - self._drag_start_y)
        # 先结束本次手势，确保随后 _step 触发回调/异常时不会遗留按下状态。
        self._drag_start_y = None
        if moved >= 4:
            return
        # 没有拖动：点上半行 = 上一个，点下半行 = 下一个
        # 两条分界线分别属于中三分之一，不满足严格不等号时保持原值。
        if event.y < self._ch / 3:
            self._step(-1)
        elif event.y > self._ch * 2 / 3:
            self._step(1)
