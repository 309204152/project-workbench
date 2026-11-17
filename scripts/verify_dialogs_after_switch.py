"""验证全部对话框：切到别的程序再切回来，是否仍浮在主窗口之上。

覆盖：新建项目 / 新建待办 / 设置承担业绩 / 新增用户 / 修改密码。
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
    str(Path(tempfile.mkdtemp(prefix="pm_ad_cfg_")) / "config.json"),
)

import ctypes  # noqa: E402
import ctypes.wintypes as w  # noqa: E402
import subprocess  # noqa: E402

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_ad_db_")) / "data.db"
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
results: dict = {}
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


def probe(dlg) -> dict:
    cx = dlg.winfo_rootx() + dlg.winfo_width() // 2
    cy = dlg.winfo_rooty() + dlg.winfo_height() // 2
    hit = u.GetAncestor(u.WindowFromPoint(w.POINT(cx, cy)), 2)
    return {"on_top": int(hit or 0) == hwnd(dlg), "alive": bool(dlg.winfo_exists())}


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
        for _ in range(25):
            time.sleep(0.2)
            h = u.FindWindowW("Notepad", None) or u.FindWindowW(None, "无标题 - 记事本")
            if h:
                note["hwnd"] = h
                break

    def activate_app():
        u.keybd_event(0x12, 0, 0, 0)
        time.sleep(0.05)
        u.SetForegroundWindow(root_hwnd)
        u.keybd_event(0x12, 0, 2, 0)

    # 每个场景：打开 -> 切走 -> 切回 -> 检查 -> 关闭 -> 下一个
    def open_perf_target():
        app.navigate("performance")
        page = app.main._pages["performance"]
        tree = getattr(page, "tree", None)
        if tree is not None:
            kids = tree.get_children()
            if kids:
                tree.selection_set(kids[0])
                tree.focus(kids[0])
        page.set_target()

    scenarios = [
        ("新建项目", lambda: (app.navigate("projects"),
                          app.main._pages["projects"].new_project())),
        ("新建待办", lambda: (app.navigate("todos"),
                          app.main._pages["todos"].new_todo())),
        ("新增用户", lambda: (app.navigate("users"),
                          app.main._pages["users"].new_user())),
        ("设置承担业绩", open_perf_target),
        ("修改密码", lambda: (app.navigate("settings"),
                          app.main._pages["settings"]._change_pwd())),
    ]

    def run_scenario(idx: int):
        if idx >= len(scenarios):
            return finish()
        name, opener = scenarios[idx]
        print(f"--- {name} ---")
        # 必须先注册回调再调用 opener：opener 会阻塞在 wait_window 里
        root.after(700, lambda: step1(idx, name))
        opener()

    def step1(idx, name):
        dlg = captured.get("dlg")
        results[name] = {"before": probe(dlg)}
        start_notepad()
        if note["hwnd"]:
            u.SetForegroundWindow(note["hwnd"])
        root.after(800, lambda: step2(idx, name))

    def step2(idx, name):
        dlg = captured.get("dlg")
        results[name]["away"] = probe(dlg)
        activate_app()
        root.after(1400, lambda: step3(idx, name))

    def step3(idx, name):
        dlg = captured.get("dlg")
        results[name]["back"] = probe(dlg)
        try:
            graspee = dlg.grab_current()
            results[name]["grab_kept"] = str(graspee) == str(dlg)
        except Exception:
            results[name]["grab_kept"] = False
        try:
            if dlg and dlg.winfo_exists():
                dlg.cancel()
        except Exception:
            pass
        if note["proc"]:
            subprocess.run(["taskkill", "/PID", str(note["proc"].pid), "/F"],
                           capture_output=True)
            note["proc"] = None
        root.after(500, lambda: run_scenario(idx + 1))

    def finish():
        print("=" * 46)
        bad = []
        for name, r in results.items():
            print(f"{name}: 打开={r['before']['on_top']} "
                  f"切走={r['away']['on_top']} 切回={r['back']['on_top']} "
                  f"模态锁={r.get('grab_kept')}")
            if not r["back"]["on_top"]:
                bad.append(name)
        print("仍然消失的对话框:", bad or "无")
        print("RESULT:", "PASS 全部对话框切回后仍在前" if not bad else "FAIL")
        app.quit_app()

    root.after(700, lambda: run_scenario(0))
    root.after(40000, lambda: root.destroy())
    root.mainloop()
    return 0 if not [n for n, r in results.items() if not r["back"]["on_top"]] else 1


if __name__ == "__main__":
    raise SystemExit(main())
