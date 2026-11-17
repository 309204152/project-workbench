"""系统设置：外观、业务参数、数据管理、账号安全。"""
from __future__ import annotations

import datetime as dt
import os
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from ..config import APP_NAME, APP_VERSION, CONFIG, ROLES, user_config_dir
from ..db import DB, DatabaseError, hash_password
from ..widgets import (BaseDialog, Card, PillButton, ScrollFrame, alert, confirm,
                       styled_entry, toast)
from .base import BasePage


class BusyDialog(BaseDialog):
    """转圈提示窗：耗时操作期间锁住主界面，但不阻塞事件循环。"""

    def __init__(self, parent, theme, text: str):
        super().__init__(parent, "请稍候", width=440, height=None, theme=theme)
        c = theme.c
        # 不可关闭：隐藏关闭按钮与底部按钮区，屏蔽 Esc
        try:
            self.close_btn.pack_forget()
            self.footer_sep.grid_remove()
            self.footer.grid_remove()
        except Exception:
            pass
        try:
            self.unbind("<Escape>")
        except Exception:
            pass
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=26, pady=18)
        head = tk.Frame(body, bg=c["surface"])
        head.pack(fill="x")
        tk.Label(head, text="◔", bg=c["surface"], fg=c["primary"],
                 font=(theme.family, 16, "bold")).pack(side="left", padx=(0, 10))
        self.msg = tk.Label(head, text=text, bg=c["surface"], fg=c["text"],
                            font=(theme.family, 10), anchor="w", justify="left",
                            wraplength=340)
        self.msg.pack(side="left", fill="x", expand=True)
        tk.Label(body, text="网络共享目录可能较慢，请稍候；不要关闭程序。",
                 bg=c["surface"], fg=c["text_muted"], font=(theme.family, 8),
                 anchor="w").pack(fill="x", pady=(10, 0))
        self.update_idletasks()
        # 精确按内容算高度，避免隐藏的按钮区仍占位
        need = self.bar.winfo_reqheight() + self.body.winfo_reqheight() + 8
        x, y = self._center_pos(self._dlg_w, need)
        self.geometry(f"{self._dlg_w}x{need}+{x}+{y}")
        self.lift()

    def set_text(self, text: str) -> None:
        try:
            self.msg.configure(text=text)
        except Exception:
            pass

    def cancel(self):
        # 切换/备份过程中不允许中断
        pass


class ChangeDbDialog(BaseDialog):
    """更改数据存储位置。返回规范化后的路径，取消返回 None。"""

    def __init__(self, parent, theme, current: str):
        super().__init__(parent, "更改数据存储位置", width=660, height=None, theme=theme)
        c = theme.c
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=(14, 16))

        tk.Label(body, text="填写 data.db 的完整路径；只填文件夹也可以，程序会自动补上 data.db。",
                 bg=c["surface"], fg=c["text"], font=(theme.family, 9),
                 anchor="w", justify="left").pack(fill="x")
        tk.Label(body, text="多人共用可填局域网共享目录，例如 \\\\192.168.1.10\\share\\pm\\data.db",
                 bg=c["surface"], fg=c["text_muted"], font=(theme.family, 8),
                 anchor="w", justify="left").pack(fill="x", pady=(2, 10))

        self.var = tk.StringVar(value=current)
        self.entry = styled_entry(body, theme, width=60, textvariable=self.var)
        self.entry.pack(fill="x", ipady=7)

        btns = tk.Frame(body, bg=c["surface"])
        btns.pack(fill="x", pady=(10, 0))
        PillButton(btns, "浏览本机文件夹", self._browse, kind="ghost", theme=theme,
                   font_size=9, bold=False).pack(side="left")
        PillButton(btns, "默认位置", self._use_default, kind="ghost", theme=theme,
                   font_size=9, bold=False).pack(side="left", padx=(8, 0))

        self.err = tk.Label(body, text="", bg=c["surface"], fg=c["danger"],
                            font=(theme.family, 9), anchor="w", justify="left",
                            wraplength=580)
        self.err.pack(fill="x", pady=(8, 0))

        self.add_footer_buttons("应用并重连", "取消", on_ok=self._ok)
        self.after(120, lambda: self.entry.focus_set())

    def _browse(self):
        # 父窗口必须是本对话框：主窗口此时被 grab 锁定，用它当父窗口会点不动
        d = filedialog.askdirectory(parent=self, title="选择存放 data.db 的文件夹")
        if d:
            self.var.set(os.path.join(d, "data.db"))

    def _use_default(self):
        self.var.set(str(user_config_dir() / "data.db"))

    def _ok(self):
        raw = self.var.get().strip().strip('"')
        if not raw:
            self.err.configure(text="请填写数据库路径")
            return
        if os.path.isdir(raw) or not raw.lower().endswith(".db"):
            raw = os.path.join(raw, "data.db")
        self.result = raw
        self.destroy()


