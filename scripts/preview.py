"""开发用预览脚本：直接进入主界面并对每个页面截图。"""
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


def main():
    theme_name = sys.argv[1] if len(sys.argv) > 1 else "light"
    keys = sys.argv[2].split(",") if len(sys.argv) > 2 else [
        "dashboard", "projects", "todos", "calculator", "users", "settings", "logs"]

    from main import _enable_dpi_awareness
    _enable_dpi_awareness()

    DB.connect()
    admin = DB.query_one("SELECT * FROM users WHERE role='admin' ORDER BY id LIMIT 1")
    user = {k: admin[k] for k in ("id", "username", "display_name", "role")}

    root = tk.Tk()
    root.title("预览")
    try:
        root.state("zoomed")
    except tk.TclError:
        root.geometry("1440x900+0+0")
    THEME.set(theme_name)
    THEME.apply(root)
    root.configure(bg=THEME.c["bg"])
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()
    root.after(300, lambda: (root.lift(), root.focus_force()))

    app = FakeApp(user)
    win = MainWindow(root, app)
    app.main = win
    win.pack(fill="both", expand=True)

    from PIL import ImageGrab

    def shoot(name):
        root.update_idletasks()
        root.update()
        root.after(120, lambda: None)
        root.update()
        x, y = root.winfo_rootx(), root.winfo_rooty()
        w, h = root.winfo_width(), root.winfo_height()
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        path = os.path.join(OUT, f"ui_{theme_name}_{name}.png")
        img.save(path)
        print("saved", path, img.size)

    for key in keys:
        win.navigate(key)
        root.update_idletasks()
        root.update()
        root.after(200)
        root.update()
        shoot(key)

    root.destroy()


if __name__ == "__main__":
    main()
