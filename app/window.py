import os
import calendar
import json
import re
import unicodedata
import tkinter as tk
import tkinter.ttk as ttk
import webbrowser
from datetime import date, datetime
from tkinter import filedialog, messagebox

from . import appInfo, characterTransfer, clock, fileOperations, paths, remainDays, settings, theme, userData
from .wheelPicker import WheelColumn
from .translator import Translator

# 让 Windows 高分屏显示更清晰
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass


LANG_ORDER = ["zh", "en", "ja"]
LANG_NAMES = {"zh": "中文", "en": "English", "ja": "日本語"}


def _load_app_icon(size=96):
    """加载只读资源 data/icon.png 并缩放到大约 size 像素；缺失/格式不支持返回 None。"""
    path = os.path.join(paths.resource_dir(), "icon.png")
    try:
        image = tk.PhotoImage(file=path)
    except Exception:
        return None
    factor = max(1, round(image.width() / size))
    if factor > 1:
        image = image.subsample(factor, factor)
    return image


def _normalize_birthday(text):
    """把生日文本规范成 "MM-DD"（允许 4-1、04/01 这类写法）；非法时返回 None。

    月份 1~12、日期 1~32：日期超过当月天数时按「设定日期」处理
    （例如 08-32 会按 9 月 1 日那一刻倒计时，且永远不会真正到达）。
    """
    match = re.fullmatch(r"\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*", text or "")
    if match is None:
        return None
    month, day = int(match.group(1)), int(match.group(2))
    if not (1 <= month <= 12 and 1 <= day <= 32):
        return None
    return f"{month:02d}-{day:02d}"


def _top_characters(limit=5):
    """最近生日 Top N：按生日剩余天数从近到远排序（与收藏无关，始终是全体角色里最近的 N 位）。"""
    remaining = remainDays.get_all_characters_remaining_days()
    items = [(name, days) for name, days in remaining.items() if days is not None]
    items.sort(key=lambda item: item[1])
    return items[:limit]


def _favorite_characters(favorites=None):
    """收藏分区：收藏角色按生日剩余天数从近到远排序（缺失生日的忽略）。"""
    favorites = favorites or set()
    remaining = remainDays.get_all_characters_remaining_days()
    items = [(name, days) for name, days in remaining.items()
             if name in favorites and days is not None]
    items.sort(key=lambda item: item[1])
    return items


def _all_characters(favorites=None):
    """返回全部角色英文名列表（下拉框用）：收藏在前，各自按生日临近排序（缺失生日的排最后）。"""
    favorites = favorites or set()
    remaining = remainDays.get_all_characters_remaining_days()
    items = [(name, days) for name, days in remaining.items()]
    items.sort(key=lambda item: (
        0 if item[0] in favorites else 1,
        item[1] is None,
        item[1] if item[1] is not None else 0,
    ))
    return [name for name, _ in items]


def _search_norm(text):
    """搜索用规范化：全角半角统一、大小写不敏感、去掉长音符号等组合字符。"""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().strip()


def _search_characters(query, keys, names):
    """按键名或显示名称搜索角色，返回匹配的键名列表（保留 keys 的顺序）。"""
    q = _search_norm(query)
    if not q:
        return []
    return [en for en in keys
            if q in _search_norm(en) or q in _search_norm(names.get(en, en))]


def _bind_click(widget, callback):
    """给控件及其所有子控件绑定点击事件，并显示手型光标。"""
    widget.bind("<Button-1>", callback)
    try:
        widget.config(cursor="hand2")
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        _bind_click(child, callback)


