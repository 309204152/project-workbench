"""验证 v1.1.13：项目回款台账 + 仪表盘回款展示。

覆盖：
  1) 回款对话框新建（已回款 / 待回款）与项目汇总联动
  2) 回款台账筛选、排序、汇总、CSV 导出
  3) 编辑回款（金额 / 状态变更）与删除后的汇总重算
  4) 仪表盘回款卡片、回款动态、待回款提醒、登记入口与金额打码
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
    str(Path(tempfile.mkdtemp(prefix="pm_pay_cfg_")) / "config.json"),
)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(
    Path(tempfile.mkdtemp(prefix="pm_pay_db_")) / "data.db")

import main as main_mod  # noqa: E402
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
    try:
        if hasattr(widget, "cget") and "text" in widget.keys():
            t = str(widget.cget("text"))
            if t.strip():
                out.append(t)
    except Exception:
        pass
    for child in widget.winfo_children():
        out.extend(labels_of(child))
    return out


def set_project(dlg, pid):
    label = next(k for k, v in dlg._proj_map.items() if v == pid)
    dlg.project_var.set(label)


def main() -> int:
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    app.on_login(DB.authenticate("admin", "admin123"))
    uid = app.uid
    pid = DB.create_project("回款验证项目", 500000, 6, uid, client="星海科技")

    # ---------- 导航与页面 ----------
    app.navigate("payments")
    pump(app.root, 5)
    check("导航含项目回款", "payments" in app.main._nav, True)
    page = app.main._pages["payments"]
    check("台账初始为空", len(DB.list_payments(project_id=pid)), 0)

    from app.ui.payments import PaymentDialog

    # ---------- 对话框：新建已回款 ----------
    dlg = PaymentDialog(app.root, page)
    pump(app.root, 2)
    set_project(dlg, pid)
    dlg.type_var.set("预付款")
    dlg.amount_var.set("150000")
    dlg.status_var.set("已回款")
    dlg.pay_var.set("2026-01-15")
    dlg.remark.insert("1.0", "首付款到账")
    dlg._save()
    check("新建已回款落库", len(DB.list_payments(project_id=pid)), 1)
    check("项目已回款同步", DB.get_project(pid)["received_amount"], 150000)

    # ---------- 对话框：新建待回款 ----------
    dlg2 = PaymentDialog(app.root, page)
    pump(app.root, 2)
    set_project(dlg2, pid)
    dlg2.type_var.set("履约保证金")
    dlg2.amount_var.set("50000")
    dlg2.status_var.set("待回款")
    dlg2.pay_var.set("")
    dlg2.expected_var.set("2026-12-31")
    dlg2._save()
    check("待回款不计入已到账", DB.get_project(pid)["received_amount"], 150000)
    check("汇总待回款", DB.payment_summary()["pending"], 50000)

    # ---------- 台账展示与筛选 ----------
    page.reload()
    pump(app.root, 2)
    vals = [page.tree.item(i, "values") for i in page.tree.get_children()]
    check("表格行数", len(vals), 2)
    check("待回款排最前", vals[0][6], "待回款")
    check("类型展示", sorted(v[1] for v in vals), ["履约保证金", "预付款"])
    check("预期日期展示", any(v[8] == "2026-12-31" for v in vals), True)
    page.type_var.set("预付款")
    page._on_filter()
    pump(app.root, 2)
    check("类型筛选生效", len(page.tree.get_children()), 1)
    page.type_var.set("全部")
    page._on_filter()
    pump(app.root, 2)

    # ---------- 编辑：待回款转已回款 ----------
    pending = [r for r in DB.list_payments(project_id=pid) if r["status"] == "待回款"][0]
    edit = PaymentDialog(app.root, page, pending)
    pump(app.root, 2)
    edit.status_var.set("已回款")
    edit.amount_var.set("60000")
    edit.pay_var.set("2026-02-01")
    edit._save()
    check("编辑后项目已回款", DB.get_project(pid)["received_amount"], 210000)
    check("已无待回款计划", len(DB.upcoming_payments()), 0)

    # ---------- CSV 导出 ----------
    import app.ui.payments as payments_mod

    out = str(Path(tempfile.mkdtemp(prefix="pm_pay_out_")) / "回款.csv")
    payments_mod.filedialog.asksaveasfilename = lambda **kwargs: out
    page.export()
    content = Path(out).read_text(encoding="utf-8-sig")
    check("CSV 表头含回款类型", "回款类型" in content.splitlines()[0], True)
    check("CSV 含预付款", "预付款" in content, True)
    check("CSV 含履约保证金", "履约保证金" in content, True)

    # ---------- 仪表盘 ----------
    # 走真实流程：数据变动后通知仪表盘刷新（与按钮入口一致）
    app.notify_data_changed()
    app.navigate("dashboard")
    pump(app.root, 5)
    dpage = app.main._pages["dashboard"]
    texts = labels_of(dpage)
    check("回款指标卡", any("项目回款" in t for t in texts), True)
    check("回款动态区", any("回款动态" in t for t in texts), True)
    check("登记回款入口", any("登记回款" in t for t in texts), True)
    check("回款率展示", any("回款率" in t for t in texts), True)
    check("金额默认打码", any("¥ ****" in t for t in texts), True)
    check("仪表盘回款汇总", dpage.pay_summary["received"], 210000)

    # ---------- 删除后重算 ----------
    first = DB.list_payments(project_id=pid)[0]
    DB.delete_payment(first["id"])
    check("删除后项目已回款",
          DB.get_project(pid)["received_amount"], 210000 - first["amount"])

    app.root.destroy()
    if app.tray:
        app.tray.stop()
    DB.close()
    print("\n===== 验证结果 =====")
    print("全部通过" if ok else "存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
