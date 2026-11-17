"""自检：托盘图标、关闭到托盘、恢复窗口、记住账号密码。

用临时配置和临时数据库，不会污染用户真实数据。
运行后退出码 0 表示全部通过。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_tray_cfg_")) / "config.json"),
)

import ctypes  # noqa: E402
import tkinter as tk  # noqa: E402

from PIL import ImageGrab  # noqa: E402

from app.config import CONFIG  # noqa: E402
from app.secure import unprotect  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_tray_db_")) / "data.db"
CONFIG.set("db_path", str(TMP_DB))
CONFIG.set("db_configured", True)
CONFIG.set("theme", "light")
CONFIG.set("remember_user", "")
CONFIG.set("remember_password", False)
CONFIG.set("saved_password", "")
CONFIG.set("tray_hint_shown", True)   # 不弹气泡，避免遮挡截图

import app.ui.first_run as first_run  # noqa: E402

first_run.DatabaseSetupDialog.show = lambda self: str(TMP_DB)

import main as main_mod  # noqa: E402

report: dict = {}
shot_dir = ROOT / "_selftest"
shot_dir.mkdir(exist_ok=True)


def frame(widget) -> int:
    try:
        return int(widget.wm_frame(), 16)
    except Exception:
        return 0


def main() -> int:
    app = main_mod.App()
    root = app.root
    user32 = ctypes.windll.user32

    def step1():
        report["tray_ready"] = app.tray_ready
        report["login_view"] = app.login is not None
        report["pwd_prefill_empty"] = (app.login.pwd_var.get() == "") if app.login else None
        report["root_viewable"] = bool(root.winfo_viewable())
        # 填账号密码并勾选记住
        app.login.user_var.set("admin")
        app.login.pwd_var.set("admin123")
        app.login.remember.set(True)
        app.login.do_login()
        root.after(700, step2)

    frame_of_root = 0

    def step2():
        report["logged_in"] = app.current_user is not None
        report["saved_user"] = CONFIG.get("remember_user")
        report["remember_flag"] = CONFIG.get("remember_password")
        report["pwd_roundtrip_ok"] = (
            unprotect(str(CONFIG.get("saved_password") or "")) == "admin123")
        report["saved_pwd_is_cipher"] = not str(
            CONFIG.get("saved_password") or "").endswith("admin123")
        # 关闭窗口 -> 应收进托盘而不是退出
        app._on_close()
        root.after(600, step3)

    def step3():
        report["hidden_after_close"] = not bool(root.winfo_viewable())
        report["tray_still_ok"] = app.tray_ready
        report["root_exists"] = bool(root.winfo_exists())
        try:
            ImageGrab.grab(bbox=(
                root.winfo_screenwidth() - 420, root.winfo_screenheight() - 90,
                root.winfo_screenwidth(), root.winfo_screenheight(),
            )).save(shot_dir / "tray_area.png")
        except Exception as exc:
            report["shot_err"] = str(exc)
        # 走真实的托盘事件链路：托盘线程 -> 事件队列 -> 主线程恢复窗口
        app.tray._events.put(("show",))
        root.after(700, step4)

    def step4():
        report["visible_after_restore"] = bool(root.winfo_viewable())
        try:
            ImageGrab.grab(all_screens=True).save(shot_dir / "restored.png")
        except Exception as exc:
            report["shot_err2"] = str(exc)
        # 重新打开登录页，验证密码自动填充
        app.logout()
        root.after(500, step5)

    def step5():
        lv = app.login
        report["prefill_user"] = lv.user_var.get() if lv else ""
        report["prefill_pwd"] = lv.pwd_var.get() if lv else ""
        report["prefill_checked"] = bool(lv.remember.get()) if lv else None
        # 走真实的托盘「退出程序」事件
        app.tray._events.put(("quit",))
        root.after(1500, lambda: report.update({"quit_timeout": True}))

    root.after(600, step1)
    root.mainloop()

    print("=" * 52)
    for k, v in report.items():
        print(f"{k}: {v}")
    print("=" * 52)
    ok = (
        report.get("tray_ready") is True
        and report.get("logged_in") is True
        and report.get("saved_user") == "admin"
        and report.get("pwd_roundtrip_ok") is True
        and report.get("saved_pwd_is_cipher") is True
        and report.get("hidden_after_close") is True
        and report.get("tray_still_ok") is True
        and report.get("visible_after_restore") is True
        and report.get("prefill_user") == "admin"
        and report.get("prefill_pwd") == "admin123"
        and report.get("prefill_checked") is True
    )
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
