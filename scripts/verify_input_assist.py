"""验证：客户名称 / 项目负责人的历史记录建议，以及日期用鼠标点日历选择。

全程使用临时配置与临时数据库，不会碰到用户真实数据。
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
    str(Path(tempfile.mkdtemp(prefix="pm_ia_cfg_")) / "config.json"),
)

import ctypes  # noqa: E402
import ctypes.wintypes as w  # noqa: E402

from app.config import CONFIG  # noqa: E402

TMP_DB = Path(tempfile.mkdtemp(prefix="pm_ia_db_")) / "data.db"
CONFIG.set("db_path", str(TMP_DB))
CONFIG.set("db_configured", True)
CONFIG.set("theme", "light")
CONFIG.set("minimize_to_tray", False)
CONFIG.set("input_history", {})

import app.ui.first_run as fr  # noqa: E402

fr.DatabaseSetupDialog.show = lambda self: str(TMP_DB)

import main as main_mod  # noqa: E402
from app.db import DB  # noqa: E402
from app.ui.projects import ProjectDialog  # noqa: E402

u = ctypes.windll.user32
SHOT_DIR = Path(tempfile.mkdtemp(prefix="pm_ia_shot_"))
results: dict[str, object] = {}


# ---------------------------------------------------------------- 工具

# 实测：本机 Tk 的 winfo_rootx 与 SetCursorPos 用的是同一套屏幕坐标（1:1），
# 系统虽设了 125% 缩放，但 Tk 与鼠标 API 都按未缩放像素工作，不能再乘。
SCALE = 1.0


def click_xy(x: float, y: float) -> None:
    u.SetCursorPos(int(round(x)), int(round(y)))
    time.sleep(0.06)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)


def click_widget(widget) -> None:
    widget.update_idletasks()
    click_xy(widget.winfo_rootx() + widget.winfo_width() // 2,
             widget.winfo_rooty() + widget.winfo_height() // 2)


def click_at_bbox(listbox, index: int) -> bool:
    box = listbox.bbox(index)
    if not box:
        return False
    x = listbox.winfo_rootx() + box[0] + box[2] // 2
    y = listbox.winfo_rooty() + box[1] + box[3] // 2
    click_xy(x, y)
    return True


def grab(region, root, name: str) -> None:
    """整屏截图后裁出目标区域（屏幕物理像素按比例换算）。"""
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=True)
        k = img.width / float(root.winfo_screenwidth() or img.width)
        x1, y1, x2, y2 = region
        box = (int(x1 * k), int(y1 * k), int(x2 * k), int(y2 * k))
        m = int(26 * k)
        box = (max(0, box[0] - m), max(0, box[1] - m),
               min(img.width, box[2] + m), min(img.height, box[3] + m))
        img.crop(box).save(SHOT_DIR / name)
        print("截图:", SHOT_DIR / name)
    except Exception as exc:      # 锁屏 / 无桌面环境下允许失败
        print("截图失败:", exc)


def ensure_front(dlg) -> bool:
    """确保对话框真的在最前，否则鼠标会点到主窗口上。"""
    try:
        hwnd = int(dlg.wm_frame(), 16)
    except Exception:
        return False
    for _ in range(8):
        dlg.update()
        cx = dlg.winfo_rootx() + 60
        cy = dlg.winfo_rooty() + 22
        hit = u.GetAncestor(u.WindowFromPoint(w.POINT(int(cx * SCALE), int(cy * SCALE))), 2)
        if int(hit or 0) == hwnd:
            return True
        dlg._bring_to_front()
        try:
            u.SetForegroundWindow(hwnd)
        except Exception:
            pass
        dlg.update()
        time.sleep(0.2)
    return False


def area(widget) -> tuple[int, int, int, int]:
    return (widget.winfo_rootx(), widget.winfo_rooty(),
            widget.winfo_rootx() + widget.winfo_width(),
            widget.winfo_rooty() + widget.winfo_height())


def area_union(widgets) -> tuple[int, int, int, int]:
    boxes = [area(x) for x in widgets if x is not None and x.winfo_exists()]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


# ---------------------------------------------------------------- 主流程

def main() -> int:
    print("main start", flush=True)
    app = main_mod.App()
    print("app ready", flush=True)
    if app.tray:
        app.tray.stop()
    app.tray = None
    root = app.root

    def _report(exc, val, tb):
        import traceback
        traceback.print_exception(exc, val, tb)
        print("回调异常:", val, flush=True)

    root.report_callback_exception = _report
    print("db ok", flush=True)
    app.on_login(DB.authenticate("admin", "admin123"))
    print("login ok", flush=True)
    app.navigate("projects")
    print("nav ok", flush=True)
    page = app.main._pages["projects"]

    st: dict = {}

    def open_dialog() -> ProjectDialog:
        dlg = ProjectDialog(root, page)
        dlg.update_idletasks()
        dlg._fit_height()
        dlg._bring_to_front()
        dlg._start_cover_watch()        # 与 show() 的调用时机保持一致
        dlg.update()
        ensure_front(dlg)
        return dlg

    # 1. 先保存一个项目，把客户 / 负责人写进历史
    def step1():
        dlg = open_dialog()
        st["dlg1"] = dlg
        dlg.name_var.set("历史记录测试项目")
        dlg.amount_var.set("1200000")
        dlg.client_var.set("星海科技有限公司")
        dlg.owner_var.set("张伟")
        root.after(400, dlg._save)
        root.after(1100, step2)

    def step2():
        hist = CONFIG.get("input_history") or {}
        clients = hist.get("client") or []
        owners = hist.get("owner") or []
        results["历史写入"] = ("星海科技有限公司" in clients
                          and "张伟" in owners)
        print("input_history =", hist)

        dlg = open_dialog()
        st["dlg2"] = dlg
        results["新建时客户候选"] = dlg._client_hints[:6]
        results["新建时负责人候选"] = dlg._owner_hints[:6]
        results["候选来自历史"] = "星海科技有限公司" in dlg._client_hints
        root.after(400, step3)

    # 2. 点客户名称右侧箭头，展开历史下拉
    def step3():
        dlg = st["dlg2"]
        se = dlg.client_suggest
        results["输入框已就位"] = bool(se.winfo_exists() and se.entry.winfo_width() > 40)
        dlg = st["dlg2"]
        results["对话框在前"] = ensure_front(dlg)
        if os.environ.get("IA_LOGIC") == "1":
            se.toggle()
        else:
            click_widget(se.arrow)
        root.after(700, step4)

    def step4():
        dlg = st["dlg2"]
        popup = dlg.client_suggest._popup
        alive = bool(popup is not None and popup.winfo_exists())
        results["下拉已弹出"] = alive
        if not alive:
            print("下拉没有弹出，跳过选择")
            return go_calendar()
        results["下拉条目"] = list(popup.items)[:6]
        try:
            ph = int(popup.wm_frame(), 16)
            r = w.RECT()
            u.GetWindowRect(ph, ctypes.byref(r))
            print(" popup 几何:", popup.wm_geometry(), "GetWindowRect:",
                  (r.left, r.top, r.right, r.bottom),
                  "visible:", u.IsWindowVisible(ph), flush=True)
            r2 = w.RECT()
            u.GetClientRect(ph, ctypes.byref(r2))
            print(" popup 客户区:", (r2.right, r2.bottom),
                  "listbox 逻辑:", popup.listbox.winfo_rootx(),
                  popup.listbox.winfo_rooty(), flush=True)
        except Exception as exc:
            print(" popup 探针失败:", exc, flush=True)
        grab(area_union([dlg, popup]), root, "01_suggest.png")
        click_at_bbox(popup.listbox, 0)
        root.after(600, step5)

    def step5():
        dlg = st["dlg2"]
        results["点选后填入"] = dlg.client_var.get()
        results["点选正确"] = dlg.client_var.get() == "星海科技有限公司"
        results["下拉已收起"] = dlg.client_suggest._popup is None
        go_calendar()

    # 3. 点截止日期的日历按钮，用鼠标选一天
    def go_calendar():
        dlg = st["dlg2"]
        ensure_front(dlg)
        if os.environ.get("IA_LOGIC") == "1":
            dlg.due_field.open_calendar()
        else:
            click_widget(dlg.due_field.icon)
        root.after(700, step6)

    def step6():
        dlg = st["dlg2"]
        cal = dlg.due_field._popup
        alive = bool(cal is not None and cal.winfo_exists())
        results["日历已弹出"] = alive
        if not alive:
            print("日历没有弹出")
            return finish()
        results["日历标题"] = cal.title_lbl.cget("text")
        # 选一个本月中间的日子
        pick = None
        for cell in cal.cells:
            if getattr(cell, "_state", "") in ("normal", "today"):
                pick = cell
                break
        if pick is None:
            return finish()
        st["pick_date"] = pick._date
        grab(area_union([dlg, cal]), root, "02_calendar.png")
        click_widget(pick)
        root.after(600, step7)

    def step7():
        dlg = st["dlg2"]
        value = dlg.due_var.get()
        expect = st["pick_date"].isoformat()
        results["日历选中日期"] = value
        results["日历选择正确"] = value == expect
        results["日历已收起"] = dlg.due_field._popup is None
        root.after(300, step8)

    # 4. 输入过滤：只有包含关键字的候选才出现
    def step8():
        dlg = st["dlg2"]
        se = dlg.client_suggest
        results["按关键字过滤"] = se.candidates("星海")
        results["无匹配时为空"] = se.candidates("不存在的客户xyz") == []
        root.after(200, step9)

    # 5. 编辑场景：日期已有值时，日历要定位到该月并高亮
    def step9():
        dlg = st["dlg2"]
        dlg.due_var.set("2026-12-25")
        dlg.due_field.open_calendar()
        root.after(500, step10)

    def step10():
        dlg = st["dlg2"]
        cal = dlg.due_field._popup
        alive = bool(cal is not None and cal.winfo_exists())
        results["回填日历弹出"] = alive
        if not alive:
            return go_todo()
        results["回填月份标题"] = cal.title_lbl.cget("text")
        sel_cells = [c for c in cal.cells if getattr(c, "_state", "") == "sel"]
        results["高亮选中日"] = ([c._date.isoformat() for c in sel_cells]
                             if sel_cells else [])
        results["编辑回填定位正确"] = (
            alive and results["回填月份标题"] == "2026 年 12 月"
            and [c._date.isoformat() for c in sel_cells] == ["2026-12-25"])
        cal.close()
        root.after(200, go_todo)

    # 6. 待办对话框的日期同样是日历选择
    def go_todo():
        try:
            dlg = st.get("dlg2")
            if dlg is not None and dlg.winfo_exists():
                dlg.cancel()
        except Exception:
            pass
        app.navigate("todos")
        root.after(400, step11)

    def step11():
        from app.ui.todos import TodoDialog
        page = app.main._pages["todos"]
        dlg = TodoDialog(root, page)
        dlg.update_idletasks()
        dlg._fit_height()
        dlg._bring_to_front()
        dlg._start_cover_watch()
        dlg.update()
        ensure_front(dlg)
        st["todo"] = dlg
        results["待办有日期字段"] = bool(hasattr(dlg, "due_var"))
        try:
            dlg.due_field.open_calendar()
        except Exception:
            # 待办对话框没有保存字段引用时，按标签查找
            pass
        root.after(600, step12)

    def step12():
        dlg = st["todo"]
        cal = getattr(getattr(dlg, "due_field", None), "_popup", None)
        alive = bool(cal is not None and cal.winfo_exists())
        results["待办日历弹出"] = alive
        if alive:
            pick = next((c for c in cal.cells
                         if getattr(c, "_state", "") in ("normal", "today")), None)
            if pick is not None:
                results["待办日历选中"] = pick._date.isoformat()
                cal.on_pick(pick._date)
                cal.close()
                results["待办日期写入"] = dlg.due_var.get()
        finish()

    def finish():
        print("=" * 52)
        ok = True
        for key in ("历史写入", "候选来自历史", "下拉已弹出", "点选正确",
                    "下拉已收起", "日历已弹出", "日历选择正确", "日历已收起",
                    "编辑回填定位正确", "待办日历弹出"):
            val = results.get(key)
            good = (val is True) or (isinstance(val, list) and bool(val))
            if key in ("下拉已弹出", "日历已弹出", "点选正确", "下拉已收起",
                       "日历选择正确", "日历已收起", "历史写入", "候选来自历史"):
                good = bool(val)
                ok = ok and good
            print(f"{key}: {val} -> {'OK' if good else 'FAIL'}")
        print("客户候选:", results.get("新建时客户候选"))
        print("下拉条目:", results.get("下拉条目"))
        print("日历选中:", results.get("日历选中日期"))
        print("过滤结果:", results.get("按关键字过滤"))
        print("编辑回填:", results.get("回填月份标题"), results.get("高亮选中日"))
        print("待办日期:", results.get("待办日期写入"))
        print("RESULT:", "PASS" if ok else "FAIL")
        try:
            dlg = st.get("dlg2")
            if dlg is not None and dlg.winfo_exists():
                dlg.cancel()
        except Exception:
            pass
        app.quit_app()

    root.after(800, step1)
    root.after(45000, finish)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
