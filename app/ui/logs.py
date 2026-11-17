"""操作日志（仅管理员）。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..db import DB
from ..widgets import PillButton, confirm, toast
from .base import BasePage


class LogsPage(BasePage):
    title = "操作日志"
    subtitle = "记录登录、增删改与导出等关键操作"

    def build(self):
        c = self.c
        if not self.app.is_admin:
            tk.Label(self.content, text="仅管理员可访问此页面", bg=c["bg"],
                     fg=c["text_muted"], font=(self.theme.family, 11)).pack(pady=60)
            return

        bar = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(bar, bg=c["surface"])
        inner.pack(fill="x", padx=14, pady=12)
        tk.Label(inner, text="最近 300 条操作记录", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold")).pack(side="left")
        PillButton(inner, "刷新", self.reload, kind="ghost", theme=self.theme,
                   icon="↻", font_size=9, bold=False).pack(side="right")
        PillButton(inner, "清空日志", self.clear, kind="danger", theme=self.theme,
                   icon="⌫", font_size=9, bold=False).pack(side="right", padx=(0, 8))

        card = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True)
        cols = ("time", "user", "action", "detail")
        self.tree = ttk.Treeview(card, columns=cols, show="headings")
        for col, text, width, anchor in (
            ("time", "时间", 170, "center"),
            ("user", "操作人", 120, "w"),
            ("action", "操作", 140, "w"),
            ("detail", "详情", 520, "w"),
        ):
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor,
                             stretch=col in ("detail",))
        self.tree.tag_configure("odd", background=c["row_alt"])
        vsb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        vsb.pack(side="right", fill="y")
        self.reload()

    def reload(self):
        self.tree.delete(*self.tree.get_children())
        logs = DB.list_logs(300)
        for i, r in enumerate(logs):
            self.tree.insert("", "end", tags=("odd",) if i % 2 else (), values=(
                r["created_at"], r.get("username") or "—", r.get("action") or "",
                r.get("detail") or "",
            ))
        if not logs:
            self.tree.insert("", "end", values=("", "", "暂无日志", ""))

    def clear(self):
        if not confirm(self.winfo_toplevel(), "清空日志",
                       "确定清空全部操作日志吗？该操作不可恢复。", self.theme,
                       "清空", danger=True):
            return
        DB._execute("DELETE FROM audit_logs")
        DB.log(self.app.username, "清空日志")
        toast(self.winfo_toplevel(), "日志已清空", "success", self.theme)
        self.reload()
