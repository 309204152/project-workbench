"""复现「设置 → 更改存储位置」卡死问题，卡住时打印主线程堆栈。

用法：python scripts/repro_db_change.py
"""
from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 自检脚本使用临时配置，避免覆盖用户真实的 config.json
os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_cfg_")) / "config.json"),
)

STEP = {"v": "init"}


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pm_dbchange_"))
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="")
    ap.add_argument("--expect", default="success", choices=["success", "fail"],
                    help="fail: 目标不可写，期望切换失败并回滚")
    a, _ = ap.parse_known_args()
    new_db = Path(a.target) if a.target else tmp / "newloc" / "data.db"

    from app.config import CONFIG
    CONFIG.set("db_path", str(tmp / "old" / "data.db"))
    CONFIG.set("db_configured", True)
    CONFIG.set("theme", "light")

    import app.ui.first_run as fr
    fr.DatabaseSetupDialog.show = lambda self: str(fr.default_db_path())  # type: ignore

    import app.ui.settings as settings_mod

    # 自动确认二次确认框，避免真的弹窗阻塞
    settings_mod.confirm = lambda *a, **k: True  # type: ignore[assignment]
    ALERTS: list[str] = []
    def _alert(*a, **k):
        ALERTS.append(str(a[1]) if len(a) > 1 else str(a))
        print("ALERT:", ALERTS[-1])
    settings_mod.alert = _alert  # type: ignore[assignment]

    from app.widgets import PillButton
    import app.widgets as widgets_mod

    captured = {}
    orig_show = widgets_mod.BaseDialog.show

    def show_capture(self):
        captured["dlg"] = self
        return orig_show(self)

    widgets_mod.BaseDialog.show = show_capture

    import main as main_mod
    from app.db import DB

    app = main_mod.App()
    admin = DB.authenticate("admin", "admin123")
    app.on_login(admin)
    app.navigate("settings")

    page = app.main._pages.get("settings")
    report: dict[str, object] = {}

    def drive():
        """在对话框的事件循环里操作：填路径 → 点『应用并重连』。"""
        STEP["v"] = "drive"
        dlg = captured.get("dlg")
        if not dlg:
            report["drive"] = "no dialog captured"
            app.root.after(100, app.root.destroy)
            return
        entries = []

        def walk(w):
            for ch in w.winfo_children():
                if isinstance(ch, tk.Entry):
                    entries.append(ch)
                walk(ch)

        walk(dlg)
        if not entries:
            report["drive"] = "no entry"
            dlg.destroy()
            return
        entries[0].delete(0, "end")
        entries[0].insert(0, str(new_db))

        btns = []

        def walk2(w):
            for ch in w.winfo_children():
                if isinstance(ch, PillButton):
                    btns.append(ch)
                walk2(ch)

        walk2(dlg)
        apply_btn = None
        for b in btns:
            if "应用" in b.cget("text"):
                apply_btn = b
                break
        report["buttons"] = [b.cget("text") for b in btns]
        if not apply_btn:
            report["drive"] = "no apply button"
            dlg.destroy()
            return
        STEP["v"] = "click_apply"
        print("通过真实事件触发『应用并重连』…")
        apply_btn.event_generate("<Button-1>")
        apply_btn.event_generate("<ButtonRelease-1>")
        report["after_apply"] = "returned"
        STEP["v"] = "after_apply"
        print("apply 返回，DB.path =", DB.path, "exists =", Path(DB.path).exists())
        app.root.after(600, finish)

    def finish():
        STEP["v"] = "finish"
        report["db_path_attr"] = DB.path
        report["config_db_path"] = CONFIG.get("db_path")
        report["new_db_exists"] = new_db.exists()
        report["page_alive"] = bool(app.main and app.main._pages)
        report["settings_page"] = bool(app.main._pages.get("settings"))
        for k, v in report.items():
            print(f"{k}: {v}")
        switched = str(new_db) in str(CONFIG.get("db_path"))
        if a.expect == "fail":
            # 目标不可写：必须坚守原库、给出提示、界面仍然可用
            ok = (not switched) and bool(ALERTS) and report.get("page_alive") \
                 and not report.get("new_db_exists")
        else:
            ok = switched and report.get("new_db_exists") and report.get("page_alive")
        print("RESULT:", "PASS" if ok else "FAIL")
        app.root.after(200, app.root.destroy)

    # 12 秒还没走完就打印堆栈，说明卡死
    faulthandler.dump_traceback_later(12, exit=True, file=sys.stderr)

    def start():
        STEP["v"] = "open_dialog"
        page._change_db()

    app.root.after(400, lambda: (app.root.after(600, drive), start()))
    app.root.mainloop()
    faulthandler.cancel_dump_traceback_later()
    print("loop exited, step =", STEP["v"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
