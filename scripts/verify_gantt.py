"""验证甘特图工具：模版载入、行选择、新增任务、三种格式导出、浅色/深色界面。

全部使用临时配置与临时库，不碰用户真实数据。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

CFG = Path(tempfile.mkdtemp(prefix="pm_gantt_cfg_")) / "config.json"
DBF = Path(tempfile.mkdtemp(prefix="pm_gantt_db_")) / "data.db"
OUT = Path(tempfile.mkdtemp(prefix="pm_gantt_out_"))
CFG.write_text(json.dumps({
    "db_path": str(DBF), "db_configured": True, "theme": "light",
    "minimize_to_tray": False,
}, ensure_ascii=False), encoding="utf-8")
os.environ["PM_CONFIG_FILE"] = str(CFG)

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(DBF)

import main as main_mod  # noqa: E402
import app.ui.gantt as G  # noqa: E402
from app.db import DB  # noqa: E402
from app.gantt import TEMPLATES, build_tasks, KIND_GROUP
import app.gantt as gantt  # noqa: E402

u = ctypes.windll.user32
RESULTS: dict[str, object] = {}


def work_area():
    r = w.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
    return r.left, r.top, r.right, r.bottom


def grab(root, path: Path) -> None:
    from PIL import ImageGrab
    hwnd = int(root.wm_frame(), 16)
    root.deiconify()
    root.update()
    u.keybd_event(0x12, 0, 0, 0)
    u.ShowWindow(hwnd, 9)
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)
    for _ in range(5):
        root.update()
        time.sleep(0.12)
    root.update()
    root.attributes("-topmost", True)      # 强制压到最前，避免被浏览器抢走
    root.update()
    time.sleep(0.35)
    try:
        img = ImageGrab.grab()
    finally:
        try:
            root.attributes("-topmost", False)
        except Exception:
            pass
    print(f"[grab] root={root.winfo_rootx()},{root.winfo_rooty()} "
          f"size={root.winfo_width()}x{root.winfo_height()} "
          f"screen={root.winfo_screenwidth()}x{root.winfo_screenheight()} "
          f"img={img.size} work={work_area()}", flush=True)
    sw = root.winfo_screenwidth() or img.width
    k = img.width / float(sw)
    x1, y1 = root.winfo_rootx(), root.winfo_rooty()
    x2, y2 = x1 + root.winfo_width(), y1 + root.winfo_height()
    wx1, wy1, wx2, wy2 = work_area()
    x1, y1 = max(x1, wx1), max(y1, wy1)
    x2, y2 = min(x2, wx2), min(y2, wy2)
    box = (int(x1 * k), int(y1 * k), int(x2 * k), int(y2 * k))
    if box[2] - box[0] < 50 or box[3] - box[1] < 50:
        img.save(path)
    else:
        img.crop(box).save(path)


def main() -> int:
    # 对话框与资源管理器在实际测试里会阻塞，替换为无副作用实现
    G.confirm = lambda *a, **kw: True
    G.alert = lambda *a, **kw: print("ALERT:", a[1] if len(a) > 1 else a)
    saved: list[Path] = []

    def fake_save(**kw):
        ext = kw.get("defaultextension", ".bin")
        p = OUT / f"gantt_test{ext}"
        saved.append(p)
        return str(p)

    G.filedialog.asksaveasfilename = fake_save
    G.os.startfile = lambda p: None
    G.toast = lambda *a, **kw: None

    print("[step] 创建应用", flush=True)
    app = main_mod.App()
    print("[step] 应用已创建", flush=True)
    if app.tray:
        app.tray.stop()
    app.tray = None
    app.on_login(DB.authenticate("admin", "admin123"))
    app.root.geometry("1360x860+40+20")
    app.navigate("gantt")
    print("[step] 已进入甘特页", flush=True)
    for _ in range(6):
        app.root.update()
        time.sleep(0.15)

    page = app.main._pages["gantt"]
    RESULTS["页面已打开"] = page.winfo_exists() == 1
    RESULTS["默认载入模版"] = page.tpl_name
    RESULTS["默认行数"] = len(page.tasks)
    RESULTS["含阶段行"] = any(t.is_group for t in page.tasks)
    RESULTS["画布已绘制"] = len(page.canvas.find_all()) > 30
    RESULTS["表头已绘制"] = len(page.header_canvas.find_all()) > 5
    RESULTS["统计文字"] = page.hint.cget("text")

    # ---- 左表必须同时有「开始 / 结束」两列（v1.1.10 补的）
    head_texts = [page.header_canvas.itemcget(i, "text")
                  for i in page.header_canvas.find_all()
                  if page.header_canvas.type(i) == "text"]
    RESULTS["表头含开始列"] = "开始" in head_texts
    RESULTS["表头含结束列"] = "结束" in head_texts
    body_texts = [page.canvas.itemcget(i, "text")
                  for i in page.canvas.find_all() if page.canvas.type(i) == "text"]
    import re as _re
    date_like = [t for t in body_texts if _re.fullmatch(r"\d{2}-\d{2}", t or "")]
    RESULTS["左表日期单元格数"] = len(date_like)
    RESULTS["统计含计划周期"] = "结束" in page.hint.cget("text")
    RESULTS["左列总宽"] = gantt.LEFT_W

    grab(app.root, OUT / "gantt_light.png")

    # ---- 换工程类模版
    page.tpl_var.set(TEMPLATES[1].name)
    page.apply_template()
    for _ in range(4):
        app.root.update()
        time.sleep(0.1)
    RESULTS["切换模版后行数"] = len(page.tasks)
    RESULTS["切换模版名称"] = page.tpl_name
    RESULTS["模版已换"] = page.tpl_name == TEMPLATES[1].name
    grab(app.root, OUT / "gantt_engineering.png")

    # ---- 点选第 3 行
    row_h = 30
    page.canvas.event_generate("<Button-1>", x=200, y=int(row_h * 2.5))
    app.root.update()
    page._on_click(type("E", (), {"y": int(row_h * 2.5)}))
    app.root.update()
    RESULTS["点选行号"] = page.selected
    RESULTS["点选命中"] = page._selected_task().name if page._selected_task() else None

    # ---- 新增任务（直接构造对话框并填值）
    before = len(page.tasks)
    dlg = G.TaskDialog(app.root, page, None)
    dlg.update_idletasks()
    dlg.name_var.set("新增验证任务")
    dlg.owner_var.set("张三")
    dlg.start_var.set("2026-12-01")
    dlg.end_var.set("2026-12-10")
    dlg.progress_var.set("40")
    dlg._save()
    dlg.destroy()
    page.tasks.insert(before, dlg.task)
    page._sync_groups()
    page._redraw()
    app.root.update()
    RESULTS["新增任务"] = len(page.tasks) == before + 1
    RESULTS["新增任务名"] = page.tasks[before].name

    # ---- 编辑任务（改进度）
    page.selected = before
    t = page.tasks[before]
    d2 = G.TaskDialog(app.root, page, t)
    d2.update_idletasks()
    d2.progress_var.set("75")
    d2._save()
    d2.destroy()
    RESULTS["编辑进度生效"] = page.tasks[before].progress == 75
    page._redraw()
    app.root.update()

    # ---- 三种导出
    page.export_excel()
    app.root.update()
    page.export_image_file()
    app.root.update()
    page.export_pdf_file()
    app.root.update()
    from PIL import Image
    for p in saved:
        exists = p.exists() and p.stat().st_size > 1000
        RESULTS[f"导出 {p.suffix}"] = f"{p.stat().st_size // 1024} KB" if exists else "缺失"
    xlsx = next((p for p in saved if p.suffix == ".xlsx"), None)
    if xlsx and xlsx.exists():
        from openpyxl import load_workbook
        wb = load_workbook(xlsx)
        ws = wb.active
        RESULTS["Excel 工作表"] = ws.title
        RESULTS["Excel 尺寸"] = f"{ws.max_row} 行 × {ws.max_column} 列"
        RESULTS["Excel 标题"] = ws["A1"].value
        RESULTS["Excel 表头"] = [ws.cell(row=3, column=i).value for i in range(1, 7)]
    png = next((p for p in saved if p.suffix == ".png"), None)
    if png and png.exists():
        im = Image.open(png)
        RESULTS["图片尺寸"] = f"{im.width}×{im.height}"

    # ---- 深色主题
    print("[step] 导出完成，准备切深色", flush=True)
    app.toggle_theme("dark")
    print("[step] 已切深色", flush=True)
    app.navigate("gantt")
    for _ in range(8):
        app.root.update()
        time.sleep(0.15)
    page = app.main._pages["gantt"]
    print("[step] 甘特页已重建，行数", len(page.tasks), flush=True)
    RESULTS["深色下仍有任务"] = len(page.tasks)
    RESULTS["深色下画布已绘制"] = len(page.canvas.find_all()) > 30
    RESULTS["深色下条形色"] = page._palette()["bar"]
    RESULTS["深色下文字色"] = page._palette()["text"]

    # ---- 空表保护
    page.tasks = []
    page._redraw()
    app.root.update()
    RESULTS["空表提示"] = len(page.canvas.find_all()) >= 1

    OK_KEYS = ["页面已打开", "含阶段行", "画布已绘制", "表头已绘制", "模版已换",
               "点选命中", "新增任务", "编辑进度生效", "导出 .xlsx", "导出 .png",
               "导出 .pdf", "深色下仍有任务", "深色下画布已绘制"]
    ok = True
    for k, v in RESULTS.items():
        print(f"{k}: {v}")
    for k in OK_KEYS:
        v = RESULTS.get(k)
        if v in (None, False, "缺失"):
            ok = False
            print(f"FAIL -> {k}")
    print("RESULT:", "PASS" if ok else "FAIL")
    print("OUT:", OUT)

    print("[step] 准备退出", flush=True)
    app.quit_app()
    print("[step] 已退出", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
