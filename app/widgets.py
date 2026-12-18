"""通用 UI 组件：卡片、按钮、徽标、输入框、对话框、提示条、图表画布。"""
from __future__ import annotations

import datetime as dt
import sys
import tkinter as tk
from tkinter import ttk
from typing import Callable, Sequence

from .theme import THEME, Theme, status_style, priority_style


# ---------------------------------------------------------------- 基础容器

class Card(tk.Frame):
    """白底细边框卡片。"""

    def __init__(self, master, theme: Theme | None = None, padding: int = 16, **kw):
        self.theme = theme or THEME
        c = self.theme.c
        super().__init__(
            master, bg=c["surface"], highlightbackground=c["border"],
            highlightthickness=1, bd=0, **kw,
        )
        self._pad = padding
        self.inner = tk.Frame(self, bg=c["surface"])
        self.inner.pack(fill="both", expand=True, padx=padding, pady=padding)


class ScrollFrame(tk.Frame):
    """纵向滚动容器，内容放在 .body 中。"""

    def __init__(self, master, theme: Theme | None = None, bg_key: str = "bg", **kw):
        self.theme = theme or THEME
        c = self.theme.c
        super().__init__(master, bg=c[bg_key], **kw)
        self.canvas = tk.Canvas(self, bg=c[bg_key], highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=c[bg_key])
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._on_body)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.canvas.bind("<Enter>", lambda e: self._bind_wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._bind_wheel(False))

    def _on_body(self, _=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)

    def _on_scroll(self, first, last):
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.vsb.pack_forget()
        else:
            self.vsb.pack(side="right", fill="y")
        self.vsb.set(first, last)

    def _bind_wheel(self, on: bool):
        if on:
            self.canvas.bind_all("<MouseWheel>", self._wheel)
        else:
            self.canvas.unbind_all("<MouseWheel>")

    def _wheel(self, event):
        try:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass


# ---------------------------------------------------------------- 按钮

class PillButton(tk.Label):
    """扁平圆润按钮，支持 hover，kind: primary / soft / ghost / danger / success。"""

    def __init__(
        self,
        master,
        text: str,
        command: Callable[[], None] | None = None,
        kind: str = "primary",
        theme: Theme | None = None,
        icon: str = "",
        padx: int = 14,
        pady: int = 7,
        font_size: int = 10,
        bold: bool = True,
    ):
        self.theme = theme or THEME
        self.kind = kind
        self.command = command
        self._icon = icon
        bg, fg, hover_bg, hover_fg = self._colors()
        super().__init__(
            master,
            text=f"{icon}  {text}" if icon else text,
            bg=bg, fg=fg, cursor="hand2",
            font=(self.theme.family, font_size, "bold" if bold else "normal"),
            padx=padx, pady=pady, bd=0,
        )
        self._bg, self._fg = bg, fg
        self._hover_bg, self._hover_fg = hover_bg, hover_fg
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _colors(self):
        c = self.theme.c
        return {
            "primary": (c["primary"], "#FFFFFF", c["primary_hover"], "#FFFFFF"),
            "soft": (c["primary_soft"], c["primary"], c["primary"], "#FFFFFF"),
            "ghost": (c["surface"], c["text"], c["surface_hover"], c["text"]),
            "danger": (c["danger_soft"], c["danger"], c["danger"], "#FFFFFF"),
            "success": (c["success_soft"], c["success"], c["success"], "#FFFFFF"),
            "outline": (c["surface"], c["text_muted"], c["surface_hover"], c["text"]),
        }.get(self.kind, (c["surface_alt"], c["text"], c["border"], c["text"]))

    def _on_enter(self, _=None):
        self.configure(bg=self._hover_bg, fg=self._hover_fg)

    def _on_leave(self, _=None):
        self.configure(bg=self._bg, fg=self._fg)

    def _on_click(self, _=None):
        self.configure(bg=self._hover_bg)

    def _on_release(self, _=None):
        self.configure(bg=self._hover_bg)
        if self.command:
            self.command()

    def set_text(self, text: str, icon: str = "") -> None:
        self.configure(text=f"{icon}  {text}" if icon else text)


class IconButton(tk.Label):
    """方形图标按钮，用于表格行操作。"""

    def __init__(self, master, text: str, command=None, theme: Theme | None = None,
                 kind: str = "ghost", tip: str = ""):
        self.theme = theme or THEME
        c = self.theme.c
        self.command = command
        self._kind = kind
        self._base_bg = c["surface"]
        self._hover_bg = c["primary_soft"] if kind != "danger" else c["danger_soft"]
        self._fg = c["text_muted"] if kind != "danger" else c["danger"]
        super().__init__(
            master, text=text, bg=self._base_bg, fg=self._fg, cursor="hand2",
            font=(self.theme.family, 10), padx=6, pady=3, bd=0,
        )
        self.bind("<Enter>", lambda e: self.configure(bg=self._hover_bg, fg=c["primary"] if kind != "danger" else c["danger"]))
        self.bind("<Leave>", lambda e: self.configure(bg=self._base_bg, fg=self._fg))
        self.bind("<Button-1>", lambda e: self.command() if self.command else None)


# ---------------------------------------------------------------- 徽标 / 进度

class Badge(tk.Label):
    def __init__(self, master, text: str, fg: str, bg: str, theme: Theme | None = None,
                 font_size: int = 9):
        self.theme = theme or THEME
        super().__init__(
            master, text=f" {text} ", bg=bg, fg=fg, bd=0,
            font=(self.theme.family, font_size, "bold"), padx=4, pady=2,
        )


def make_status_badge(master, status: str, theme: Theme | None = None) -> Badge:
    theme = theme or THEME
    fg, bg = status_style(theme, status)
    return Badge(master, status, fg, bg, theme)


def make_priority_badge(master, priority: str, theme: Theme | None = None) -> Badge:
    theme = theme or THEME
    fg, bg = priority_style(theme, priority)
    return Badge(master, f"{priority}优先", fg, bg, theme)


