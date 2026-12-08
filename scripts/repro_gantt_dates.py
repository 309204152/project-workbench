"""复现：甘特图里"只有开始时间、没有结束时间"。

截三张图：甘特图页整体、新增任务对话框、双击任务后的编辑对话框。
"""
from __future__ import annotations

import os
import sys
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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


def pump(root, ms=350):
    root.update_idletasks()
    root.update()
    root.after(ms, root.quit)
    root.mainloop()


def grab(root, path, win=None):
    from PIL import ImageGrab
    target = win or root
    pump(root, 500)
    x, y = target.winfo_rootx(), target.winfo_rooty()
    w, h = target.winfo_width(), target.winfo_height()
    ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(path)
    print("saved", path, (w, h), flush=True)


def main():
    DB.connect()
    admin = DB.query_one("SELECT * FROM users WHERE role='admin' ORDER BY id LIMIT 1")
    user = {k: admin[k] for k in ("id", "username", "display_name", "role")}

    from main import _enable_dpi_awareness
    _enable_dpi_awareness()

    root = tk.Tk()
    root.title("复现")
    root.geometry("1360x860+40+40")
    THEME.set("light")
    THEME.apply(root)
    root.configure(bg=THEME.c["bg"])
    root.attributes("-topmost", True)

    app = FakeApp(user)
    win = MainWindow(root, app)
    app.main = win
    win.pack(fill="both", expand=True)
    pump(root, 600)

    win.navigate("gantt")
    pump(root, 900)
    page = win._pages.get("gantt")
    print("page:", page, flush=True)
    grab(root, os.path.join(OUT, "repro_gantt_page.png"))

    # 直接构造任务对话框（不走 show()，否则阻塞在 nested mainloop 里）
    from app.ui.gantt import TaskDialog
    dlg = TaskDialog(root, page, None)
    pump(root, 700)
    print("dialog geometry:", dlg.geometry(), flush=True)
    for name in ("start_field", "end_field", "progress_entry", "name_entry"):
        w = getattr(dlg, name, None)
        if w is None:
            print("  %-14s MISSING" % name); continue
        print("  %-14s mapped=%s  x=%d y=%d w=%d h=%d" % (
            name, w.winfo_ismapped(), w.winfo_rootx() - dlg.winfo_rootx(),
            w.winfo_rooty() - dlg.winfo_rooty(), w.winfo_width(), w.winfo_height()), flush=True)
    print("  start_var=", dlg.start_var.get(), " end_var=", dlg.end_var.get(), flush=True)
    dlg.lift(); dlg.attributes("-topmost", True); pump(root, 500)
    grab(root, os.path.join(OUT, "repro_gantt_taskdlg.png"), dlg)
    dlg.attributes("-topmost", False)
    dlg.destroy()
    pump(root, 300)

    root.destroy()


if __name__ == "__main__":
    main()
