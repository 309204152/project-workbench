"""端到端流程测试：登录 → 主界面 → 页面切换 → 主题切换 → 退出。"""
from __future__ import annotations

import os
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 测试一律使用临时配置，绝不覆盖用户真实的 config.json
os.environ.setdefault(
    "PM_CONFIG_FILE",
    os.path.join(tempfile.mkdtemp(prefix="pm_cfg_"), "config.json"),
)

from main import App


def pump(root, times=5):
    for _ in range(times):
        root.update_idletasks()
        root.update()


def main():
    # 自动化测试：独立临时配置 + 独立临时数据库，不碰用户真实数据和配置
    from app.config import CONFIG
    CONFIG.set("db_path", os.path.join(tempfile.mkdtemp(prefix="pm_flow_"), "test.db"))
    CONFIG.set("db_configured", True)
    CONFIG.set("theme", "light")
    app = App()
    app.root.attributes("-topmost", True)
    pump(app.root, 4)
    assert app.login is not None, "登录页未创建"

    # 错误密码
    app.login.user_var.set("admin")
    app.login.pwd_var.set("wrong-pwd")
    app.login.do_login()
    pump(app.root, 2)
    assert app.current_user is None, "错误密码不应登录成功"
    assert app.login.err.cget("text").strip(), "应显示错误提示"
    print("错误密码拦截 OK:", app.login.err.cget("text").strip())

    # 正确密码
    app.login.pwd_var.set("admin123")
    app.login.do_login()
    import time
    time.sleep(0.35)
    pump(app.root, 6)
    assert app.current_user is not None, "登录失败"
    assert app.main is not None, "主窗口未创建"
    print("登录成功 OK:", app.current_user["username"], app.current_user["role"])

    # 遍历页面
    for key in ["projects", "todos", "performance", "calculator", "users", "logs",
                "settings", "dashboard"]:
        app.navigate(key)
        pump(app.root, 3)
        page = app.main._pages.get(key)
        assert page is not None, f"页面 {key} 未创建"
    print("页面切换 OK")

    # 业务动作：新建项目（走真实数据库）
    from app.ui.projects import ProjectDialog
    from app.db import DB
    app.navigate("projects")
    pump(app.root, 2)
    page = app.main._pages["projects"]
    before = len(page._rows)
    # 临时清空承担业绩，便于验证「金额 × 比例」的全额口径
    admin_id = app.current_user["id"]
    old_target = DB.get_target(admin_id, DB.current_year())
    DB.update_user(admin_id, annual_target=0)
    dlg = ProjectDialog(app.root, page)
    dlg.name_var.set("E2E 自动化测试项目")
    dlg.amount_var.set("123456")
    dlg.rate_var.set("7.5")
    pump(app.root, 2)
    assert "9,259" in dlg.bonus_lbl.cget("text"), dlg.bonus_lbl.cget("text")
    dlg._save()
    pump(app.root, 2)
    page.reload()
    pump(app.root, 2)
    assert len(page._rows) == before + 1, "项目未写入"
    found = next(r for r in page._rows if r["name"] == "E2E 自动化测试项目")
    assert abs(found["bonus_amount"] - 9259.2) < 0.01, found["bonus_amount"]
    print("新建项目 OK: 奖金 =", found["bonus_amount"])

    # 业绩扣除：设置承担业绩后，未达线项目奖金应归零
    DB.update_user(admin_id, annual_target=10000000)
    p = DB.get_project(found["id"])
    assert p["bonus_amount"] == 0, p["bonus_amount"]
    print("承担业绩扣减 OK: 未达线奖金 =", p["bonus_amount"])
    DB.update_user(admin_id, annual_target=old_target)

    # 清理测试数据
    DB.delete_project(found["id"])
    page.reload()
    pump(app.root, 2)
    assert len(page._rows) == before
    print("删除项目 OK")

    # 主题切换（触发整体重建）
    app.toggle_theme()
    pump(app.root, 4)
    assert app.main is not None, "切换主题后主窗口丢失"
    print("切换主题 OK ->", app.theme.name)

    # 退出登录
    app.logout()
    pump(app.root, 3)
    assert app.login is not None and app.current_user is None
    print("退出登录 OK")

    app.root.destroy()
    print("\n端到端流程全部通过")


if __name__ == "__main__":
    main()