class MiniProgress(tk.Canvas):
    """细进度条。"""

    def __init__(self, master, value: float = 0, width: int = 80, height: int = 6,
                 theme: Theme | None = None):
        self.theme = theme or THEME
        c = self.theme.c
        super().__init__(master, width=width, height=height, bg=c["surface"],
                         highlightthickness=0, bd=0)
        # 不要用 _w / _h：tkinter 内部用 self._w 保存控件路径名
        self._bar_w, self._bar_h = width, height
        self._v = max(0.0, min(100.0, value))
        self._draw()

    def _draw(self):
        c = self.theme.c
        self.delete("all")
        r = self._bar_h / 2
        self.create_oval(0, 0, self._bar_h, self._bar_h, fill=c["surface_alt"], outline="")
        self.create_rectangle(r, 0, self._bar_w - r, self._bar_h,
                              fill=c["surface_alt"], outline="")
        self.create_oval(self._bar_w - self._bar_h, 0, self._bar_w, self._bar_h,
                         fill=c["surface_alt"], outline="")
        w = max(self._bar_h, self._bar_w * self._v / 100.0) if self._v > 0 else 0
        if w > 0:
            color = c["success"] if self._v >= 100 else c["primary"]
            self.create_oval(0, 0, self._bar_h, self._bar_h, fill=color, outline="")
            self.create_rectangle(r, 0, w - r if w > r * 2 else w, self._bar_h,
                                  fill=color, outline="")
            self.create_oval(w - self._bar_h, 0, w, self._bar_h, fill=color, outline="")

    def set(self, value: float):
        self._v = max(0.0, min(100.0, value))
        self._draw()


# ---------------------------------------------------------------- 输入

class PlaceholderEntry(tk.Entry):
    def __init__(self, master, placeholder: str = "", theme: Theme | None = None, **kw):
        self.theme = theme or THEME
        self._c = self.theme.c
        self.placeholder = placeholder
        super().__init__(
            master,
            bg=self._c["surface"], fg=self._c["text"],
            insertbackground=self._c["text"],
            highlightthickness=1, highlightbackground=self._c["border"],
            highlightcolor=self._c["primary"], relief="flat", bd=0,
            font=(self.theme.family, 10),
            **kw,
        )
        self._showing = False
        if placeholder:
            self._show_placeholder()
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _show_placeholder(self):
        self._showing = True
        self.insert(0, self.placeholder)
        self.configure(fg=self._c["text_muted"])

    def _on_focus_in(self, _=None):
        if self._showing:
            self.delete(0, "end")
            self.configure(fg=self._c["text"])
            self._showing = False

    def _on_focus_out(self, _=None):
        if not self.get().strip():
            self.delete(0, "end")
            self._show_placeholder()

    def value(self) -> str:
        return "" if self._showing else self.get().strip()

    def clear(self):
        self.delete(0, "end")
        if self.placeholder:
            self._show_placeholder()


def styled_entry(master, theme: Theme | None = None, width: int = 20, textvariable=None) -> tk.Entry:
    theme = theme or THEME
    c = theme.c
    kw = dict(
        bg=c["surface_alt"], fg=c["text"], insertbackground=c["text"],
        highlightthickness=1, highlightbackground=c["border"],
        highlightcolor=c["primary"], relief="flat", bd=0,
        font=(theme.family, 10), width=width,
    )
    if textvariable is not None:
        kw["textvariable"] = textvariable
    return tk.Entry(master, **kw)


def styled_text(master, theme: Theme | None = None, height: int = 3) -> tk.Text:
    theme = theme or THEME
    c = theme.c
    return tk.Text(
        master, height=height, bg=c["surface"], fg=c["text"],
        insertbackground=c["text"], highlightthickness=1,
        highlightbackground=c["border"], highlightcolor=c["primary"],
        relief="flat", bd=0, font=(theme.family, 10), wrap="word",
        padx=8, pady=6,
    )


# ---------------------------------------------------------------- 浮层

