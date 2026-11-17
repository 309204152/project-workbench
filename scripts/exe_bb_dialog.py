"""打包 EXE 黑盒验证：对话框被主窗口盖住的问题（v1.1.5 修复）。

流程：
  启动 EXE（临时配置 + 临时库）→ 截图登录页 → 等坐标文件后点击「登 录」
  → 截图主界面 → 等坐标文件后点击「新建项目」→ 截图对话框
  → 切到记事本 → 切回 → 命中测试 + 截图

坐标由外部写文件驱动（没人眼的猜测会点空），握手文件放在会话临时目录：
  bb_click_login.txt / bb_click_new.txt，内容格式 "x,y"
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EXE = ROOT / "dist" / "项目管理工作台.exe"
WORK = Path(os.environ.get("TEMP", ".")) / "pm_exe_bb"
WORK.mkdir(parents=True, exist_ok=True)
CFG = WORK / "config.json"
DBF = WORK / "data.db"

u = ctypes.windll.user32
gdi = ctypes.windll.gdi32

PW_RENDERFULLCONTENT = 0x00000002
SW_RESTORE = 9


# ---------------------------------------------------------------- 窗口工具
def enum_top(pid: int) -> list[tuple[int, str, tuple]]:
    """pid=0 表示不做进程过滤（onefile 模式下真正的 GUI 在子进程里）。"""
    out: list[tuple[int, str, tuple]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _lparam):
        p = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if pid and p.value != pid:
            return True
        if not u.IsWindowVisible(hwnd):
            return True
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 2)
        u.GetWindowTextW(hwnd, buf, n + 2)
        r = w.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        out.append((int(hwnd), buf.value, (r.left, r.top, r.right, r.bottom),
                    int(p.value)))
        return True

    u.EnumWindows(cb, None)
    return out


def grab(path: Path) -> None:
    """整屏截图：像素坐标即屏幕坐标，便于直接换算点击位置。"""
    from PIL import ImageGrab
    ImageGrab.grab(all_screens=True).save(path)


def shot(hwnd: int, path: Path) -> bool:
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    wd, ht = r.right - r.left, r.bottom - r.top
    if wd <= 0 or ht <= 0:
        return False
    hdc = u.GetWindowDC(hwnd)
    mdc = gdi.CreateCompatibleDC(hdc)
    bmp = gdi.CreateCompatibleBitmap(hdc, wd, ht)
    gdi.SelectObject(mdc, bmp)
    ok = u.PrintWindow(hwnd, mdc, PW_RENDERFULLCONTENT)

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG),
                    ("biPlanes", w.WORD), ("biBitCount", w.WORD),
                    ("biCompression", w.DWORD), ("biSizeImage", w.DWORD),
                    ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG),
                    ("biClrUsed", w.DWORD), ("biClrImportant", w.DWORD)]

    bi = BIH()
    bi.biSize = ctypes.sizeof(BIH)
    bi.biWidth, bi.biHeight = wd, -ht
    bi.biPlanes, bi.biBitCount = 1, 32
    buf = ctypes.create_string_buffer(wd * ht * 4)
    gdi.GetDIBits(mdc, bmp, 0, ht, buf, ctypes.byref(bi), 0)
    gdi.DeleteObject(bmp)
    gdi.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)

    from PIL import Image
    img = Image.frombuffer("RGBA", (wd, ht), buf, "raw", "BGRA", 0, 1)
    img.convert("RGB").save(path)
    return bool(ok)


def click(x: int, y: int) -> None:
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.12)
    u.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
    time.sleep(0.06)
    u.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP


def center(hwnd: int) -> tuple[int, int]:
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left + r.right) // 2, (r.top + r.bottom) // 2


def wait_file(name: str, timeout: float = 150.0) -> tuple[int, int]:
    f = WORK / name
    end = time.time() + timeout
    while time.time() < end:
        if f.exists():
            txt = f.read_text(encoding="utf-8").strip()
            f.unlink()
            a, b = txt.split(",")
            return int(a), int(b)
        time.sleep(0.2)
    raise TimeoutError(name)


def foreground(hwnd: int) -> None:
    """跨进程 SetForegroundWindow 需要先模拟一次按键，否则被系统拒绝。"""
    u.keybd_event(0x12, 0, 0, 0)
    time.sleep(0.05)
    u.ShowWindow(hwnd, SW_RESTORE)
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)


def hit_test(x: int, y: int) -> int:
    return int(u.GetAncestor(u.WindowFromPoint(w.POINT(x, y)), 2) or 0)


# ---------------------------------------------------------------- 主流程
def main() -> int:
    if not EXE.exists():
        print("找不到 EXE:", EXE)
        return 2
    for p in (CFG, DBF):
        if p.exists():
            p.unlink()
    for p in WORK.glob("*.txt"):
        p.unlink()

    # 预填账号 + DPAPI 加密的密码，只需点一次「登 录」即可进入
    from app.secure import protect
    CFG.write_text(json.dumps({
        "db_path": str(DBF),
        "db_configured": True,
        "theme": "light",
        "minimize_to_tray": False,
        "remember_user": "admin",
        "remember_password": True,
        "saved_password": protect("admin123"),
        "window_geometry": "1280x820+60+40",
    }, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    env["PM_CONFIG_FILE"] = str(CFG)
    subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
    time.sleep(0.8)
    proc = subprocess.Popen([str(EXE)], env=env)
    print("EXE pid =", proc.pid, flush=True)
    app_pid = 0

    def find(pred, timeout=45.0):
        nonlocal app_pid
        end = time.time() + timeout
        while time.time() < end:
            for hwnd, title, rect, pid in enum_top(0):
                if pred(title, rect):
                    app_pid = pid
                    return hwnd, title, rect
            time.sleep(0.3)
        return 0, "", ()

    login_hwnd, login_title, _ = find(lambda t, r: t.startswith("项目管理工作台 v"))
    if not login_hwnd:
        print("FAIL 登录窗口没出现", flush=True)
        proc.kill()
        return 1
    print("登录窗口:", login_title, "pid =", app_pid, flush=True)
    foreground(login_hwnd)
    time.sleep(1.6)
    grab(WORK / "bb_01_login.png")
    print("登录页已截图", flush=True)

    x, y = wait_file("bb_click_login.txt")
    click(x, y)
    print(f"点击登录按钮 ({x},{y})", flush=True)

    main_hwnd, main_title, main_rect = find(lambda t, r: "—" in t and t.startswith("项目管理工作台 v"), timeout=30)
    if not main_hwnd:
        grab(WORK / "bb_02_login_failed.png")
        print("FAIL 登录没成功", flush=True)
        proc.kill()
        return 1
    print("主窗口:", main_title, main_rect, flush=True)
    foreground(main_hwnd)
    time.sleep(2.0)
    grab(WORK / "bb_02_main.png")
    print("主界面已截图", flush=True)

    x, y = wait_file("bb_click_new.txt")
    click(x, y)
    print(f"点击新建项目 ({x},{y})", flush=True)
    time.sleep(1.5)
    foreground(main_hwnd)
    time.sleep(0.6)
    grab(WORK / "bb_03_dialog.png")

    # 找出对话框窗口（同一进程、非主窗口、宽度 < 900）
    dlg = 0
    for hwnd, title, rect, pid in enum_top(app_pid):
        if hwnd == main_hwnd:
            continue
        if rect[2] - rect[0] < 900:
            dlg = hwnd
            dlg_title = title
            dlg_rect = rect
            break
    if not dlg:
        print("FAIL 没找到对话框窗口（可能没点开）", flush=True)
        proc.kill()
        return 1
    print("对话框:", dlg_title, dlg_rect, flush=True)
    dx, dy = center(dlg)

    note = subprocess.Popen(["notepad.exe"])
    time.sleep(0.4)
    note_hwnd = 0
    for _ in range(30):
        h = u.FindWindowW("Notepad", None)
        if h:
            note_hwnd = h
            break
        time.sleep(0.2)
    if note_hwnd:
        foreground(note_hwnd)
    time.sleep(1.4)
    away = hit_test(dx, dy)
    grab(WORK / "bb_04_away.png")
    print("切走时对话框窗口命中:", away == dlg, "(visible without shot:", bool(u.IsWindowVisible(dlg)), ")")

    foreground(main_hwnd)
    time.sleep(1.8)
    back = hit_test(dx, dy)
    grab(WORK / "bb_05_back.png")
    if back != dlg:
        grab(WORK / "bb_05b_dlg.png")
    proc_kill_note = None
    if note.poll() is None:
        proc_kill_note = subprocess.run(["taskkill", "/PID", str(note.pid), "/F"],
                                        capture_output=True)

    ok = (back == dlg) and bool(u.IsWindowVisible(dlg))
    print("切回后对话框仍在最前:", back == dlg,
          "| 原生可见:", bool(u.IsWindowVisible(dlg)))
    print("RESULT:", "PASS" if ok else "FAIL")

    # 清理：关闭对话框再退出，避免留下模态锁
    u.PostMessageW(main_hwnd, 0x0010, 0, 0)   # WM_CLOSE
    time.sleep(1.0)
    subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