class ChangePasswordDialog(BaseDialog):
    def __init__(self, parent, page, theme):
        self.page = page
        super().__init__(parent, "修改密码", width=460, height=None, theme=theme)
        c = theme.c
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=12)
        self.vars = {}
        for label, key in (("原密码", "old"), ("新密码（至少 6 位）", "new"),
                           ("确认新密码", "new2")):
            tk.Label(body, text=label, bg=c["surface"], fg=c["text_muted"],
                     font=(theme.family, 9, "bold"), anchor="w").pack(
                fill="x", pady=(8, 4))
            var = tk.StringVar()
            self.vars[key] = var
            e = styled_entry(body, theme, width=20, textvariable=var)
            e.configure(show="●")
            e.pack(fill="x", ipady=6)
        self.err = tk.Label(body, text="", bg=c["surface"], fg=c["danger"],
                            font=(theme.family, 9), anchor="w")
        self.err.pack(fill="x", pady=(8, 0))
        self.add_footer_buttons("确认修改", "取消", on_ok=self._save)

    def _save(self):
        old = self.vars["old"].get()
        new = self.vars["new"].get()
        if new != self.vars["new2"].get():
            self.err.configure(text="两次输入的新密码不一致")
            return
        try:
            DB.change_password(self.page.app.uid, old, new)
        except DatabaseError as exc:
            self.err.configure(text=str(exc))
            return
        DB.log(self.page.app.username, "修改密码")
        self.result = True
        self.destroy()


