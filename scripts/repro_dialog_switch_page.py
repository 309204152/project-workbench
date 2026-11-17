"""复现：对话框打开时切换左侧页面，对话框是否消失。

三个场景：新建项目、新建待办、业绩考核-设置承担业绩。
每步记录窗口是否存在 / Win32 层面是否可见 / grab 归属。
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
    str(Path(tempfile.mkdtemp(prefix="pm_sw_cfg_")) / "config.json"),
)

import ctypes  # noqa: E402
import ctypes.wintypes as w  # noqa: E402

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_sw_db_")) / "data.db"
CONFIG.set("db_path", str(TMP_DB))
CONFIG.set("db_configured", True)
CONFIG.set("theme", "light")
CONFIG.set("minimize_to_tray", False)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(TMP_DB)

import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402
import app.widgets as widgets_mod  # noqa: E402

u = ctypes.windll.user32
report: dict = {}
captured: dict = {}

_orig_show = widgets_mod.BaseDialog.show


def show_capture(self):
    captured["dlg"] = self
    return _orig_show(self)


widgets_mod.BaseDialog.show = show_capture


def hwnd(widget) -> int:
    try:
        return int(widget.wm_frame(), 16)
    except Exception:
        return 0


def snap(tag: str) -> dict:
    dlg = captured.get("dlg")
    alive = bool(dlg and dlg.winfo_exists())
    info = {
        "exists": alive,
        "tk_viewable": bool(dlg.winfo_viewable()) if alive else False,
        "native_visible": bool(u.IsWindowVisible(hwnd(dlg))) if alive else False,
        "grab": str(dlg.grab_current()) if alive else "-",
    }
    report[tag] = info
    print(f"[{tag}] {info}")
    return info


def main() -> int:
    app = main_mod.App()
    if app.tray:
        app.tray.stop()          # 先停线程再丢引用，避免 ctypes 回调被回收
    app.tray = None
    root = app.root
    app.on_login(DB.authenticate("admin", "admin123"))

    def close_dlg():
        dlg = captured.get("dlg")
        try:
            if dlg and dlg.winfo_exists():
                dlg.cancel()
        except Exception:
            pass

    # ---------------- 场景 1：新建项目 ----------------
    def open_projects():
        app.navigate("projects")
        root.after(600, lambda: app.main._pages["projects"].new_project())
        root.after(1800, after_projects_open)

    def after_projects_open():
        snap("1_新建项目_已打开")
        app.navigate("todos")            # 用户点左侧导航切页
        root.after(800, after_switch_todos)

    def after_switch_todos():
        snap("2_切到待办页后")
        app.navigate("projects")
        root.after(800, after_back_projects)

    def after_back_projects():
        snap("3_切回项目页后")
        close_dlg()
        root.after(400, open_todos)

    # ---------------- 场景 2：新建待办 ----------------
    def open_todos():
        app.navigate("todos")
        root.after(600, lambda: app.main._pages["todos"].new_todo())
        root.after(1800, after_todos_open)

    def after_todos_open():
        snap("4_新建待办_已打开")
        app.navigate("dashboard")
        root.after(800, after_switch_dash)

    def after_switch_dash():
        snap("5_切到仪表盘后")
        close_dlg()
        root.after(400, open_perf)

    # ---------------- 场景 3：设置承担业绩 ----------------
    def open_perf():
        app.navigate("performance")

        def do_it():
            page = app.main._pages["performance"]
            tree = getattr(page, "tree", None)
            if tree is not None:
                kids = tree.get_children()
                if kids:
                    tree.selection_set(kids[0])
                    tree.focus(kids[0])
            page.set_target()

        root.after(700, do_it)
        root.after(1900, after_perf_open)

    def after_perf_open():
        snap("6_设置业绩_已打开")
        app.navigate("projects")
        root.after(800, after_perf_switch)

    def after_perf_switch():
        snap("7_切走业绩页后")
        close_dlg()
        root.after(300, finish)

    def finish():
        print("-" * 50)
        for k, v in report.items():
            print(f"{k}: {v}")
        bad = [k for k, v in report.items() if not v["native_visible"]]
        print("消失的环节:", bad or "无")
        print("RESULT:", "PASS 对话框全程保持可见" if not bad else "FAIL 对话框消失")
        app.quit_app()

    root.after(600, open_projects)
    root.after(20000, lambda: root.destroy())      # 兜底
    root.mainloop()
    return 0 if not [k for k, v in report.items() if not v["native_visible"]] else 1


if __name__ == "__main__":
    raise SystemExit(main())
