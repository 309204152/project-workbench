"""甘特图：内置模版一键生成进度计划，支持导出 Excel / 图片 / PDF。"""
from __future__ import annotations

import datetime as dt
import os
import tkinter as tk
from tkinter import filedialog, ttk

from ..db import DB
from ..gantt import (KIND_GROUP, KIND_LABEL, KIND_MILESTONE, KIND_TASK,
                     LEFT_DAYS_X, LEFT_END_X, LEFT_NAME_W, LEFT_OWNER_W,
                     LEFT_OWNER_X, LEFT_START_X, SCALE_AUTO, SCALE_LABEL,
                     TEMPLATES, GanttLayout, Task, build_tasks, export_excel,
                     export_image, export_pdf, fmt_date, template_by_name,
                     template_names)
from ..widgets import (BaseDialog, DateField, PillButton, alert, confirm,
                       styled_entry, toast)
from .base import BasePage

BAD_CHARS = '\\/:*?"<>|'

# 主题切换会重建整个界面（页面实例被销毁），甘特数据先存在模块里，重建后恢复
_STATE: dict = {}


def _num(text: str, default: int = 0) -> int:
    try:
        return int(float(str(text).strip()))
    except (TypeError, ValueError):
        return default


class TaskDialog(BaseDialog):
    """新增 / 编辑一行任务。阶段行只能改名（时间由子任务汇总）。"""

    def __init__(self, parent, page: "GanttPage", task: Task | None = None):
        self.page = page
        self.theme = page.theme
        self.c = self.theme.c
        self.task = task
        self.is_edit = task is not None
        self.is_group = bool(task and task.is_group)
        title = "编辑任务" if self.is_edit else "新增任务"
        if self.is_group:
            title = "编辑阶段"
        super().__init__(parent, title, width=560, height=None, theme=self.theme)
        self._build()
        self.add_footer_buttons("保存", "取消", on_ok=self._save)

    # ------------------------------------------------------------ UI
    def _label(self, parent, text: str, row: int, col: int):
        tk.Label(parent, text=text, bg=self.c["surface"], fg=self.c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").grid(
            row=row, column=col, sticky="w", padx=(0, 8), pady=(8, 2))

    def _build(self):
        c = self.c
        t = self.task
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=(8, 4))
        body.grid_columnconfigure(0, weight=1, uniform="f")
        body.grid_columnconfigure(1, weight=1, uniform="f")

        today = dt.date.today()
        default_start = t.start if t else today
        default_end = t.end if t else today + dt.timedelta(days=4)

        self.name_var = tk.StringVar(value=t.name if t else "")
        self.owner_var = tk.StringVar(value=(t.owner if t else "") or "")
        self.start_var = tk.StringVar(value=default_start.isoformat())
        self.end_var = tk.StringVar(value=default_end.isoformat())
        self.progress_var = tk.StringVar(value=str(t.progress if t else 0))
        kind = t.kind if t else KIND_TASK
        if self.is_group:
            kind = KIND_GROUP
        self.kind_var = tk.StringVar(value=KIND_LABEL.get(kind, "任务"))

        r = 0
        self._label(body, "任务名称", r, 0)
        tk.Label(body, text="", bg=c["surface"]).grid(row=r, column=1)
        r += 1
        self.name_entry = styled_entry(body, self.theme, width=30,
                                       textvariable=self.name_var)
        self.name_entry.grid(row=r, column=0, columnspan=2, sticky="ew", ipady=6, pady=(0, 4))
        r += 1

        self._label(body, "类型", r, 0)
        self._label(body, "负责人", r, 1)
        r += 1
        self.kind_cb = ttk.Combobox(body, textvariable=self.kind_var, state="readonly",
                                    values=[KIND_LABEL[KIND_TASK],
                                            KIND_LABEL[KIND_MILESTONE]],
                                    width=12)
        self.kind_cb.grid(row=r, column=0, sticky="ew", padx=(0, 8), ipady=3)
        styled_entry(body, self.theme, width=16,
                     textvariable=self.owner_var).grid(row=r, column=1, sticky="ew",
                                                       ipady=6, padx=(8, 0))
        r += 1

        self._label(body, "开始日期", r, 0)
        self._label(body, "结束日期", r, 1)
        r += 1
        self.start_field = DateField(body, self.start_var, self.theme, allow_empty=False)
        self.start_field.grid(row=r, column=0, sticky="ew", padx=(0, 8))
        self.end_field = DateField(body, self.end_var, self.theme, allow_empty=False)
        self.end_field.grid(row=r, column=1, sticky="ew", padx=(8, 0))
        r += 1

        self._label(body, "进度（%）", r, 0)
        tk.Label(body, text="0 ~ 100，留 0 表示尚未开始", bg=c["surface"],
                 fg=c["text_muted"], font=(self.theme.family, 8), anchor="w").grid(
            row=r, column=1, sticky="w", padx=(8, 0), pady=(8, 2))
        r += 1
        self.progress_entry = styled_entry(body, self.theme, width=8,
                                           textvariable=self.progress_var)
        self.progress_entry.grid(row=r, column=0, sticky="w", ipady=6, pady=(0, 6))

        if self.is_group:
            # 阶段行的日期与进度由子任务自动汇总，不给编辑
            for w in (self.start_field, self.end_field, self.progress_entry):
                w.configure(cursor="arrow")
            self.kind_cb.configure(state="disabled")
            self.progress_entry.configure(state="readonly",
                                          readonlybackground=c["surface_alt"])
            tk.Label(body, text="阶段的时间范围与进度由下面的任务自动汇总，只需维护名称",
                     bg=c["surface"], fg=c["text_muted"],
                     font=(self.theme.family, 8), anchor="w").grid(
                row=r + 1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        self.name_entry.focus_set()
        self.name_entry.bind("<Return>", lambda e: self._save())

    # ------------------------------------------------------------ 保存
    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            alert(self, "任务名称不能为空", "校验失败", self.theme, "error")
            return
        if self.is_group:
            self.task.name = name
            self.result = True
            self.destroy()
            return
        try:
            start = dt.date.fromisoformat(self.start_var.get().strip())
            end = dt.date.fromisoformat(self.end_var.get().strip())
        except ValueError:
            alert(self, "日期格式应为 YYYY-MM-DD，请用右侧日历选择", "校验失败",
                  self.theme, "error")
            return
        if end < start:
            alert(self, "结束日期不能早于开始日期", "校验失败", self.theme, "error")
            return
        progress = max(0, min(100, _num(self.progress_var.get())))
        kind = KIND_TASK
        if self.kind_var.get() == KIND_LABEL[KIND_MILESTONE]:
            kind = KIND_MILESTONE
        if self.task is None:
            self.task = Task(name=name, start=start, end=end, owner=self.owner_var.get().strip(),
                             progress=progress, kind=kind)
        else:
            self.task.name = name
            self.task.owner = self.owner_var.get().strip()
            self.task.start = start
            self.task.end = end
            self.task.progress = progress
            self.task.kind = kind
        self.result = True
        self.destroy()


class GanttPage(BasePage):
    title = "甘特图"
    subtitle = "内置模版一键生成进度计划，可导出 Excel / 图片 / PDF"

    # ------------------------------------------------------------ 构建
    def build(self):
        if not hasattr(self, "tasks"):
            self._reset_state()
        self._build_actions()
        self._build_toolbar()
        self._build_chart()
        self.after(60, self._redraw)

    def _reset_state(self):
        if _STATE.get("tasks"):
            self.tasks = _STATE["tasks"]
            self.tpl_name = _STATE.get("tpl", TEMPLATES[0].name)
            self.base_date = _STATE.get("base", dt.date.today())
            self.view_scale = _STATE.get("scale", SCALE_AUTO)
            self.plan_name = _STATE.get("name", "项目进度计划")
            self.selected = None
            return
        self.tpl_name = TEMPLATES[0].name
        self.base_date = dt.date.today() - dt.timedelta(days=20)
        self.view_scale = SCALE_AUTO
        self.selected: int | None = None
        self.tasks: list[Task] = build_tasks(TEMPLATES[0], self.base_date)
        self.plan_name = f"{TEMPLATES[0].name}进度计划"

    def _build_actions(self):
        for text, cmd, kind, icon in (
            ("导出 Excel", self.export_excel, "primary", "▦"),
            ("导出图片", self.export_image_file, "soft", "▣"),
            ("导出 PDF", self.export_pdf_file, "soft", "▤"),
        ):
            PillButton(self.actions, text, cmd, kind=kind, theme=self.theme,
                       icon=icon, font_size=9, padx=11, pady=6).pack(side="left",
                                                                    padx=(6, 0))

    def _build_toolbar(self):
        c = self.c
        bar = tk.Frame(self.content, bg=c["bg"])
        bar.pack(fill="x", pady=(0, 10))

        tk.Label(bar, text="计划名称", bg=c["bg"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left")
        self.name_var = tk.StringVar(value=self.plan_name)
        self.name_var.trace_add("write", lambda *_: setattr(
            self, "plan_name", self.name_var.get().strip() or "项目进度计划"))
        styled_entry(bar, self.theme, width=24, textvariable=self.name_var).pack(
            side="left", ipady=6, padx=(8, 18))

        tk.Label(bar, text="内置模版", bg=c["bg"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left")
        self.tpl_var = tk.StringVar(value=self.tpl_name)
        self.tpl_cb = ttk.Combobox(bar, textvariable=self.tpl_var, state="readonly",
                                   values=template_names(), width=21)
        self.tpl_cb.pack(side="left", padx=(8, 6), ipady=3)
        self.tpl_cb.bind("<<ComboboxSelected>>", lambda e: self._on_tpl_pick())
        PillButton(bar, "载入模版", self.apply_template, kind="soft", theme=self.theme,
                   font_size=9, padx=10, pady=5, bold=False).pack(side="left", padx=(0, 18))

        tk.Label(bar, text="计划开始", bg=c["bg"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left")
        holder = tk.Frame(bar, bg=c["bg"], width=142, height=30)
        holder.pack(side="left", padx=(8, 18))
        holder.pack_propagate(False)
        self.base_var = tk.StringVar(value=self.base_date.isoformat())
        DateField(holder, self.base_var, self.theme, allow_empty=False,
                  on_change=self._on_base_change).pack(fill="both", expand=True)

        tk.Label(bar, text="刻度", bg=c["bg"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left")
        self.scale_var = tk.StringVar(value=SCALE_LABEL[self.view_scale])
        scb = ttk.Combobox(bar, textvariable=self.scale_var, state="readonly",
                           values=[SCALE_LABEL[k] for k in
                                   (SCALE_AUTO, "day", "week", "month")], width=6)
        scb.pack(side="left", padx=(8, 0), ipady=3)
        scb.bind("<<ComboboxSelected>>", lambda e: self._on_scale_change())

    def _build_chart(self):
        c = self.c
        card = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True)

        head = tk.Frame(card, bg=c["surface"])
        head.pack(fill="x", padx=14, pady=(10, 6))
        tk.Label(head, text="甘特图预览", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold")).pack(side="left")
        self.hint = tk.Label(head, text="", bg=c["surface"], fg=c["text_muted"],
                             font=(self.theme.family, 8))
        self.hint.pack(side="left", padx=(10, 0), pady=(3, 0))

        for text, cmd, kind in (("+ 任务", self.add_task, "primary"),
                                ("编辑", self.edit_task, "soft"),
                                ("删除", self.remove_task, "ghost"),
                                ("上移", lambda: self.move_task(-1), "ghost"),
                                ("下移", lambda: self.move_task(1), "ghost")):
            PillButton(head, text, cmd, kind=kind, theme=self.theme, font_size=9,
                       padx=10, pady=5, bold=(kind == "primary")).pack(side="right",
                                                                      padx=(5, 0))

        wrap = tk.Frame(card, bg=c["surface"])
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        wrap.rowconfigure(1, weight=1)
        wrap.columnconfigure(0, weight=1)

        # 表头单独一块画布，纵向滚动时保持固定
        self.header_canvas = tk.Canvas(wrap, bg=c["surface"], highlightthickness=0,
                                       bd=0, height=46)
        self.header_canvas.grid(row=0, column=0, sticky="ew")

        self.canvas = tk.Canvas(wrap, bg=c["surface"], highlightthickness=0, bd=0)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.vsb.grid(row=1, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.vsb.set)

        # 只在宽度真正变化时重画：configure(scrollregion) 会反过来触发 Configure，
        # 无条件重画会形成死循环（表现为界面卡死、脚本卡在 update()）
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.header_canvas.bind("<Configure>", self._on_header_configure)

    def _on_canvas_configure(self, event):
        if abs(event.width - getattr(self, "_drawn_w", 0)) > 2:
            self._schedule_draw()

    def _on_header_configure(self, event):
        if abs(event.width - getattr(self, "_header_w", 0)) > 2:
            self._schedule_draw()

    # ------------------------------------------------------------ 状态
    def _on_tpl_pick(self):
        """切模版只是选中；点「载入模版」才真正替换任务，避免误操作丢数据。"""

    def apply_template(self):
        tpl = template_by_name(self.tpl_var.get())
        if tpl is None:
            return
        if self.tasks and not confirm(
                self.winfo_toplevel(), "载入模版",
                f"将用「{tpl.name}」替换当前 {len(self.tasks)} 行内容，确定继续？",
                self.theme):
            return
        self.tpl_name = tpl.name
        self.tasks = build_tasks(tpl, self.base_date)
        self.plan_name = f"{tpl.name}进度计划"
        self.name_var.set(self.plan_name)
        self.selected = None
        self._redraw()
        toast(self.winfo_toplevel(), f"已载入模版：{tpl.name}", "success", self.theme)

    def _on_base_change(self):
        """改计划开始日：整体平移所有任务，保持相对排布。"""
        try:
            new_base = dt.date.fromisoformat(self.base_var.get().strip())
        except ValueError:
            return
        delta = (new_base - self.base_date).days
        if delta == 0:
            return
        for t in self.tasks:
            t.start += dt.timedelta(days=delta)
            t.end += dt.timedelta(days=delta)
        self.base_date = new_base
        self._redraw()

    def _on_scale_change(self):
        label = self.scale_var.get()
        for key, text in SCALE_LABEL.items():
            if text == label:
                self.view_scale = key
                break
        self._redraw()

    def _sync_groups(self):
        """按子任务重算每个阶段行的时间范围与进度。"""
        out: list[Task] = []
        i = 0
        while i < len(self.tasks):
            t = self.tasks[i]
            if not t.is_group:
                out.append(t)
                i += 1
                continue
            group = t
            j = i + 1
            children: list[Task] = []
            while j < len(self.tasks) and not self.tasks[j].is_group:
                children.append(self.tasks[j])
                j += 1
            if children:
                group.start = min(c_.start for c_ in children)
                group.end = max(c_.end for c_ in children)
                total = sum(c_.days for c_ in children) or 1
                group.progress = int(sum(c_.days * c_.progress for c_ in children) / total)
                out.append(group)
                out.extend(children)
            i = j
        self.tasks = out

    # ------------------------------------------------------------ 任务操作
    def _selected_task(self) -> Task | None:
        if self.selected is None or not (0 <= self.selected < len(self.tasks)):
            return None
        return self.tasks[self.selected]

    def add_task(self):
        dlg = TaskDialog(self.winfo_toplevel(), self, None)
        if not dlg.show():
            return
        task = dlg.task
        idx = len(self.tasks)
        sel = self._selected_task()
        if sel is not None:
            idx = self.tasks.index(sel) + 1
        self.tasks.insert(idx, task)
        self.selected = idx
        self._sync_groups()
        self._redraw()
        toast(self.winfo_toplevel(), "已添加任务", "success", self.theme)

    def edit_task(self):
        task = self._selected_task()
        if task is None:
            toast(self.winfo_toplevel(), "请先在图上点选一行", "warning", self.theme)
            return
        dlg = TaskDialog(self.winfo_toplevel(), self, task)
        if not dlg.show():
            return
        self._sync_groups()
        self._redraw()

    def remove_task(self):
        task = self._selected_task()
        if task is None:
            toast(self.winfo_toplevel(), "请先在图上点选一行", "warning", self.theme)
            return
        idx = self.tasks.index(task)
        msg = f"确定删除「{task.name}」？"
        if task.is_group:
            children = []
            j = idx + 1
            while j < len(self.tasks) and not self.tasks[j].is_group:
                children.append(self.tasks[j])
                j += 1
            msg = f"「{task.name}」是阶段，删除会一并移除其下 {len(children)} 项任务，确定？"
        if not confirm(self.winfo_toplevel(), "删除确认", msg, self.theme):
            return
        if task.is_group:
            j = idx + 1
            while j < len(self.tasks) and not self.tasks[j].is_group:
                j += 1
            del self.tasks[idx:j]
        else:
            del self.tasks[idx]
        self.selected = None
        self._sync_groups()
        self._redraw()
        toast(self.winfo_toplevel(), "已删除", "success", self.theme)

    def move_task(self, step: int):
        """在同一阶段内上移 / 下移一行。"""
        task = self._selected_task()
        if task is None:
            toast(self.winfo_toplevel(), "请先在图上点选一行", "warning", self.theme)
            return
        if task.is_group:
            toast(self.winfo_toplevel(), "阶段行由下面的任务顺序决定，请移动具体任务",
                  "warning", self.theme)
            return
        idx = self.tasks.index(task)

        def in_same_phase(pos: int) -> bool:
            if not (0 <= pos < len(self.tasks)):
                return False
            if self.tasks[pos].is_group:
                return False
            # 向上找到所属阶段
            def phase_of(p: int):
                q = p
                while q >= 0:
                    if self.tasks[q].is_group:
                        return q
                    q -= 1
                return -1

            def phase_at(p: int):
                q = p
                while q >= 0:
                    if self.tasks[q].is_group:
                        return q
                    q -= 1
                return -1
            return phase_of(idx) == phase_at(pos)

        target = idx + step
        if not in_same_phase(target):
            toast(self.winfo_toplevel(), "已经到该阶段的首/末行", "warning", self.theme)
            return
        self.tasks[idx], self.tasks[target] = self.tasks[target], self.tasks[idx]
        self.selected = target
        self._sync_groups()
        self._redraw()

    def _on_click(self, event):
        if not self.tasks:
            return
        y = event.y + self.canvas.canvasy(0)
        idx = int(y // GanttLayout(self.tasks, 1000).row_h)
        self.selected = idx if 0 <= idx < len(self.tasks) else None
        self._redraw()

    def _on_double_click(self, event):
        self._on_click(event)
        if self._selected_task() is not None:
            self.edit_task()

    def _on_wheel(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    # ------------------------------------------------------------ 绘制
    def _palette(self):
        c = self.c
        dark = self.theme.name == "dark"
        return {
            "bg": c["surface"],
            "head": c["table_head"],
            "head_text": c["text_muted"],
            "border": c["border"],
            "grid": c["border"],
            "grid_strong": c["border_strong"],
            "weekend": c["surface_alt"] if dark else "#F7F9FD",
            "text": c["text"],
            "muted": c["text_muted"],
            "bar": "#3F3F6E" if dark else "#C9C9F2",
            "bar_done": c["primary"],
            "group": "#6E7488" if dark else "#9AA1B4",
            "group_soft": c["surface_alt"] if dark else "#F1F3F9",
            "milestone": "#F0B429" if dark else "#E0A100",
            "today": c["danger"],
            "select": c["primary_soft"],
        }

    def _schedule_draw(self):
        job = getattr(self, "_draw_job", None)
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._draw_job = self.after(110, self._redraw)

    def _remember(self):
        _STATE.update(tasks=self.tasks, tpl=self.tpl_name, base=self.base_date,
                      scale=self.view_scale, name=self.plan_name)

    def _redraw(self):
        self._draw_job = None
        self._remember()
        if not self.winfo_exists():
            return
        self._draw_header()
        self._draw_body()
        self.hint.configure(text=self._summary_text())
        self.tpl_var.set(self.tpl_name)

    def _plan_span(self) -> tuple[dt.date, dt.date] | None:
        """计划周期：所有真实任务的最早开始 ~ 最晚结束。"""
        real = [t for t in self.tasks if not t.is_group]
        if not real:
            return None
        return min(t.start for t in real), max(t.end for t in real)

    def _layout(self, width: int) -> GanttLayout:
        return GanttLayout(self.tasks, width, self.view_scale, top=0)

    def _font(self, size: int, bold: bool = False):
        return (self.theme.family, size, "bold") if bold else (self.theme.family, size)

    def _measure(self, text: str, size: int, bold: bool = False) -> int:
        return self.theme.font(size, "bold" if bold else "normal").measure(text)

    def _clip(self, text: str, max_w: int, size: int, bold: bool = False) -> str:
        if not text or self._measure(text, size, bold) <= max_w:
            return text
        cut = text
        while cut and self._measure(cut + "…", size, bold) > max_w:
            cut = cut[:-1]
        return (cut + "…") if cut else ""

    def _draw_header(self):
        cv = self.header_canvas
        cv.delete("all")
        w = cv.winfo_width()
        if w < 80:
            return
        p = self._palette()
        lay = self._layout(w)
        hh = lay.header_h
        cv.create_rectangle(0, 0, w, hh, fill=p["head"], outline="")
        cv.create_line(0, 23, w, 23, fill=p["border"])
        cv.create_line(0, hh - 1, w, hh - 1, fill=p["border"])

        mid = 23
        cv.create_text(14, mid, text="任务", anchor="w", fill=p["head_text"],
                       font=self._font(9, True))
        cv.create_text(LEFT_OWNER_X + 10, mid, text="负责人", anchor="w",
                       fill=p["head_text"], font=self._font(9, True))
        cv.create_text(LEFT_START_X + 6, mid, text="开始", anchor="w",
                       fill=p["head_text"], font=self._font(9, True))
        cv.create_text(LEFT_END_X + 6, mid, text="结束", anchor="w",
                       fill=p["head_text"], font=self._font(9, True))
        cv.create_text(LEFT_DAYS_X + 6, mid, text="工期", anchor="w",
                       fill=p["head_text"], font=self._font(9, True))
        for x in (LEFT_OWNER_X, LEFT_START_X, LEFT_END_X, LEFT_DAYS_X):
            cv.create_line(x, 0, x, hh, fill=p["border"])
        cv.create_line(lay.left_w, 0, lay.left_w, hh, fill=p["border"])

        for b in lay.bands():
            x1, x2 = b.x1, b.x2
            inner = (x2 - x1) - 8
            label = b.label
            if self._measure(label, 8) > inner:
                label = b.short
            if self._measure(label, 8) > inner:
                label = ""
            if label:
                cv.create_text((x1 + x2) / 2, 12, text=label, fill=p["head_text"],
                               font=self._font(8))
            cv.create_line(x1, 0, x1, hh, fill=p["border"])

        tx = lay.today_x()
        self._header_w = w
        for b in lay.ticks():
            if b.x2 - b.x1 < 16:
                continue
            if tx is not None and b.x1 <= tx < b.x2:
                continue          # 该格让位给「今天」标签
            cv.create_text((b.x1 + b.x2) / 2, hh - 11, text=b.label,
                           fill=p["head_text"] if b.strong else p["muted"],
                           font=self._font(7))
        if tx is not None:
            cv.create_rectangle(tx - 19, hh - 22, tx + 19, hh - 1,
                                fill=p["today"], outline="")
            cv.create_text(tx, hh - 11, text="今天", fill="#FFFFFF",
                           font=self._font(8))

    def _draw_body(self):
        cv = self.canvas
        p = self._palette()
        cv.delete("all")
        w = cv.winfo_width()
        if w < 80:
            return
        lay = self._layout(w)
        if not self.tasks:
            cv.create_text(w / 2, 100, text="暂无任务：从上方选一个内置模版载入，或点「+ 任务」",
                           fill=p["muted"], font=self._font(10))
            cv.configure(scrollregion=(0, 0, w, 200))
            return

        top = lay.body_top
        H = lay.height

        def Y(y: float) -> float:
            return y - top

        # 周末底色
        for x1, x2 in lay.weekend_spans():
            cv.create_rectangle(x1, 0, x2, Y(H - 12), fill=p["weekend"], outline="")
        # 阶段行底色
        for i, t in enumerate(lay.tasks):
            if t.is_group:
                cv.create_rectangle(0, Y(lay.row_top(i)), w, Y(lay.row_top(i) + lay.row_h),
                                    fill=p["group_soft"], outline="")
        # 选中行
        if self.selected is not None and 0 <= self.selected < len(lay.tasks):
            y1 = Y(lay.row_top(self.selected))
            cv.create_rectangle(0, y1, w, y1 + lay.row_h, fill=p["select"], outline="")
            cv.create_rectangle(0, y1, 3, y1 + lay.row_h, fill=p["bar_done"], outline="")

        # 网格
        for x, strong in lay.grid_lines():
            cv.create_line(x, 0, x, Y(H - 12),
                           fill=p["grid_strong"] if strong else p["grid"])
        # 行线
        for i in range(len(lay.tasks) + 1):
            y = Y(lay.row_top(i))
            cv.create_line(0, y, w, y, fill=p["grid"])

        # 左侧文字
        for i, t in enumerate(lay.tasks):
            cy = Y(lay.row_top(i) + lay.row_h / 2)
            indent = 14 if t.is_group else 30
            name = self._clip(t.name, LEFT_NAME_W - indent - 10, 9, t.is_group)
            cv.create_text(indent, cy, text=name, anchor="w", fill=p["text"],
                           font=self._font(9, t.is_group))
            if not t.is_group:
                owner = self._clip(t.owner, LEFT_OWNER_W - 12, 8)
                cv.create_text(LEFT_OWNER_X + 10, cy, text=owner, anchor="w",
                               fill=p["muted"], font=self._font(8))
            # 开始 / 结束：阶段行显示子任务汇总区间
            cv.create_text(LEFT_START_X + 6, cy, text=fmt_date(t.start, lay.base_year),
                           anchor="w", fill=p["text"] if not t.is_group else p["muted"],
                           font=self._font(8))
            cv.create_text(LEFT_END_X + 6, cy, text=fmt_date(t.end, lay.base_year),
                           anchor="w", fill=p["text"] if not t.is_group else p["muted"],
                           font=self._font(8))
            if not t.is_group:
                cv.create_text(LEFT_DAYS_X + 6, cy, text=f"{t.days}天", anchor="w",
                               fill=p["muted"], font=self._font(8))

        # 条形
        for i, t in enumerate(lay.tasks):
            x1, y1, x2, y2 = lay.bar_rect(i)
            y1, y2 = Y(y1), Y(y2)
            if t.is_group:
                mid = (y1 + y2) / 2
                cv.create_rectangle(x1, mid - 2, x2, mid + 2, fill=p["group"], outline="")
                for xe in (x1, x2):
                    cv.create_polygon(xe - 4, mid + 6, xe + 4, mid + 6, xe, mid - 1,
                                      fill=p["group"], outline="")
                continue
            if t.is_milestone:
                cx, cy = x1 + 1, (y1 + y2) / 2
                cv.create_polygon(cx, cy - 6, cx + 6, cy, cx, cy + 6, cx - 6, cy,
                                  fill=p["milestone"], outline=p["bg"])
                continue
            cv.create_rectangle(x1, y1, x2, y2, fill=p["bar"], outline="")
            if t.progress >= 100:
                cv.create_rectangle(x1, y1, x2, y2, fill=p["bar_done"], outline="")
            elif t.progress > 0:
                dx = lay.x_of(t.done_date() + dt.timedelta(days=1))
                cv.create_rectangle(x1, y1, max(x1 + 2, dx), y2, fill=p["bar_done"],
                                    outline="")
            if t.progress > 0 and x2 - x1 > 34:
                cv.create_text(x2 + 6, (y1 + y2) / 2, text=f"{int(t.progress)}%",
                               anchor="w", fill=p["muted"], font=self._font(7))

        # 今日线（标签画在表头，避免压住第一行）
        tx = lay.today_x()
        if tx is not None:
            cv.create_line(tx, 0, tx, Y(H - 12), fill=p["today"])

        cv.create_line(lay.left_w, 0, lay.left_w, Y(H - 12), fill=p["border"])
        self._drawn_w = w
        region = (0, 0, w, max(H - top, cv.winfo_height()))
        if getattr(self, "_scroll_region", None) != region:
            self._scroll_region = region
            cv.configure(scrollregion=region)

    # ------------------------------------------------------------ 导出
    def _summary_text(self) -> str:
        real = [t for t in self.tasks if not t.is_group]
        if not real:
            return "暂无任务"
        first, last = min(t.start for t in real), max(t.end for t in real)
        span = (last - first).days + 1
        total = sum(t.days for t in real) or 1
        overall = int(sum(t.days * t.progress for t in real) / total)
        return (f"共 {len(real)} 项任务 · 计划 {first:%Y-%m-%d} 开始 / "
                f"{last:%Y-%m-%d} 结束 · 跨度 {span} 天 · 整体进度 {overall}%")

    def _subtitle(self) -> str:
        real = [t for t in self.tasks if not t.is_group]
        if not real:
            return ""
        first, last = min(t.start for t in real), max(t.end for t in real)
        return (f"模版：{self.tpl_name}　计划周期 {first:%Y-%m-%d} ~ {last:%Y-%m-%d}"
                f"　{self._summary_text()}")

    def _default_name(self, ext: str) -> str:
        safe = "".join(ch for ch in self.plan_name if ch not in BAD_CHARS).strip()
        safe = safe or "项目甘特图"
        return f"{safe}_{dt.date.today():%Y%m%d}{ext}"

    def _after_export(self, path: str, action: str):
        try:
            DB.log(self.app.username, action, path)
        except Exception:
            pass
        toast(self.winfo_toplevel(), f"已导出：{os.path.basename(path)}", "success",
              self.theme)
        try:
            os.startfile(os.path.dirname(path))  # type: ignore[attr-defined]
        except Exception:
            pass

    def _ensure_tasks(self) -> bool:
        if not self.tasks:
            toast(self.winfo_toplevel(), "还没有任务可导出", "warning", self.theme)
            return False
        return True

    def export_excel(self):
        if not self._ensure_tasks():
            return
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="导出甘特图（Excel）",
            defaultextension=".xlsx", initialfile=self._default_name(".xlsx"),
            filetypes=[("Excel 工作簿", "*.xlsx"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            export_excel(path, self.tasks, self.plan_name, self._subtitle())
        except Exception as exc:
            alert(self, f"导出失败：{exc}", "错误", self.theme, "error")
            return
        self._after_export(path, "导出甘特图 Excel")

    def export_image_file(self):
        if not self._ensure_tasks():
            return
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="导出甘特图（图片）",
            defaultextension=".png", initialfile=self._default_name(".png"),
            filetypes=[("PNG 图片", "*.png"), ("JPEG 图片", "*.jpg"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            export_image(path, self.tasks, self.plan_name, self._subtitle(), scale=2)
        except Exception as exc:
            alert(self, f"导出失败：{exc}", "错误", self.theme, "error")
            return
        self._after_export(path, "导出甘特图图片")

    def export_pdf_file(self):
        if not self._ensure_tasks():
            return
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="导出甘特图（PDF）",
            defaultextension=".pdf", initialfile=self._default_name(".pdf"),
            filetypes=[("PDF 文档", "*.pdf"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            export_pdf(path, self.tasks, self.plan_name, self._subtitle())
        except Exception as exc:
            alert(self, f"导出失败：{exc}", "错误", self.theme, "error")
            return
        self._after_export(path, "导出甘特图 PDF")
