"""深色 / 浅色双主题与 ttk 样式配置。"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

FONT_FAMILY = "Microsoft YaHei UI"

LIGHT = {
    "bg": "#F4F5F9",
    "sidebar": "#FFFFFF",
    "surface": "#FFFFFF",
    "surface_alt": "#F7F8FB",
    "surface_hover": "#F0F2F8",
    "border": "#E5E8F0",
    "border_strong": "#D3D8E4",
    "text": "#1B1F2A",
    "text_muted": "#7A8194",
    "text_inverse": "#FFFFFF",
    "primary": "#5B5BD6",
    "primary_hover": "#4A4AC2",
    "primary_soft": "#EDEDFC",
    "success": "#12A150",
    "success_soft": "#E6F7EE",
    "warning": "#C77700",
    "warning_soft": "#FDF3E3",
    "danger": "#DC2B33",
    "danger_soft": "#FDECEC",
    "info": "#2F6FED",
    "info_soft": "#EAF1FE",
    "shadow": "#E9EBF2",
    "row_alt": "#FAFBFD",
    "table_head": "#F1F3F9",
}

DARK = {
    "bg": "#101119",
    "sidebar": "#171922",
    "surface": "#1B1E28",
    "surface_alt": "#222531",
    "surface_hover": "#272B38",
    "border": "#2B2F3C",
    "border_strong": "#3A3F4F",
    "text": "#ECEFF6",
    "text_muted": "#98A0B3",
    "text_inverse": "#FFFFFF",
    "primary": "#7B7BF5",
    "primary_hover": "#8F8FFF",
    "primary_soft": "#26263C",
    "success": "#3DD07F",
    "success_soft": "#1C3327",
    "warning": "#F0B429",
    "warning_soft": "#33290F",
    "danger": "#FF6B6B",
    "danger_soft": "#3A1F22",
    "info": "#5A9BFF",
    "info_soft": "#1C2A42",
    "shadow": "#0B0C12",
    "row_alt": "#1F222C",
    "table_head": "#262A36",
}

THEMES = {"light": LIGHT, "dark": DARK}


class Theme:
    """持有当前主题色板，并把样式应用到 ttk。"""

    def __init__(self, name: str = "light") -> None:
        self.name = name if name in THEMES else "light"
        self.c: dict[str, str] = THEMES[self.name]
        self._fonts: dict[str, tkfont.Font] = {}

    # -- 切换 -------------------------------------------------------
    def toggle(self) -> str:
        self.name = "dark" if self.name == "light" else "light"
        self.c = THEMES[self.name]
        return self.name

    def set(self, name: str) -> None:
        self.name = name if name in THEMES else "light"
        self.c = THEMES[self.name]

    # -- 字体 -------------------------------------------------------
    def font(self, size: int = 10, weight: str = "normal") -> tkfont.Font:
        key = f"{size}-{weight}"
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=FONT_FAMILY, size=size, weight=weight)
        return self._fonts[key]

    @property
    def family(self) -> str:
        return FONT_FAMILY

    # -- 应用到 ttk -------------------------------------------------
    def apply(self, root: tk.Misc) -> None:
        c = self.c
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        base_font = (FONT_FAMILY, 10)
        style.configure(".", font=base_font, background=c["bg"], foreground=c["text"])

        # 容器
        style.configure("TFrame", background=c["bg"])
        style.configure("Card.TFrame", background=c["surface"])
        style.configure("Sidebar.TFrame", background=c["sidebar"])
        style.configure("TSeparator", background=c["border"])

        # 标签
        style.configure("TLabel", background=c["bg"], foreground=c["text"], font=base_font)
        style.configure("Card.TLabel", background=c["surface"], foreground=c["text"])
        style.configure(
            "Muted.TLabel", background=c["surface"], foreground=c["text_muted"],
            font=(FONT_FAMILY, 9),
        )
        style.configure(
            "CardTitle.TLabel", background=c["surface"], foreground=c["text"],
            font=(FONT_FAMILY, 11, "bold"),
        )
        style.configure(
            "Metric.TLabel", background=c["surface"], foreground=c["text"],
            font=(FONT_FAMILY, 19, "bold"),
        )
        style.configure(
            "H1.TLabel", background=c["bg"], foreground=c["text"],
            font=(FONT_FAMILY, 16, "bold"),
        )
        style.configure(
            "H2.TLabel", background=c["surface"], foreground=c["text"],
            font=(FONT_FAMILY, 12, "bold"),
        )

        # 输入框
        style.configure(
            "TEntry", fieldbackground=c["surface"], foreground=c["text"],
            bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"],
            insertcolor=c["text"], padding=6, font=base_font,
        )
        style.map(
            "TEntry",
            bordercolor=[("focus", c["primary"])],
            lightcolor=[("focus", c["primary"])],
            darkcolor=[("focus", c["primary"])],
            fieldbackground=[("disabled", c["surface_alt"])],
            foreground=[("disabled", c["text_muted"])],
        )
        style.configure(
            "TCombobox", fieldbackground=c["surface"], background=c["surface"],
            foreground=c["text"], arrowcolor=c["text_muted"], bordercolor=c["border"],
            lightcolor=c["border"], darkcolor=c["border"], padding=5,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", c["surface"]), ("disabled", c["surface_alt"])],
            foreground=[("readonly", c["text"])],
            bordercolor=[("focus", c["primary"])],
            arrowcolor=[("active", c["primary"])],
        )
        root.option_add("*TCombobox*Listbox.background", c["surface"])
        root.option_add("*TCombobox*Listbox.foreground", c["text"])
        root.option_add("*TCombobox*Listbox.selectBackground", c["primary"])
        root.option_add("*TCombobox*Listbox.selectForeground", c["text_inverse"])
        root.option_add("*TCombobox*Listbox.font", f"{{{FONT_FAMILY}}} 10")

        # 按钮
        style.configure(
            "TButton", background=c["surface_alt"], foreground=c["text"],
            bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"],
            padding=(12, 6), font=base_font, relief="flat",
        )
        style.map(
            "TButton",
            background=[("active", c["surface_hover"]), ("pressed", c["border"])],
            bordercolor=[("active", c["border_strong"])],
        )
        style.configure(
            "Accent.TButton", background=c["primary"], foreground="#FFFFFF",
            bordercolor=c["primary"], lightcolor=c["primary"], darkcolor=c["primary"],
            padding=(14, 7), font=(FONT_FAMILY, 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", c["primary_hover"]), ("pressed", c["primary_hover"])],
            foreground=[("disabled", c["text_muted"])],
        )
        style.configure(
            "Danger.TButton", background=c["danger_soft"], foreground=c["danger"],
            bordercolor=c["danger_soft"], padding=(12, 6),
        )
        style.map("Danger.TButton", background=[("active", c["danger"])],
                  foreground=[("active", "#FFFFFF")])

        # 表格
        style.configure(
            "Treeview", background=c["surface"], fieldbackground=c["surface"],
            foreground=c["text"], bordercolor=c["border"], rowheight=34,
            font=(FONT_FAMILY, 10), borderwidth=0,
        )
        style.configure(
            "Treeview.Heading", background=c["table_head"], foreground=c["text_muted"],
            font=(FONT_FAMILY, 9, "bold"), relief="flat", padding=(8, 10),
            bordercolor=c["border"],
        )
        style.map(
            "Treeview.Heading",
            background=[("active", c["surface_hover"])],
            foreground=[("active", c["text"])],
        )
        style.map(
            "Treeview",
            background=[("selected", c["primary_soft"])],
            foreground=[("selected", c["text"])],
        )
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        # 滚动条
        style.configure(
            "Vertical.TScrollbar", background=c["border"], troughcolor=c["bg"],
            bordercolor=c["bg"], arrowcolor=c["text_muted"], width=10, relief="flat",
        )
        style.map("Vertical.TScrollbar", background=[("active", c["border_strong"])])
        style.configure(
            "Horizontal.TScrollbar", background=c["border"], troughcolor=c["bg"],
            bordercolor=c["bg"], arrowcolor=c["text_muted"], relief="flat",
        )

        # 复选框 / 单选
        style.configure(
            "TCheckbutton", background=c["surface"], foreground=c["text"],
            font=base_font, focuscolor=c["surface"],
        )
        style.map("TCheckbutton", background=[("active", c["surface"])])
        style.configure(
            "TRadiobutton", background=c["surface"], foreground=c["text"],
            font=base_font, focuscolor=c["surface"],
        )
        style.map("TRadiobutton", background=[("active", c["surface"])])

        # 进度条
        style.configure(
            "Horizontal.TProgressbar", background=c["primary"], troughcolor=c["surface_alt"],
            bordercolor=c["surface_alt"], lightcolor=c["primary"], darkcolor=c["primary"],
            thickness=6,
        )


THEME = Theme("light")


def status_style(theme: Theme, status: str) -> tuple[str, str]:
    """项目状态 -> (前景色, 背景色)。"""
    c = theme.c
    return {
        "已完成": (c["success"], c["success_soft"]),
        "进行中": (c["info"], c["info_soft"]),
        "已暂停": (c["warning"], c["warning_soft"]),
        "已取消": (c["text_muted"], c["surface_alt"]),
        "未开始": (c["text_muted"], c["surface_alt"]),
    }.get(status, (c["text"], c["surface_alt"]))


def priority_style(theme: Theme, priority: str) -> tuple[str, str]:
    c = theme.c
    return {
        "高": (c["danger"], c["danger_soft"]),
        "中": (c["warning"], c["warning_soft"]),
        "低": (c["text_muted"], c["surface_alt"]),
    }.get(priority, (c["text"], c["surface_alt"]))
