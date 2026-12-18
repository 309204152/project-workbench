"""界面冒烟测试：构建全部页面并驱动事件循环，检查无异常。"""
from __future__ import annotations

import os
import sys
import tempfile
import tkinter as tk
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import DB, Database
from app.theme import THEME
from app.ui.login import LoginView
from app.ui.main_window import MainWindow

errors: list[str] = []


class FakeApp:
    def __init__(self, user):
        self.theme = THEME
        self.current_user = user
        self.main = None
        self.rebuilt = 0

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
        self.rebuilt += 1

    def rebuild(self, toast_msg=None):
        self.rebuilt += 1

    def navigate(self, key):
        if self.main:
            self.main.navigate(key)

    def notify_data_changed(self):
        pass

    def logout(self):
        pass

    def on_login(self, user):
        self.current_user = user


def pump(root, times=6):
    for _ in range(times):
        root.update_idletasks()
        root.update()


def main():
    tmp = tempfile.mktemp(suffix=".db")
    db = Database(tmp)
    db.connect()
    admin_id = db.create_user("admin", "admin123", "管理员", "admin")
    uid = db.create_user("zhang", "pass1234", "张三", "user")
    db.update_user(uid, annual_target=800000)
    # 灌入演示数据
    pid1 = db.create_project("企业官网建设项目", 268000, 5, admin_id,
                             client="星海科技", status="进行中", owner_name="张三",
                             start_date="2026-09-01", due_date="2026-12-31",
                             received_amount=120000, progress=65,
                             remark="含前端改版与后台管理")
    pid2 = db.create_project("小程序会员系统", 158000, 8, admin_id,
                             client="云岭食品", status="已完成",
                             start_date="2026-06-01", due_date="2026-09-30",
                             received_amount=158000, progress=100)
    db.create_project("内部OA升级", 96000, 3, admin_id, status="未开始")
    db.create_todo("整理项目验收材料", admin_id, project_id=pid2, priority="高",
                   due_date="2026-11-10", detail="包含验收报告与发票")
    db.create_todo("与客户确认二期需求", admin_id, project_id=pid1, priority="中",
                   due_date="2026-11-25")
    db.create_todo("提交月度奖金结算表", admin_id, priority="高", due_date="2026-11-18")
    db.create_todo("已完成的历史任务", admin_id, priority="低",
                   due_date="2026-11-01", status="已完成")
    DB._path = db.path
    DB._conn = db.conn

    root = tk.Tk()
    root.geometry("1360x860")
    root.report_callback_exception = lambda *a: errors.append(
        "".join(traceback.format_exception(*a)))
    THEME.set("light")
    THEME.apply(root)

    # 登录页
    try:
        login = LoginView(root, FakeApp({"id": admin_id, "username": "admin",
                                         "display_name": "管理员", "role": "admin"}))
        login.pack(fill="both", expand=True)
        pump(root)
        login.destroy()
        print("登录页 OK")
    except Exception:
        errors.append(traceback.format_exc())

    # 主窗口 + 全部页面
    for role, user in (("admin", {"id": admin_id, "username": "admin",
                                  "display_name": "管理员", "role": "admin"}),
                       ("user", {"id": uid, "username": "zhang",
                                 "display_name": "张三", "role": "user"})):
        app = FakeApp(user)
        try:
            win = MainWindow(root, app)
            app.main = win
            win.pack(fill="both", expand=True)
            pump(root)
            keys = ["dashboard", "projects", "payments", "todos", "performance",
                    "calculator", "users", "gantt", "settings", "logs"]
            for key in keys:
                if key not in win._nav and role != "admin":
                    continue
                win.navigate(key)
                pump(root, 3)
                print(f"[{role}] 页面 {key} OK")
            # 深浅主题各构建一次
            THEME.set("dark")
            THEME.apply(root)
            win.invalidate()
            win.navigate("dashboard")
            pump(root, 3)
            THEME.set("light")
            THEME.apply(root)
            win.destroy()
            pump(root, 2)
        except Exception:
            errors.append(f"role={role}\n" + traceback.format_exc())

    # 对话框构建检查
    try:
        app = FakeApp({"id": admin_id, "username": "admin",
                       "display_name": "管理员", "role": "admin"})
        win = MainWindow(root, app)
        app.main = win
        win.pack(fill="both", expand=True)
        win.navigate("projects")
        pump(root, 3)
        page = win._pages["projects"]
        from app.ui.projects import ProjectDialog
        dlg = ProjectDialog(root, page)
        pump(root, 2)
        dlg.amount_var.set("500000")
        dlg.rate_var.set("12")
        pump(root, 2)
        bonus_text = dlg.bonus_lbl.cget("text")
        # 新增字段的控件与预填均可用
        dlg.business_owner_var.set("王敏")
        dlg.business_contact_var.set("13800001001")
        dlg.design_owner_var.set("李设计")
        dlg.design_contact_var.set("lisi@example.com")
        pump(root, 2)
        dlg.destroy()
        print("项目对话框 OK，奖金预览 =", bonus_text, "（商务/设计负责人字段可用）")

        # 变更记录对话框（含筛选切换）
        from app.ui.projects import ChangeHistoryDialog
        hist = ChangeHistoryDialog(root, page, DB.get_project(pid1))
        pump(root, 2)
        row_count = len(hist.tree.get_children())
        hist.filter_var.set("金额与业绩")
        hist._fill()
        pump(root, 1)
        hist.destroy()
        print("变更记录对话框 OK，记录数 =", row_count)

        from app.ui.todos import TodoDialog
        win.navigate("todos")
        pump(root, 2)
        tdlg = TodoDialog(root, win._pages["todos"])
        pump(root, 2)
        tdlg.destroy()
        print("待办对话框 OK")

        from app.ui.payments import PaymentDialog
        win.navigate("payments")
        pump(root, 2)
        pldlg = PaymentDialog(root, win._pages["payments"])
        pump(root, 2)
        pldlg.type_var.set("预付款")
        pldlg.amount_var.set("120000")
        pldlg.status_var.set("待回款")
        pldlg.expected_var.set("2026-12-31")
        pump(root, 2)
        pldlg.destroy()
        print("回款对话框 OK（类型 / 金额 / 状态 / 预计日期可用）")

        from app.ui.settings import ChangePasswordDialog
        win.navigate("settings")
        pump(root, 2)
        pd = ChangePasswordDialog(root, win._pages["settings"], THEME)
        pump(root, 2)
        pd.destroy()
        print("改密对话框 OK")
        win.destroy()
    except Exception:
        errors.append(traceback.format_exc())

    root.destroy()
    db.close()
    try:
        os.unlink(tmp)
    except OSError:
        pass

    if errors:
        print("\n===== 发现异常 =====")
        for e in errors:
            print(e)
        sys.exit(1)
    print("\n全部界面构建通过")


if __name__ == "__main__":
    main()
