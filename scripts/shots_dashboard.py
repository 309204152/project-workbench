"""用演示数据重出仪表盘文档截图（浅色 + 深色）。

只写临时库，不碰用户 %APPDATA% 下的配置与数据。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

CFG = Path(tempfile.mkdtemp(prefix="pm_shot_cfg_")) / "config.json"
DBF = Path(tempfile.mkdtemp(prefix="pm_shot_db_")) / "data.db"
CFG.write_text(json.dumps({
    "db_path": str(DBF), "db_configured": True, "theme": "light",
    "minimize_to_tray": False,
}, ensure_ascii=False), encoding="utf-8")
os.environ["PM_CONFIG_FILE"] = str(CFG)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(DBF)

import seed_demo  # noqa: E402
import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402

u = ctypes.windll.user32


def work_area() -> tuple[int, int, int, int]:
    """当前进程视角下的桌面工作区（与本进程 Tk 的逻辑坐标一致）。"""
    r = w.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)   # SPI_GETWORKAREA
    return r.left, r.top, r.right, r.bottom
def grab_window(root, path: Path, delay: int = 700) -> None:
    from PIL import ImageGrab
    hwnd = int(root.wm_frame(), 16)
    root.deiconify()
    root.lift()
    root.update()
    u.keybd_event(0x12, 0, 0, 0)
    time.sleep(0.05)
    u.ShowWindow(hwnd, 9)
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)
    # 关掉可能悬在屏幕上的输入法候选框
    u.keybd_event(0x1B, 0, 0, 0)
    u.keybd_event(0x1B, 0, 2, 0)
    # 主题重建后窗口几何可能瞬时异常，多跑几拍再量尺寸
    for _ in range(6):
        root.update()
        time.sleep(0.15)
    root.update()
    img = ImageGrab.grab()
    # Tk 的逻辑坐标 -> 截图物理像素：按屏幕宽度比例换算
    sw = root.winfo_screenwidth() or img.width
    k = img.width / float(sw)
    x1, y1 = root.winfo_rootx(), root.winfo_rooty()
    x2, y2 = x1 + root.winfo_width(), y1 + root.winfo_height()
    wx1, wy1, wx2, wy2 = work_area()
    x1, y1 = max(x1, wx1), max(y1, wy1)
    x2, y2 = min(x2, wx2), min(y2, wy2)          # 裁掉任务栏
    box = (int(x1 * k), int(y1 * k), int(x2 * k), int(y2 * k))
    img.crop(box).save(path)
    print("已保存", path, img.size, "->", (box[2] - box[0], box[3] - box[1]))


def main() -> int:
    seed_demo.main()
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    user = DB.authenticate("admin", "admin123")
    app.on_login(user)
    # 固定窗口尺寸，避免最大化截图带上任务栏
    app.navigate("dashboard")

    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    grab_window(app.root, out / "01_dashboard_light.png")

    app.toggle_theme("dark")
    app.navigate("dashboard")
    # 等「已切换为深色主题」提示条消失再截图
    for _ in range(22):
        app.root.update()
        time.sleep(0.15)
    grab_window(app.root, out / "02_dashboard_dark.png")

    app.quit_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