class _Popup(tk.Toplevel):
    """贴住锚点控件显示的无边框浮层。

    做法与主程序其余自绘窗口一致：overrideredirect + 手动定位。
    浮层的 owner 是锚点所在的顶层窗口，因此对话框 grab_set 之后
    浮层仍在 grab 子树内，鼠标点击照常送达。
    """

    def __init__(self, anchor: tk.Widget, theme: Theme, keep: tk.Widget | None = None,
                 on_close: Callable[[], None] | None = None):
        self.anchor = anchor
        self.keep = keep or anchor      # 点在这块区域内不关闭（含输入框与箭头）
        self.on_close = on_close
        self.theme = theme
        self.c = theme.c
        self._owner = anchor.winfo_toplevel()
        super().__init__(self._owner)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=self.c["border"])
        self._mouse_inside = False
        self._closed = False
        self._focus_id = None
        self._owner_click_id = None
        try:
            self.transient(self._owner)
        except tk.TclError:
            pass
        self.bind("<Enter>", lambda e: self._set_inside(True))
        self.bind("<Leave>", lambda e: self._set_inside(False))

    # -- 显示 / 关闭 ------------------------------------------------
    @staticmethod
    def _work_area() -> tuple[int, int, int, int]:
        """桌面可用区域（已扣掉任务栏），避免浮层被任务栏截掉。"""
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                rect = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(
                        0x0030, 0, ctypes.byref(rect), 0):      # SPI_GETWORKAREA
                    return rect.left, rect.top, rect.right, rect.bottom
            except Exception:
                pass
        return 0, 0, 1920, 1080

    def show(self, width: int | None = None, height: int | None = None) -> None:
        self.update_idletasks()
        w = width or self.winfo_reqwidth()
        h = height or self.winfo_reqheight()
        a = self.anchor
        x = a.winfo_rootx()
        y = a.winfo_rooty() + a.winfo_height() + 2
        wx1, wy1, wx2, wy2 = self._work_area()
        if x + w > wx2 - 8:
            x = max(wx1 + 8, wx2 - w - 8)
        if y + h > wy2 - 8:                     # 下方放不下就翻到锚点上方
            y = max(wy1 + 8, a.winfo_rooty() - h - 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.deiconify()
        self.lift()
        self._bind_owner_native()
        try:
            self.attributes("-topmost", True)
            self.after(160, self._drop_topmost)
        except tk.TclError:
            pass
        # 点窗口里别的地方就收起（浮层自成顶层窗口，点自己不会触发这里）
        try:
            self._owner_click_id = self._owner.bind("<Button-1>", self._on_owner_click, add="+")
        except tk.TclError:
            self._owner_click_id = None
        try:
            self._focus_id = a.bind("<FocusOut>", self._on_anchor_out, add="+")
        except tk.TclError:
            self._focus_id = None

    def _bind_owner_native(self) -> None:
        """让浮层成为对话框的 owned window。

        Tk 的 wm transient 对 overrideredirect 窗口不生效，浮层因此没有真正的
        owner：对话框被「提升到最前」时会把浮层压到下面，用户点到的其实是对话框。
        这里直接设 GWLP_HWNDPARENT，之后浮层始终显示在 owner 之上。
        """
        if sys.platform != "win32":
            return
        try:
            import ctypes
            u = ctypes.windll.user32
            setter = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
            setter.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            setter.restype = ctypes.c_void_p
            setter(int(self.wm_frame(), 16), -8, int(self._owner.wm_frame(), 16))
        except Exception:
            pass

    def _drop_topmost(self) -> None:
        try:
            if self.winfo_exists():
                self.attributes("-topmost", False)
        except tk.TclError:
            pass
        # 取消置顶后再补一次原生提升：owner 窗口若随后被激活，浮层容易被压到下面
        try:
            self.after(60, self._raise_native)
        except tk.TclError:
            pass

    def _raise_native(self) -> None:
        if self._closed or not self.winfo_exists() or sys.platform != "win32":
            return
        try:
            import ctypes
            ctypes.windll.user32.SetWindowPos(
                int(self.wm_frame(), 16), 0, 0, 0, 0, 0,
                0x0001 | 0x0002 | 0x0010)       # NOSIZE | NOMOVE | NOACTIVATE
        except Exception:
            pass

    def _set_inside(self, flag: bool) -> None:
        self._mouse_inside = flag

    @staticmethod
    def _hit(widget: tk.Widget, px: int, py: int) -> bool:
        try:
            x, y = widget.winfo_rootx(), widget.winfo_rooty()
            return (x <= px < x + widget.winfo_width()
                    and y <= py < y + widget.winfo_height())
        except tk.TclError:
            return False

    def _on_owner_click(self, event) -> None:
        if self._closed or not self.winfo_exists():
            return
        if self._hit(self.keep, event.x_root, event.y_root):
            return                          # 点回输入框本身，不关
        self.close()

    def _on_anchor_out(self, _e=None) -> None:
        # 焦点转给别的输入框时收起；转给浮层自己则保持
        self.after(220, self._close_if_idle)

    def _close_if_idle(self) -> None:
        if self._closed or not self.winfo_exists():
            return
        try:
            focused = self.focus_get()
        except (tk.TclError, KeyError):
            focused = None
        if focused is None:
            return                          # 焦点不明（可能已切到别的程序），交给点击关闭
        name = str(focused)
        if name.startswith(str(self)) or name.startswith(str(self.keep)):
            return
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._focus_id:
            try:
                self.anchor.unbind("<FocusOut>", self._focus_id)
            except Exception:
                pass
            self._focus_id = None
        if self._owner_click_id:
            try:
                self._owner.unbind("<Button-1>", self._owner_click_id)
            except Exception:
                pass
            self._owner_click_id = None
        try:
            self.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass


# ---------------------------------------------------------------- 输入建议

class _SuggestPopup(_Popup):
    """历史候选列表。"""

    def __init__(self, anchor: tk.Widget, theme: Theme, items: Sequence[str],
                 on_pick: Callable[[str], None], keep: tk.Widget | None = None,
                 limit: int = 8, on_close: Callable[[], None] | None = None):
        super().__init__(anchor, theme, keep, on_close)
        c = self.c
        rows = max(1, min(len(items), limit))
        inner = tk.Frame(self, bg=c["surface"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.listbox = tk.Listbox(
            inner, bg=c["surface"], fg=c["text"],
            selectbackground=c["primary"], selectforeground="#FFFFFF",
            relief="flat", bd=0, highlightthickness=0,
            font=(theme.family, 10), activestyle="none",
            exportselection=False, height=rows,
        )
        self.listbox.pack(fill="both", expand=True, padx=3, pady=3)
        for text in items:
            self.listbox.insert("end", text)
        self.listbox.selection_set(0)
        self.listbox.activate(0)
        self.items = list(items)
        self.on_pick = on_pick
        self.listbox.bind("<ButtonRelease-1>", self._click)
        self.listbox.bind("<Motion>", self._hover)
        self.listbox.bind("<Enter>", lambda e: self._set_inside(True))
        self.listbox.bind("<Leave>", lambda e: self._set_inside(False))

    def _click(self, event):
        idx = self.listbox.nearest(event.y)
        if 0 <= idx < len(self.items):
            self.on_pick(self.items[idx])
        self.close()

    def _hover(self, event):
        idx = self.listbox.nearest(event.y)
        if 0 <= idx < len(self.items):
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(idx)
            self.listbox.activate(idx)

    def move(self, delta: int) -> None:
        if not self.items:
            return
        sel = self.listbox.curselection()
        idx = (sel[0] if sel else 0) + delta
        idx = max(0, min(len(self.items) - 1, idx))
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self.listbox.activate(idx)
        self.listbox.see(idx)

    def current(self) -> str:
        sel = self.listbox.curselection()
        if sel and 0 <= sel[0] < len(self.items):
            return self.items[sel[0]]
        return ""

    def size_hint(self) -> tuple[int, int]:
        self.update_idletasks()
        return self.winfo_reqwidth(), self.winfo_reqheight()


class SuggestEntry(tk.Frame):
    """带历史建议的输入框：可自由输入，也可点 ▾ 或用 ↑↓ 从历史里挑。"""

    def __init__(self, master, textvariable: tk.StringVar, theme: Theme | None = None,
                 source: Callable[[], Sequence[str]] | None = None,
                 limit: int = 8, on_commit: Callable[[str], None] | None = None):
        theme = theme or THEME
        c = theme.c
        super().__init__(master, bg=c["surface_alt"], highlightthickness=1,
                         highlightbackground=c["border"], highlightcolor=c["border"],
                         bd=0)
        self.theme = theme
        self.c = c
        self.var = textvariable
        self.source = source or (lambda: [])
        self.limit = limit
        self.on_commit = on_commit
        self._popup: _SuggestPopup | None = None

        self.entry = tk.Entry(
            self, textvariable=textvariable, bg=c["surface_alt"], fg=c["text"],
            insertbackground=c["text"], relief="flat", bd=0, highlightthickness=0,
            font=(theme.family, 10),
        )
        self.entry.grid(row=0, column=0, sticky="ew", ipady=5, padx=(6, 2))
        self.grid_columnconfigure(0, weight=1)

        self.arrow = tk.Label(self, text="▾", bg=c["surface_alt"], fg=c["text_muted"],
                              font=(theme.family, 9), cursor="hand2", padx=6)
        self.arrow.grid(row=0, column=1, sticky="ns")

        self.arrow.bind("<Button-1>", lambda e: self.toggle())
        self.arrow.bind("<Enter>", lambda e: self.arrow.configure(fg=c["primary"]))
        self.arrow.bind("<Leave>", lambda e: self.arrow.configure(fg=c["text_muted"]))
        self.entry.bind("<FocusIn>", lambda e: self._highlight(True))
        self.entry.bind("<FocusOut>", lambda e: self._highlight(False))
        self.entry.bind("<KeyRelease>", self._on_key)
        self.entry.bind("<Down>", lambda e: self._nav(1))
        self.entry.bind("<Up>", lambda e: self._nav(-1))
        self.entry.bind("<Return>", self._accept)
        self.entry.bind("<Escape>", lambda e: self._close_popup())

    # -- 外观 -------------------------------------------------------
    def _highlight(self, on: bool) -> None:
        self.configure(highlightbackground=self.c["primary"] if on else self.c["border"])

    # -- 候选 -------------------------------------------------------
    def candidates(self, keyword: str = "") -> list[str]:
        try:
            raw = list(self.source() or [])
        except Exception:
            raw = []
        seen: set[str] = set()
        items: list[str] = []
        kw = keyword.strip().lower()
        for item in raw:
            text = str(item).strip()
            if not text or text in seen:
                continue
            if kw and kw not in text.lower():
                continue
            if kw and text == keyword.strip():
                continue
            seen.add(text)
            items.append(text)
        return items

    # -- 交互 -------------------------------------------------------
    def toggle(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._close_popup()
            return
        self.entry.focus_set()
        self._open_popup(self.candidates("")[: self.limit * 3])

    def _open_popup(self, items: Sequence[str]) -> None:
        if not items:
            self._close_popup()
            return
        self._close_popup()
        popup = _SuggestPopup(self.entry, self.theme, items, self._pick,
                              keep=self, limit=self.limit,
                              on_close=lambda: setattr(self, "_popup", None))
        self._popup = popup
        w, h = popup.size_hint()
        popup.show(width=max(self.winfo_width(), 180), height=h)

    def _close_popup(self) -> None:
        if self._popup is not None:
            try:
                self._popup.close()
            except Exception:
                pass
            self._popup = None

    def _pick(self, text: str) -> None:
        self.var.set(text)
        self.entry.icursor("end")
        self.entry.focus_set()
        if self.on_commit:
            self.on_commit(text)

    def _on_key(self, event):
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab",
                            "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return
        items = self.candidates(self.var.get())[: self.limit]
        if items:
            self._open_popup(items)
        else:
            self._close_popup()

    def _nav(self, delta: int):
        if self._popup is None or not self._popup.winfo_exists():
            self._open_popup(self.candidates(self.var.get())[: self.limit])
            return "break"
        self._popup.move(delta)
        return "break"

    def _accept(self, _e=None):
        if self._popup is not None and self._popup.winfo_exists():
            text = self._popup.current()
            if text:
                self._pick(text)
                return "break"
        return None


# ---------------------------------------------------------------- 日期选择

class _CalendarPopup(_Popup):
    """月历浮层，点格子即选中。"""

    WEEKDAYS = "一二三四五六日"

    def __init__(self, anchor: tk.Widget, theme: Theme, initial: dt.date | None,
                 allow_empty: bool, on_pick: Callable[[dt.date | None], None],
                 keep: tk.Widget | None = None,
                 on_close: Callable[[], None] | None = None):
        super().__init__(anchor, theme, keep, on_close)
        c = self.c
        self.on_pick = on_pick
        self.allow_empty = allow_empty
        self.sel = initial
        base = initial or dt.date.today()
        self.view = dt.date(base.year, base.month, 1)

        wrap = tk.Frame(self, bg=c["surface"])
        wrap.pack(padx=1, pady=1)

        head = tk.Frame(wrap, bg=c["surface"])
        head.pack(fill="x", padx=8, pady=(8, 2))
        self._nav_btn(head, "‹", -1).pack(side="left")
        self._nav_btn(head, "›", 1).pack(side="right")
        self.title_lbl = tk.Label(head, text="", bg=c["surface"], fg=c["text"],
                                  font=(theme.family, 11, "bold"))
        self.title_lbl.pack(side="left", expand=True)

        gframe = tk.Frame(wrap, bg=c["surface"])
        gframe.pack(padx=8, pady=(0, 2))
        for i, wd in enumerate(self.WEEKDAYS):
            tk.Label(gframe, text=wd, bg=c["surface"], fg=c["text_muted"],
                     font=(theme.family, 9), width=3
                     ).grid(row=0, column=i, pady=(0, 3))

        self.cells: list[tk.Label] = []
        for row in range(6):
            for col in range(7):
                cell = tk.Label(gframe, text="", width=3, pady=3, bg=c["surface"],
                                fg=c["text"], font=(theme.family, 10), cursor="hand2")
                cell.grid(row=row + 1, column=col, padx=1, pady=1)
                cell._state = "normal"          # type: ignore[attr-defined]
                cell._date = None               # type: ignore[attr-defined]
                cell.bind("<Button-1>", lambda e, cc=cell: self._pick(cc))
                cell.bind("<Enter>", lambda e, cc=cell: self._hover(cc, True))
                cell.bind("<Leave>", lambda e, cc=cell: self._hover(cc, False))
                self.cells.append(cell)

        foot = tk.Frame(wrap, bg=c["surface"])
        foot.pack(fill="x", padx=10, pady=(2, 8))
        self._link(foot, "今天", self._pick_today).pack(side="left")
        if allow_empty:
            self._link(foot, "清空", self._pick_empty).pack(side="left", padx=(10, 0))
        tk.Label(foot, text="单击即可选择", bg=c["surface"], fg=c["text_muted"],
                 font=(theme.family, 8)).pack(side="right")

        self._render()

    # -- 构件 -------------------------------------------------------
    def _nav_btn(self, parent, text: str, delta: int) -> tk.Label:
        c = self.c
        lbl = tk.Label(parent, text=text, bg=c["surface"], fg=c["text_muted"],
                       font=(self.theme.family, 13), cursor="hand2", padx=8)
        lbl.bind("<Button-1>", lambda e: self._shift(delta))
        lbl.bind("<Enter>", lambda e: lbl.configure(fg=c["primary"]))
        lbl.bind("<Leave>", lambda e: lbl.configure(fg=c["text_muted"]))
        return lbl

    def _link(self, parent, text: str, command) -> tk.Label:
        c = self.c
        lbl = tk.Label(parent, text=text, bg=c["surface"], fg=c["primary"],
                       font=(self.theme.family, 9), cursor="hand2")
        lbl.bind("<Button-1>", lambda e: command())
        lbl.bind("<Enter>", lambda e: lbl.configure(fg=c["primary_hover"]))
        lbl.bind("<Leave>", lambda e: lbl.configure(fg=c["primary"]))
        return lbl

    # -- 渲染 -------------------------------------------------------
    def _shift(self, delta: int) -> None:
        year, month = self.view.year, self.view.month + delta
        if month < 1:
            year, month = year - 1, 12
        elif month > 12:
            year, month = year + 1, 1
        self.view = dt.date(year, month, 1)
        self._render()

    def _render(self) -> None:
        c = self.c
        year, month = self.view.year, self.view.month
        self.title_lbl.configure(text=f"{year} 年 {month} 月")
        first = dt.date(year, month, 1)
        start = first - dt.timedelta(days=first.weekday())   # 周一为一周起始
        today = dt.date.today()
        for i, cell in enumerate(self.cells):
            day = start + dt.timedelta(days=i)
            cell._date = day
            cell.configure(text=str(day.day))
            if self.sel == day:
                cell._state = "sel"
                cell.configure(bg=c["primary"], fg="#FFFFFF")
            elif day.month != month:
                cell._state = "out"
                cell.configure(bg=c["surface"], fg=c["border_strong"])
            elif day == today:
                cell._state = "today"
                cell.configure(bg=c["primary_soft"], fg=c["primary"])
            else:
                cell._state = "normal"
                cell.configure(bg=c["surface"], fg=c["text"])

    def _hover(self, cell: tk.Label, on: bool) -> None:
        if getattr(cell, "_state", "") == "sel":
            return
        if on:
            cell.configure(bg=self.c["surface_hover"])
        else:
            base = self.c["primary_soft"] if cell._state == "today" else self.c["surface"]
            cell.configure(bg=base)

    # -- 选择 -------------------------------------------------------
    def _pick(self, cell: tk.Label) -> None:
        day = getattr(cell, "_date", None)
        if day is not None:
            self.on_pick(day)
        self.close()

    def _pick_today(self) -> None:
        self.on_pick(dt.date.today())
        self.close()

    def _pick_empty(self) -> None:
        self.on_pick(None)
        self.close()


class DateField(tk.Frame):
    """日期输入：可手动键入，也可点右侧日历按钮用鼠标选。"""

    def __init__(self, master, textvariable: tk.StringVar, theme: Theme | None = None,
                 allow_empty: bool = True, on_change: Callable[[], None] | None = None):
        theme = theme or THEME
        c = theme.c
        super().__init__(master, bg=c["surface_alt"], highlightthickness=1,
                         highlightbackground=c["border"], highlightcolor=c["border"],
                         bd=0)
        self.theme = theme
        self.c = c
        self.var = textvariable
        self.allow_empty = allow_empty
        self.on_change = on_change
        self._popup: _CalendarPopup | None = None

        self.entry = tk.Entry(
            self, textvariable=textvariable, bg=c["surface_alt"], fg=c["text"],
            insertbackground=c["text"], relief="flat", bd=0, highlightthickness=0,
            font=(theme.family, 10),
        )
        self.entry.grid(row=0, column=0, sticky="ew", ipady=5, padx=(6, 2))
        self.grid_columnconfigure(0, weight=1)

        holder = tk.Frame(self, bg=c["surface_alt"])
        holder.grid(row=0, column=1, padx=(0, 6))
        self.icon = tk.Canvas(holder, width=17, height=17, bg=c["surface_alt"],
                              highlightthickness=0, bd=0, cursor="hand2")
        self.icon.pack()
        self._draw_icon()

        self.icon.bind("<Button-1>", lambda e: self.open_calendar())
        self.icon.bind("<Enter>", lambda e: self._icon_hover(True))
        self.icon.bind("<Leave>", lambda e: self._icon_hover(False))
        self.entry.bind("<FocusIn>", lambda e: self._highlight(True))
        self.entry.bind("<FocusOut>", lambda e: self._highlight(False))

    # -- 外观 -------------------------------------------------------
    def _highlight(self, on: bool) -> None:
        self.configure(highlightbackground=self.c["primary"] if on else self.c["border"])

    def _icon_hover(self, on: bool) -> None:
        self.icon.configure(bg=self.c["primary_soft"] if on else self.c["surface_alt"])
        self._draw_icon()

    def _draw_icon(self) -> None:
        c = self.c
        self.icon.delete("all")
        color = c["primary"]
        x0, y0, x1, y1 = 2.0, 3.0, 15.0, 15.0
        self.icon.create_rectangle(x0, y0, x1, y1, outline=color, width=1.4)
        self.icon.create_line(x0, y0 + 5, x1, y0 + 5, fill=color, width=1.4)
        self.icon.create_line(x0 + 4, y0 - 1, x0 + 4, y0 + 2, fill=color, width=2)
        self.icon.create_line(x1 - 4, y0 - 1, x1 - 4, y0 + 2, fill=color, width=2)
        for dy in (8.0, 11.5):
            for dx in (5.0, 8.5, 12.0):
                self.icon.create_rectangle(dx, dy, dx + 2, dy + 2,
                                           outline="", fill=color)

    # -- 交互 -------------------------------------------------------
    def open_calendar(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._close_calendar()
            return
        try:
            initial = dt.date.fromisoformat(self.var.get().strip())
        except ValueError:
            initial = None
        self._popup = _CalendarPopup(self.entry, self.theme, initial,
                                     self.allow_empty, self._apply, keep=self,
                                     on_close=lambda: setattr(self, "_popup", None))
        self._popup.show()

    def _close_calendar(self) -> None:
        if self._popup is not None:
            try:
                self._popup.close()
            except Exception:
                pass
            self._popup = None

    def _apply(self, value: dt.date | None) -> None:
        self.var.set(value.isoformat() if value else "")
        self.entry.icursor("end")
        self.entry.focus_set()
        if self.on_change:
            self.on_change()


# ---------------------------------------------------------------- 对话框

class BaseDialog(tk.Toplevel):
    """无边框自定义对话框，带标题栏与关闭按钮，居中于父窗口。"""

    def __init__(self, parent, title: str, width: int = 620, height: int | None = 560,
                 theme: Theme | None = None, resizable: bool = False):
        self.theme = theme or THEME
        c = self.theme.c
        self.parent = parent
        super().__init__(parent)
        self.title(title)
        self.configure(bg=c["surface"])
        self.overrideredirect(True)
        self.resizable(resizable, resizable)
        self.result = None
        self._drag = (0, 0)
        # 注意：不要使用 self._w，tkinter.Toplevel 内部用它保存窗口路径名
        self._dlg_w = width
        self._dlg_h = height or 400
        self._auto_h = height is None
        self._x, self._y = self._center_pos(self._dlg_w, self._dlg_h)
        self.geometry(f"{self._dlg_w}x{self._dlg_h}+{self._x}+{self._y}")

        # 外边框
        self.outer = tk.Frame(self, bg=c["border"], bd=0)
        self.outer.pack(fill="both", expand=True)
        self.outer.grid_columnconfigure(0, weight=1)
        self.outer.grid_rowconfigure(2, weight=1)

        # 标题栏
        self.bar = tk.Frame(self.outer, bg=c["surface"], height=46)
        self.bar.grid(row=0, column=0, sticky="ew")
        self.bar.grid_propagate(False)
        self.title_lbl = tk.Label(
            self.bar, text=title, bg=c["surface"], fg=c["text"],
            font=(self.theme.family, 12, "bold"), anchor="w",
        )
        self.title_lbl.pack(side="left", padx=18)
        self.close_btn = tk.Label(
            self.bar, text="✕", bg=c["surface"], fg=c["text_muted"],
            font=(self.theme.family, 11), cursor="hand2", padx=14, pady=4,
        )
        self.close_btn.pack(side="right", padx=8)
        self.close_btn.bind("<Button-1>", lambda e: self.cancel())
        self.close_btn.bind("<Enter>", lambda e: self.close_btn.configure(bg=c["danger"], fg="#FFFFFF"))
        self.close_btn.bind("<Leave>", lambda e: self.close_btn.configure(bg=c["surface"], fg=c["text_muted"]))

        tk.Frame(self.outer, bg=c["border"], height=1).grid(row=1, column=0, sticky="ew")

        # 内容区
        self.body = tk.Frame(self.outer, bg=c["surface"])
        self.body.grid(row=2, column=0, sticky="nsew")

        # 底部按钮区（先占位，按钮在 add_footer_buttons 中添加）
        self.footer_sep = tk.Frame(self.outer, bg=c["border"], height=1)
        self.footer_sep.grid(row=3, column=0, sticky="ew")
        self.footer = tk.Frame(self.outer, bg=c["surface"], height=64)
        self.footer.grid(row=4, column=0, sticky="ew")
        self.footer.grid_propagate(False)

        # 拖动
        for w_ in (self.bar, self.title_lbl):
            w_.bind("<Button-1>", self._start_drag)
            w_.bind("<B1-Motion>", self._do_drag)

        self.bind("<Escape>", lambda e: self.cancel())
        self.bind("<Return>", self._on_return)
        # 父窗口不可见时（如启动阶段主窗口尚未显示）不要建立 transient 关系，
        # 否则无边框窗口会被系统隐藏，用户只看到一个空白的主窗口。
        try:
            if parent is not None and parent.winfo_viewable():
                self.transient(parent)
        except tk.TclError:
            pass
        try:
            self.grab_set()
        except tk.TclError:
            pass

        # Windows 在 owner 最小化时会把无边框附属窗口一起隐藏，还原后不会自动恢复，
        # 结果是「对话框看不见、但它仍持有 grab，主窗口点不动」。
        # 这里监听父窗口的还原 / 重新获得焦点，把自己重新显示出来。
        self._wake_fail = 0
        self._lift_job = None
        self._cover_job = None
        self._watch_ids: list[tuple[object, str, str]] = []
        for seq in ("<Map>", "<FocusIn>"):
            try:
                fid = parent.bind(seq, self._on_parent_wake, add="+")
                if fid:
                    self._watch_ids.append((parent, seq, fid))
            except Exception:
                pass

    def _native_visible(self) -> bool:
        """Win32 层面的可见性（Tk 的 viewable 对无边框窗口会失真）。"""
        if sys.platform != "win32":
            try:
                return bool(self.winfo_viewable())
            except tk.TclError:
                return False
        try:
            import ctypes
            return bool(ctypes.windll.user32.IsWindowVisible(self._hwnd()))
        except Exception:
            try:
                return bool(self.winfo_viewable())
            except tk.TclError:
                return False

    def _hwnd(self) -> int:
        return int(self.wm_frame(), 16)

    def _force_show_native(self) -> None:
        """Tk 的 deiconify 不会给 overrideredirect 窗口发 ShowWindow，这里补上。"""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = self._hwnd()
            SW_SHOW, SWP_NOSIZE, SWP_NOMOVE = 5, 0x0001, 0x0002
            HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
            u.ShowWindow(hwnd, SW_SHOW)
            # 先置顶再取消置顶，可把窗口稳定提到同层最前
            u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE)
            u.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE)
        except Exception:
            pass

    def _do_lift(self, again: bool = True) -> None:
        self._lift_job = None
        try:
            if not self.winfo_exists():
                return
            self.lift()
            if sys.platform == "win32":
                import ctypes
                u = ctypes.windll.user32
                SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
                HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
                hwnd = self._hwnd()
                # 只调 HWND_TOP 会被主窗口随后的激活动作盖回去；
                # 先置顶再取消置顶，才能稳定停在同层最前
                u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                               SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
                u.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                               SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            if again:
                # Windows 激活主窗口的流程可能晚于我们这一步，延迟再提一次
                self._lift_job = self.after(280, lambda: self._do_lift(False))
        except Exception:
            pass

    # ---------------------------------------------------------- 层级看门狗
    def _start_cover_watch(self) -> None:
        """对话框存活期间持续检查：主窗口在前台却把自己盖住时立刻提上来。

        Windows 在「切到别的程序再切回来」时会把最大化主窗口重新激活到最前，
        无边框的附属对话框不会自动跟随，表现就是「对话框不见了、主窗口点不动」。
        """
        if sys.platform != "win32":
            return
        self._cover_job = None
        self._cover_watch()

    def _cover_watch(self) -> None:
        self._cover_job = None
        try:
            if not self.winfo_exists():
                return
            if not self._lift_job and self._covered_by_parent():
                self._do_lift()
        except tk.TclError:
            pass
        try:
            self._cover_job = self.after(500, self._cover_watch)
        except tk.TclError:
            pass

    def _covered_by_parent(self) -> bool:
        """对话框中心点是否落在主窗口上（= 被主窗口盖住）。"""
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            parent_hwnd = int(self.parent.winfo_toplevel().wm_frame(), 16)
            if not parent_hwnd:
                return False
            pt = wintypes.POINT()
            pt.x = self.winfo_rootx() + self.winfo_width() // 2
            pt.y = self.winfo_rooty() + self.winfo_height() // 2
            hit = u.WindowFromPoint(pt)
            if not hit:
                return False
            root_hit = u.GetAncestor(hit, 2) or hit       # GA_ROOT
            return int(root_hit) == parent_hwnd
        except Exception:
            return False


    def _on_parent_wake(self, _=None) -> None:
        """父窗口回到前台时，确保对话框仍然可见并位于主窗口之上。"""
        try:
            if not self.winfo_exists():
                return
            if not self._native_visible():
                self.deiconify()
                self.update_idletasks()
                self._force_show_native()
            if self._native_visible():
                self._wake_fail = 0
                # 父窗口每次聚焦都会触发，合并成一次提升，避免频繁置前
                if not self._lift_job:
                    self._lift_job = self.after(50, self._do_lift)
            else:
                # 连续多次都救不回来，就关掉自己释放 grab，避免主窗口被永久锁死
                self._wake_fail += 1
                if self._wake_fail >= 3:
                    self.cancel()
        except tk.TclError:
            pass

    def destroy(self):
        for widget, seq, fid in getattr(self, "_watch_ids", []):
            try:
                widget.unbind(seq, fid)
            except Exception:
                pass
        self._watch_ids = []
        for attr in ("_lift_job", "_cover_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)
        super().destroy()

    def _center_pos(self, w: int, h: int) -> tuple[int, int]:
        try:
            px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
            pw, ph = self.parent.winfo_width(), self.parent.winfo_height()
            if pw < 100:
                raise ValueError
        except Exception:
            pw, ph = self.winfo_screenwidth(), self.winfo_screenheight()
            px, py = 0, 0
        x = px + (pw - w) // 2
        y = py + max(16, (ph - h) // 2)
        return max(0, x), max(0, y)

    def _fit_height(self) -> None:
        """根据内容自动调整高度（仅当构造时未指定高度）。"""
        if not self._auto_h:
            return
        self.update_idletasks()
        need = self.outer.winfo_reqheight() + 4
        max_h = self.winfo_screenheight() - 90
        h = max(200, min(need, max_h))
        x, y = self._center_pos(self._dlg_w, h)
        self.geometry(f"{self._dlg_w}x{h}+{x}+{y}")

    def _on_return(self, _=None):
        pass

    def _start_drag(self, event):
        self._drag = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _do_drag(self, event):
        self.geometry(f"+{event.x_root - self._drag[0]}+{event.y_root - self._drag[1]}")

    def add_footer_buttons(self, ok_text="保存", cancel_text="取消", on_ok=None):
        btn_ok = PillButton(self.footer, ok_text, on_ok or self.ok, kind="primary")
        btn_ok.pack(side="right", padx=(8, 18), pady=12)
        if cancel_text:
            btn_cancel = PillButton(self.footer, cancel_text, self.cancel, kind="ghost")
            btn_cancel.pack(side="right", pady=12)
        return btn_ok

    def ok(self):
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()

    def show(self):
        self._fit_height()
        self._bring_to_front()
        self._start_cover_watch()
        self.wait_window()
        return self.result

    def _bring_to_front(self) -> None:
        """无边框窗口的 z 序在 Windows 上不可靠，显式提到最前。"""
        try:
            if not self.winfo_exists():
                return
            self.deiconify()
            self.attributes("-topmost", True)
            self.lift()
            self.focus_force()
            self.after(260, self._drop_topmost)
        except tk.TclError:
            pass

    def _drop_topmost(self) -> None:
        try:
            if self.winfo_exists():
                self.attributes("-topmost", False)
        except tk.TclError:
            pass


class ConfirmDialog(BaseDialog):
    def __init__(self, parent, title: str, message: str, theme: Theme | None = None,
                 ok_text: str = "确定", danger: bool = False):
        theme = theme or THEME
        super().__init__(parent, title, width=430, height=None, theme=theme)
        c = theme.c
        wrap = tk.Frame(self.body, bg=c["surface"])
        wrap.pack(fill="both", expand=True, padx=22, pady=18)
        tk.Label(
            wrap, text=message, bg=c["surface"], fg=c["text"],
            font=(theme.family, 10), wraplength=370, justify="left",
        ).pack(anchor="w")
        self.add_footer_buttons(ok_text=ok_text, cancel_text="取消", on_ok=self._confirm)
        self._danger = danger

    def _confirm(self):
        self.result = True
        self.destroy()


def confirm(parent, title: str, message: str, theme: Theme | None = None,
            ok_text: str = "确定", danger: bool = False) -> bool:
    return bool(ConfirmDialog(parent, title, message, theme, ok_text, danger).show())


class PromptDialog(BaseDialog):
    """单值输入框（用于重置密码、修改比例等）。"""

    def __init__(self, parent, title: str, label: str, default: str = "",
                 theme: Theme | None = None, validate: Callable[[str], str] | None = None):
        theme = theme or THEME
        super().__init__(parent, title, width=440, height=None, theme=theme)
        c = theme.c
        self._validate = validate
        box = tk.Frame(self.body, bg=c["surface"])
        box.pack(fill="both", expand=True, padx=22, pady=16)
        tk.Label(box, text=label, bg=c["surface"], fg=c["text_muted"],
                 font=(theme.family, 10), anchor="w").pack(fill="x", pady=(0, 8))
        self.var = tk.StringVar(value=default)
        self.entry = tk.Entry(
            box, textvariable=self.var, bg=c["surface"], fg=c["text"],
            insertbackground=c["text"], highlightthickness=1,
            highlightbackground=c["border"], highlightcolor=c["primary"],
            relief="flat", bd=0, font=(theme.family, 11),
        )
        self.entry.pack(fill="x", ipady=7, pady=2)
        self.error = tk.Label(box, text="", bg=c["surface"], fg=c["danger"],
                              font=(theme.family, 9), anchor="w")
        self.error.pack(fill="x", pady=(6, 0))
        self.add_footer_buttons(ok_text="确定", on_ok=self._ok)
        self.entry.focus_set()
        self.after(60, lambda: self.entry.selection_range(0, "end"))

    def _ok(self):
        value = self.var.get().strip()
        if self._validate:
            err = self._validate(value)
            if err:
                self.error.configure(text=err)
                return
        self.result = value
        self.destroy()


class MessageDialog(BaseDialog):
    def __init__(self, parent, title: str, message: str, theme: Theme | None = None,
                 ok_text: str = "知道了", kind: str = "info"):
        theme = theme or THEME
        super().__init__(parent, title, width=440, height=None, theme=theme)
        c = theme.c
        color = {"info": c["info"], "error": c["danger"], "success": c["success"]}.get(kind, c["info"])
        icon = {"info": "ℹ", "error": "!", "success": "✓"}.get(kind, "ℹ")
        box = tk.Frame(self.body, bg=c["surface"])
        box.pack(fill="both", expand=True, padx=22, pady=16)
        head = tk.Frame(box, bg=c["surface"])
        head.pack(fill="x", anchor="w")
        tk.Label(head, text=icon, bg=c["surface"], fg=color,
                 font=(theme.family, 15, "bold")).pack(side="left", padx=(0, 8))
        tk.Label(head, text=message, bg=c["surface"], fg=c["text"],
                 font=(theme.family, 10), wraplength=350, justify="left").pack(side="left")
        self.add_footer_buttons(ok_text=ok_text, cancel_text=None, on_ok=self.ok)


def alert(parent, message: str, title: str = "提示", theme: Theme | None = None, kind: str = "info"):
    MessageDialog(parent, title, message, theme, kind=kind).show()


# ---------------------------------------------------------------- Toast

class Toast:
    """窗口右下角浮动提示，2.4 秒后自动淡出。"""

    _current: "Toast | None" = None

    def __init__(self, root, message: str, kind: str = "success", theme: Theme | None = None,
                 duration: int = 2400):
        theme = theme or THEME
        c = theme.c
        if Toast._current:
            try:
                Toast._current.destroy()
            except Exception:
                pass
        color = {"success": c["success"], "error": c["danger"],
                 "info": c["info"], "warning": c["warning"]}.get(kind, c["primary"])
        icon = {"success": "✓", "error": "✕", "info": "ℹ", "warning": "!"}.get(kind, "✓")
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        frame = tk.Frame(self.top, bg=c["text"], bd=0)
        frame.pack()
        tk.Frame(frame, bg=color, width=4).pack(side="left", fill="y")
        tk.Label(frame, text=f" {icon}  {message} ", bg=c["text"], fg=c["surface"],
                 font=(theme.family, 10), padx=12, pady=10).pack(side="left")
        self.top.update_idletasks()
        w, h = self.top.winfo_width(), self.top.winfo_height()
        try:
            rx, ry = root.winfo_rootx(), root.winfo_rooty()
            rw, rh = root.winfo_width(), root.winfo_height()
        except Exception:
            rx, ry, rw, rh = 0, 0, self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        self.top.geometry(f"+{rx + rw - w - 28}+{ry + rh - h - 28}")
        try:
            self.top.attributes("-alpha", 0.97)
        except Exception:
            pass
        Toast._current = self
        self.top.after(duration, self.destroy)

    def destroy(self):
        try:
            self.top.destroy()
        except Exception:
            pass
        if Toast._current is self:
            Toast._current = None


def toast(root, message: str, kind: str = "success", theme: Theme | None = None):
    try:
        Toast(root, message, kind, theme)
    except Exception:
        pass


# ---------------------------------------------------------------- 图表

class LineChart(tk.Canvas):
    """手绘面积折线图，用于月度金额趋势。"""

    def __init__(self, master, data: Sequence[tuple[str, float]], theme: Theme | None = None,
                 height: int = 190, mask_values: bool = False):
        self.theme = theme or THEME
        c = self.theme.c
        super().__init__(master, bg=c["surface"], highlightthickness=0, bd=0,
                         height=height)
        self.data = list(data)
        self.mask_values = mask_values
        self.bind("<Configure>", lambda e: self.redraw())

    def set_data(self, data: Sequence[tuple[str, float]]):
        self.data = list(data)
        self.redraw()

    def redraw(self):
        self.delete("all")
        c = self.theme.c
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 50 or not self.data:
            return
        pad_l, pad_r, pad_t, pad_b = 12, 12, 26, 26
        cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
        values = [v for _, v in self.data]
        vmax = max(values) if max(values) > 0 else 1.0
        n = len(self.data)
        step = cw / max(1, n - 1) if n > 1 else cw

        # 网格线
        for i in range(4):
            y = pad_t + ch * i / 3
            self.create_line(pad_l, y, w - pad_r, y, fill=c["border"], dash=(2, 4))

        pts = []
        for i, (_, v) in enumerate(self.data):
            x = pad_l + (cw / 2 if n == 1 else step * i)
            y = pad_t + ch - (v / vmax) * ch if vmax else pad_t + ch
            pts.append((x, y))

        # 面积填充（多层渐变近似）
        if len(pts) >= 2:
            poly = [(pts[0][0], pad_t + ch)] + pts + [(pts[-1][0], pad_t + ch)]
            for k in range(8):
                shade = self._mix(c["primary"], c["surface"], 0.85 - k * 0.055)
                top_shift = k * 1.6
                pts_k = [(px, py + top_shift) for px, py in poly[1:-1]]
                self.create_polygon(poly[0], *pts_k, poly[-1], fill=shade, outline="")
            self.create_line(*[coord for p in pts for coord in p], fill=c["primary"],
                             width=2.5, smooth=True, splinesteps=24)

        # 数据点与数值
        for i, ((label, v), (x, y)) in enumerate(zip(self.data, pts)):
            self.create_oval(x - 3.5, y - 3.5, x + 3.5, y + 3.5, fill=c["surface"],
                             outline=c["primary"], width=2)
            if v > 0:
                if self.mask_values:
                    txt = "****"
                else:
                    txt = f"{v/10000:.1f}万" if v >= 10000 else f"{v:.0f}"
                self.create_text(x, y - 14, text=txt, fill=c["text_muted"],
                                 font=(self.theme.family, 8))
            self.create_text(x, h - 12, text=label, fill=c["text_muted"],
                             font=(self.theme.family, 8))

    @staticmethod
    def _mix(hex1: str, hex2: str, t: float) -> str:
        """按比例混合两色，t=0 取 hex1。"""
        def rgb(hx):
            hx = hx.lstrip("#")
            return tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))
        r1, g1, b1 = rgb(hex1)
        r2, g2, b2 = rgb(hex2)
        r = int(r2 + (r1 - r2) * t)
        g = int(g2 + (g1 - g2) * t)
        b = int(b2 + (b1 - b2) * t)
        return f"#{r:02x}{g:02x}{b:02x}"


class DonutChart(tk.Canvas):
    """手绘环形图 + 图例。"""

    def __init__(self, master, data: Sequence[tuple[str, int, str]], theme: Theme | None = None,
                 size: int = 168):
        self.theme = theme or THEME
        c = self.theme.c
        super().__init__(master, bg=c["surface"], highlightthickness=0, bd=0,
                         height=size)
        self.data = list(data)
        self.size = size
        self.bind("<Configure>", lambda e: self.redraw())

    def set_data(self, data):
        self.data = list(data)
        self.redraw()

    def redraw(self):
        self.delete("all")
        c = self.theme.c
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40:
            return
        total = sum(v for _, v, _ in self.data)
        cx, cy = 12 + self.size / 2 - 20, h / 2
        r = min(self.size, h) / 2 - 14
        thick = 17
        if total <= 0:
            self.create_oval(cx - r, cy - r, cx + r, cy + r, outline=c["surface_alt"],
                             width=thick)
            self.create_text(cx, cy, text="暂无数据", fill=c["text_muted"],
                             font=(self.theme.family, 9))
            return
        start = 90
        for label, value, color in self.data:
            if value <= 0:
                continue
            extent = -360 * value / total
            self.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=extent,
                            style="arc", outline=color, width=thick)
            start += extent
        self.create_text(cx, cy - 8, text=str(total), fill=c["text"],
                         font=(self.theme.family, 17, "bold"))
        self.create_text(cx, cy + 14, text="项目总数", fill=c["text_muted"],
                         font=(self.theme.family, 8))

        # 图例
        lx = cx + r + 20
        visible = [d for d in self.data if d[1] > 0]
        ly = cy - (len(visible) * 22) / 2
        for label, value, color in visible:
            self.create_oval(lx, ly + 4, lx + 8, ly + 12, fill=color, outline="")
            self.create_text(lx + 16, ly + 8, text=label, anchor="w",
                             fill=c["text_muted"], font=(self.theme.family, 9))
            self.create_text(lx + 78, ly + 8, text=str(value), anchor="w",
                             fill=c["text"], font=(self.theme.family, 9, "bold"))
            ly += 22
