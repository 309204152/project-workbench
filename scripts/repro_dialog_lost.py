"""复现「新建项目对话框切换窗口后消失、再点没反应」。

模拟：打开对话框 → 最小化主窗口（等于切走）→ 还原（切回）
检查：对话框是否还在、是否被主窗口盖住、主窗口是否还能点击。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 自检脚本使用临时配置，避免覆盖用户真实的 config.json
os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_cfg_")) / "config.json"),
)

u = ctypes.windll.user32


def frame(widget) -> int:
    try:
        return int(widget.wm_frame(), 16)
    except Exception:
        return 0


def owner_of_point(x: int, y: int) -> int:
    pt = w.POINT(x, y)
    return u.WindowFromPoint(pt)


def top_level_of(hwnd: int) -> int:
    """取该窗口所属的顶层窗口。"""
    cur = hwnd
    for _ in range(12):
        parent = u.GetAncestor(cur, 2)  # GA_ROOT
        if not parent or parent == cur:
            break
        cur = parent
    return cur


def z_index(hwnd: int) -> int:
    """在所有顶层窗口的 Z 序中排第几（0 = 最前）。"""
    h = u.GetTopWindow(0)
    i = 0
    while h:
        if h == hwnd:
            return i
        h = u.GetWindow(h, 2)  # GW_HWNDNEXT
        i += 1
        if i > 2000:
            break
    return -1


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pm_dlg_"))
    from app.config import CONFIG
    CONFIG.set("db_path", str(tmp / "t.db"))
    CONFIG.set("db_configured", True)
    CONFIG.set("theme", "light")

    import app.ui.first_run as fr
    fr.DatabaseSetupDialog.show = lambda self: str(fr.default_db_path())  # type: ignore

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
    app.navigate("projects")
    page = app.main._pages.get("projects")

    report = {}
    root = app.root

    def open_dialog():
        page.new_project()   # 阻塞在 dlg.show()

    def grab_refs():
        dlg = captured.get("dlg")
        report["dlg_exists"] = bool(dlg and dlg.winfo_exists())
        report["dlg_mapped"] = bool(dlg and dlg.winfo_ismapped())
        report["dlg_viewable"] = bool(dlg and dlg.winfo_viewable())
        report["dlg_geom"] = dlg.geometry() if dlg else "-"
        report["dlg_hwnd"] = frame(dlg) if dlg else 0
        report["root_hwnd"] = frame(root)

    def step_min():
        grab_refs()
        u.ShowWindow(report["root_hwnd"], 6)   # SW_MINIMIZE
        root.after(900, step_restore)

    def step_restore():
        dlg = captured.get("dlg")
        report["after_min_dlg_mapped"] = bool(dlg and dlg.winfo_ismapped())
        u.ShowWindow(report["root_hwnd"], 9)   # SW_RESTORE
        try:
            u.SetForegroundWindow(report["root_hwnd"])
        except Exception:
            pass
        root.after(1200, step_check)

    def step_check():
        dlg = captured.get("dlg")
        if dlg and dlg.winfo_exists():
            dlg_hwnd = frame(dlg)   # 实时取，deiconify 后句柄可能变化
            report["dlg_hwnd"] = dlg_hwnd
            viewable = dlg.winfo_viewable()
            hwnd_visible = bool(u.IsWindowVisible(dlg_hwnd))
            report["dlg_still_viewable"] = viewable
            report["is_window_visible"] = hwnd_visible

            # 中心点最上层是谁：若命中主窗口说明被盖住；命中别的程序属于测试环境干扰
            cx = dlg.winfo_rootx() + dlg.winfo_width() // 2
            cy = dlg.winfo_rooty() + dlg.winfo_height() // 2
            hit = owner_of_point(cx, cy)
            hit_top = top_level_of(hit) if hit else 0
            report["hit_is_dlg"] = (hit_top == dlg_hwnd)
            report["hit_is_root"] = (hit_top == report["root_hwnd"])
            report["covered_by_main"] = report["hit_is_root"]
            report["grab_current"] = str(root.grab_current())
        else:
            report["dlg_still_viewable"] = 0
            report["is_window_visible"] = False

        for k, v in report.items():
            print(f"{k}: {v}")

        ok = bool(report.get("dlg_still_viewable")) and bool(report.get("is_window_visible")) \
            and not report.get("covered_by_main")
        print("RESULT:", "PASS 对话框已恢复显示" if ok else "FAIL 对话框仍不可见")

        try:
            if dlg and dlg.winfo_exists():
                dlg.destroy()
        except Exception:
            pass
        root.after(300, root.destroy)

    root.after(500, lambda: (root.after(1200, step_min), open_dialog()))
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
