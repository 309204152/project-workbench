"""验证仪表盘默认统计当前年度、可切换年度。

造 2025 年 2 个项目 + 2026 年 1 个项目：
  - 首次进入仪表盘：只算 2026（1 个项目）
  - 切到 2025：只算 2025（2 个项目）
  - 切到全部年度：3 个项目
并输出截图 docs/screenshots/09_dashboard_year.png
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_dash_cfg_")) / "config.json"),
)

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_dash_db_")) / "data.db"
CONFIG.set("db_path", str(TMP_DB))
CONFIG.set("db_configured", True)
CONFIG.set("theme", "light")
CONFIG.set("minimize_to_tray", False)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(TMP_DB)

import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402

u = None


def grab(widget, path: Path) -> None:
    """整屏截图（PrintWindow 对 Tk 自绘控件不可靠）。"""
    from PIL import ImageGrab
    ImageGrab.grab(all_screens=True).save(path)


def raise_window(root) -> None:
    """把程序窗口提到前台，否则整屏截图会抓到自己（IDE）。"""
    import ctypes
    import time as _t
    hwnd = int(root.wm_frame(), 16)
    u32 = ctypes.windll.user32
    root.deiconify()
    root.lift()
    root.focus_force()
    root.update()
    u32.keybd_event(0x12, 0, 0, 0)
    _t.sleep(0.05)
    u32.ShowWindow(hwnd, 9)
    u32.SetForegroundWindow(hwnd)
    u32.keybd_event(0x12, 0, 2, 0)
    root.update()


def main() -> int:
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    app.on_login(DB.authenticate("admin", "admin123"))
    uid = app.uid
    year = dt.date.today().year

    DB.create_project("旧年度·官网改版", 500_000, 8, uid, assess_year=year - 1)
    DB.create_project("旧年度·小程序", 300_000, 8, uid, assess_year=year - 1)
    DB.create_project("本年度·数据中台", 1_200_000, 10, uid, assess_year=year)

    app.navigate("dashboard")
    page = app.main._pages["dashboard"]
    page.refresh()

    ok = True

    def check(label, got, want):
        nonlocal ok
        good = got == want
        ok = ok and good
        print(f"{label}: {got} (期望 {want}) {'OK' if good else 'FAIL'}")

    check("默认年度", page.year, year)
    check(f"{year} 年项目数", page.stats["projects"], 1)
    check(f"{year} 年金额", round(page.stats["amount"], 2), 1_200_000.0)
    check("年度选择框默认值", page.year_var.get(), f"{year} 年")

    # 切到上一年
    page.year_var.set(f"{year - 1} 年")
    page._on_year_change()
    app.root.update()
    app.root.after(300, app.root.quit)
    app.root.mainloop()
    check(f"{year - 1} 年项目数", page.stats["projects"], 2)
    check(f"{year - 1} 年金额", round(page.stats["amount"], 2), 800_000.0)

    # 切到全部年度
    page.year_var.set("全部年度")
    page._on_year_change()
    app.root.update()
    app.root.after(300, app.root.quit)
    app.root.mainloop()
    check("全部年度项目数", page.stats["projects"], 3)
    check("全部年度金额", round(page.stats["amount"], 2), 2_000_000.0)

    # 回到当前年度截图留档
    page.year_var.set(f"{year} 年")
    page._on_year_change()
    app.root.after(600, app.root.quit)
    app.root.mainloop()
    shot = ROOT / "docs" / "screenshots" / "09_dashboard_year.png"
    shot.parent.mkdir(parents=True, exist_ok=True)
    raise_window(app.root)
    app.root.after(500, lambda: (grab(app.root, shot), app.root.quit()))
    app.root.mainloop()
    print("截图:", shot if shot.exists() else "未生成")

    print("RESULT:", "PASS 仪表盘按年度统计" if ok else "FAIL")
    app.quit_app()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
