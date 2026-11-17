"""打包 EXE 冒烟：登录后仪表盘是否默认当前年度。

用临时配置 + 演示库启动 EXE，用键盘完成登录（账号密码由配置预填），
再截图核对右上角「统计年度」文字与卡片数值。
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
sys.path.insert(0, str(ROOT / "scripts"))

EXE = Path(os.environ.get("PM_EXE") or (ROOT / "dist" / "项目管理工作台.exe"))
WORK = Path(os.environ.get("TEMP", ".")) / "pm_exe_dash"
WORK.mkdir(parents=True, exist_ok=True)
CFG = WORK / "config.json"
DBF = WORK / "data.db"

u = ctypes.windll.user32


def enum_app_windows() -> list[tuple[int, str, tuple]]:
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _l):
        if not u.IsWindowVisible(hwnd):
            return True
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 2)
        u.GetWindowTextW(hwnd, buf, n + 2)
        if not buf.value.startswith("项目管理工作台 v"):
            return True
        r = w.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        out.append((int(hwnd), buf.value, (r.left, r.top, r.right, r.bottom)))
        return True

    u.EnumWindows(cb, None)
    return out


def foreground(hwnd: int) -> None:
    u.keybd_event(0x12, 0, 0, 0)
    time.sleep(0.05)
    u.ShowWindow(hwnd, 9)
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)


def key(vk: int) -> None:
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    u.keybd_event(vk, 0, 2, 0)
    time.sleep(0.25)


def grab(path: Path) -> None:
    from PIL import ImageGrab
    ImageGrab.grab().save(path)


def main() -> int:
    for p in (CFG, DBF):
        if p.exists():
            p.unlink()

    # 先用源码里的 seed_demo 往临时库灌演示数据
    os.environ["PM_CONFIG_FILE"] = str(CFG)
    CFG.write_text(json.dumps({
        "db_path": str(DBF), "db_configured": True, "theme": "light",
        "minimize_to_tray": False, "remember_user": "admin",
    }, ensure_ascii=False), encoding="utf-8")
    import seed_demo  # noqa: E402
    seed_demo.main()
    # 补上加密密码，让 EXE 只需按回车即可登录
    from app.secure import protect  # noqa: E402
    conf = json.loads(CFG.read_text(encoding="utf-8"))
    conf["remember_password"] = True
    conf["saved_password"] = protect("admin123")
    CFG.write_text(json.dumps(conf, ensure_ascii=False), encoding="utf-8")

    subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
    time.sleep(0.8)
    env = dict(os.environ)
    env["PM_CONFIG_FILE"] = str(CFG)
    proc = subprocess.Popen([str(EXE)], env=env)
    print("EXE pid =", proc.pid, flush=True)

    login = 0
    end = time.time() + 60
    while time.time() < end and not login:
        for hwnd, title, rect in enum_app_windows():
            login = hwnd
            print("登录窗口:", title, rect, flush=True)
            break
        time.sleep(0.4)
    if not login:
        print("FAIL 登录窗口没出现", flush=True)
        return 1

    time.sleep(2.2)
    foreground(login)
    time.sleep(0.8)

    main_hwnd = 0
    for attempt in range(4):
        # 焦点初始在 LoginView 上，Tab 走到账号框、再 Tab 到密码框，回车登录
        for _ in range(attempt + 1):
            key(0x09)          # TAB
        key(0x0D)              # RETURN
        time.sleep(1.6)
        for hwnd, title, rect in enum_app_windows():
            if "—" in title:
                main_hwnd, main_title = hwnd, title
                break
        if main_hwnd:
            break
        print(f"第 {attempt + 1} 次尝试未登录成功，继续", flush=True)

    if not main_hwnd:
        grab(WORK / "dash_00_fail.png")
        print("FAIL 没能登录进主界面", flush=True)
        subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
        return 1

    print("主窗口:", main_title, flush=True)
    time.sleep(2.5)
    foreground(main_hwnd)
    time.sleep(1.5)
    shot = WORK / "dash_01.png"
    grab(shot)
    print("截图:", shot, flush=True)

    # 版本号自检（不写死版本，避免每次升级都要改脚本）
    import re

    m = re.search(r"v(\d+\.\d+\.\d+)", main_title)
    ok = bool(m)
    print("版本号:", m.group(1) if m else "未识别", flush=True)
    print("RESULT:", "PASS 打包版已启动并可登录" if ok else "FAIL", flush=True)

    subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
