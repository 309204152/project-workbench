"""验证 v1.1.11 新建项目新增字段：商务/设计负责人及联系方式。

覆盖：
  1) 表单默认值与历史联想候选注入
  2) 联系方式校验（合法/非法）
  3) 新建项目提交：字段随 payload 落库
  4) 编辑项目：打开已有项目时回填，修改后再保存
  5) 表格列头 / 单元格显示
  6) CSV 导出列
"""
from __future__ import annotations

import csv
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_owner_cfg_")) / "config.json"),
)

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_owner_db_")) / "data.db"
CONFIG.set("db_path", str(TMP_DB))
CONFIG.set("db_configured", True)
CONFIG.set("theme", "light")
CONFIG.set("minimize_to_tray", False)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(TMP_DB)

import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402
from app.ui.projects import valid_contact  # noqa: E402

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


def main() -> int:
    # ---------- 纯函数校验 ----------
    check("联系方式留空合法", valid_contact(""), True)
    check("手机号合法", valid_contact("13800001001"), True)
    check("座机合法", valid_contact("0851-1234567"), True)
    check("邮箱合法", valid_contact("lisi@example.com"), True)
    check("微信号合法", valid_contact("wx_lisi_2026"), True)
    check("纯 1 位数字非法", valid_contact("1"), False)
    check("错误邮箱非法", valid_contact("abc@"), False)
    check("超长非法", valid_contact("x" * 61), False)

    # ---------- 启动应用 ----------
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    app.on_login(DB.authenticate("admin", "admin123"))
    uid = app.uid
    app.navigate("projects")
    page = app.main._pages["projects"]
    pump(app.root)
    from app.ui.projects import ProjectDialog

    # 历史联想：先把值写入 config 历史，再打开对话框看 hint
    from app.config import remember_inputs
    remember_inputs({
        "business_owner": "历史商务", "business_contact": "13900000000",
        "design_owner": "历史设计", "design_contact": "design@example.com",
    })

    # ---------- 新建：构建对话框，填写并保存 ----------
    dlg = ProjectDialog(app.root, page)
    pump(app.root, 2)
    check("新建对话框商务负责人默认空", dlg.business_owner_var.get(), "")
    check("历史商务进入联想候选", "历史商务" in dlg._business_owner_hints, True)
    check("历史设计联系方式进入联想候选",
          "design@example.com" in dlg._design_contact_hints, True)
    dlg.name_var.set("负责人字段验证项目")
    dlg.amount_var.set("200000")
    dlg.rate_var.set("10")
    dlg.business_owner_var.set("王敏")
    dlg.business_contact_var.set("13800001001")
    dlg.design_owner_var.set("李设计")
    dlg.design_contact_var.set("lisi@example.com")
    # 直接调用 _save：成功会 destroy 并置 result=True
    dlg._save()
    pump(app.root)
    check("保存成功", dlg.result, True)

    row = next(r for r in DB.list_projects(uid, True)
               if r["name"] == "负责人字段验证项目")
    check("DB 商务负责人", row["business_owner"], "王敏")
    check("DB 商务联系方式", row["business_contact"], "13800001001")
    check("DB 设计负责人", row["design_owner"], "李设计")
    check("DB 设计联系方式", row["design_contact"], "lisi@example.com")

    # ---------- 表格展示 ----------
    page.reload()
    pump(app.root)
    cols = page.tree["columns"]
    for col in ("business_owner", "business_contact", "design_owner", "design_contact"):
        check(f"表格含列 {col}", col in cols, True)
    iid = str(row["id"])
    values = list(page.tree.item(iid, "values"))
    check("表格商务负责人单元格", values[cols.index("business_owner")], "王敏")
    check("表格设计联系方式单元格",
          values[cols.index("design_contact")], "lisi@example.com")
    heads = [page.tree.heading(c, "text") for c in cols]
    check("表头商务联系方式", "商务联系方式" in heads, True)

    # ---------- 编辑：回填与修改 ----------
    proj = DB.get_project(row["id"])
    edlg = ProjectDialog(app.root, page, proj)
    pump(app.root, 2)
    check("编辑回填商务负责人", edlg.business_owner_var.get(), "王敏")
    check("编辑回填设计联系方式", edlg.design_contact_var.get(), "lisi@example.com")
    edlg.business_contact_var.set("13700002222")
    edlg._save()
    pump(app.root)
    check("编辑保存成功", edlg.result, True)
    updated = DB.get_project(row["id"])
    check("编辑后商务联系方式", updated["business_contact"], "13700002222")
    check("编辑后其他字段不变", updated["design_owner"], "李设计")

    # ---------- CSV 导出 ----------
    import app.ui.projects as pj
    csv_path = Path(tempfile.mkdtemp(prefix="pm_owner_csv_")) / "out.csv"
    pj.filedialog.asksaveasfilename = lambda **kw: str(csv_path)
    pj.os.startfile = lambda *a, **k: None
    page.export()
    rows = list(csv.reader(csv_path.open(encoding="utf-8-sig")))
    for name in ("商务负责人", "商务联系方式", "设计负责人", "设计联系方式"):
        check(f"CSV 表头 {name}", name in rows[0], True)
    data_row = next(r for r in rows[1:] if r and r[0] == row["seq_no"])
    check("CSV 商务负责人值", data_row[rows[0].index("商务负责人")], "王敏")
    check("CSV 设计联系方式值",
          data_row[rows[0].index("设计联系方式")], "lisi@example.com")

    print("RESULT:", "PASS 新建项目新增负责人字段全链路" if ok else "FAIL")
    app.quit_app()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
