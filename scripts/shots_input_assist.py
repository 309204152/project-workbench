"""生成文档用的「输入联想」「日期选择」截图（脱敏演示库）。

不模拟鼠标，直接调用控件 API 展开下拉/日历，避免焦点竞争导致弹层不出现。
用法：PM_CONFIG_FILE=<临时配置> python scripts/shots_input_assist.py
"""
from __future__ import annotations

import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import ImageGrab

from app.db import DB
from app.theme import THEME
from app.ui.main_window import MainWindow

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


class FakeApp:
    def __init__(self, user):
        self.theme = THEME
        self.current_user = user
        self.main = None

    @property
    def uid(self):
        return self.current_user["id"]

    @property
    def username(self):
        return self.current_user["username"]

    @property
    def is_admin(self):
        return self.current_user["role"] == "admin"

    def toggle_theme(self):
        THEME.toggle()

    def rebuild(self, toast_msg=None):
        pass

    def navigate(self, key):
        if self.main:
            self.main.navigate(key)

    def notify_data_changed(self):
        pass

    def logout(self):
        pass


def bbox_of(widgets):
    """多个控件的屏幕坐标并集。"""
    xs, ys, xe, ye = [], [], [], []
    for w in widgets:
        if w is None:
            continue
        try:
            if not w.winfo_exists():
                continue
            xs.append(w.winfo_rootx())
            ys.append(w.winfo_rooty())
            xe.append(w.winfo_rootx() + w.winfo_width())
            ye.append(w.winfo_rooty() + w.winfo_height())
        except tk.TclError:
            continue
    return min(xs), min(ys), max(xe), max(ye)


def main() -> int:
    from main import _enable_dpi_awareness

    _enable_dpi_awareness()
    DB.connect()
    admin = DB.query_one("SELECT * FROM users WHERE role='admin' ORDER BY id LIMIT 1")
    user = {k: admin[k] for k in ("id", "username", "display_name", "role")}

    root = tk.Tk()
    root.geometry("1600x900+0+0")
    THEME.set("light")
    THEME.apply(root)
    root.configure(bg=THEME.c["bg"])
    root.attributes("-topmost", True)

    app = FakeApp(user)
    win = MainWindow(root, app)
    app.main = win
    win.pack(fill="both", expand=True)
    win.navigate("projects")
    root.update_idletasks()
    root.update()

    from app.ui.projects import ProjectDialog

    page = win._pages["projects"]
    dlg = ProjectDialog(root, page, None)
    dlg.lift()
    dlg.attributes("-topmost", True)
    for _ in range(8):
        dlg.update_idletasks()
        dlg.update()
        time.sleep(0.05)

    # 预填一些内容，让截图更好看
    dlg.name_var.set("企业官网建设项目")
    dlg.amount_var.set("268000")
    dlg.due_var.set("2026-12-31")
    dlg.update_idletasks()
    dlg.update()

    # 1) 客户名称联想下拉
    dlg.client_suggest.toggle()
    time.sleep(0.35)
    root.update_idletasks()
    root.update()
    time.sleep(0.15)
    box = bbox_of([dlg, dlg.client_suggest._popup])
    img = ImageGrab.grab(bbox=box)
    p1 = os.path.join(OUT, "shot_suggest.png")
    img.save(p1)
    print("saved", p1, img.size)
    dlg.client_suggest._close_popup()
    root.update()

    # 2) 截止日期日历
    dlg.due_field.open_calendar()
    time.sleep(0.35)
    root.update_idletasks()
    root.update()
    time.sleep(0.15)
    box = bbox_of([dlg, dlg.due_field._popup])
    img = ImageGrab.grab(bbox=box)
    p2 = os.path.join(OUT, "shot_calendar.png")
    img.save(p2)
    print("saved", p2, img.size)

    dlg.due_field._close_calendar()
    dlg.destroy()
    root.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
