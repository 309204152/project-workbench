"""验证「项目管理」「待办事项」两个页面的年度筛选。

造跨年度数据：
  项目  —— 去年 2 个（50 万 + 30 万）、今年 1 个（120 万）
  待办  —— 去年 2 条（截止日期在去年）、今年 1 条、以及 1 条无截止日期（按创建时间归今年）

逐项断言：下拉默认值、切换后行数、合计金额、业绩口径标签、CSV 导出内容。
最后输出两张截图到 docs/screenshots/。
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_year_cfg_")) / "config.json"),
)

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_year_db_")) / "data.db"
CONFIG.set("db_path", str(TMP_DB))
CONFIG.set("db_configured", True)
CONFIG.set("theme", "light")
CONFIG.set("minimize_to_tray", False)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(TMP_DB)

import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    good = got == want
    ok = ok and good
    print(f"{label}: {got} (期望 {want}) {'OK' if good else 'FAIL'}")


def pump(root, ms=250):
    root.update()
    root.after(ms, root.quit)
    root.mainloop()


def raise_window(root) -> None:
    import ctypes
    import time as _t
    hwnd = int(root.wm_frame(), 16)
    u32 = ctypes.windll.user32
    root.deiconify()
    root.lift()
    root.focus_force()
    root.update()
    u32.keybd_event(0x12, 0, 0, 0)
    _t.sleep(0.05)
    u32.ShowWindow(hwnd, 9)
    u32.SetForegroundWindow(hwnd)
    u32.keybd_event(0x12, 0, 2, 0)
    root.update()


def shot_window(root, path: Path) -> None:
    """只截程序窗口本身，避免把桌面任务栏拍进来。"""
    from PIL import ImageGrab
    raise_window(root)
    pump(root, 400)
    # 锁屏时前台窗口不是本程序，ImageGrab 只能拍到壁纸，直接放弃而不是产出废图
    import ctypes
    u32 = ctypes.windll.user32
    hwnd = u32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    u32.GetWindowTextW(hwnd, buf, 256)
    if root.title() not in buf.value:
        print(f"截图跳过：桌面已锁屏（前台窗口 = {buf.value!r}）")
        return
    im = ImageGrab.grab(all_screens=True)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    w, h = root.winfo_width(), root.winfo_height()
    im.crop((x, y, x + w, y + h)).save(path)
    print("截图:", path)


def main() -> int:
    app = main_mod.App()
    if app.tray:
        app.tray.stop()
    app.tray = None
    app.on_login(DB.authenticate("admin", "admin123"))
    uid = app.uid
    year = dt.date.today().year
    prev = year - 1

    # ---------------- 造数据 ----------------
    DB.create_project("旧年·官网改版", 500_000, 8, uid, assess_year=prev,
                      status="已完成", client="星海科技")
    DB.create_project("旧年·小程序二期", 300_000, 8, uid, assess_year=prev,
                      status="已完成", client="云岭食品")
    DB.create_project("本年·数据中台", 1_200_000, 10, uid, assess_year=year,
                      status="进行中", client="滨江产业园")

    DB.create_todo(created_by=uid, title="旧年・报销单据归档", status="已完成",
                   due_date=f"{prev}-06-30", priority="低")
    DB.create_todo(created_by=uid, title="旧年・合同续签", status="待办",
                   due_date=f"{prev}-12-31", priority="中")
    DB.create_todo(created_by=uid, title="本年・季度复盘", status="待办",
                   due_date=f"{year}-03-15", priority="高")
    DB.create_todo(created_by=uid, title="本年・无截止日期的事项", status="待办",
                   due_date="", priority="中")

    # ---------------- 数据层 ----------------
    check("available_years 含去年", prev in DB.available_years(), True)
    check("available_years(todos) 含去年", prev in DB.available_years("todos"), True)
    check(f"list_projects({prev})", len(DB.list_projects(uid, True, year=prev)), 2)
    check(f"list_todos({prev})", len(DB.list_todos(uid, True, year=prev)), 2)
    check(f"list_todos({year}) 含无截止日期项",
          len(DB.list_todos(uid, True, year=year)), 2)
    check("list_todos 不传 year 仍返回全部", len(DB.list_todos(uid, True)), 4)

    # ---------------- 项目管理页 ----------------
    app.navigate("projects")
    pp = app.main._pages["projects"]
    pump(app.root)
    check("项目页默认年度", pp.year, None)
    check("项目页下拉默认文案", pp.year_var.get(), "全部年度")
    check("全部年度行数", len(pp._rows), 3)
    check("全部年度合计金额", round(sum(r["amount"] for r in pp._rows), 2), 2_000_000.0)

    pp.year_var.set(f"{prev} 年")
    pp._on_year_change()
    pump(app.root)
    check(f"{prev} 年行数", len(pp._rows), 2)
    check(f"{prev} 年合计金额", round(sum(r["amount"] for r in pp._rows), 2), 800_000.0)
    check(f"{prev} 年承担业绩标签", pp._summary_caps["target"].cget("text"),
          f"{prev} 承担业绩")
    check(f"{prev} 年已回款无异常", pp._summary_labels["count"].cget("text"), "2")

    pp.year_var.set(f"{year} 年")
    pp._on_year_change()
    pump(app.root)
    check(f"{year} 年行数", len(pp._rows), 1)
    check(f"{year} 年合计金额", round(sum(r["amount"] for r in pp._rows), 2),
          1_200_000.0)
    check(f"{year} 年业绩标签", pp._summary_caps["achieved"].cget("text"),
          f"{year} 年度业绩")

    # 关键词 + 年度 组合筛选
    pp.year_var.set(f"{prev} 年")
    pp._on_year_change()
    pp.keyword_var.set("官网")
    pp.reload()
    pump(app.root)
    check("去年 + 关键词「官网」", len(pp._rows), 1)
    pp.keyword_var.set("")
    pp.reload()
    pump(app.root)

    # CSV 导出（屏蔽文件对话框与资源管理器）
    import app.ui.projects as pj
    csv_path = Path(tempfile.mkdtemp(prefix="pm_year_csv_")) / "out.csv"
    pj.filedialog.asksaveasfilename = lambda **kw: str(csv_path)
    pj.os.startfile = lambda *a, **k: None
    pp.export()
    rows = list(csv.reader(csv_path.open(encoding="utf-8-sig")))
    check("CSV 表头首列", rows[0][0], "序号")
    check("CSV 数据行数", len([r for r in rows[1:] if r and r[0] and not r[0].startswith("合计")]),
          2)
    total_line = [r for r in rows if r and r[0].startswith("合计")]
    check("CSV 合计行标注年度", total_line[0][0] if total_line else "", f"合计（{prev} 年）")

    # 截图：项目管理（去年）
    shot_window(app.root, ROOT / "docs" / "screenshots" / "14_projects_year.png")

    # ---------------- 待办事项页 ----------------
    app.navigate("todos")
    tp = app.main._pages["todos"]
    pump(app.root)
    check("待办页默认年度", tp.year, None)
    check("待办页全部年度行数", len(tp._rows), 4)
    check("待办页未完成计数", tp._stat_lbls["open"].cget("text"), "3")

    tp.year_var.set(f"{prev} 年")
    tp._on_year_change()
    pump(app.root)
    check(f"待办页 {prev} 年行数", len(tp._rows), 2)
    check(f"待办页 {prev} 年已完成", tp._stat_lbls["done"].cget("text"), "1")
    check(f"待办页 {prev} 年统计文案", tp._scope_lbl.cget("text"),
          f"统计范围：{prev} 年度（按截止日期归集）")

    tp.year_var.set(f"{year} 年")
    tp._on_year_change()
    pump(app.root)
    check(f"待办页 {year} 年行数", len(tp._rows), 2)
    check(f"待办页 {year} 年未完成", tp._stat_lbls["open"].cget("text"), "2")

    # 截图：待办（去年）
    tp.year_var.set(f"{prev} 年")
    tp._on_year_change()
    shot_window(app.root, ROOT / "docs" / "screenshots" / "15_todos_year.png")

    # 回到全部年度，避免留下筛选态
    tp.year_var.set("全部年度")
    tp._on_year_change()
    pump(app.root)
    check("待办页可切回全部年度", len(tp._rows), 4)

    print("RESULT:", "PASS 项目管理 / 待办事项支持按年度筛选" if ok else "FAIL")
    app.quit_app()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
