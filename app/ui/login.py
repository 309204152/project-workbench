"""登录界面。"""
from __future__ import annotations

import tkinter as tk

from ..config import APP_NAME, APP_VERSION, CONFIG
from ..db import DB, DatabaseError
from ..secure import protect, unprotect
from ..theme import THEME, Theme
from ..widgets import PillButton, alert, toast


def _gradient(canvas: tk.Canvas, w: int, h: int, c1: str, c2: str, steps: int = 160):
    """在画布上绘制线性渐变背景。"""
    def rgb(hx):
        hx = hx.lstrip("#")
        return tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))

    r1, g1, b1 = rgb(c1)
    r2, g2, b2 = rgb(c2)
    canvas.delete("grad")
    for i in range(steps):
        t = i / max(1, steps - 1)
        col = f"#{int(r1 + (r2 - r1) * t):02x}{int(g1 + (g2 - g1) * t):02x}{int(b1 + (b2 - b1) * t):02x}"
        x0 = w * i / steps
        x1 = w * (i + 1) / steps + 1
        canvas.create_rectangle(x0, 0, x1, h, fill=col, outline="", tags="grad")


class LoginView(tk.Frame):
    def __init__(self, master, app, theme: Theme | None = None):
        self.app = app
        self.theme = theme or THEME
        c = self.theme.c
        super().__init__(master, bg=c["bg"])
        self._err_job = None
        self._build()

    # ------------------------------------------------------------ 布局
    def _build(self):
        c = self.theme.c
        self.grid_columnconfigure(0, weight=0, minsize=520)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---------------- 左侧品牌区 ----------------
        left = tk.Canvas(self, highlightthickness=0, bd=0, width=520)
        left.grid(row=0, column=0, sticky="nsew")
        self._left_canvas = left

        def draw_left(_=None):
            w, h = left.winfo_width(), left.winfo_height()
            if w < 10:
                return
            _gradient(left, w, h, c["primary"], "#7C3AED")
            left.delete("deco")
            # 装饰圆
            left.create_oval(w - 210, -90, w + 120, 240, fill="", outline="#FFFFFF",
                             width=1, tags="deco", stipple="gray50")
            left.create_oval(-140, h - 240, 40, h + 60, fill="", outline="#FFFFFF",
                             width=1, tags="deco", stipple="gray50")
            left.create_text(60, 84, text="◆", fill="#FFFFFF", font=(self.theme.family, 22),
                             anchor="w", tags="deco")
            left.create_text(96, 86, text=APP_NAME, fill="#FFFFFF",
                             font=(self.theme.family, 17, "bold"), anchor="w", tags="deco")
            left.create_text(60, h * 0.36, text="把项目、金额与奖金\n算得清清楚楚", fill="#FFFFFF",
                             font=(self.theme.family, 26, "bold"), anchor="w",
                             justify="left", tags="deco")
            left.create_text(60, h * 0.36 + 100, text="工作待办 · 项目台账 · 奖金测算 · 多人协作",
                             fill="#EDEBFF", font=(self.theme.family, 11), anchor="w",
                             tags="deco")
            # 特性清单
            feats = [
                "项目序号自动编号，支持自定义前缀",
                "奖金 = 项目金额 × 奖金比例，实时计算",
                "待办优先排序、逾期高亮提醒",
                "多账号登录，按角色隔离数据权限",
            ]
            y0 = h * 0.36 + 160
            for i, f in enumerate(feats):
                y = y0 + i * 34
                left.create_oval(62, y - 4, 70, y + 4, fill="#FFFFFF", outline="",
                                 tags="deco")
                left.create_text(84, y, text=f, fill="#F0EEFF",
                                 font=(self.theme.family, 10), anchor="w", tags="deco")
            left.create_text(60, h - 52, text=f"版本 {APP_VERSION}   ·   本地数据存储，安全可控",
                             fill="#DCD8FF", font=(self.theme.family, 9), anchor="w",
                             tags="deco")

        left.bind("<Configure>", draw_left)
        self._draw_left = draw_left

        # ---------------- 右侧表单区 ----------------
        right = tk.Frame(self, bg=c["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        # 主题切换
        topbar = tk.Frame(right, bg=c["bg"])
        topbar.place(relx=1.0, y=18, anchor="ne", x=-24)
        theme_btn = tk.Label(
            topbar, text="☾  深色" if self.theme.name == "light" else "☀  浅色",
            bg=c["bg"], fg=c["text_muted"], cursor="hand2",
            font=(self.theme.family, 9), padx=10, pady=5,
        )
        theme_btn.pack()
        theme_btn.bind("<Button-1>", lambda e: self.app.toggle_theme())
        theme_btn.bind("<Enter>", lambda e: theme_btn.configure(fg=c["primary"]))
        theme_btn.bind("<Leave>", lambda e: theme_btn.configure(fg=c["text_muted"]))

        card = tk.Frame(right, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center", width=400)

        box = tk.Frame(card, bg=c["surface"])
        box.pack(fill="both", expand=True, padx=40, pady=34)

        tk.Label(box, text="欢迎回来", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 20, "bold"), anchor="w").pack(fill="x")
        tk.Label(box, text="登录后开始管理你的项目与奖金", bg=c["surface"],
                 fg=c["text_muted"], font=(self.theme.family, 10), anchor="w"
                 ).pack(fill="x", pady=(6, 24))

        # 用户名
        tk.Label(box, text="账号", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w").pack(fill="x")
        self.user_var = tk.StringVar(value=CONFIG.get("remember_user", ""))
        self.user_entry = self._make_entry(box, self.user_var)
        self.user_entry.pack(fill="x", ipady=7, pady=(6, 16))

        # 密码
        tk.Label(box, text="密码", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w").pack(fill="x")
        self.saved_pwd = ""
        if CONFIG.get("remember_password"):
            self.saved_pwd = unprotect(str(CONFIG.get("saved_password") or ""))
        self.pwd_var = tk.StringVar(value=self.saved_pwd)
        self.pwd_entry = self._make_entry(box, self.pwd_var, show="●")
        self.pwd_entry.pack(fill="x", ipady=7, pady=(6, 10))

        # 记住账号和密码
        # 只有真正存下了密码才默认勾选；仅有账号时不勾，避免误解
        remember_on = bool(self.saved_pwd) or bool(CONFIG.get("remember_password"))
        self.remember = tk.BooleanVar(value=remember_on)
        chk_row = tk.Frame(box, bg=c["surface"])
        chk_row.pack(fill="x")
        chk = tk.Checkbutton(
            chk_row, text="记住账号和密码", variable=self.remember, bg=c["surface"],
            fg=c["text_muted"], activebackground=c["surface"], activeforeground=c["text"],
            selectcolor=c["surface_alt"], font=(self.theme.family, 9),
            bd=0, highlightthickness=0, cursor="hand2",
        )
        chk.pack(side="left")
        self.remember.set(remember_on)
        tk.Label(chk_row, text="密码经本机凭据加密后保存", bg=c["surface"],
                 fg=c["text_muted"], font=(self.theme.family, 8)).pack(side="right")

        self.err = tk.Label(box, text="", bg=c["surface"], fg=c["danger"],
                            font=(self.theme.family, 9), anchor="w")
        self.err.pack(fill="x", pady=(6, 0))

        self.login_btn = PillButton(box, "登 录", self.do_login, kind="primary",
                                    theme=self.theme, pady=10, font_size=11)
        self.login_btn.pack(fill="x", pady=(10, 0))

        hint = "首次使用：账号 admin，密码 admin123"
        # 只有管理员一个账号时仍按首次使用提示，避免新用户不知道初始密码
        if DB.user_count() > 1:
            hint = "忘记密码请联系管理员重置"
        tk.Label(box, text=hint, bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 8)).pack(pady=(16, 0))

        for w in (self.user_entry, self.pwd_entry):
            w.bind("<Return>", lambda e: self.do_login())
        self.user_entry.bind("<Down>", lambda e: self.pwd_entry.focus_set())
        if self.user_var.get():
            self.pwd_entry.focus_set()
        else:
            self.user_entry.focus_set()

        self.after(50, lambda: self.focus_set())

    def _make_entry(self, master, var, show=None):
        c = self.theme.c
        e = tk.Entry(
            master, textvariable=var, bg=c["surface_alt"], fg=c["text"],
            insertbackground=c["text"], relief="flat", bd=0,
            highlightthickness=1, highlightbackground=c["border"],
            highlightcolor=c["primary"], font=(self.theme.family, 11),
        )
        if show:
            e.configure(show=show)
        return e

    # ------------------------------------------------------------ 行为
    def do_login(self):
        username = self.user_var.get().strip()
        password = self.pwd_var.get()
        if not username:
            self._show_error("请输入账号")
            self.user_entry.focus_set()
            return
        if not password:
            self._show_error("请输入密码")
            self.pwd_entry.focus_set()
            return
        try:
            user = DB.authenticate(username, password)
        except DatabaseError as exc:
            self._show_error(str(exc))
            return
        except Exception as exc:
            self._show_error(f"登录异常：{exc}")
            return

        if not user:
            self._show_error("账号或密码不正确")
            self.pwd_var.set("")
            self.pwd_entry.focus_set()
            return

        if self.remember.get():
            token = protect(password)
            CONFIG.update({
                "remember_user": username,
                "saved_password": token,
                # 加密失败（极少数环境）时只记住账号，不落明文
                "remember_password": bool(token),
            })
        else:
            CONFIG.update({
                "remember_user": "",
                "saved_password": "",
                "remember_password": False,
            })
        DB.log(username, "登录", f"角色 {user.get('role')}")
        self.login_btn.set_text("登录中…")
        self.after(120, lambda: self.app.on_login(user))

    def _show_error(self, msg: str):
        self.err.configure(text=f"  {msg}")
        if self._err_job:
            try:
                self.after_cancel(self._err_job)
            except Exception:
                pass
        self._err_job = self.after(4000, lambda: self.err.configure(text=""))