class SettingsPage(BasePage):
    title = "系统设置"
    subtitle = "外观、业务默认值与数据安全"

    def build(self):
        c = self.c
        scroll = ScrollFrame(self.content, self.theme, bg_key="bg")
        scroll.pack(fill="both", expand=True)
        wrap = scroll.body
        wrap.configure(bg=c["bg"])

        self._appearance(wrap)
        self._startup(wrap)
        self._business(wrap)
        self._data(wrap)
        self._account(wrap)
        self._about(wrap)

    # ------------------------------------------------------------ 通用
    def _section(self, parent, title: str, desc: str):
        c = self.c
        card = tk.Frame(parent, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.pack(fill="x", pady=(0, 14))
        head = tk.Frame(card, bg=c["surface"])
        head.pack(fill="x", padx=18, pady=(14, 0))
        tk.Label(head, text=title, bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold"), anchor="w").pack(anchor="w")
        if desc:
            tk.Label(head, text=desc, bg=c["surface"], fg=c["text_muted"],
                     font=(self.theme.family, 8), anchor="w").pack(anchor="w", pady=(2, 0))
        body = tk.Frame(card, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=18, pady=(10, 16))
        return body

    def _row(self, parent, label: str, var: tk.StringVar, hint: str = "", width: int = 10):
        c = self.c
        row = tk.Frame(parent, bg=c["surface"])
        row.pack(fill="x", pady=4)
        tk.Label(row, text=label, bg=c["surface"], fg=c["text"], width=14, anchor="w",
                 font=(self.theme.family, 9)).pack(side="left")
        entry = styled_entry(row, self.theme, width=width, textvariable=var)
        entry.pack(side="left", ipady=5)
        if hint:
            tk.Label(row, text=hint, bg=c["surface"], fg=c["text_muted"],
                     font=(self.theme.family, 8)).pack(side="left", padx=(10, 0))
        return entry

    # ------------------------------------------------------------ 外观
    def _appearance(self, parent):
        c = self.c
        body = self._section(parent, "外观主题", "深色适合夜间长时间使用，浅色适合白天")
        row = tk.Frame(body, bg=c["surface"])
        row.pack(fill="x")
        for key, label, desc in (("light", "浅色主题", "明亮清爽"), ("dark", "深色主题", "低亮度护眼")):
            active = self.theme.name == key
            box = tk.Frame(
                row, bg=c["primary_soft"] if active else c["surface_alt"],
                highlightbackground=c["primary"] if active else c["border"],
                highlightthickness=1, cursor="hand2",
            )
            box.pack(side="left", padx=(0, 10), ipadx=8, ipady=6)
            tk.Label(box, text=label, bg=box["bg"],
                     fg=c["primary"] if active else c["text"],
                     font=(self.theme.family, 10, "bold")).pack(anchor="w", padx=12, pady=(6, 0))
            tk.Label(box, text=desc, bg=box["bg"], fg=c["text_muted"],
                     font=(self.theme.family, 8)).pack(anchor="w", padx=12, pady=(0, 6))
            for w in (box, *box.winfo_children()):
                w.bind("<Button-1>", lambda e, k=key: self._switch_theme(k))

    def _switch_theme(self, key: str):
        if key == self.theme.name:
            return
        CONFIG.set("theme", key)
        self.app.rebuild(toast_msg="主题已切换")

    # ------------------------------------------------------------ 启动与托盘
    def _startup(self, parent):
        c = self.c
        body = self._section(parent, "启动与托盘",
                             "关掉窗口后程序可以继续在系统托盘后台运行")
        tray_ok = bool(getattr(self.app, "tray_ready", False))
        self.tray_var = tk.BooleanVar(value=bool(CONFIG.get("minimize_to_tray", True)))
        chk = tk.Checkbutton(
            body, text="点击关闭按钮时最小化到系统托盘（右键托盘图标可退出程序）",
            variable=self.tray_var, bg=c["surface"], fg=c["text"],
            activebackground=c["surface"], activeforeground=c["text"],
            selectcolor=c["surface_alt"], font=(self.theme.family, 9),
            bd=0, highlightthickness=0, cursor="hand2",
            command=self._save_tray,
        )
        chk.pack(anchor="w")
        if not tray_ok:
            try:
                chk.configure(state="disabled", cursor="arrow")
            except Exception:
                pass
            tk.Label(body, text="当前环境未能创建托盘图标，关闭窗口将直接退出程序。",
                     bg=c["surface"], fg=c["danger"], font=(self.theme.family, 8),
                     anchor="w").pack(fill="x", pady=(6, 0))

        row = tk.Frame(body, bg=c["surface"])
        row.pack(fill="x", pady=(12, 0))
        PillButton(row, "立即最小化到托盘", lambda: self.app.hide_to_tray(),
                   kind="ghost", theme=self.theme, icon="▽", font_size=9,
                   bold=False).pack(side="left")
        PillButton(row, "清除已记住的账号密码", self._clear_saved_login,
                   kind="ghost", theme=self.theme, icon="⌫", font_size=9,
                   bold=False).pack(side="left", padx=(8, 0))

        saved_user = CONFIG.get("remember_user", "") or ""
        has_pwd = bool(CONFIG.get("saved_password", ""))
        tk.Label(
            body,
            text=(f"当前已记住：{saved_user}" + ("，并已保存密码" if has_pwd else "，未保存密码")
                  if saved_user else "当前未记住任何账号。下次登录勾选「记住账号和密码」即可自动填充。"),
            bg=c["surface"], fg=c["text_muted"], font=(self.theme.family, 8),
            anchor="w",
        ).pack(fill="x", pady=(10, 0))

    def _save_tray(self):
        CONFIG.set("minimize_to_tray", bool(self.tray_var.get()))
        toast(self.winfo_toplevel(), "设置已保存", "success", self.theme)

    def _clear_saved_login(self):
        if not confirm(self.winfo_toplevel(), "清除已记住的账号密码",
                       "清除后下次登录需要重新输入账号和密码。确定清除吗？",
                       self.theme, "清除", danger=True):
            return
        CONFIG.update({
            "remember_user": "",
            "saved_password": "",
            "remember_password": False,
        })
        self.app.rebuild(toast_msg="已清除记住的账号密码")

    # ------------------------------------------------------------ 业务
    def _business(self, parent):
        c = self.c
        body = self._section(parent, "业务默认值",
                             "新建项目时自动填充，可在单个项目中单独调整")
        self.rate_var = tk.StringVar(
            value=f"{float(CONFIG.get('default_bonus_rate', 0.05) or 0.05) * 100:g}")
        self._row(body, "默认奖金比例", self.rate_var, "单位：%", width=8)

        self.prefix_var = tk.StringVar(value=CONFIG.get("seq_prefix", "XM") or "XM")
        self._row(body, "项目序号前缀", self.prefix_var, "例如 XM-2026-0001", width=10)

        rule = tk.Frame(body, bg=c["surface_alt"])
        rule.pack(fill="x", pady=(12, 0))
        tk.Label(
            rule,
            text="奖金规则：先完成承担业绩，超出部分才计提。\n"
                 "项目奖金 =（累计项目金额 − 承担业绩）× 奖金比例；\n"
                 "承担业绩在「用户管理」中按人设置，也可在「业绩考核」页按年度单独调整。",
            bg=c["surface_alt"], fg=c["text_muted"], font=(self.theme.family, 8),
            justify="left", anchor="w",
        ).pack(fill="x", padx=14, pady=10)

        btn_row = tk.Frame(body, bg=c["surface"])
        btn_row.pack(fill="x", pady=(12, 0))
        PillButton(btn_row, "保存设置", self._save_business, kind="primary",
                   theme=self.theme, icon="✓").pack(side="left")

    def _save_business(self):
        try:
            rate = float(self.rate_var.get().strip() or 0)
        except ValueError:
            alert(self.winfo_toplevel(), "默认奖金比例必须是数字", "校验失败",
                  self.theme, "error")
            return
        if not (0 <= rate <= 100):
            alert(self.winfo_toplevel(), "默认奖金比例应在 0 ~ 100 之间", "校验失败",
                  self.theme, "error")
            return
        prefix = self.prefix_var.get().strip() or "XM"
        CONFIG.set("default_bonus_rate", rate / 100.0)
        CONFIG.set("seq_prefix", prefix)
        DB.log(self.app.username, "修改业务参数", f"默认比例 {rate:g}%，前缀 {prefix}")
        toast(self.winfo_toplevel(), "设置已保存", "success", self.theme)

    # ------------------------------------------------------------ 数据
    def _data(self, parent):
        c = self.c
        body = self._section(
            parent, "数据存储",
            "数据库可放在本机，也可填写局域网共享路径（如 \\\\192.168.1.10\\share\\pm\\data.db）"
        )
        path_lbl = tk.Label(
            body, text=str(DB.path), bg=c["surface_alt"], fg=c["text"],
            font=(self.theme.family, 9), anchor="w", padx=10, pady=8,
            justify="left", wraplength=760,
        )
        path_lbl.pack(fill="x", pady=(0, 4))

        try:
            size = os.path.getsize(str(DB.path))
            size_text = f"{size / 1024:.0f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} MB"
        except OSError:
            size_text = "—"
        tk.Label(
            body,
            text=f"当前文件大小 {size_text}。首次启动时已选择存放位置，可随时在此更改；"
                 "更换位置前建议先「备份数据库」。",
            bg=c["surface"], fg=c["text_muted"], font=(self.theme.family, 8),
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        row = tk.Frame(body, bg=c["surface"])
        row.pack(fill="x")
        PillButton(row, "更改存储位置", self._change_db, kind="ghost", theme=self.theme,
                   icon="⇄", font_size=9, bold=False).pack(side="left")
        PillButton(row, "备份数据库", self._backup, kind="ghost", theme=self.theme,
                   icon="⤓", font_size=9, bold=False).pack(side="left", padx=(8, 0))
        PillButton(row, "恢复备份", self._restore, kind="danger", theme=self.theme,
                   icon="⤒", font_size=9, bold=False).pack(side="left", padx=(8, 0))
        PillButton(row, "打开所在文件夹", self._open_folder, kind="ghost",
                   theme=self.theme, icon="▤", font_size=9, bold=False).pack(
            side="left", padx=(8, 0))

        info = DB.stats()
        stat_row = tk.Frame(body, bg=c["surface"])
        stat_row.pack(fill="x", pady=(12, 0))
        tk.Label(stat_row, text=f"数据库内共有 {info['projects']} 个项目、"
                                f"{info['todos']} 条待办、"
                                f"{len(DB.list_users())} 个账号",
                 bg=c["surface"], fg=c["text_muted"], font=(self.theme.family, 8)
                 ).pack(side="left")

    # ------------------------------------------------------------ 异步执行
    def _run_async(self, title: str, work, done=None, fail=None):
        """后台线程执行耗时操作，主线程用 after 轮询，界面不冻结。"""
        busy = BusyDialog(self.winfo_toplevel(), self.theme, title)
        result: dict = {}
        app = self.app

        def runner():
            try:
                result["value"] = work()
            except BaseException as exc:  # noqa: BLE001
                result["error"] = exc

        th = threading.Thread(target=runner, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                app.root.after(120, poll)
                return
            try:
                busy.destroy()
            except Exception:
                pass
            err = result.get("error")
            if err is not None:
                handler = fail or (lambda e: alert(
                    app.root, f"操作失败：{e}", "错误", self.theme, "error"))
                handler(err)
            elif done:
                done(result.get("value"))

        app.root.after(150, poll)
        # 超过 8 秒还没结束，多半是网络路径慢，给用户一个解释
        def slow_hint():
            try:
                if busy.winfo_exists():
                    busy.set_text(title.replace("…", "") + "\n仍在连接，目标可能位于网络共享盘，请耐心等待…")
            except Exception:
                pass
        app.root.after(8000, slow_hint)

    @staticmethod
    def _friendly_db_error(exc: BaseException) -> str:
        s = str(exc)
        low = s.lower()
        if isinstance(exc, PermissionError) or "permission" in low or "拒绝访问" in s:
            return ("目标文件夹没有写入权限。请换一个位置，"
                    "不要使用 C:\\Program Files 等系统目录，共享目录需开放写权限。")
        if "unable to open database file" in low:
            return ("无法在该位置打开数据库：可能是文件夹不存在、无写入权限，"
                    "或网络共享地址不可访问。")
        if "disk i/o" in low or "io error" in low:
            return "磁盘或网络共享读写异常，请检查共享目录是否可访问、网络是否稳定。"
        if "database is locked" in low:
            return "数据库正被其他程序或其他人占用，请稍后重试。"
        return s

    # ------------------------------------------------------------ 数据操作
    def _change_db(self):
        dlg = ChangeDbDialog(self.winfo_toplevel(), self.theme, str(DB.path))
        target = dlg.show()
        if not target:
            return
        if os.path.normcase(target) == os.path.normcase(str(DB.path)):
            toast(self.winfo_toplevel(), "路径没有变化", "info", self.theme)
            return
        # 对话框已销毁，这里才执行切换，避免在弹窗回调里嵌套销毁 + 再弹窗
        self._apply_db_path(target)

    def _apply_db_path(self, target: str):
        exists = os.path.exists(target)
        msg = ("该位置已有数据库文件，将直接连接其中的数据。\n"
               if exists else
               "该位置没有数据库，将新建空数据库并创建默认管理员（admin / admin123）。\n")
        if not confirm(self.winfo_toplevel(), "确认切换数据源",
                       msg + f"路径：{target}\n\n切换后界面会重新加载，当前登录状态保留。",
                       self.theme, "切换"):
            return
        old = str(DB.path)

        def work():
            parent = os.path.dirname(target)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent, exist_ok=True)
            if parent:
                probe = os.path.join(parent, f".pm_write_{os.getpid()}")
                with open(probe, "w", encoding="utf-8") as f:
                    f.write("ok")
                os.remove(probe)
            DB.close()
            DB.connect(target)
            DB.seed_admin()
            return target

        def done(_):
            CONFIG.set("db_path", target)
            try:
                DB.log(self.app.username, "切换数据源", f"{old} -> {target}")
            except Exception:
                pass
            self.app.rebuild(toast_msg="数据源已切换")

        def fail(exc):
            # 回滚到原库，避免连接处于半关闭状态
            try:
                DB.close()
            except Exception:
                pass
            try:
                DB.connect(old)
                CONFIG.set("db_path", old)
            except Exception:
                pass
            alert(self.winfo_toplevel(),
                  f"切换失败，已恢复到原数据源。\n\n原因：{self._friendly_db_error(exc)}",
                  "切换失败", self.theme, "error")

        self._run_async("正在连接新的数据源…", work, done, fail)

    def _backup(self):
        default_name = f"项目数据备份_{dt.datetime.now():%Y%m%d_%H%M%S}.db"
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="备份数据库", defaultextension=".db",
            initialfile=default_name, filetypes=[("数据库文件", "*.db")],
        )
        if not path:
            return

        def work():
            DB.conn.commit()
            shutil.copy2(DB.path, path)
            return path

        def done(_):
            try:
                DB.log(self.app.username, "备份数据库", path)
            except Exception:
                pass
            toast(self.winfo_toplevel(), "备份完成", "success", self.theme)

        def fail(exc):
            alert(self.winfo_toplevel(), f"备份失败：{self._friendly_db_error(exc)}",
                  "备份失败", self.theme, "error")

        self._run_async("正在备份数据库…", work, done, fail)

    def _restore(self):
        path = filedialog.askopenfilename(
            parent=self.winfo_toplevel(), title="选择备份文件",
            filetypes=[("数据库文件", "*.db"), ("所有文件", "*.*")],
        )
        if not path:
            return
        if not confirm(self.winfo_toplevel(), "恢复备份",
                       "恢复将覆盖当前数据库中的全部数据，且不可撤销。\n"
                       "建议先执行一次备份。确定继续吗？", self.theme, "恢复",
                       danger=True):
            return
        current = str(DB.path)

        def work():
            DB.close()
            shutil.copy2(path, current)
            DB.connect(current)

        def done(_):
            self.app.rebuild(toast_msg="数据已恢复")

        def fail(exc):
            try:
                DB.close()
            except Exception:
                pass
            try:
                DB.connect(current)
            except Exception:
                pass
            alert(self.winfo_toplevel(), f"恢复失败：{self._friendly_db_error(exc)}",
                  "恢复失败", self.theme, "error")

        self._run_async("正在恢复数据库…", work, done, fail)

    def _open_folder(self):
        try:
            os.startfile(os.path.dirname(os.path.abspath(str(DB.path))))  # type: ignore
        except Exception as exc:
            alert(self.winfo_toplevel(), f"无法打开文件夹：{exc}", "提示", self.theme)

    # ------------------------------------------------------------ 账号
    def _account(self, parent):
        c = self.c
        body = self._section(parent, "账号安全", "定期修改密码可提升账号安全性")
        info = tk.Frame(body, bg=c["surface"])
        info.pack(fill="x", pady=(0, 10))
        tk.Label(info, text=f"当前账号：{self.app.username}　"
                            f"角色：{ROLES.get(self.app.current_user.get('role'), '普通用户')}",
                 bg=c["surface"], fg=c["text"], font=(self.theme.family, 9)).pack(side="left")
        PillButton(body, "修改密码", self._change_pwd, kind="ghost", theme=self.theme,
                   icon="⚿", font_size=9, bold=False).pack(anchor="w")

    def _change_pwd(self):
        dlg = ChangePasswordDialog(self.winfo_toplevel(), self, self.theme)
        if dlg.show():
            toast(self.winfo_toplevel(), "密码修改成功", "success", self.theme)

    # ------------------------------------------------------------ 关于
    def _about(self, parent):
        c = self.c
        body = self._section(parent, "关于软件", "")
        tk.Label(body, text=f"{APP_NAME}  v{APP_VERSION}", bg=c["surface"],
                 fg=c["text"], font=(self.theme.family, 11, "bold"), anchor="w"
                 ).pack(anchor="w")
        tk.Label(
            body,
            text="项目台账 · 序号编号 · 奖金测算 · 待办管理 · 多人权限\n"
                 "数据保存在本地 SQLite 数据库，支持局域网共享与手动备份。",
            bg=c["surface"], fg=c["text_muted"], font=(self.theme.family, 9),
            justify="left", anchor="w",
        ).pack(anchor="w", pady=(6, 0))
