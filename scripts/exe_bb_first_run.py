"""打包 EXE 黑盒验证：对话框切走再切回是否仍在最前（v1.1.5）。

不需要模拟点击：用「首次启动的数据库位置向导」作为被测对话框——它与
新建项目/新建待办等对话框同为 BaseDialog 子类，走完全相同的层级看门狗逻辑。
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
EXE = ROOT / "dist" / "项目管理工作台.exe"
WORK = Path(os.environ.get("TEMP", ".")) / "pm_exe_fr"
WORK.mkdir(parents=True, exist_ok=True)
CFG = WORK / "config.json"

u = ctypes.windll.user32


def windows() -> list[tuple[int, str, tuple, int]]:
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _l):
        if not u.IsWindowVisible(hwnd):
            return True
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 2)
        u.GetWindowTextW(hwnd, buf, n + 2)
        r = w.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        pid = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append((int(hwnd), buf.value, (r.left, r.top, r.right, r.bottom), int(pid.value)))
        return True

    u.EnumWindows(cb, None)
    return out


def exe_pids() -> set[int]:
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE.name}", "/FO", "CSV", "/NH"],
                       capture_output=True)
    txt = r.stdout.decode("gbk", "ignore")
    pids = set()
    for line in txt.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[1].isdigit():
            pids.add(int(parts[1]))
    return pids


def grab(path: Path) -> None:
    from PIL import ImageGrab
    ImageGrab.grab(all_screens=True).save(path)


def foreground(hwnd: int) -> None:
    u.keybd_event(0x12, 0, 0, 0)
    time.sleep(0.05)
    u.ShowWindow(hwnd, 9)          # SW_RESTORE
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)


def hit(x: int, y: int) -> int:
    return int(u.GetAncestor(u.WindowFromPoint(w.POINT(x, y)), 2) or 0)


def main() -> int:
    if not EXE.exists():
        print("找不到 EXE", EXE, flush=True)
        return 2

    for p in (CFG, WORK / "data.db"):
        if p.exists():
            p.unlink()
    CFG.write_text(json.dumps({
        "theme": "light",
        "minimize_to_tray": False,
        "db_configured": False,      # 故意不配数据库 -> 弹首启向导
        "db_path": "",
        "window_geometry": "1280x820+80+60",
    }, ensure_ascii=False), encoding="utf-8")

    subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
    time.sleep(0.8)
    env = dict(os.environ)
    env["PM_CONFIG_FILE"] = str(CFG)
    proc = subprocess.Popen([str(EXE)], env=env)
    print("EXE pid =", proc.pid, flush=True)

    dlg = 0
    end = time.time() + 60
    while time.time() < end and not dlg:
        pids = exe_pids()
        for hwnd, title, rect, pid in windows():
            if pid in pids and rect[2] - rect[0] < 900 and rect[2] > rect[0]:
                dlg, dlg_title, dlg_rect = hwnd, title, rect
                break
        time.sleep(0.4)

    if not dlg:
        grab(WORK / "fr_00_none.png")
        print("FAIL 首启向导没出现", flush=True)
        subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
        return 1

    print("向导窗口:", dlg_title, dlg_rect, flush=True)
    time.sleep(1.2)
    cx, cy = (dlg_rect[0] + dlg_rect[2]) // 2, (dlg_rect[1] + dlg_rect[3]) // 2
    on_top_before = hit(cx, cy) == dlg
    grab(WORK / "fr_01_open.png")

    note = subprocess.Popen(["notepad.exe"])
    time.sleep(0.6)
    note_hwnd = u.FindWindowW("Notepad", None) or u.FindWindowW("Notepad", "无标题 - 记事本")
    if note_hwnd:
        foreground(note_hwnd)
    time.sleep(1.4)
    away = hit(cx, cy)
    grab(WORK / "fr_02_away.png")
    print("切到记事本时，该位置属于向导:", away == dlg, flush=True)

    # 模拟 alt-tab 切回：把程序窗口重新激活
    foreground(dlg)
    time.sleep(0.4)
    foreground(dlg)
    time.sleep(1.8)
    back = hit(cx, cy)
    grab(WORK / "fr_03_back.png")
    visible = bool(u.IsWindowVisible(dlg))
    if note.poll() is None:
        subprocess.run(["taskkill", "/PID", str(note.pid), "/F"], capture_output=True)

    print(f"打开时在最前: {on_top_before}", flush=True)
    print(f"切回后仍在最前: {back == dlg} | 原生可见: {visible}", flush=True)
    ok = on_top_before and back == dlg and visible
    print("RESULT:", "PASS 打包版对话框切回后仍在最前" if ok else "FAIL", flush=True)

    subprocess.run(["taskkill", "/IM", EXE.name, "/F"], capture_output=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
