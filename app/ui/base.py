"""页面基类：统一标题栏与内容区布局。"""
from __future__ import annotations

import tkinter as tk

from ..theme import THEME, Theme


class BasePage(tk.Frame):
    """所有功能页面的基类。

    结构：顶部标题栏（标题 + 副标题 + 右侧操作区）+ 内容区 content。
    """

    title = ""
    subtitle = ""

    def __init__(self, master, app):
        self.app = app
        self.theme: Theme = app.theme
        self.c = self.theme.c
        super().__init__(master, bg=self.c["bg"])
        self._build_header()
        self.content = tk.Frame(self, bg=self.c["bg"])
        self.content.pack(fill="both", expand=True, padx=24, pady=(4, 18))
        self.build()

    # -- 顶部 -------------------------------------------------------
    def _build_header(self):
        c = self.c
        bar = tk.Frame(self, bg=c["bg"], height=72)
        bar.pack(fill="x", padx=24)
        bar.pack_propagate(False)
        left = tk.Frame(bar, bg=c["bg"])
        left.pack(side="left", fill="y", pady=(14, 0))
        tk.Label(left, text=self.title, bg=c["bg"], fg=c["text"],
                 font=(self.theme.family, 16, "bold"), anchor="w").pack(anchor="w")
        if self.subtitle:
            tk.Label(left, text=self.subtitle, bg=c["bg"], fg=c["text_muted"],
                     font=(self.theme.family, 9), anchor="w").pack(anchor="w", pady=(3, 0))
        self.actions = tk.Frame(bar, bg=c["bg"])
        self.actions.pack(side="right", fill="y", pady=(16, 0))

    # -- 子类实现 ---------------------------------------------------
    def build(self):
        pass

    def page_state(self) -> dict:
        """页面级状态（如筛选年度），切换主题重建页面后仍然保留。"""
        store = getattr(self.app, "_page_state", None)
        if store is None:
            store = {}
            self.app._page_state = store
        return store.setdefault(type(self).__name__, {})

    def refresh(self):
        """数据变更后刷新页面（默认重建内容）。"""
        for w in self.content.winfo_children():
            w.destroy()
        # 同时清空标题栏右侧操作区，避免重复叠加按钮
        for w in self.actions.winfo_children():
            w.destroy()
        self.build()
