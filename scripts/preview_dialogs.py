"""开发用：对话框截图。"""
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
    from main import _enable_dpi_awareness
    _enable_dpi_awareness()
    DB.connect()
    admin = DB.query_one("SELECT * FROM users WHERE role='admin' ORDER BY id LIMIT 1")
    user = {k: admin[k] for k in ("id", "username", "display_name", "role")}

    root = tk.Tk()
    root.geometry("1600x900+0+0")
    THEME.set(theme_name)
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

    from PIL import ImageGrab
    from app.ui.projects import ProjectDialog, ProjectsPage
    from app.ui.todos import TodoDialog

    def shoot(dlg, name):
        import time
        dlg.lift()
        dlg.attributes("-topmost", True)
        dlg._fit_height()
        for _ in range(6):
            dlg.update_idletasks()
            dlg.update()
            time.sleep(0.06)
        x, y = dlg.winfo_rootx(), dlg.winfo_rooty()
        w, h = dlg.winfo_width(), dlg.winfo_height()
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        path = os.path.join(OUT, f"dlg_{theme_name}_{name}.png")
        img.save(path)
        print("saved", path, img.size)

    page = win._pages["projects"]
    proj = DB.list_projects(int(user["id"]), True)[1]
    dlg = ProjectDialog(root, page, proj)
    shoot(dlg, "project_edit")
    dlg.destroy()

    dlg2 = ProjectDialog(root, page, None)
    shoot(dlg2, "project_new")
    dlg2.destroy()

    win.navigate("todos")
    root.update()
    tdlg = TodoDialog(root, win._pages["todos"], DB.list_todos()[0])
    shoot(tdlg, "todo")
    tdlg.destroy()

    # 业绩考核明细
    win.navigate("performance")
    root.update()
    rows = win._pages["performance"]._rows
    if rows:
        from app.ui.performance import PerformanceDetailDialog
        dd = PerformanceDetailDialog(root, THEME, rows[0], 2026)
        shoot(dd, "performance_detail")
        dd.destroy()

    # 首次启动：数据库位置向导
    from app.ui.first_run import DatabaseSetupDialog
    fd = DatabaseSetupDialog(root, THEME, "")
    shoot(fd, "first_run")
    fd.destroy()

    root.destroy()


if __name__ == "__main__":
    main()
