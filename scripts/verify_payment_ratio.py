"""验证 v1.1.14：回款比例、开票金额自动计算与回款进度。

覆盖：
  1) 数据层：比例 / 开票金额落库、默认开票金额计算、项目回款进度
  2) 表单：比例联动自动算开票金额、手改金额后不被覆盖、编辑回填、非法比例拦截
  3) 台账：比例 / 开票 / 进度列、汇总进度条、CSV 导出新列
  4) 仪表盘：回款卡展示开票金额
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_ratio_cfg_")) / "config.json"),
)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(
    Path(tempfile.mkdtemp(prefix="pm_ratio_db_")) / "data.db")

import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    good = got == want
    ok = ok and good
    print(f"{label}: {got!r} (期望 {want!r}) {'OK' if good else 'FAIL'}")


def pump(root, times=4):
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
    pid = DB.create_project("比例开票验证项目", 1000000, 6, uid, client="测试客户")

    app.navigate("payments")
    pump(app.root, 5)
    page = app.main._pages["payments"]

    # ---------- 数据层：比例与开票金额 ----------
    p1 = DB.create_payment(pid, "预付款", 300000, ratio=30,
                           invoice_amount=300000, pay_date="2026-01-10",
                           status="已回款", created_by=uid)
    row = next(r for r in DB.list_payments() if r["id"] == p1)
    check("比例落库", row["ratio"], 30.0)
    check("开票金额落库", row["invoice_amount"], 300000.0)

    p2 = DB.create_payment(pid, "验收款", 200000, ratio=20,
                           invoice_amount=0, pay_date="2026-02-10",
                           status="已回款", created_by=uid)
    row2 = next(r for r in DB.list_payments() if r["id"] == p2)
    check("无开票金额时按比例兜底", row2["invoice_amount"], 200000.0)

    p3 = DB.create_payment(pid, "质保金", 100000, ratio=0,
                           invoice_amount=50000, expected_date="2026-12-20",
                           status="待回款", created_by=uid)
    row3 = next(r for r in DB.list_payments() if r["id"] == p3)
    check("手动开票金额保留", row3["invoice_amount"], 50000.0)
    check("无比例按回款金额兜底", DB.payment_summary()["invoice"], 550000.0)

    prog = DB.project_payment_progress(pid)
    check("项目回款进度", prog["progress"], 50.0)
    check("项目累计已到账", prog["received"], 500000.0)
    check("项目待回款", prog["pending"], 100000.0)

    # ---------- 表单联动 ----------
    import app.ui.payments as payments_mod
    from app.ui.payments import PaymentDialog

    dlg = PaymentDialog(app.root, page)
    pump(app.root, 2)
    set_project(dlg, pid)
    dlg.ratio_var.set("30")
    pump(app.root, 2)
    check("比例自动算开票金额", dlg.invoice_var.get(), "300000.00")
    check("比例自动带回款金额", dlg.amount_var.get(), "300000.00")

    # 用户手改回款金额后，再改比例不应覆盖回款金额
    dlg.amount_var.set("280000")
    pump(app.root, 1)
    dlg.ratio_var.set("50")
    pump(app.root, 2)
    check("手改金额后不被覆盖", dlg.amount_var.get(), "280000")
    check("比例变化仍更新开票", dlg.invoice_var.get(), "500000.00")

    dlg.type_var.set("进度款")
    dlg.status_var.set("已回款")
    dlg.pay_var.set("2026-03-05")
    dlg._save()
    p4 = next(r for r in DB.list_payments() if r["payment_type"] == "进度款")
    check("保存比例", p4["ratio"], 50.0)
    check("保存开票金额", p4["invoice_amount"], 500000.0)
    check("保存回款金额", p4["amount"], 280000.0)

    # 编辑回填
    edit = PaymentDialog(app.root, page, p4)
    pump(app.root, 2)
    check("编辑回填比例", edit.ratio_var.get(), "50")
    check("编辑回填开票金额", edit.invoice_var.get(), "500000.00")
    edit.destroy()

    # 非法比例拦截（替换 alert 避免模态阻塞）
    alerts: list[str] = []
    payments_mod.alert = lambda master, message, *a, **k: alerts.append(message)
    bad = PaymentDialog(app.root, page)
    pump(app.root, 2)
    set_project(bad, pid)
    bad.ratio_var.set("150%")
    bad.amount_var.set("10000")
    bad.invoice_var.set("10000")
    bad._save()
    check("超范围比例被拦截", any("比例" in x for x in alerts), True)
    bad.destroy()

    # ---------- 台账展示 ----------
    page.reload()
    pump(app.root, 2)
    vals = [page.tree.item(i, "values") for i in page.tree.get_children()]
    check("表格列数", len(vals[0]), 12)
    check("比例列展示", any(v[2] in ("30%", "50%", "20%") for v in vals), True)
    check("开票列展示", any(v[4] == "500,000.00" for v in vals), True)
    check("项目进度列展示", any(v[5].endswith("%") for v in vals), True)
    texts = labels_of(page)
    check("汇总含开票金额", any("开票金额" in t for t in texts), True)
    check("汇总含回款进度", any("回款进度" in t for t in texts), True)

    # ---------- CSV 导出 ----------
    out = str(Path(tempfile.mkdtemp(prefix="pm_ratio_out_")) / "回款.csv")
    payments_mod.filedialog.asksaveasfilename = lambda **kwargs: out
    page.export()
    header = Path(out).read_text(encoding="utf-8-sig").splitlines()[0]
    check("CSV 含比例列", "回款比例(%)" in header, True)
    check("CSV 含开票列", "本次开票金额(元)" in header, True)
    check("CSV 含进度列", "项目回款进度(%)" in header, True)

    # ---------- 仪表盘 ----------
    app.notify_data_changed()
    app.navigate("dashboard")
    pump(app.root, 5)
    dtexts = labels_of(app.main._pages["dashboard"])
    check("仪表盘回款率展示", any("回款率" in t for t in dtexts), True)
    check("仪表盘开票展示", any("开票" in t for t in dtexts), True)

    app.root.destroy()
    if app.tray:
        app.tray.stop()
    DB.close()
    print("\n===== 验证结果 =====")
    print("全部通过" if ok else "存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
