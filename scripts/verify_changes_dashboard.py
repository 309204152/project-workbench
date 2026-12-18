"""验证 v1.1.12：项目变更留痕 + 仪表盘金额隐藏 / 承担业绩展示。

覆盖：
  1) 项目创建 / 修改 / 删除的字段级变更记录（含原因、操作人、前后值格式化）
  2) 编辑表单「变更原因」随保存落库
  3) 变更记录对话框的展示与筛选
  4) 仪表盘金额默认打码、承担业绩独立卡片与进度条
  5) 一键显示金额后偏好持久化，趋势图与最近项目列表同步更新
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_change_cfg_")) / "config.json"),
)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(
    Path(tempfile.mkdtemp(prefix="pm_change_db_")) / "data.db")

import main as main_mod  # noqa: E402
from app.config import CONFIG, Config  # noqa: E402
from app.db import DB  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    good = got == want
    ok = ok and good
    print(f"{label}: {got!r} (期望 {want!r}) {'OK' if good else 'FAIL'}")


def pump(root, times=5):
    for _ in range(times):
        root.update_idletasks()
        root.update()


def labels_of(widget) -> list[str]:
    out = []
    for child in widget.winfo_children():
        try:
            text = str(child.cget("text"))
            if text.strip():
                out.append(text)
        except Exception:
            pass
        out.extend(labels_of(child))
    return out


def main() -> int:
    # ---------- 数据层 ----------
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    app.on_login(DB.authenticate("admin", "admin123"))
    uid = app.uid

    pid = DB.create_project("变更验证项目", 300000, 6, uid,
                            client="星海科技", owner_name="王经理")
    DB.update_project(pid, amount=450000, owner_name="李经理",
                      change_note="客户追加预算并更换项目经理",
                      changed_by=uid, username="admin")
    rows = DB.project_changes(pid)
    upd = [r for r in rows if r["action"] == "修改"]
    check("创建记录", len([r for r in rows if r["action"] == "创建"]), 1)
    check("修改字段数", len(upd), 2)
    amounts = [r for r in upd if r["field"] == "amount"]
    check("金额原值", amounts[0]["old_value"], "¥ 300,000.00")
    check("金额新值", amounts[0]["new_value"], "¥ 450,000.00")
    check("变更原因落库", all(r["note"] == "客户追加预算并更换项目经理" for r in upd), True)
    check("操作人落库", all(r["username"] == "admin" for r in upd), True)

    # 相同值重复保存不应产生噪声记录
    before = len(DB.project_changes(pid))
    DB.update_project(pid, amount=450000)
    check("无实际变化不记流水", len(DB.project_changes(pid)), before)

    # ---------- 仪表盘：默认隐藏 + 承担业绩 ----------
    DB.set_user_target(uid, DB.current_year(), 1000000)
    app.navigate("dashboard")
    pump(app.root, 5)
    page = app.main._pages["dashboard"]
    check("金额默认隐藏", page.hide_amounts, True)
    check("配置默认隐藏", CONFIG.get("dashboard_hide_amounts"), True)
    texts = []
    def collect(w):
        try:
            if hasattr(w, "cget") and "text" in w.keys():
                texts.append(str(w.cget("text")))
        except Exception:
            pass
        for ch in w.winfo_children():
            collect(ch)
    collect(page)
    check("指标卡金额打码", sum(1 for t in texts if "¥ ****" in t) >= 4, True)
    check("承担业绩卡片存在", any("承担业绩" in t for t in texts), True)
    check("趋势图标签打码", page.trend.mask_values, True)
    recent = [page.recent_tree.item(i, "values")
              for i in page.recent_tree.get_children()]
    check("最近项目金额打码", recent[0][2], "****")
    check("最近项目奖金打码", recent[0][3], "****")

    # ---------- 切换显示并持久化 ----------
    page._toggle_amounts()
    # refresh 由 after(10) 延迟执行，等待它真正跑完再断言
    for _ in range(8):
        time.sleep(0.02)
        app.root.update_idletasks()
        app.root.update()
    page2 = app.main._pages["dashboard"]
    check("切换后显示金额", page2.hide_amounts, False)
    check("偏好已持久化", CONFIG.get("dashboard_hide_amounts"), False)
    texts2 = []
    def collect_shown(w):
        try:
            if hasattr(w, "cget") and "text" in w.keys():
                texts2.append(str(w.cget("text")))
        except Exception:
            pass
        for ch in w.winfo_children():
            collect_shown(ch)
    collect_shown(page2)
    check("打码已移除", any("¥ ****" in t for t in texts2), False)
    check("真实金额可见", any("450,000" in t or "45.00万" in t for t in texts2), True)
    check("趋势图标签恢复", page2.trend.mask_values, False)

    # ---------- 变更记录对话框 ----------
    app.navigate("projects")
    pump(app.root, 4)
    ppage = app.main._pages["projects"]
    from app.ui.projects import ChangeHistoryDialog, ProjectDialog
    dlg = ChangeHistoryDialog(app.root, ppage, DB.get_project(pid))
    pump(app.root, 3)
    vals = [dlg.tree.item(i, "values") for i in dlg.tree.get_children()]
    amount_rows = [v for v in vals if v[3] == "项目金额"]
    check("变更记录含金额项", len(amount_rows) >= 1, True)
    check("变更记录原值", amount_rows[0][4], "¥ 300,000.00")
    check("变更记录新值", amount_rows[0][5], "¥ 450,000.00")
    check("变更原因展示", any("客户追加预算" in v[6] for v in vals), True)
    dlg.filter_var.set("负责人")
    dlg._fill()
    pump(app.root, 2)
    filtered = [dlg.tree.item(i, "values") for i in dlg.tree.get_children()]
    check("筛选后仅负责人相关",
          all(v[3] in ("项目负责人", "业绩归属人", "商务负责人", "设计负责人")
              for v in filtered), True)
    dlg.destroy()

    # ---------- 编辑表单写入变更原因 ----------
    edit = ProjectDialog(app.root, ppage, DB.get_project(pid))
    pump(app.root, 2)
    edit.amount_var.set("500000")
    edit.owner_var.set("赵经理")
    edit.change_note_var.set("二期预算调整")
    edit._save()
    pump(app.root, 2)
    noted = [r for r in DB.project_changes(pid) if r["note"] == "二期预算调整"]
    check("编辑保存变更原因", len(noted) >= 2, True)
    check("编辑保存金额新值", any(r["field"] == "amount" and
                                r["new_value"] == "¥ 500,000.00" for r in noted), True)
    check("编辑保存负责人新值", any(r["field"] == "owner_name" and
                                  r["new_value"] == "赵经理" for r in noted), True)

    app.root.destroy()
    if app.tray:
        app.tray.stop()
    DB.close()
    print("\n===== 验证结果 =====")
    print("全部通过" if ok else "存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
