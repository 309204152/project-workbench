"""用户与权限管理（仅管理员可见）。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..config import ROLES
from ..db import DB, DatabaseError
from ..widgets import (BaseDialog, PillButton, PromptDialog, alert, confirm,
                       styled_entry, toast)
from .base import BasePage


class UserDialog(BaseDialog):
    def __init__(self, parent, page: "UsersPage", user: dict | None = None):
        self.page = page
        self.theme = page.theme
        self.c = self.theme.c
        self.user = user
        self.is_edit = user is not None
        super().__init__(parent, "编辑账号" if self.is_edit else "新建账号",
                         width=520, height=None,
                         theme=self.theme)
        self._build()
        self.add_footer_buttons("保存", "取消", on_ok=self._save)

    def _build(self):
        c = self.c
        u = self.user or {}
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=14)
        body.grid_columnconfigure(0, weight=1)

        self.username_var = tk.StringVar(value=u.get("username") or "")
        self.display_var = tk.StringVar(value=u.get("display_name") or "")
        self.pwd_var = tk.StringVar()
        self.pwd2_var = tk.StringVar()
        self.target_var = tk.StringVar(
            value=f"{float(u.get('annual_target') or 0):.2f}")
        self.role_var = tk.StringVar(value=ROLES.get(u.get("role") or "user"))
        self.active_var = tk.BooleanVar(value=bool(u.get("is_active", 1)))

        if self.is_edit:
            tk.Label(body, text=f"账号：{u.get('username')}", bg=c["surface"],
                     fg=c["text"], font=(self.theme.family, 11, "bold"),
                     anchor="w").pack(fill="x", pady=(0, 12))
        else:
            self._field(body, "登录账号 *", self.username_var)

        self._field(body, "显示名称", self.display_var)
        self._field(body, "年度承担业绩（元）", self.target_var)
        tk.Label(body, text="每人每年的业绩指标。超出该额度的项目金额才计提奖金，填 0 表示不设门槛；"
                            "如需某一年单独设置，可在「业绩考核」页按年度修改。",
                 bg=c["surface"], fg=c["text_muted"], font=(self.theme.family, 8),
                 wraplength=460, justify="left").pack(fill="x", pady=(2, 0))

        if not self.is_edit:
            self._field(body, "登录密码 *（至少 6 位）", self.pwd_var, show="●")
            self._field(body, "确认密码 *", self.pwd2_var, show="●")

        tk.Label(body, text="角色权限", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w"
                 ).pack(fill="x", pady=(10, 4))
        cb = ttk.Combobox(body, textvariable=self.role_var,
                          values=list(ROLES.values()), state="readonly",
                          font=(self.theme.family, 10))
        cb.pack(fill="x", ipady=3)

        chk = tk.Checkbutton(
            body, text="账号启用", variable=self.active_var, bg=c["surface"],
            fg=c["text"], activebackground=c["surface"], selectcolor=c["surface"],
            font=(self.theme.family, 9), bd=0, highlightthickness=0, cursor="hand2",
        )
        chk.pack(anchor="w", pady=(14, 0))

        tk.Label(body, text="普通用户只能查看和维护自己创建的项目与待办；"
                            "管理员可查看全部数据并管理账号。",
                 bg=c["surface"], fg=c["text_muted"], font=(self.theme.family, 8),
                 wraplength=440, justify="left").pack(fill="x", pady=(10, 0))

    def _field(self, parent, label, var, show=None):
        c = self.c
        tk.Label(parent, text=label, bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w"
                 ).pack(fill="x", pady=(10, 4))
        e = styled_entry(parent, self.theme, width=20, textvariable=var)
        if show:
            e.configure(show=show)
        e.pack(fill="x", ipady=6)
        return e

    def _save(self):
        role_key = {v: k for k, v in ROLES.items()}.get(self.role_var.get(), "user")
        try:
            target = float(self.target_var.get().replace(",", "").strip() or 0)
        except ValueError:
            alert(self, "年度承担业绩必须是数字", "校验失败", self.theme, "error")
            return
        if target < 0:
            alert(self, "年度承担业绩不能为负数", "校验失败", self.theme, "error")
            return
        try:
            if self.is_edit:
                DB.update_user(
                    self.user["id"],
                    display_name=self.display_var.get().strip(),
                    role=role_key,
                    is_active=self.active_var.get(),
                    annual_target=target,
                )
                DB.log(self.page.app.username, "编辑账号", self.user["username"])
            else:
                username = self.username_var.get().strip()
                if not username:
                    alert(self, "请填写登录账号", "校验失败", self.theme, "error")
                    return
                if self.pwd_var.get() != self.pwd2_var.get():
                    alert(self, "两次输入的密码不一致", "校验失败", self.theme, "error")
                    return
                uid = DB.create_user(username, self.pwd_var.get(),
                                     self.display_var.get().strip() or username,
                                     role_key, annual_target=target)
                if not self.active_var.get():
                    DB.update_user(uid, is_active=False)
                DB.log(self.page.app.username, "新建账号", username)
            self.result = True
        except DatabaseError as exc:
            alert(self, str(exc), "保存失败", self.theme, "error")
            return
        self.destroy()


class UsersPage(BasePage):
    title = "用户管理"
    subtitle = "管理登录账号与权限（仅管理员）"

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
        tk.Label(inner, text="账号列表", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold")).pack(side="left")
        PillButton(inner, "新建账号", self.new_user, kind="primary", theme=self.theme,
                   icon="+").pack(side="right")
        PillButton(inner, "重置密码", self.reset_pwd, kind="ghost", theme=self.theme,
                   icon="⚿", font_size=9, bold=False).pack(side="right", padx=(0, 8))
        PillButton(inner, "删除", self.delete_user, kind="danger", theme=self.theme,
                   icon="✕", font_size=9, bold=False).pack(side="right", padx=(0, 8))

        card = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True)
        cols = ("username", "display", "role", "target", "active", "created", "last")
        self.tree = ttk.Treeview(card, columns=cols, show="headings", height=12)
        for col, text, width, anchor in (
            ("username", "登录账号", 150, "w"),
            ("display", "显示名称", 150, "w"),
            ("role", "角色", 100, "center"),
            ("target", "年度承担业绩(元)", 150, "e"),
            ("active", "状态", 80, "center"),
            ("created", "创建时间", 160, "center"),
            ("last", "最后登录", 160, "center"),
        ):
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor,
                             stretch=col == "display")
        self.tree.tag_configure("odd", background=c["row_alt"])
        self.tree.tag_configure("disabled", foreground=c["text_muted"])
        self.tree.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree.bind("<Double-1>", lambda e: self.edit_user())

        self._menu = tk.Menu(self, tearoff=0, bg=c["surface"], fg=c["text"],
                             activebackground=c["primary"], activeforeground="#FFFFFF",
                             bd=0, font=(self.theme.family, 9))
        self._menu.add_command(label="编辑账号", command=self.edit_user)
        self._menu.add_command(label="重置密码", command=self.reset_pwd)
        self._menu.add_separator()
        self._menu.add_command(label="删除账号", command=self.delete_user)
        self.tree.bind("<Button-3>", self._context)

        self._users = []
        self.reload()

    def reload(self):
        self._users = DB.list_users()
        self.tree.delete(*self.tree.get_children())
        for i, u in enumerate(self._users):
            tags = ["odd"] if i % 2 else []
            if not u["is_active"]:
                tags.append("disabled")
            self.tree.insert("", "end", iid=str(u["id"]), tags=tuple(tags), values=(
                u["username"], u.get("display_name") or "—",
                ROLES.get(u["role"], u["role"]),
                f"{float(u.get('annual_target') or 0):,.2f}",
                "启用" if u["is_active"] else "已停用",
                (u.get("created_at") or "")[:16],
                (u.get("last_login") or "从未登录")[:16],
            ))

    def _selected_user(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            return None
        uid = int(sel[0])
        return next((u for u in self._users if u["id"] == uid), None)

    def new_user(self):
        dlg = UserDialog(self.winfo_toplevel(), self)
        if dlg.show():
            toast(self.winfo_toplevel(), "账号已创建", "success", self.theme)
            self.reload()

    def edit_user(self):
        user = self._selected_user()
        if not user:
            toast(self.winfo_toplevel(), "请先选择账号", "warning", self.theme)
            return
        dlg = UserDialog(self.winfo_toplevel(), self, user)
        if dlg.show():
            toast(self.winfo_toplevel(), "账号已更新", "success", self.theme)
            self.reload()

    def reset_pwd(self):
        user = self._selected_user()
        if not user:
            toast(self.winfo_toplevel(), "请先选择账号", "warning", self.theme)
            return

        def validate(v: str) -> str:
            if len(v) < 6:
                return "密码至少 6 位"
            return ""

        new_pwd = PromptDialog(self.winfo_toplevel(), "重置密码",
                               f"为账号「{user['username']}」设置新密码",
                               theme=self.theme, validate=validate).show()
        if not new_pwd:
            return
        try:
            DB.reset_password(user["id"], new_pwd)
        except DatabaseError as exc:
            alert(self, str(exc), "重置失败", self.theme, "error")
            return
        DB.log(self.app.username, "重置密码", user["username"])
        toast(self.winfo_toplevel(), "密码已重置", "success", self.theme)

    def delete_user(self):
        user = self._selected_user()
        if not user:
            toast(self.winfo_toplevel(), "请先选择账号", "warning", self.theme)
            return
        if user["id"] == self.app.uid:
            alert(self.winfo_toplevel(), "不能删除当前登录的账号", "无法删除",
                  self.theme, "error")
            return
        if not confirm(self.winfo_toplevel(), "删除账号",
                       f"确定删除账号「{user['username']}」吗？\n"
                       "该账号创建的项目与待办将保留，但不再能登录。",
                       self.theme, "删除", danger=True):
            return
        try:
            DB.delete_user(user["id"])
        except DatabaseError as exc:
            alert(self, str(exc), "删除失败", self.theme, "error")
            return
        DB.log(self.app.username, "删除账号", user["username"])
        toast(self.winfo_toplevel(), "账号已删除", "success", self.theme)
        self.reload()

    def _context(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()
