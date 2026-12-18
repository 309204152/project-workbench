"""主窗口：侧边栏导航 + 页面容器。"""
from __future__ import annotations

import datetime as dt
import tkinter as tk

from ..config import APP_NAME, APP_VERSION, ROLES
from ..db import DB
from ..theme import THEME, Theme
from ..widgets import PillButton, confirm, toast

NAV_ITEMS = [
    ("dashboard", "仪表盘", "▦", False),
    ("projects", "项目管理", "▤", False),
    ("payments", "项目回款", "¥", False),
    ("todos", "待办事项", "✓", False),
    ("performance", "业绩考核", "◎", False),
    ("calculator", "奖金测算", "∑", False),
    ("users", "用户管理", "◉", True),
    ("gantt", "甘特图", "▥", False),
    ("logs", "操作日志", "≡", True),
    ("settings", "系统设置", "⚙", False),
]


class NavItem(tk.Frame):
    def __init__(self, master, key: str, label: str, icon: str, command, theme: Theme):
        self.theme = theme
        self.c = theme.c
        self.key = key
        self.command = command
        self.active = False
        super().__init__(master, bg=self.c["sidebar"], height=44, cursor="hand2")
        self.pack_propagate(False)

        self.bar = tk.Frame(self, bg=self.c["sidebar"], width=3)
        self.bar.pack(side="left", fill="y")
        self.icon = tk.Label(self, text=icon, bg=self.c["sidebar"], fg=self.c["text_muted"],
                             font=("Segoe UI Symbol", 12), width=3, anchor="center")
        self.icon.pack(side="left", fill="y", pady=(1, 0))
        self.label = tk.Label(self, text=label, bg=self.c["sidebar"], fg=self.c["text"],
                              font=(self.theme.family, 10), anchor="w")
        self.label.pack(side="left", fill="both", expand=True)

        for w in (self, self.icon, self.label):
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
            w.bind("<Button-1>", self._click)

    def _paint(self, bg):
        for w in (self, self.icon, self.label):
            w.configure(bg=bg)

    def _enter(self, _=None):
        if not self.active:
            self._paint(self.c["surface_hover"])

    def _leave(self, _=None):
        if not self.active:
            self._paint(self.c["sidebar"])
            self.icon.configure(fg=self.c["text_muted"])
            self.label.configure(fg=self.c["text"])

    def _click(self, _=None):
        self.command(self.key)

    def set_active(self, active: bool):
        self.active = active
        if active:
            self._paint(self.c["primary_soft"])
            self.bar.configure(bg=self.c["primary"])
            self.icon.configure(fg=self.c["primary"])
            self.label.configure(fg=self.c["primary"], font=(self.theme.family, 10, "bold"))
        else:
            self._paint(self.c["sidebar"])
            self.bar.configure(bg=self.c["sidebar"])
            self.icon.configure(fg=self.c["text_muted"])
            self.label.configure(fg=self.c["text"], font=(self.theme.family, 10))


