"""测量 EXE 冷启动耗时：从进程创建到登录窗口可见。

用法：python scripts/measure_startup.py [exe路径] [--runs 3]

使用 PM_CONFIG_FILE 指向临时配置，绝不触碰用户真实 config.json。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXE = ROOT / "dist" / "项目管理工作台.exe"
WORK = Path(os.environ.get("TEMP", ".")) / "pm_startup"
WORK.mkdir(parents=True, exist_ok=True)
DB = WORK / "data.db"
CFG = WORK / "config.json"

u = ctypes.windll.user32


def prepare() -> None:
    sys.path.insert(0, str(ROOT))
    if not DB.exists():
        from app.db import Database
        db = Database(DB)
        close = getattr(db, "close", None)
        if close:
            close()
    data = {
        "db_path": str(DB),
        "db_configured": True,
        "theme": "light",
        "remember_user": "",
        "remember_password": False,
        "minimize_to_tray": True,
        "window_geometry": "1360x860",
    }
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def visible_titles() -> list[str]:
    out: list[str] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _l):
        if u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd) > 0:
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 2)
            u.GetWindowTextW(hwnd, buf, n + 2)
            cls = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, cls, 256)
            if cls.value.startswith("Tk"):
                out.append(buf.value)
        return True

    u.EnumWindows(cb, None)
    return out


def kill(name: str) -> None:
    subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True)


def one_run(exe: Path, timeout: float = 60.0) -> float:
    kill(exe.name)
    time.sleep(0.6)
    env = dict(os.environ)
    env["PM_CONFIG_FILE"] = str(CFG)
    t0 = time.perf_counter()
    proc = subprocess.Popen([str(exe)], env=env, cwd=str(exe.parent))
    hit = None
    while time.perf_counter() - t0 < timeout:
        titles = visible_titles()
        if titles:
            hit = time.perf_counter() - t0
            break
        if proc.poll() is not None and not titles:
            # 进程已退出且没有窗口
            break
        time.sleep(0.02)
    kill(exe.name)
    if hit is None:
        raise RuntimeError("超时未出现窗口")
    return hit


def main() -> int:
    args = [a for a in sys.argv[1:]]
    runs = 3
    if "--runs" in args:
        i = args.index("--runs")
        runs = int(args[i + 1])
        del args[i:i + 2]
    exe = Path(args[0]) if args else DEFAULT_EXE
    if not exe.exists():
        print(f"找不到 {exe}")
        return 1

    prepare()
    print(f"被测文件: {exe.name}  ({exe.stat().st_size / 1048576:.1f} MB)")
    times = []
    for i in range(runs):
        t = one_run(exe)
        times.append(t)
        print(f"  第 {i + 1} 次启动: {t:.2f} 秒")
    print(f"中位数: {statistics.median(times):.2f} 秒   最快: {min(times):.2f} 秒")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