def build_window():
    # 每次启动都从真实时间开始（开发者模式 / 测试时间只保留在本次运行中）
    clock.disable_dev_mode()
    # 首次启动：迁移旧版 data/ 用户数据到 %APPDATA%\CharactersBirthday，或初始化默认角色
    userData.ensure_initialized()
    # 读取上次保存的界面语言（%APPDATA%\CharactersBirthday\settings.json）；缺失/损坏回退中文
    try:
        translator = Translator(settings.load_language())
    except (OSError, ValueError):
        translator = Translator("zh")
    t = translator.translate

    root = tk.Tk()
    root.configure(bg=theme.BG)

    # 设置窗口尺寸，并使其在屏幕居中显示
    width, height = 380, 640
    root.update_idletasks()
    x = (root.winfo_screenwidth() - width) // 2
    y = (root.winfo_screenheight() - height) // 2
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.minsize(340, 520)

    # 让下拉框（Combobox）贴合现有配色
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        "TCombobox",
        fieldbackground=theme.CARD_BG,
        background=theme.CARD_BG,
        foreground=theme.TEXT,
        arrowcolor=theme.SUBTEXT,
        bordercolor=theme.CARD_BORDER,
        lightcolor=theme.CARD_BG,
        darkcolor=theme.CARD_BG,
        padding=5,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", theme.CARD_BG)],
        selectbackground=[("readonly", theme.CARD_BG)],
        selectforeground=[("readonly", theme.TEXT)],
        foreground=[("readonly", theme.TEXT)],
    )
    root.option_add("*TCombobox*Listbox.font", theme.FONT_SUB)
    root.option_add("*TCombobox*Listbox.background", theme.CARD_BG)
    root.option_add("*TCombobox*Listbox.foreground", theme.TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", theme.RANK_BG)
    root.option_add("*TCombobox*Listbox.selectForeground", theme.TEXT)

    # 收藏角色的键名集合（data/favorites.json；只保留仍存在于数据里的键）
    favorites = {key for key in fileOperations.read_favorites()
                 if key in fileOperations.read_all_characters_birthday()}

    # 读取角色数据：日文名、最近生日 Top5、以及全部角色列表（下拉框收藏优先）
    names = fileOperations.read_all_characters_names()
    characters = _top_characters(5)
    all_characters = _all_characters(favorites)
    favorite_characters = _favorite_characters(favorites)
    top_count = len(characters)
    # 当前选中的角色（默认最近生日的角色）
    selected = {"en": characters[0][0] if characters else None}
    card_refs = []           # [(en, card, rank_frame, rank_label)]：同一角色可能同时在收藏区与 Top5 各有一张卡片
    card_badges = []
    section_labels = {"fav": None, "top": None}
    empty_add_widgets = {"hint": None, "button": None}

    # 今天日期：用于判断“今天生日”以及生成日期文案
    today = clock.today()
    today_key = f"{today.month:02d}-{today.day:02d}"

    def _days_text(days):
        """把剩余天数转成显示文案，并标记是否为今天生日。"""
        if days == 0:
            return t("today"), True
        if days == 1:
            return t("tomorrow"), False
        return f"{days} {t('days_unit')}", False

    def _refresh_detail():
        # 根据当前选中的角色刷新详情区的名字、生日和秒级倒计时
        _refresh_favorite_button()
        en_name = selected["en"]
        if en_name is None:
            detail_name.config(text=t("no_data"))
            detail_meta.config(text="")
            detail_countdown.config(text="--", fg=theme.ACCENT)
            return

        birthday = fileOperations.read_selected_character_birthday(en_name)
        detail_name.config(text=names.get(en_name, en_name))
        detail_meta.config(text=f"{t('birthday')} {birthday} · {en_name}")

        if birthday == today_key:
            detail_countdown.config(text=t("today"), fg=theme.ACCENT_TODAY)
            return

        countdown = remainDays.get_selected_character_countdown(en_name)
        if countdown is None:
            # 生日写在那里、但现实中没有这一天（例如 8 月 32 日）：给个明确说法
            detail_countdown.config(
                text=t("no_such_date") if birthday else "--",
                fg=theme.SUBTEXT if birthday else theme.ACCENT,
            )
            return
        days, hours, minutes, seconds = countdown
        detail_countdown.config(
            text=f"{days}{t('days_unit')} {hours:02d}:{minutes:02d}:{seconds:02d}",
            fg=theme.ACCENT,
        )

    def _select(en_name):
        # 切换选中角色：同步下拉框显示、高亮对应卡片，并刷新详情
        selected["en"] = en_name
        if en_name in all_characters:
            combobox.current(all_characters.index(en_name))
        for en, card, rank_frame, rank_label in card_refs:
            if en == en_name:
                card.config(highlightbackground=theme.ACCENT)
                rank_frame.config(bg=theme.ACCENT)
                rank_label.config(bg=theme.ACCENT, fg="white")
            else:
                card.config(highlightbackground=theme.CARD_BORDER)
                rank_frame.config(bg=theme.RANK_BG)
                rank_label.config(bg=theme.RANK_BG, fg=theme.RANK_FG)
        _refresh_detail()

    def _refresh_badges():
        # 重新计算各卡片徽章的剩余天数，刷新文案与“今天生日”配色
        remaining = remainDays.get_all_characters_remaining_days()
        for badge, en_name in card_badges:
            days = remaining.get(en_name)
            if days is None:
                continue
            days_text, is_today = _days_text(days)
            badge.config(
                text=days_text,
                bg=theme.ACCENT_TODAY if is_today else theme.ACCENT,
            )

    def _refresh_clock():
        # 顶部显示应用当前日期与时间，精确到秒（开发者模式下显示测试时间）
        now = clock.now()
        subtitle.config(text=t("date_format",
                               year=now.year, month=now.month, day=now.day,
                               hour=now.hour, minute=now.minute, second=now.second))
        if clock.is_dev_mode():
            dev_time_label.config(text=clock.format_now(now))

    def _tick():
        # 每秒刷新一次倒计时与时钟；跨天时重新排序卡片并刷新日期相关文案
        nonlocal today, today_key
        _refresh_detail()
        _refresh_clock()
        new_today = clock.today()
        if new_today != today:
            today = new_today
            today_key = f"{today.month:02d}-{today.day:02d}"
            _build_cards()
            _apply_lang()
            if selected["en"] is not None:
                _select(selected["en"])
        root.after(1000, _tick)

    def _apply_lang():
        # 按当前语言刷新所有静态文案与徽章
        root.title(t("app_title"))
        title.config(text=t("app_title"))
        _refresh_clock()
        select_label.config(text=t("select_character"))
        detail_caption.config(text=t("until_next_birthday"))
        footer.config(text=t("total_count", n=len(all_characters), top=top_count))
        if section_labels["fav"] is not None:
            section_labels["fav"].config(
                text=t("favorites_title", n=len(favorite_characters)))
        if section_labels["top"] is not None:
            section_labels["top"].config(text=t("preview_title", top=top_count))
        if empty_add_widgets["hint"] is not None:
            empty_add_widgets["hint"].config(text=t("empty_add_hint"))
            empty_add_widgets["button"].config(text=f"＋ {t('add_character')}")
        settings_button.config(text=t("settings"))
        # 开发者模式控制条上的文案
        dev_title_label.config(text=t("dev_title"))
        for key, button in dev_shift_buttons.items():
            button.config(text=t(key))
        _refresh_badges()
        _refresh_detail()

    def _set_lang(lang, parent=None):
        # 在设置 → 语言设置里选定语言后，刷新整个界面，并把选择持久化到 data/settings.json
        translator.set_lang(lang)
        _apply_lang()
        try:
            settings.save_language(lang)
        except OSError as exc:
            # 写盘失败不阻止本次切换；提示用户本次生效但退出后不会保留
            messagebox.showerror(t("op_fail_title"),
                                 t("lang_save_failed", error=exc),
                                 parent=parent or root)

    def _refresh_favorite_button():
        # 刷新详情卡上的收藏按钮：☆ 收藏 / ★ 已收藏
        en = selected["en"]
        if en is None:
            fav_button.config(text=t("favorite_add"), fg=theme.SUBTEXT, state="disabled")
            return
        is_fav = en in favorites
        fav_button.config(text=t("favorite_added") if is_fav else t("favorite_add"),
                          fg=(theme.ACCENT_TODAY if is_fav else theme.SUBTEXT),
                          state="normal")

    def _set_favorite(en, favorite):
        # 收藏 / 取消收藏指定角色，写入本地文件并立即刷新主页；成功返回 True
        if en is None or en not in all_characters:
            return False
        previous = set(favorites)
        if favorite:
            favorites.add(en)
        else:
            favorites.discard(en)
        if favorites == previous:
            return True
        try:
            fileOperations.write_favorites(favorites)
        except OSError as exc:
            favorites.clear()
            favorites.update(previous)
            messagebox.showerror(t("op_fail_title"),
                                 t("err_save_failed", error=exc))
            return False
        _build_cards()
        _apply_lang()
        if selected["en"] is not None:
            _select(selected["en"])
        return True

    def _toggle_favorite():
        # 详情卡收藏按钮：切换当前选中角色的收藏状态
        en = selected["en"]
        if en is None or en not in all_characters:
            return
        _set_favorite(en, en not in favorites)

    # ---------- 设置：添加 / 删除角色 ----------
    def _open_settings(start_view="menu"):
        # 设置窗口：先选功能（添加 / 删除），选中后再进入各自的子页；
        # start_view="add" 时（主页零角色引导按钮）直接打开「添加角色」子页
        dialog = tk.Toplevel(root)
        dialog.title(t("settings"))
        dialog.configure(bg=theme.BG)
        dialog.transient(root)
        dialog.resizable(False, False)
        dialog.minsize(300, 0)   # 设置菜单里的按钮按文字宽度会很窄，这里兜住最小宽度

        body = tk.Frame(dialog, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=18, pady=16)
        view = {"name": "menu"}

        # 固定在顶部的标题（「设置」/「设置 · 添加角色」…）；切换视图时只重建下面的内容区
        heading = tk.Label(body, text=t("settings"), bg=theme.BG, fg=theme.TEXT,
                           font=theme.FONT_TITLE, anchor="w")
        heading.pack(fill="x", pady=(0, 12))

        content = tk.Frame(body, bg=theme.BG)
        content.pack(fill="both", expand=True)

        def _clear():
            for child in content.winfo_children():
                child.destroy()

        def _center():
            dialog.update_idletasks()
            x = root.winfo_rootx() + (root.winfo_width() - dialog.winfo_reqwidth()) // 2
            y = root.winfo_rooty() + (root.winfo_height() - dialog.winfo_reqheight()) // 2
            dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")

        def _hint(text):
            tk.Label(content, text=text, bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_META, anchor="w").pack(fill="x", pady=(2, 0))

        def _field(label_text, hint_text=None):
            # 一个字段 = 标题 + 输入框（+ 灰色提示行）
            tk.Label(content, text=label_text, bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_SUB, anchor="w").pack(fill="x", pady=(10, 0))
            entry = tk.Entry(content, font=theme.FONT_SUB, bg=theme.CARD_BG,
                             fg=theme.TEXT, relief="flat", width=28,
                             highlightthickness=1,
                             highlightbackground=theme.CARD_BORDER,
                             highlightcolor=theme.ACCENT,
                             insertbackground=theme.TEXT)
            entry.pack(fill="x", ipady=5, pady=(3, 0))
            if hint_text:
                _hint(hint_text)
            return entry

        def _error_label():
            label = tk.Label(content, text="", bg=theme.BG, fg=theme.ERROR,
                             font=theme.FONT_META, anchor="w", justify="left",
                             wraplength=260)
            label.pack(fill="x", pady=(4, 0))
            return label

        def _button_row():
            row = tk.Frame(content, bg=theme.BG)
            row.pack(fill="x", pady=(14, 0))
            return row

        def _plain_button(parent, text, command):
            return tk.Button(parent, text=text, command=command,
                             bg=theme.CARD_BG, fg=theme.SUBTEXT,
                             activebackground=theme.CARD_BORDER,
                             activeforeground=theme.TEXT,
                             relief="flat", bd=0, font=theme.FONT_SUB,
                             cursor="hand2", padx=16, pady=5,
                             highlightthickness=1,
                             highlightbackground=theme.CARD_BORDER)

        def _primary_button(parent, text, command, danger=False):
            color = theme.ERROR if danger else theme.ACCENT
            return tk.Button(parent, text=text, command=command,
                             bg=color, fg="white",
                             activebackground=color, activeforeground="white",
                             relief="flat", bd=0, font=theme.FONT_SUB,
                             cursor="hand2", padx=16, pady=5)

        # ---------- 菜单项样式 ----------
        def _menu_button(text, command, danger=False, accent=False):
            fg = theme.ERROR if danger else (theme.ACCENT if accent else theme.TEXT)
            tk.Button(content, text=text, command=command, anchor="w",
                      bg=theme.CARD_BG,
                      fg=fg,
                      activebackground=theme.CARD_BORDER,
                      activeforeground=fg,
                      relief="flat", bd=0, font=theme.FONT_SUB,
                      cursor="hand2", padx=14, pady=10,
                      highlightthickness=1,
                      highlightbackground=theme.CARD_BORDER).pack(
                          fill="x", pady=(0, 8))

        def _notify(success, message):
            # 角色数据操作结束后的统一弹窗：无论成功还是失败都提示
            title = t("op_success_title") if success else t("op_fail_title")
            if success:
                messagebox.showinfo(title, message, parent=dialog)
            else:
                messagebox.showerror(title, message, parent=dialog)

        # ---------- 搜索式角色选择器（设置内选择角色用） ----------
        def _character_search_picker(candidates, initial_key, on_choose=None):
            """在 content 当前位置放一个搜索选择器：输入键名或名称实时筛选，
            点选结果或按回车确定角色。返回 (get_selected, refresh)。
            refresh(keys, select_key=None) 在候选变化后重建（如删除/改名后）。
            """
            pool = {"keys": list(candidates)}
            chosen = {"key": None}
            matches = {"keys": []}

            search_var = tk.StringVar()
            search_entry = tk.Entry(
                content, textvariable=search_var, font=theme.FONT_SUB,
                bg=theme.CARD_BG, fg=theme.TEXT, relief="flat", width=28,
                highlightthickness=1, highlightbackground=theme.CARD_BORDER,
                highlightcolor=theme.ACCENT, insertbackground=theme.TEXT,
            )
            search_entry.pack(fill="x", ipady=5, pady=(4, 0))

            results_frame = tk.Frame(content, bg=theme.BG)
            result_list = tk.Frame(results_frame, bg=theme.BG)
            result_listbox = tk.Listbox(
                result_list, height=4, font=theme.FONT_SUB, bg=theme.CARD_BG,
                fg=theme.TEXT, selectbackground=theme.RANK_BG,
                selectforeground=theme.TEXT, relief="flat", highlightthickness=1,
                highlightbackground=theme.CARD_BORDER, activestyle="none",
                exportselection=False,
            )
            result_scroll = tk.Scrollbar(result_list, orient="vertical",
                                         command=result_listbox.yview)
            result_listbox.configure(yscrollcommand=result_scroll.set)
            result_scroll.pack(side="right", fill="y")
            result_listbox.pack(side="left", fill="both", expand=True)
            no_match_label = tk.Label(results_frame, text=t("search_no_match"),
                                      bg=theme.BG, fg=theme.SUBTEXT,
                                      font=theme.FONT_META, anchor="w")

            selected_label = tk.Label(content, bg=theme.BG, fg=theme.ACCENT,
                                      font=theme.FONT_META, anchor="w",
                                      justify="left", wraplength=260)
            selected_label.pack(fill="x", pady=(4, 0))

            def _selected_text(en):
                if en is None:
                    return t("search_not_selected")
                return t("search_selected", name=names.get(en, en), key=en)

            def _choose(en):
                chosen["key"] = en
                selected_label.config(text=_selected_text(en))
                search_var.set("")
                if on_choose is not None:
                    on_choose(en)

            def _on_listbox_select(_event=None):
                picked = result_listbox.curselection()
                if picked:
                    idx = picked[0]
                    if 0 <= idx < len(matches["keys"]):
                        _choose(matches["keys"][idx])

            result_listbox.bind("<<ListboxSelect>>", _on_listbox_select)

            def _update_results(*_args):
                query = search_var.get().strip()
                if not query:
                    matches["keys"] = []
                    results_frame.pack_forget()
                    return
                found = _search_characters(query, pool["keys"], names)
                matches["keys"] = found
                result_listbox.delete(0, "end")
                if found:
                    no_match_label.pack_forget()
                    for en in found:
                        result_listbox.insert("end", f"{names.get(en, en)} · {en}")
                    result_listbox.config(height=min(len(found), 5))
                    result_listbox.selection_clear(0, "end")
                    result_list.pack(fill="x")
                else:
                    result_list.pack_forget()
                    no_match_label.pack(fill="x")
                results_frame.pack(fill="x", pady=(4, 0), after=search_entry)

            search_var.trace_add("write", _update_results)

            def _on_search_return(_event=None):
                if matches["keys"]:
                    _choose(matches["keys"][0])
                return "break"

            search_entry.bind("<Return>", _on_search_return)

            def _refresh(keys, select_key=None):
                pool["keys"] = list(keys)
                if select_key in pool["keys"]:
                    chosen["key"] = select_key
                elif chosen["key"] in pool["keys"]:
                    pass
                else:
                    chosen["key"] = pool["keys"][0] if pool["keys"] else None
                selected_label.config(text=_selected_text(chosen["key"]))
                matches["keys"] = []
                search_var.set("")
                results_frame.pack_forget()
                return chosen["key"]

            _refresh(candidates, initial_key)
            return (lambda: chosen["key"]), _refresh

        # ---------- 恢复初始设置：默认角色 + 空收藏；保留当前语言，关闭开发者模式 ----------
        def _confirm_reset_settings():
            if not messagebox.askyesno(t("reset_settings"), t("reset_confirm"),
                                       parent=dialog, icon="warning",
                                       default="no"):
                return
            try:
                fileOperations.reset_to_defaults()
            except OSError as exc:
                _notify(False, t("reset_failed", error=exc))
                return
            favorites.clear()
            clock.disable_dev_mode()
            _dev_time_changed()    # 回到真实今天并隐藏底部测试时间控制条
            _reload_characters()   # 重读默认角色与空收藏、重建卡片并选中最近生日的角色
            _notify(True, t("reset_success"))

        # ---------- 设置菜单：角色设置 / 语言设置 / 关于 ----------
        def _render_menu():
            view["name"] = "menu"
            _clear()
            dialog.title(t("settings"))
            heading.config(text=t("settings"))
            _menu_button(t("character_settings"), _render_character_settings)
            _menu_button(t("language_settings"), _render_language)
            _menu_button(t("developer_mode"), _render_developer)
            _menu_button(t("about"), _render_about)
            _menu_button(t("reset_settings"), _confirm_reset_settings, danger=True)
            _plain_button(_button_row(), t("btn_close"), dialog.destroy).pack(side="right")
            _center()

        # ---------- 角色设置：添加 / 删除角色 ----------
        def _render_character_settings():
            view["name"] = "characters"
            _clear()
            dialog.title(f"{t('settings')} · {t('character_settings')}")
            heading.config(text=f"{t('settings')} · {t('character_settings')}")
            _menu_button(f"＋ {t('add_character')}", _render_add)
            _menu_button(t("edit_character"), _render_edit)
            _menu_button(t("favorite_manage"), _render_favorites)
            _menu_button(t("transfer_data"), _render_transfer)
            _menu_button(f"－ {t('delete_character')}", _render_delete, danger=True)
            _plain_button(_button_row(), t("btn_back"), _render_menu).pack(side="right")
            _center()

        # ---------- 收藏角色管理：查看 / 取消收藏 / 添加收藏 ----------
        def _render_favorites():
            view["name"] = "favorites"
            _clear()
            dialog.title(f"{t('settings')} · {t('favorite_manage')}")
            heading.config(text=f"{t('settings')} · {t('favorite_manage')}")
            fav_items = _favorite_characters(favorites)
            fav_keys = [en for en, _ in fav_items]

            _hint(t("favorite_manage_hint"))
            tk.Label(content, text=t("favorite_list_label", n=len(fav_items)),
                     bg=theme.BG, fg=theme.TEXT, font=theme.FONT_SUB,
                     anchor="w").pack(fill="x", pady=(12, 0))

            fav_error = tk.Label(content, text="", bg=theme.BG, fg=theme.ERROR,
                                 font=theme.FONT_META, anchor="w")
            if fav_items:
                list_frame = tk.Frame(content, bg=theme.BG)
                list_frame.pack(fill="x", pady=(4, 0))
                listbox = tk.Listbox(
                    list_frame, height=min(len(fav_items), 7),
                    font=theme.FONT_SUB, bg=theme.CARD_BG, fg=theme.TEXT,
                    selectbackground=theme.RANK_BG, selectforeground=theme.TEXT,
                    relief="flat", highlightthickness=1,
                    highlightbackground=theme.CARD_BORDER,
                    activestyle="none", exportselection=False,
                )
                scrollbar = tk.Scrollbar(list_frame, orient="vertical",
                                         command=listbox.yview)
                listbox.configure(yscrollcommand=scrollbar.set)
                scrollbar.pack(side="right", fill="y")
                listbox.pack(side="left", fill="both", expand=True)
                for en, days in fav_items:
                    birthday = fileOperations.read_selected_character_birthday(en)
                    listbox.insert(
                        "end",
                        f"★ {names.get(en, en)} · {birthday} · {_days_text(days)[0]}",
                    )
                listbox.selection_set(0)   # 默认选中第一位，方便直接取消

                fav_error.pack(fill="x", pady=(4, 0))

                def _remove_selected():
                    picked = listbox.curselection()
                    if not picked:
                        fav_error.config(text=t("favorite_select_first"))
                        return
                    en = fav_keys[picked[0]]
                    if _set_favorite(en, False):
                        _render_favorites()

                remove_row = _button_row()
                _primary_button(remove_row, t("favorite_remove"),
                                _remove_selected, danger=True).pack(side="right")
            else:
                _hint(t("favorite_none"))

            tk.Label(content, text=t("favorite_add_section"),
                     bg=theme.BG, fg=theme.TEXT, font=theme.FONT_SUB,
                     anchor="w").pack(fill="x", pady=(14, 0))
            non_favorites = [en for en in all_characters if en not in favorites]
            if non_favorites:
                _hint(t("favorite_pick"))
                get_add_selected, _refresh_add_search = _character_search_picker(
                    non_favorites, non_favorites[0])

                def _add_selected():
                    en = get_add_selected()
                    if en is None or en not in non_favorites:
                        return
                    if _set_favorite(en, True):
                        _render_favorites()

                add_row = tk.Frame(content, bg=theme.BG)
                add_row.pack(fill="x", pady=(8, 0))
                _primary_button(add_row, t("favorite_add"),
                                _add_selected).pack(side="right")
            else:
                _hint(t("favorite_all_added") if all_characters else t("no_data"))

            _plain_button(_button_row(), t("btn_back"),
                          _render_character_settings).pack(side="right")
            _center()

        # ---------- 导出 / 导入角色数据（JSON 文件） ----------
        def _render_transfer():
            view["name"] = "transfer"
            _clear()
            dialog.title(f"{t('settings')} · {t('transfer_data')}")
            heading.config(text=f"{t('settings')} · {t('transfer_data')}")
            total, defaults_count, added_count = characterTransfer.summarize()

            def _wrap_label(text, fg=theme.SUBTEXT, font=theme.FONT_META):
                tk.Label(content, text=text, bg=theme.BG, fg=fg, font=font,
                         anchor="w", justify="left", wraplength=260).pack(
                             fill="x", pady=(3, 0))

            if total == 0:
                _wrap_label(t("transfer_empty_hint"), fg=theme.ERROR,
                            font=theme.FONT_SUB)
            else:
                _wrap_label(t("transfer_current", total=total,
                              defaults=defaults_count, added=added_count),
                            fg=theme.TEXT, font=theme.FONT_SUB)

            # ---- 导出 ----
            tk.Label(content, text=t("export_section"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w").pack(fill="x", pady=(14, 0))
            include_defaults = tk.BooleanVar(value=False)
            tk.Checkbutton(
                content, text=t("export_include_defaults"),
                variable=include_defaults, bg=theme.BG, fg=theme.TEXT,
                activebackground=theme.BG, activeforeground=theme.TEXT,
                selectcolor=theme.CARD_BG, highlightthickness=0, bd=0,
                font=theme.FONT_SUB, anchor="w", cursor="hand2",
            ).pack(fill="x", pady=(6, 0))
            _wrap_label(t("export_scope_hint"))

            def _do_export():
                if not fileOperations.read_all_characters_birthday():
                    _notify(False, t("export_empty"))
                    return
                include = bool(include_defaults.get())
                document = characterTransfer.build_document(include)
                if not document["characters"]:
                    _notify(False, t("export_no_added"))
                    return
                default_name = f"CharactersBirthday_{datetime.now():%Y%m%d_%H%M%S}.json"
                path = filedialog.asksaveasfilename(
                    parent=dialog, title=t("export_dialog_title"),
                    defaultextension=".json", initialfile=default_name,
                    filetypes=[(t("json_filetype"), "*.json"),
                               (t("all_files"), "*.*")],
                )
                if not path:
                    return
                try:
                    with open(path, "w", encoding="utf-8", newline="\n") as file:
                        file.write(characterTransfer.dumps_document(document))
                except OSError as exc:
                    _notify(False, t("export_failed", error=exc))
                    return
                _notify(True, t("export_success", n=len(document["characters"]),
                                path=path))

            export_row = tk.Frame(content, bg=theme.BG)
            export_row.pack(fill="x", pady=(10, 0))
            _primary_button(export_row, t("export_button"),
                            _do_export).pack(side="right")

            # ---- 导入 ----
            tk.Label(content, text=t("import_section"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w").pack(fill="x", pady=(18, 0))
            _wrap_label(t("import_hint"))

            def _do_import():
                path = filedialog.askopenfilename(
                    parent=dialog, title=t("import_dialog_title"),
                    filetypes=[(t("json_filetype"), "*.json"),
                               (t("all_files"), "*.*")],
                )
                if not path:
                    return
                try:
                    with open(path, "rb") as file:
                        raw = file.read()
                except OSError as exc:
                    _notify(False, t("import_read_failed", error=exc))
                    return
                try:
                    data = json.loads(raw.decode("utf-8-sig"))
                except (UnicodeDecodeError, ValueError):
                    _notify(False, t("import_invalid_json"))
                    return
                try:
                    entries = characterTransfer.parse_document(data)
                except characterTransfer.CharacterTransferError as exc:
                    _notify(False, t("import_empty_file") if exc.code == "empty"
                            else t("import_invalid_format"))
                    return
                if not messagebox.askyesno(
                        t("import_button"),
                        t("import_confirm", n=len(entries)),
                        parent=dialog, icon="question"):
                    return
                try:
                    added, updated = characterTransfer.apply_import(entries)
                except OSError as exc:
                    _notify(False, t("import_failed", error=exc))
                    return
                _reload_characters(entries[0]["key"])
                _render_transfer()
                _notify(True, t("import_success", added=added, updated=updated))

            import_row = tk.Frame(content, bg=theme.BG)
            import_row.pack(fill="x", pady=(10, 0))
            _primary_button(import_row, t("import_button"),
                            _do_import).pack(side="right")

            _plain_button(_button_row(), t("btn_back"),
                          _render_character_settings).pack(side="right")
            _center()

        # ---------- 语言设置：直接选择语言 ----------
        def _render_language():
            view["name"] = "language"
            _clear()
            dialog.title(f"{t('settings')} · {t('language_settings')}")
            heading.config(text=f"{t('settings')} · {t('language_settings')}")
            for code in LANG_ORDER:
                is_current = code == translator.lang
                _menu_button(("✓ " if is_current else "   ") + LANG_NAMES[code],
                             lambda c=code: _choose_lang(c), accent=is_current)
            _plain_button(_button_row(), t("btn_back"), _render_menu).pack(side="right")
            _center()

        def _choose_lang(code):
            _set_lang(code, parent=dialog)
            _render_language()

        # ---------- 开发者模式 ----------
        def _render_developer():
            view["name"] = "developer"
            _clear()
            dialog.title(f"{t('settings')} · {t('developer_mode')}")
            heading.config(text=f"{t('settings')} · {t('developer_mode')}")

            tk.Label(content, text=t("dev_intro"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w", justify="left",
                     wraplength=250).pack(fill="x")

            enabled = clock.is_dev_mode()
            tk.Label(content,
                     text=t("dev_status_on") if enabled else t("dev_status_off"),
                     bg=theme.BG, fg=(theme.ACCENT if enabled else theme.SUBTEXT),
                     font=theme.FONT_SUB, anchor="w", justify="left",
                     wraplength=250).pack(fill="x", pady=(10, 0))
            if enabled:
                tk.Label(content,
                         text=f"{t('dev_current_label')}  {clock.format_now()}",
                         bg=theme.BG, fg=theme.SUBTEXT,
                         font=theme.FONT_META, anchor="w").pack(fill="x", pady=(4, 0))

            def _toggle_dev():
                # 切换开发者模式；测试时间只在本次运行内有效
                if clock.is_dev_mode():
                    clock.disable_dev_mode()
                else:
                    clock.enable_dev_mode()
                _dev_time_changed()
                _render_developer()

            row = _button_row()
            _primary_button(row, t("dev_disable") if enabled else t("dev_enable"),
                            _toggle_dev).pack(side="right")
            _plain_button(row, t("btn_back"), _render_menu).pack(side="right", padx=(0, 8))
            _center()

        # ---------- 添加子页 ----------
        def _render_add():
            view["name"] = "add"
            _clear()
            dialog.title(f"{t('settings')} · {t('add_character')}")
            heading.config(text=f"{t('settings')} · {t('add_character')}")

            key_entry = _field(t("field_key"))
            name_entry = _field(t("field_name"), t("hint_name_default"))
            birthday_entry = _field(t("field_birthday"), t("hint_birthday_format"))
            add_error = _error_label()

            def _commit_add():
                # 校验 → 写盘 → 刷新主界面；成功/失败都弹出提示
                key = key_entry.get().strip()
                name = name_entry.get().strip()
                birthday = _normalize_birthday(birthday_entry.get())

                if not key:
                    add_error.config(text=t("err_key_required"))
                    key_entry.focus_set()
                    _notify(False, t("err_key_required"))
                    return
                if birthday is None:
                    add_error.config(text=t("err_birthday_invalid"))
                    birthday_entry.focus_set()
                    _notify(False, t("err_birthday_invalid"))
                    return
                if fileOperations.character_exists(key):
                    msg = t("err_key_exists", key=key)
                    add_error.config(text=msg)
                    key_entry.focus_set()
                    _notify(False, msg)
                    return
                try:
                    fileOperations.add_character(key, name, birthday)
                except (OSError, ValueError) as exc:
                    msg = t("err_save_failed", error=exc)
                    add_error.config(text=msg)
                    _notify(False, msg)
                    return

                add_error.config(text="")
                for entry in (key_entry, name_entry, birthday_entry):
                    entry.delete(0, "end")
                _reload_characters(key)
                key_entry.focus_set()
                _notify(True, t("add_success", name=name or key))

            for entry in (key_entry, name_entry, birthday_entry):
                entry.bind("<Return>", lambda event: _commit_add())

            row = _button_row()
            _primary_button(row, t("btn_save"), _commit_add).pack(side="right")
            _plain_button(row, t("btn_back"), _render_character_settings).pack(side="right", padx=(0, 8))
            _center()
            key_entry.focus_set()

        # ---------- 修改角色信息子页 ----------
        def _render_edit():
            view["name"] = "edit"
            _clear()
            dialog.title(f"{t('settings')} · {t('edit_character')}")
            heading.config(text=f"{t('settings')} · {t('edit_character')}")

            _hint(t("edit_pick"))
            target = {"key": None}
            get_edit_selected, refresh_edit_search = _character_search_picker(
                all_characters,
                selected["en"] if selected["en"] in all_characters else (
                    all_characters[0] if all_characters else None),
                lambda en: _on_pick(en),
            )
            key_entry = _field(t("field_key"))
            name_entry = _field(t("field_name"), t("hint_name_default"))
            birthday_entry = _field(t("field_birthday"), t("hint_birthday_format"))
            edit_error = _error_label()

            def _fill_fields(en):
                # 把选中角色的当前信息填进输入框
                target["key"] = en
                for entry in (key_entry, name_entry, birthday_entry):
                    entry.delete(0, "end")
                if en is None:
                    return
                key_entry.insert(0, en)
                name_entry.insert(0, names.get(en, en))
                birthday_entry.insert(0, fileOperations.read_selected_character_birthday(en) or "")

            def _on_pick(en):
                edit_error.config(text="")
                _fill_fields(en)

            def _refresh_edit_picker(select_key=None):
                # 重建候选并把选中角色的当前信息填进输入框
                edit_error.config(text="")
                if not all_characters:
                    refresh_edit_search([], None)
                    _fill_fields(None)
                    edit_error.config(text=t("no_data"))
                    return
                if select_key in all_characters:
                    key = select_key
                elif target["key"] in all_characters:
                    key = target["key"]
                else:
                    key = selected["en"] if selected["en"] in all_characters else all_characters[0]
                refresh_edit_search(all_characters, key)
                _fill_fields(key)

            def _commit_edit():
                original = target["key"]
                if original is None or original not in all_characters:
                    edit_error.config(text=t("err_no_selection"))
                    _notify(False, t("err_no_selection"))
                    return
                key = key_entry.get().strip()
                name = name_entry.get().strip()
                birthday = _normalize_birthday(birthday_entry.get())
                if not key:
                    edit_error.config(text=t("err_key_required"))
                    key_entry.focus_set()
                    _notify(False, t("err_key_required"))
                    return
                if birthday is None:
                    edit_error.config(text=t("err_birthday_invalid"))
                    birthday_entry.focus_set()
                    _notify(False, t("err_birthday_invalid"))
                    return
                if key != original and fileOperations.character_exists(key):
                    msg = t("err_key_exists", key=key)
                    edit_error.config(text=msg)
                    key_entry.focus_set()
                    _notify(False, msg)
                    return
                try:
                    new_key, display, _birthday = fileOperations.update_character(
                        original, key, name, birthday)
                except (OSError, ValueError) as exc:
                    msg = t("err_save_failed", error=exc)
                    edit_error.config(text=msg)
                    _notify(False, msg)
                    return
                _reload_characters(new_key)
                _refresh_edit_picker(new_key)
                _center()
                _notify(True, t("edit_success", name=display))

            for entry in (key_entry, name_entry, birthday_entry):
                entry.bind("<Return>", lambda event: _commit_edit())

            row = _button_row()
            _primary_button(row, t("btn_save"), _commit_edit).pack(side="right")
            _plain_button(row, t("btn_back"), _render_character_settings).pack(side="right", padx=(0, 8))
            _refresh_edit_picker(selected["en"])
            _center()

        # ---------- 删除子页 ----------
        def _render_delete():
            view["name"] = "delete"
            _clear()
            dialog.title(f"{t('settings')} · {t('delete_character')}")
            heading.config(text=f"{t('settings')} · {t('delete_character')}")

            _hint(t("delete_pick"))
            delete_initial = selected["en"] if selected["en"] in all_characters else (
                all_characters[0] if all_characters else None)
            get_delete_selected, refresh_delete_search = _character_search_picker(
                all_characters, delete_initial)
            delete_error = _error_label()

            def _refresh_picker(select_key=None):
                # 重建候选；角色被删除后调用
                delete_error.config(text="")
                if not all_characters:
                    refresh_delete_search([], None)
                    delete_error.config(text=t("no_characters"))
                    return
                if select_key in all_characters:
                    key = select_key
                elif get_delete_selected() in all_characters:
                    key = get_delete_selected()
                else:
                    key = selected["en"] if selected["en"] in all_characters else all_characters[0]
                refresh_delete_search(all_characters, key)

            def _commit_delete():
                en = get_delete_selected()
                if en is None or en not in all_characters:
                    delete_error.config(text=t("err_no_selection"))
                    _notify(False, t("err_no_selection"))
                    return
                display_name = names.get(en, en)
                if not messagebox.askyesno(t("delete_character"),
                                           t("delete_confirm", name=display_name),
                                           parent=dialog):
                    return
                try:
                    removed = fileOperations.remove_character(en)
                except OSError as exc:
                    msg = t("err_delete_failed", error=exc)
                    delete_error.config(text=msg)
                    _notify(False, msg)
                    return
                if not removed:
                    msg = t("err_no_selection")
                    delete_error.config(text=msg)
                    _notify(False, msg)
                    return
                delete_error.config(text="")
                _reload_characters()
                _refresh_picker()
                _notify(True, t("delete_success", name=display_name))

            _refresh_picker(selected["en"])

            row = _button_row()
            _primary_button(row, t("btn_delete"), _commit_delete,
                            danger=True).pack(side="right")
            _plain_button(row, t("btn_back"), _render_character_settings).pack(side="right", padx=(0, 8))
            _center()

        # ---------- 关于子页 ----------
        def _render_about():
            view["name"] = "about"
            _clear()
            dialog.title(f"{t('settings')} · {t('about')}")
            heading.config(text=f"{t('settings')} · {t('about')}")

            icon = _load_app_icon(96)
            if icon is not None:
                dialog._icon_image = icon    # 保持引用，避免被垃圾回收后图标消失
                tk.Label(content, image=icon, bg=theme.BG, bd=0,
                         highlightthickness=0).pack(pady=(0, 10))

            tk.Label(content, text=t("about_intro"), bg=theme.BG, fg=theme.TEXT,
                     font=theme.FONT_SUB, anchor="w", justify="left",
                     wraplength=250).pack(fill="x")

            version_row = tk.Frame(content, bg=theme.BG)
            version_row.pack(fill="x", pady=(14, 0))
            tk.Label(version_row, text=t("version_label"), bg=theme.BG,
                     fg=theme.SUBTEXT, font=theme.FONT_META,
                     anchor="w").pack(side="left")
            tk.Label(version_row, text=appInfo.APP_VERSION, bg=theme.BG,
                     fg=theme.TEXT, font=theme.FONT_SUB,
                     anchor="w").pack(side="left", padx=(8, 0))

            license_row = tk.Frame(content, bg=theme.BG)
            license_row.pack(fill="x", pady=(6, 0))
            tk.Label(license_row, text=t("license_label"), bg=theme.BG,
                     fg=theme.SUBTEXT, font=theme.FONT_META,
                     anchor="w").pack(side="left")
            tk.Label(license_row, text=t("license_text"), bg=theme.BG,
                     fg=theme.TEXT, font=theme.FONT_META, anchor="w",
                     justify="left", wraplength=200).pack(side="left", padx=(8, 0))

            tk.Label(content, text=t("ai_note"), bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_META, anchor="w", justify="left",
                     wraplength=250).pack(fill="x", pady=(10, 0))

            tk.Label(content, text=t("github_label"), bg=theme.BG, fg=theme.SUBTEXT,
                     font=theme.FONT_META, anchor="w").pack(fill="x", pady=(10, 0))
            link = tk.Label(content, text=appInfo.GITHUB_URL, bg=theme.BG,
                            fg=theme.ACCENT, font=theme.FONT_META, anchor="w",
                            justify="left", wraplength=250, cursor="hand2")
            link.pack(fill="x", pady=(2, 0))
            link.bind("<Button-1>", lambda event: webbrowser.open(appInfo.GITHUB_URL))

            row = _button_row()
            _plain_button(row, t("btn_back"), _render_menu).pack(side="right")
            _center()

        # Esc：逐层返回（添加/删除 → 角色设置 → 菜单），在菜单里关闭窗口
        def _on_escape(event):
            if view["name"] == "menu":
                dialog.destroy()
            elif view["name"] in ("add", "delete", "edit", "favorites", "transfer"):
                _render_character_settings()
            else:
                _render_menu()

        dialog.bind("<Escape>", _on_escape)
        if start_view == "add":
            _render_add()
        elif start_view == "characters":
            _render_character_settings()
        else:
            _render_menu()
        dialog.grab_set()

    # ---------- 顶部标题栏 ----------
    header = tk.Frame(root, bg=theme.HEADER_BG)
    header.pack(fill="x")

    topbar = tk.Frame(header, bg=theme.HEADER_BG)
    topbar.pack(fill="x")
    settings_button = tk.Button(topbar, command=_open_settings,
                                bg=theme.HEADER_BG, fg=theme.HEADER_SUB,
                                activebackground=theme.HEADER_BG,
                                activeforeground=theme.HEADER_FG,
                                relief="flat", bd=0, font=theme.FONT_META,
                                cursor="hand2", padx=8, pady=2)
    settings_button.pack(side="right", padx=(12, 0), pady=(10, 0))

    title = tk.Label(header, bg=theme.HEADER_BG, fg=theme.HEADER_FG,
                     font=theme.FONT_TITLE)
    title.pack(pady=(4, 2))

    subtitle = tk.Label(header, bg=theme.HEADER_BG, fg=theme.HEADER_SUB,
                        font=theme.FONT_SUB)
    subtitle.pack(pady=(0, 20))

    # ---------- 角色选择下拉框（可滚动） ----------
    select_row = tk.Frame(root, bg=theme.BG)
    select_row.pack(fill="x", padx=16, pady=(14, 0))

    select_label = tk.Label(select_row, bg=theme.BG, fg=theme.SUBTEXT,
                            font=theme.FONT_SUB)
    select_label.pack(side="left")

    char_labels = [f"{names.get(en, en)} · {en}" for en in all_characters]
    combobox = ttk.Combobox(select_row, values=char_labels, state="readonly",
                            font=theme.FONT_SUB)
    combobox.pack(side="left", fill="x", expand=True, padx=(8, 0))

    def _on_select_character(event):
        # 用户在下拉框中选择后，切换到对应角色
        index = combobox.current()
        if 0 <= index < len(all_characters):
            _select(all_characters[index])

    combobox.bind("<<ComboboxSelected>>", _on_select_character)

    # ---------- 选中角色详情（精确到秒的倒计时） ----------
    detail = tk.Frame(root, bg=theme.CARD_BG,
                      highlightbackground=theme.CARD_BORDER, highlightthickness=1)
    detail.pack(fill="x", padx=16, pady=(10, 0))

    top = tk.Frame(detail, bg=theme.CARD_BG)
    top.pack(fill="x", padx=14, pady=(12, 0))
    detail_name = tk.Label(top, bg=theme.CARD_BG, fg=theme.TEXT,
                           font=theme.FONT_NAME, anchor="w")
    detail_name.pack(side="left")
    detail_caption = tk.Label(top, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                              font=theme.FONT_META, anchor="e")
    detail_caption.pack(side="right")
    fav_button = tk.Button(top, command=_toggle_favorite, bg=theme.CARD_BG,
                           fg=theme.SUBTEXT, activebackground=theme.CARD_BG,
                           activeforeground=theme.ACCENT_TODAY,
                           relief="flat", bd=0, font=theme.FONT_META,
                           cursor="hand2", padx=4, pady=0)
    fav_button.pack(side="right", padx=(0, 8))

    detail_meta = tk.Label(detail, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                           font=theme.FONT_META, anchor="w")
    detail_meta.pack(fill="x", padx=14)

    detail_countdown = tk.Label(detail, bg=theme.CARD_BG, fg=theme.ACCENT,
                                font=theme.FONT_COUNTDOWN, anchor="center")
    detail_countdown.pack(fill="x", padx=14, pady=(2, 12))

    # ---------- 可滚动的卡片区域（收藏分区在顶部，下方是最近生日 Top5） ----------
    scroll_frame = tk.Frame(root, bg=theme.BG)
    scroll_frame.pack(fill="both", expand=True)

    # height 给一个较小的请求值：窗口整体只有 640 高，卡片区靠 expand 占满剩余空间；
    # 这样开启开发者模式后在底部加控制条时，卡片区自动让出高度而不会把控制条挤出窗口。
    canvas = tk.Canvas(scroll_frame, bg=theme.BG, highlightthickness=0, bd=0, height=80)
    scrollbar = tk.Scrollbar(scroll_frame, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)

    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    # 卡片容器放在画布内，锚定左上角
    card_container = tk.Frame(canvas, bg=theme.BG)
    canvas_window = canvas.create_window((0, 0), window=card_container, anchor="nw")

    # 内容尺寸变化时，更新画布的可滚动范围
    card_container.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    # 画布宽度变化时，让卡片容器同步撑满宽度
    canvas.bind(
        "<Configure>",
        lambda e: canvas.itemconfigure(canvas_window, width=e.width),
    )

    def _on_mousewheel(event):
        canvas.yview_scroll(int(-event.delta / 120), "units")

    def _bind_wheel(widget):
        """给滚动区域内的控件递归绑定滚轮事件。"""
        widget.bind("<MouseWheel>", _on_mousewheel)
        for child in widget.winfo_children():
            _bind_wheel(child)

    canvas.bind("<MouseWheel>", _on_mousewheel)

    # ---------- 卡片 ----------
    def _build_cards():
        # 重建预览区：收藏角色单独成区放在最上方（按生日临近排序）；
        # 下方始终是全体角色的最近生日 Top5（收藏不占 Top5 的名额）。
        nonlocal characters, all_characters, favorite_characters, top_count

        for child in card_container.winfo_children():
            child.destroy()
        card_refs.clear()
        card_badges.clear()
        section_labels["fav"] = None
        section_labels["top"] = None
        empty_add_widgets["hint"] = None
        empty_add_widgets["button"] = None

        characters = _top_characters(5)
        favorite_characters = _favorite_characters(favorites)
        all_characters = _all_characters(favorites)
        top_count = len(characters)

        combobox.config(
            values=[f"{names.get(en, en)} · {en}" for en in all_characters],
        )

        def _add_section_header(text, key):
            label = tk.Label(card_container, text=text, bg=theme.BG,
                             fg=theme.SUBTEXT, font=theme.FONT_META, anchor="w")
            label.pack(fill="x", padx=18, pady=(10, 0))
            section_labels[key] = label

        def _add_card(en_name, days, index, starred=False):
            # 每张卡片一个 Frame，2 像素描边（选中时改为强调色）
            card = tk.Frame(card_container, bg=theme.CARD_BG,
                            highlightbackground=theme.CARD_BORDER, highlightthickness=2)
            card.pack(fill="x", padx=16, pady=6)

            # 左侧序号徽章（每个分区各自从 1 开始编号）
            rank = tk.Frame(card, bg=theme.RANK_BG, width=28, height=28)
            rank.pack_propagate(False)
            rank.pack(side="left", padx=(12, 10), pady=12)
            rank_label = tk.Label(rank, text=str(index), bg=theme.RANK_BG,
                                  fg=theme.RANK_FG, font=theme.FONT_RANK)
            rank_label.pack(expand=True)

            # 右侧剩余天数徽章（今天生日用暖色）
            days_text, is_today = _days_text(days)
            badge_bg = theme.ACCENT_TODAY if is_today else theme.ACCENT
            badge = tk.Label(card, text=days_text, bg=badge_bg, fg="white",
                             font=theme.FONT_DAYS, padx=12, pady=5)
            badge.pack(side="right", padx=(0, 12))
            card_badges.append((badge, en_name))

            # 中间名字与生日信息
            name_block = tk.Frame(card, bg=theme.CARD_BG)
            name_block.pack(side="left", fill="x", expand=True, pady=10)

            ja_name = names.get(en_name, en_name)
            if starred:
                ja_name = f"★ {ja_name}"
            tk.Label(name_block, text=ja_name, bg=theme.CARD_BG, fg=theme.TEXT,
                     font=theme.FONT_NAME, anchor="w").pack(anchor="w")

            birthday = fileOperations.read_selected_character_birthday(en_name)
            tk.Label(name_block, text=f"{birthday} · {en_name}", bg=theme.CARD_BG,
                     fg=theme.SUBTEXT, font=theme.FONT_META, anchor="w").pack(anchor="w")

            # 记录卡片与序号控件，便于切换选中时更新颜色；并绑定点击选中
            # （同一角色可能同时在收藏分区与 Top5 各有一张卡片，所以用列表保存）
            card_refs.append((en_name, card, rank, rank_label))
            _bind_click(card, lambda e, en=en_name: _select(en))

        # 收藏分区（仅当有收藏时显示）：全部收藏按生日临近排序，独立编号
        if favorite_characters:
            _add_section_header(
                t("favorites_title", n=len(favorite_characters)), "fav")
            for index, (en_name, days) in enumerate(favorite_characters, start=1):
                _add_card(en_name, days, index, starred=True)

        # 最近生日 Top5：始终是全体角色里生日最近的 5 位，不受收藏影响
        _add_section_header(t("preview_title", top=top_count), "top")
        for index, (en_name, days) in enumerate(characters, start=1):
            _add_card(en_name, days, index)

        if not favorite_characters and not characters:
            # 一个角色都没有：显示一行提示 + 一个直达「添加角色」页的按钮
            hint = tk.Label(card_container, text=t("empty_add_hint"),
                            bg=theme.BG, fg=theme.TEXT,
                            font=theme.FONT_SUB, anchor="center")
            hint.pack(fill="x", padx=18, pady=(30, 0))
            add_button = tk.Button(
                card_container, text=f"＋ {t('add_character')}",
                command=lambda: _open_settings("add"),
                bg=theme.ACCENT, fg="white", activebackground=theme.ACCENT,
                activeforeground="white", relief="flat", bd=0,
                font=theme.FONT_SUB, cursor="hand2", padx=24, pady=8,
            )
            add_button.pack(pady=(10, 24))
            empty_add_widgets["hint"] = hint
            empty_add_widgets["button"] = add_button

        # 卡片构建完成后，给整个卡片容器及其子控件绑定滚轮
        _bind_wheel(card_container)

    def _reload_characters(select_key=None):
        """重新从 data 读取角色数据并重建界面；新增/删除角色后调用。"""
        nonlocal names
        names = fileOperations.read_all_characters_names()
        favorites.clear()
        favorites.update(key for key in fileOperations.read_favorites()
                         if key in fileOperations.read_all_characters_birthday())
        _build_cards()   # 内部会重算 characters / all_characters / top_count，并刷新下拉框
        _apply_lang()    # 刷新日期、统计与徽章文案
        if select_key is not None and select_key in all_characters:
            _select(select_key)
            return
        # 选中的角色已不存在（刚被删除）：退回最近生日的角色；一个都不剩就清空
        fallback = characters[0][0] if characters else None
        if fallback is None:
            selected["en"] = None
            _refresh_detail()
        else:
            _select(fallback)

    # 初次构建卡片
    _build_cards()

    # ---------- 底部说明 ----------
    footer = tk.Label(root, bg=theme.BG, fg=theme.SUBTEXT, font=theme.FONT_META)
    footer.pack(pady=(6, 14))

    # ---------- 开发者模式：主页面下方的「测试时间」控制条（默认隐藏） ----------
    dev_frame = tk.Frame(root, bg=theme.CARD_BG,
                         highlightbackground=theme.CARD_BORDER, highlightthickness=1)

    dev_title_label = tk.Label(dev_frame, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                               font=theme.FONT_META, anchor="w")
    dev_title_label.pack(fill="x", padx=10, pady=(8, 0))
    dev_time_label = tk.Label(dev_frame, bg=theme.CARD_BG, fg=theme.ACCENT,
                              font=theme.FONT_META, anchor="w")
    dev_time_label.pack(fill="x", padx=10)

    # 滚轮：年 / 月 / 日    时 : 分 : 秒
    _dev_year = clock.now().year
    dev_year_values = list(range(_dev_year - 5, _dev_year + 11))
    dev_wheel_values = {
        "year": dev_year_values,
        "month": list(range(1, 13)),
        "day": list(range(1, 32)),
        "hour": list(range(24)),
        "minute": list(range(60)),
        "second": list(range(60)),
    }
    dev_wheels = {}

    dev_wheel_row = tk.Frame(dev_frame, bg=theme.CARD_BG)
    dev_wheel_row.pack(fill="x", padx=6, pady=(4, 0))

    def _dev_wheel(unit, width):
        wheel = WheelColumn(dev_wheel_row, dev_wheel_values[unit],
                            width=width, height=72,
                            bg=theme.CARD_BG, accent=theme.ACCENT,
                            dim=theme.SUBTEXT, font=theme.FONT_META,
                            bold_font=theme.FONT_DAYS,
                            on_change=lambda idx, u=unit: _dev_wheel_changed(u, idx))
        dev_wheels[unit] = wheel
        wheel.pack(side="left")
        return wheel

    def _dev_sep(text):
        tk.Label(dev_wheel_row, text=text, bg=theme.CARD_BG, fg=theme.SUBTEXT,
                 font=theme.FONT_META, width=1).pack(side="left")

    _dev_wheel("year", 56)
    _dev_sep("/")
    _dev_wheel("month", 34)
    _dev_sep("/")
    _dev_wheel("day", 34)
    tk.Frame(dev_wheel_row, bg=theme.CARD_BG, width=12, height=1).pack(side="left")
    _dev_wheel("hour", 34)
    _dev_sep(":")
    _dev_wheel("minute", 34)
    _dev_sep(":")
    _dev_wheel("second", 34)

    dev_shift_row = tk.Frame(dev_frame, bg=theme.CARD_BG)
    dev_shift_row.pack(fill="x", padx=8, pady=(4, 6))
    dev_shift_buttons = {}

    def _dev_small_button(text_key, command):
        button = tk.Button(dev_shift_row, command=command, bg=theme.BG, fg=theme.ACCENT,
                           activebackground=theme.CARD_BORDER, activeforeground=theme.TEXT,
                           relief="flat", bd=0, font=theme.FONT_META, cursor="hand2",
                           padx=6, pady=3)
        button.pack(side="left", expand=True)
        dev_shift_buttons[text_key] = button
        return button

    def _dev_shift_click(days=0, hours=0):
        clock.shift(days=days, hours=hours)
        _dev_time_changed()

    def _dev_reset():
        clock.reset_to_real()
        _dev_time_changed()

    _dev_small_button("dev_minus_day", lambda: _dev_shift_click(days=-1))
    _dev_small_button("dev_plus_day", lambda: _dev_shift_click(days=1))
    _dev_small_button("dev_minus_hour", lambda: _dev_shift_click(hours=-1))
    _dev_small_button("dev_plus_hour", lambda: _dev_shift_click(hours=1))
    _dev_small_button("dev_reset_now", _dev_reset)

    def _dev_time_changed():
        # 开发者模式开关或测试时间变化后：重算“今天”，重排卡片并刷新整个界面
        nonlocal today, today_key
        today = clock.today()
        today_key = f"{today.month:02d}-{today.day:02d}"
        _build_cards()
        _apply_lang()
        if selected["en"] is not None:
            _select(selected["en"])
        _refresh_dev_bar()

    def _dev_sync_wheels(now=None):
        # 把滚轮位置同步到当前测试时间（静默设置，不反向触发 on_change）
        now = now or clock.now()
        for unit, value in (("year", now.year), ("month", now.month), ("day", now.day),
                            ("hour", now.hour), ("minute", now.minute),
                            ("second", now.second)):
            try:
                index = dev_wheel_values[unit].index(value)
            except ValueError:
                continue
            dev_wheels[unit].set_index(index, notify=False)

    def _dev_wheel_changed(unit, index):
        # 用户滑动滚轮：把当前测试时间的对应分量换成滚轮选中的值后立即生效
        values = dev_wheel_values[unit]
        if not (0 <= index < len(values)):
            return
        now = clock.now()
        parts = {
            "year": now.year, "month": now.month, "day": now.day,
            "hour": now.hour, "minute": now.minute, "second": now.second,
        }
        parts[unit] = values[index]
        max_day = calendar.monthrange(parts["year"], parts["month"])[1]
        parts["day"] = min(parts["day"], max_day)
        try:
            target = datetime(parts["year"], parts["month"], parts["day"],
                              parts["hour"], parts["minute"], parts["second"])
        except ValueError:
            return
        clock.set_now(target)
        _dev_time_changed()

    def _refresh_dev_bar():
        # 按开发者模式开关显示 / 隐藏底部控制条，并把滚轮同步到当前测试时间
        if clock.is_dev_mode():
            now = clock.now()
            dev_time_label.config(text=clock.format_now(now))
            _dev_sync_wheels(now)
            dev_frame.pack(side="bottom", fill="x", padx=16, pady=(0, 10),
                           before=footer)
        else:
            dev_frame.pack_forget()

    """# ===== 以下为测试代码：每次点击模拟日期 +1 天，可整体删除 =====
    import datetime as _dt

    class _SimDate(_dt.date):
        offset = 0
        @classmethod
        def today(cls):
            return _dt.date.today() + _dt.timedelta(days=cls.offset)

    def _test_rollover():
        # 每点一次让模拟日期前进 1 天，重建卡片观察跨天重排效果
        _SimDate.offset += 1
        real_date = remainDays.date
        remainDays.date = _SimDate
        try:
            _build_cards()
        finally:
            remainDays.date = real_date
        if selected["en"] is not None:
            _select(selected["en"])
        test_button.config(text=f"测试：+{_SimDate.offset}天")

    test_button = tk.Button(
        root, text="测试：+0天", command=_test_rollover,
        bg=theme.CARD_BG, fg=theme.SUBTEXT,
        activebackground=theme.CARD_BG, activeforeground=theme.TEXT,
        relief="flat", bd=0, font=theme.FONT_META, cursor="hand2", padx=8, pady=2,
    )
    test_button.pack(pady=(0, 6))
    # ===== 测试代码结束 ====="""

    # 应用文案、初始选中最近生日的角色，并启动每秒刷新
    _apply_lang()
    if selected["en"] is not None:
        _select(selected["en"])
    _tick()

    return root


if __name__ == "__main__":
    build_window().mainloop()
