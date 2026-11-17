"""登录后主界面自检：造演示数据 → 自动登录 → 逐页抓窗口画面。

用法：python scripts/verify_logged_in.py
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 自检脚本使用临时配置，避免覆盖用户真实的 config.json
os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_cfg_")) / "config.json"),
)


def grab(hwnd, out: Path) -> bool:
    u = ctypes.windll.user32
    g = ctypes.windll.gdi32
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    W, H = r.right - r.left, r.bottom - r.top
    if W <= 0 or H <= 0:
        return False
    hdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, W, H)
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 2)

    class BIH(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
            ("biClrImportant", ctypes.c_uint32),
        ]

    bi = BIH()
    bi.biSize = ctypes.sizeof(BIH)
    bi.biWidth, bi.biHeight = W, -H
    bi.biPlanes, bi.biBitCount = 1, 32
    buf = ctypes.create_string_buffer(W * H * 4)
    g.GetDIBits(mdc, bmp, 0, H, buf, ctypes.byref(bi), 0)
    try:
        from PIL import Image
    except ImportError:
        return False
    Image.frombuffer("RGBA", (W, H), buf, "raw", "BGRA", 0, 1).convert("RGB").save(out)
    return True


def hwnd_of(root) -> int:
    try:
        return int(root.wm_frame(), 16)
    except Exception:
        return root.winfo_id()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pm_verify_"))
    from app.config import CONFIG
    CONFIG.set("db_path", str(tmp / "verify.db"))
    CONFIG.set("db_configured", True)
    CONFIG.set("theme", "light")

    import app.ui.first_run as fr
    fr.DatabaseSetupDialog.show = lambda self: str(fr.default_db_path())  # type: ignore

    import main as main_mod
    from app.db import DB

    app = main_mod.App()

    # 造两条项目，验证表格渲染
    admin = DB.authenticate("admin", "admin123")
    DB.create_project(
        name="测试项目-官网改版", amount=1200000, bonus_rate=5,
        created_by=admin["id"], status="进行中",
        owner_user_id=admin["id"], assess_year=2026,
    )
    DB.create_project(
        name="测试项目-数据中台", amount=800000, bonus_rate=4,
        created_by=admin["id"], status="未开始",
        owner_user_id=admin["id"], assess_year=2026,
    )

    app.on_login(admin)
    app.navigate("projects")

    report: dict[str, object] = {}
    shots = []

    def inspect():
        r = app.root
        report["viewable"] = r.winfo_viewable()
        report["size"] = f"{r.winfo_width()}x{r.winfo_height()}"
        page = app.main._pages.get("projects")
        report["page"] = bool(page and page.winfo_ismapped())
        report["page_size"] = f"{page.winfo_width()}x{page.winfo_height()}" if page else "-"
        if page:
            kids = []

            def walk(widget, depth=0):
                if depth > 3:
                    return
                for ch in widget.winfo_children():
                    kids.append((ch.winfo_class(), ch.winfo_width(), ch.winfo_height(),
                                 ch.winfo_ismapped()))
                    walk(ch, depth + 1)

            walk(page)
            report["widgets"] = len(kids)
            report["big_widgets"] = [
                k for k in kids if k[2] > 40 and k[3] == 1
            ][:10]
        frame = hwnd_of(r)
        report["hwnd"] = frame
        if frame:
            p = ROOT / "_debug_projects.png"
            report["shot"] = grab(frame, p)
        for k, v in report.items():
            print(f"{k}: {v}")
        r.after(300, r.destroy)

    app.root.after(1600, inspect)
    app.root.mainloop()
    print("RESULT:", "PASS" if report.get("page") else "FAIL")
    return 0 if report.get("page") else 1


if __name__ == "__main__":
    raise SystemExit(main())
