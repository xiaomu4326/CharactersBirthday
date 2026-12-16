"""滚轮式数值选择控件（Tkinter Canvas 实现）。

竖向的"滚轮"：中间一行高亮显示当前值，上下各露出一个相邻值；
支持鼠标滚轮、按住上下拖动、点击上/下半行来切换。
"""
import tkinter as tk


class WheelColumn(tk.Canvas):
    def __init__(self, master, values, index=0, on_change=None,
                 width=40, height=72, bg="#FFFFFF", accent="#5E81AC",
                 dim="#7B8794", font=("Microsoft YaHei UI", 9),
                 bold_font=("Microsoft YaHei UI", 11, "bold")):
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2",
                         takefocus=1)
        self.values = list(values)
        self.index = min(max(index, 0), len(self.values) - 1)
        self.on_change = on_change
        self._cw, self._ch = width, height
        self._item_h = height / 3.0
        self._bg, self._accent, self._dim = bg, accent, dim
        self._font, self._bold_font = font, bold_font
        self._drag_start_y = None
        self._drag_start_index = self.index
        self.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<Button-4>", lambda e: self._step(-1))
        self.bind("<Button-5>", lambda e: self._step(1))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._redraw()

    def _redraw(self):
        self.delete("all")
        cx = self._cw / 2
        cy = self._ch / 2
        ih = self._item_h
        # 中间选中行的高亮底
        self.create_rectangle(1, cy - ih / 2 + 1, self._cw - 1, cy + ih / 2 - 1,
                              fill="#EDF1F7", outline="")
        for offset, font, color in ((-1, self._font, self._dim),
                                    (0, self._bold_font, self._accent),
                                    (1, self._font, self._dim)):
            i = self.index + offset
            if 0 <= i < len(self.values):
                self.create_text(cx, cy + offset * ih, text=str(self.values[i]),
                                 fill=color, font=font)

    def set_index(self, index, notify=False):
        """外部同步选中项（不触发 on_change）。"""
        index = min(max(index, 0), len(self.values) - 1)
        if index == self.index:
            return
        self.index = index
        self._redraw()
        if notify and self.on_change is not None:
            self.on_change(index)

    def _step(self, delta):
        new_index = min(max(self.index + delta, 0), len(self.values) - 1)
        if new_index != self.index:
            self.index = new_index
            self._redraw()
            if self.on_change is not None:
                self.on_change(self.index)

    def _on_mousewheel(self, event):
        if event.delta == 0:
            return
        self._step(-1 if event.delta > 0 else 1)

    def _on_press(self, event):
        self._drag_start_y = event.y
        self._drag_start_index = self.index
        self.focus_set()

    def _on_drag(self, event):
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
        if self._drag_start_y is None:
            return
        moved = abs(event.y - self._drag_start_y)
        self._drag_start_y = None
        if moved >= 4:
            return
        # 没有拖动：点上半行 = 上一个，点下半行 = 下一个
        if event.y < self._ch / 3:
            self._step(-1)
        elif event.y > self._ch * 2 / 3:
            self._step(1)
