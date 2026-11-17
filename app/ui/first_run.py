"""首次启动：选择数据库文件存放位置。"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog

from ..config import APP_NAME, app_dir, user_config_dir
from ..widgets import BaseDialog, PillButton, alert, styled_entry


def default_db_path() -> str:
    return str(user_config_dir() / "data.db")


def portable_db_path() -> str:
    return str(app_dir() / "data" / "data.db")


class DatabaseSetupDialog(BaseDialog):
    """首启向导：让用户决定 data.db 放在哪里。

    返回值：选定的数据库文件路径；用户关闭则返回 None（调用方使用默认位置）。
    """

    def __init__(self, parent, theme, current: str | None = None):
        self.current = current or ""
        super().__init__(parent, "设置数据存放位置", width=680, height=None, theme=theme)
        c = theme.c

        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=28, pady=(4, 0))

        # 顶部说明
        head = tk.Frame(body, bg=c["surface"])
        head.pack(fill="x", pady=(4, 14))
        mark = tk.Label(head, text="◆", bg=c["surface"], fg=c["primary"],
                        font=(theme.family, 18, "bold"))
        mark.pack(side="left", padx=(0, 12), anchor="n")
        text = tk.Frame(head, bg=c["surface"])
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text="首次使用，请指定项目数据的存放位置", bg=c["surface"],
                 fg=c["text"], font=(theme.family, 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(
            text,
            text=f"{APP_NAME} 的全部项目、待办、账号信息都保存在一个 data.db 文件中。"
                 "位置确定后可在「系统设置 → 数据存储」随时更改。",
            bg=c["surface"], fg=c["text_muted"], font=(theme.family, 9),
            justify="left", anchor="w", wraplength=560,
        ).pack(fill="x", pady=(4, 0))

        # 路径输入
        tk.Label(body, text="数据文件路径", bg=c["surface"], fg=c["text_muted"],
                 font=(theme.family, 9, "bold"), anchor="w").pack(fill="x", pady=(6, 4))
        self.path_var = tk.StringVar(value=self.current or default_db_path())
        self.entry = styled_entry(body, theme, width=60, textvariable=self.path_var)
        self.entry.pack(fill="x", ipady=7)
        self.path_var.trace_add("write", lambda *_: self._update_hint())

        # 快捷位置
        quick = tk.Frame(body, bg=c["surface"])
        quick.pack(fill="x", pady=(10, 0))
        PillButton(quick, "默认位置（推荐）", lambda: self.path_var.set(default_db_path()),
                   kind="ghost", theme=theme, font_size=9, bold=False,
                   icon="⌂").pack(side="left")
        PillButton(quick, "放到程序目录", lambda: self.path_var.set(portable_db_path()),
                   kind="ghost", theme=theme, font_size=9, bold=False,
                   icon="▤").pack(side="left", padx=(8, 0))
        PillButton(quick, "浏览文件夹…", self._browse_dir, kind="ghost", theme=theme,
                   font_size=9, bold=False, icon="…").pack(side="left", padx=(8, 0))
        PillButton(quick, "选择已有数据库", self._browse_file, kind="ghost", theme=theme,
                   font_size=9, bold=False, icon="⤓").pack(side="left", padx=(8, 0))

        # 状态提示
        self.hint = tk.Label(body, text="", bg=c["surface"], fg=c["text_muted"],
                             font=(theme.family, 9), anchor="w", justify="left",
                             wraplength=600)
        self.hint.pack(fill="x", pady=(12, 0))

        # 多人共用说明
        tip = tk.Frame(body, bg=c["info_soft"])
        tip.pack(fill="x", pady=(14, 4))
        tk.Label(
            tip,
            text="多人共用：把数据库放在局域网共享目录（如 \\\\192.168.1.10\\share\\pm\\data.db），"
                 "每台电脑各装一份程序、各自登录即可共用同一份数据。",
            bg=c["info_soft"], fg=c["info"], font=(theme.family, 8),
            justify="left", anchor="w", wraplength=590,
        ).pack(fill="x", padx=14, pady=10)

        self._update_hint()
        self.add_footer_buttons("开始使用", "使用默认位置", on_ok=self._confirm)
        self.after(120, lambda: self.entry.focus_set())

    # ------------------------------------------------------------ 交互
    def _browse_dir(self):
        d = filedialog.askdirectory(parent=self, title="选择存放 data.db 的文件夹")
        if d:
            self.path_var.set(os.path.join(d, "data.db"))

    def _browse_file(self):
        f = filedialog.askopenfilename(
            parent=self, title="选择已有的数据库文件",
            filetypes=[("数据库文件", "*.db"), ("所有文件", "*.*")],
        )
        if f:
            self.path_var.set(f)

    def _normalize(self) -> str:
        raw = self.path_var.get().strip().strip('"')
        if not raw:
            return ""
        if os.path.isdir(raw) or not raw.lower().endswith(".db"):
            raw = os.path.join(raw, "data.db")
        return raw

    def _update_hint(self):
        c = self.theme.c
        path = self._normalize()
        if not path:
            self.hint.configure(text="请填写数据文件的存放位置。", fg=c["text_muted"])
            return
        parent = os.path.dirname(path)
        if os.path.exists(path):
            try:
                size = os.path.getsize(path) / 1024
                size_text = f"{size:.0f} KB" if size < 1024 else f"{size / 1024:.1f} MB"
            except OSError:
                size_text = "未知大小"
            self.hint.configure(
                text=f"✓ 该位置已有数据库（{size_text}），将直接连接其中的数据。", fg=c["success"])
        elif parent and not os.path.isdir(parent):
            self.hint.configure(
                text="该文件夹不存在，开始使用时会自动创建。", fg=c["warning"])
        else:
            self.hint.configure(
                text="该位置暂无数据库，将新建空白台账并创建默认管理员（admin / admin123）。",
                fg=c["text_muted"])

    def _confirm(self):
        path = self._normalize()
        if not path:
            alert(self, "请先选择数据文件的存放位置", "提示", self.theme, "error")
            return
        parent = os.path.dirname(path)
        if parent:
            try:
                os.makedirs(parent, exist_ok=True)
            except OSError as exc:
                alert(self, f"无法创建文件夹：{exc}", "位置不可用", self.theme, "error")
                return
            probe = os.path.join(parent, f".write_test_{os.getpid()}")
            try:
                with open(probe, "w", encoding="utf-8") as f:
                    f.write("ok")
                os.remove(probe)
            except OSError as exc:
                alert(self, f"该文件夹无法写入：{exc}\n请换一个位置，或检查共享目录权限。",
                      "位置不可用", self.theme, "error")
                return
        self.result = path
        self.destroy()

    def cancel(self):
        # 关闭 / 跳过一律回落到默认位置，避免每次启动都被拦截
        self.result = default_db_path()
        self.destroy()