class MainWindow(tk.Frame):
    def __init__(self, master, app):
        self.app = app
        self.theme: Theme = app.theme
        self.c = self.theme.c
        self.user = app.current_user or {}
        super().__init__(master, bg=self.c["bg"])
        self._pages: dict[str, tk.Frame] = {}
        self._nav: dict[str, NavItem] = {}
        self.current_key = ""
        self._build()
        self.navigate("dashboard")

    # ------------------------------------------------------------ 结构
    def _build(self):
        c = self.c

        self.sidebar = tk.Frame(self, bg=c["sidebar"], width=214)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Frame(self, bg=c["border"], width=1).pack(side="left", fill="y")

        # logo
        logo = tk.Frame(self.sidebar, bg=c["sidebar"], height=76)
        logo.pack(fill="x")
        logo.pack_propagate(False)
        mark = tk.Label(logo, text="◆", bg=c["sidebar"], fg=c["primary"],
                        font=(self.theme.family, 15, "bold"))
        mark.pack(side="left", padx=(20, 6))
        tk.Label(logo, text=APP_NAME, bg=c["sidebar"], fg=c["text"],
                 font=(self.theme.family, 12, "bold")).pack(side="left")

        tk.Frame(self.sidebar, bg=c["border"], height=1).pack(fill="x", padx=14)

        # 导航
        nav_wrap = tk.Frame(self.sidebar, bg=c["sidebar"])
        nav_wrap.pack(fill="both", expand=True, pady=(12, 0))
        is_admin = self.user.get("role") == "admin"
        for key, label, icon, admin_only in NAV_ITEMS:
            if admin_only and not is_admin:
                continue
            item = NavItem(nav_wrap, key, label, icon, self.navigate, self.theme)
            item.pack(fill="x", padx=(10, 10), pady=1)
            self._nav[key] = item

        # 底部用户区
        tk.Frame(self.sidebar, bg=c["border"], height=1).pack(fill="x", padx=14)
        foot = tk.Frame(self.sidebar, bg=c["sidebar"])
        foot.pack(fill="x", pady=(10, 12), padx=14)

        head = tk.Frame(foot, bg=c["sidebar"])
        head.pack(fill="x")
        avatar = tk.Canvas(head, width=34, height=34, bg=c["sidebar"],
                           highlightthickness=0)
        avatar.pack(side="left")
        initials = (self.user.get("display_name") or self.user.get("username") or "?")[:1].upper()
        avatar.create_oval(1, 1, 33, 33, fill=c["primary"], outline="")
        avatar.create_text(17, 17, text=initials, fill="#FFFFFF",
                           font=(self.theme.family, 12, "bold"))
        info = tk.Frame(head, bg=c["sidebar"])
        info.pack(side="left", padx=(10, 0), fill="x", expand=True)
        tk.Label(info, text=self.user.get("display_name") or self.user.get("username"),
                 bg=c["sidebar"], fg=c["text"], font=(self.theme.family, 10, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(info, text=ROLES.get(self.user.get("role", "user"), "普通用户"),
                 bg=c["sidebar"], fg=c["text_muted"], font=(self.theme.family, 8),
                 anchor="w").pack(fill="x")

        row = tk.Frame(foot, bg=c["sidebar"])
        row.pack(fill="x", pady=(10, 0))
        self._mini_btn(row, "☾ 深色" if self.theme.name == "light" else "☀ 浅色",
                       self.app.toggle_theme).pack(side="left")
        self._mini_btn(row, "⏻ 退出", self._logout).pack(side="right")

        # 右侧内容
        self.host = tk.Frame(self, bg=c["bg"])
        self.host.pack(side="left", fill="both", expand=True)

    def _mini_btn(self, master, text, command):
        c = self.c
        lbl = tk.Label(master, text=text, bg=c["sidebar"], fg=c["text_muted"],
                       font=(self.theme.family, 9), cursor="hand2", padx=8, pady=4)
        lbl.bind("<Button-1>", lambda e: command())
        lbl.bind("<Enter>", lambda e: lbl.configure(fg=c["primary"], bg=c["surface_hover"]))
        lbl.bind("<Leave>", lambda e: lbl.configure(fg=c["text_muted"], bg=c["sidebar"]))
        return lbl

    # ------------------------------------------------------------ 路由
    def navigate(self, key: str):
        if key == self.current_key:
            page = self._pages.get(key)
            if page and hasattr(page, "refresh"):
                page.refresh()
            return
        page = self._create_page(key)
        if page is None:
            return
        for k, p in self._pages.items():
            if k != key:
                p.pack_forget()
        page.pack(fill="both", expand=True)
        self.current_key = key
        for k, item in self._nav.items():
            item.set_active(k == key)

    def _create_page(self, key: str):
        if key in self._pages:
            return self._pages[key]
        cls = self._import_page(key)
        if cls is None:
            return None
        page = cls(self.host, self.app)
        self._pages[key] = page
        return page

    @staticmethod
    def _import_page(key: str):
        try:
            if key == "dashboard":
                from .dashboard import DashboardPage
                return DashboardPage
            if key == "projects":
                from .projects import ProjectsPage
                return ProjectsPage
            if key == "payments":
                from .payments import PaymentsPage
                return PaymentsPage
            if key == "todos":
                from .todos import TodosPage
                return TodosPage
            if key == "performance":
                from .performance import PerformancePage
                return PerformancePage
            if key == "calculator":
                from .calculator import CalculatorPage
                return CalculatorPage
            if key == "users":
                from .users import UsersPage
                return UsersPage
            if key == "gantt":
                from .gantt import GanttPage
                return GanttPage
            if key == "settings":
                from .settings import SettingsPage
                return SettingsPage
            if key == "logs":
                from .logs import LogsPage
                return LogsPage
        except Exception as exc:
            from ..widgets import alert
            alert(self, f"页面加载失败：{exc}", "错误", self.theme, "error")
        return None

    def refresh_current(self):
        page = self._pages.get(self.current_key)
        if page and hasattr(page, "refresh"):
            page.refresh()

    def invalidate(self):
        """清空缓存页面（切换主题或数据源变更后调用）。"""
        for p in list(self._pages.values()):
            try:
                p.destroy()
            except Exception:
                pass
        self._pages.clear()

    # ------------------------------------------------------------ 动作
    def _logout(self):
        if confirm(self, "退出登录", "确定要退出当前账号吗？", self.theme, "退出"):
            self.app.logout()
