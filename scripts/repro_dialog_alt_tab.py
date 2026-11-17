"""复现：对话框打开时切到别的程序再切回来，对话框是否被主窗口盖住。

用记事本当「别的程序」，模拟用户 Alt+Tab / 点任务栏。
判定方式用 WindowFromPoint 看对话框中心点实际命中的是哪个窗口。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_at_cfg_")) / "config.json"),
)

import ctypes  # noqa: E402
import ctypes.wintypes as w  # noqa: E402
import subprocess  # noqa: E402

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_at_db_")) / "data.db"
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


def root_of(h: int) -> int:
    GA_ROOT = 2
    return u.GetAncestor(h, GA_ROOT) or h


def probe(dlg) -> dict:
    """对话框中心点最上层是哪个窗口。"""
    cx = dlg.winfo_rootx() + dlg.winfo_width() // 2
    cy = dlg.winfo_rooty() + dlg.winfo_height() // 2
    hit = root_of(u.WindowFromPoint(w.POINT(cx, cy)))
    d = hwnd(dlg)
    return {"hit": hit, "dlg": d, "on_top": hit == d,
            "visible": bool(u.IsWindowVisible(d))}


def main() -> int:
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    root = app.root
    app.on_login(DB.authenticate("admin", "admin123"))
    root_hwnd = hwnd(root)

    note = {"proc": None, "hwnd": 0}

    def start_notepad():
        note["proc"] = subprocess.Popen(["notepad.exe"])
        for _ in range(30):
            time.sleep(0.2)
            h = u.FindWindowW("Notepad", None) or u.FindWindowW(None, "无标题 - 记事本")
            if h:
                note["hwnd"] = h
                break

    def open_dialog():
        app.navigate("projects")
        root.after(600, lambda: app.main._pages["projects"].new_project())
        root.after(1800, step_dialog_open)

    def step_dialog_open():
        dlg = captured.get("dlg")
        report["1_打开后"] = probe(dlg)
        start_notepad()
        report["notepad_hwnd"] = note["hwnd"]
        if note["hwnd"]:
            u.SetForegroundWindow(note["hwnd"])
        root.after(1200, step_back)

    def step_back():
        dlg = captured.get("dlg")
        report["2_切到记事本后"] = probe(dlg)
        # 模拟点任务栏回到本程序：Windows 会拒绝后台进程直接抢前台，
        # 先按一下 Alt 解除前台锁定（与用户 Alt+Tab 的效果一致）
        try:
            u.keybd_event(0x12, 0, 0, 0)
            time.sleep(0.05)
            u.SetForegroundWindow(root_hwnd)
            u.keybd_event(0x12, 0, 2, 0)
        except Exception:
            pass
        root.after(1500, step_check)

    def step_check():
        dlg = captured.get("dlg")
        report["3_切回来1.5秒后"] = probe(dlg)
        report["root_foreground"] = u.GetForegroundWindow() == root_hwnd
        report["_wake_calls"] = getattr(dlg, "_wake_count", "n/a")
        # 手动提升一次：看是「没触发」还是「触发了但无效」
        try:
            dlg._do_lift()
        except Exception as exc:  # noqa: BLE001
            report["manual_lift_err"] = str(exc)
        root.after(300, step_after_manual)

    def step_after_manual():
        dlg = captured.get("dlg")
        report["4_手动提升后"] = probe(dlg)
        from PIL import ImageGrab
        ImageGrab.grab(all_screens=True).save(
            str(ROOT / "_selftest_alt_tab.png"))
        root.after(300, finish)

    def finish():
        dlg = captured.get("dlg")
        try:
            if dlg and dlg.winfo_exists():
                dlg.destroy()
        except Exception:
            pass
        if note["proc"]:
            subprocess.run(["taskkill", "/PID", str(note["proc"].pid), "/F"],
                           capture_output=True)
        for k, v in report.items():
            print(f"{k}: {v}")
        ok = report.get("3_切回来1.5秒后", {}).get("on_top")
        print("RESULT:", "PASS 对话框仍在最前" if ok else "FAIL 对话框被主窗口盖住")
        app.quit_app()

    root.after(800, open_dialog)
    root.after(20000, lambda: root.destroy())
    root.mainloop()
    return 0 if report.get("3_切回来1.5秒后", {}).get("on_top") else 1


if __name__ == "__main__":
    raise SystemExit(main())
