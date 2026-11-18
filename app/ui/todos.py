"""待办事项：优先级排序、截止提醒、与项目关联。"""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import ttk

from ..config import PRIORITY, TODO_STATUS
from ..db import DB, DatabaseError, today_str
from ..widgets import (BaseDialog, DateField, PillButton, alert, confirm, styled_entry,
                       styled_text, toast)
from .base import BasePage
from .projects import valid_date


class TodoDialog(BaseDialog):
    def __init__(self, parent, page: "TodosPage", todo: dict | None = None):
        self.page = page
        self.theme = page.theme
        self.c = self.theme.c
        self.todo = todo
        self.is_edit = todo is not None
        super().__init__(parent, "编辑待办" if self.is_edit else "新建待办",
                         width=620, height=None, theme=self.theme)
        self._build()
        self.add_footer_buttons("保存", "取消", on_ok=self._save)

    def _build(self):
        c = self.c
        t = self.todo or {}
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=(10, 0))
        body.grid_columnconfigure(0, weight=1, uniform="f")
        body.grid_columnconfigure(1, weight=1, uniform="f")

        # 关联项目下拉数据
        opts = DB.project_options(self.page.app.uid, self.page.app.is_admin)
        self._proj_map = {"不关联项目": None}
        values = ["不关联项目"]
        for o in opts:
            label = f"{o['seq_no']} {o['name']}"
            self._proj_map[label] = o["id"]
            values.append(label)
        current = "不关联项目"
        if t.get("project_id"):
            for label, pid in self._proj_map.items():
                if pid == t["project_id"]:
                    current = label
                    break

        self.title_var = tk.StringVar(value=t.get("title") or "")
        self.proj_var = tk.StringVar(value=current)
        self.priority_var = tk.StringVar(value=t.get("priority") or "中")
        self.status_var = tk.StringVar(value=t.get("status") or "待办")
        self.due_var = tk.StringVar(value=t.get("due_date") or today_str())

        r = 0
        self._label(body, "待办标题 *", r, 0, span=2)
        r += 1
        self.title_entry = self._entry(body, self.title_var, r, 0, span=2)
        r += 1

        self._label(body, "关联项目", r, 0, span=2)
        r += 1
        ttk.Combobox(body, textvariable=self.proj_var, values=values,
                     state="readonly", font=(self.theme.family, 9)
                     ).grid(row=r, column=0, columnspan=2, sticky="ew", padx=2, ipady=4)
        r += 1

        self._label(body, "优先级", r, 0)
        self._label(body, "状态", r, 1)
        r += 1
        ttk.Combobox(body, textvariable=self.priority_var, values=list(PRIORITY),
                     state="readonly", font=(self.theme.family, 9)
                     ).grid(row=r, column=0, sticky="ew", padx=2, ipady=4)
        ttk.Combobox(body, textvariable=self.status_var, values=list(TODO_STATUS),
                     state="readonly", font=(self.theme.family, 9)
                     ).grid(row=r, column=1, sticky="ew", padx=2, ipady=4)
        r += 1

        self._label(body, "截止日期", r, 0)
        r += 1
        self.due_field = DateField(body, self.due_var, self.theme)
        self.due_field.grid(row=r, column=0, sticky="ew", padx=2)
        r += 1

        self._label(body, "详细说明", r, 0, span=2)
        r += 1
        self.detail = styled_text(body, self.theme, height=4)
        self.detail.grid(row=r, column=0, columnspan=2, sticky="nsew", padx=2)
        if t.get("detail"):
            self.detail.insert("1.0", t["detail"])
        body.grid_rowconfigure(r, weight=1)
        self.after(120, lambda: self.title_entry.focus_set())

    # -- 表单构件 ---------------------------------------------------
    def _label(self, parent, text: str, row: int, col: int, span: int = 1):
        c = self.c
        tk.Label(parent, text=text, bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w"
                 ).grid(row=row, column=col, columnspan=span, sticky="w",
                        pady=(9, 3), padx=2)

    def _entry(self, parent, var, row: int, col: int, span: int = 1):
        e = styled_entry(parent, self.theme, width=10, textvariable=var)
        e.grid(row=row, column=col, columnspan=span, sticky="ew", padx=2, ipady=5)
        return e

    def _save(self):
        title = self.title_var.get().strip()
        if not title:
            alert(self, "请填写待办标题", "校验失败", self.theme, "error")
            return
        due = self.due_var.get().strip()
        if not valid_date(due):
            alert(self, "日期格式应为 YYYY-MM-DD。也可以点日期框右侧的日历按钮，用鼠标直接选。",
                  "校验失败", self.theme, "error")
            return
        payload = dict(
            title=title,
            detail=self.detail.get("1.0", "end").strip(),
            project_id=self._proj_map.get(self.proj_var.get()),
            priority=self.priority_var.get(),
            status=self.status_var.get(),
            due_date=due,
        )
        try:
            if self.is_edit:
                DB.update_todo(self.todo["id"], **payload)
            else:
                DB.create_todo(created_by=self.page.app.uid, **payload)
            DB.log(self.page.app.username, "保存待办" if self.is_edit else "新增待办", title)
            self.result = True
        except DatabaseError as exc:
            alert(self, str(exc), "保存失败", self.theme, "error")
            return
        self.destroy()


class TodosPage(BasePage):
    title = "待办事项"
    subtitle = "按优先级处理手头工作，逾期自动标红"

    def build(self):
        c = self.c
        self.keyword_var = tk.StringVar()
        self.status_var = tk.StringVar(value="全部")
        self.priority_var = tk.StringVar(value="全部")
        self._rows: list[dict] = []
        # 年度筛选：None 表示全部年度；按截止日期所在年归集
        self.year = self.page_state().get("year")
        self.year_var = tk.StringVar(value=self._year_text())

        bar = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(bar, bg=c["surface"])
        inner.pack(fill="x", padx=14, pady=12)

        search_box = tk.Frame(inner, bg=c["surface_alt"],
                              highlightbackground=c["border"], highlightthickness=1)
        search_box.pack(side="left")
        tk.Label(search_box, text="⌕", bg=c["surface_alt"], fg=c["text_muted"],
                 font=(self.theme.family, 11)).pack(side="left", padx=(8, 0))
        e = tk.Entry(search_box, textvariable=self.keyword_var, bg=c["surface_alt"],
                     fg=c["text"], insertbackground=c["text"], relief="flat", bd=0,
                     width=24, font=(self.theme.family, 10))
        e.pack(side="left", ipady=6, padx=(4, 10))
        self.keyword_var.trace_add("write", lambda *_: self._debounced())

        for label, var, values in (("状态", self.status_var, ["全部"] + TODO_STATUS),
                                   ("优先级", self.priority_var, ["全部"] + PRIORITY)):
            tk.Label(inner, text=label, bg=c["surface"], fg=c["text_muted"],
                     font=(self.theme.family, 9)).pack(side="left", padx=(14, 6))
            cb = ttk.Combobox(inner, textvariable=var, values=values,
                              state="readonly", width=8, font=(self.theme.family, 9))
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", lambda ev: self.reload())

        tk.Label(inner, text="年度", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(14, 6))
        years = DB.available_years("todos")
        if self.year and self.year not in years:
            years = sorted(set(list(years) + [self.year]), reverse=True)
        self._year_cb = ttk.Combobox(
            inner, textvariable=self.year_var, state="readonly", width=9,
            values=[f"{y} 年" for y in years] + ["全部年度"],
            font=(self.theme.family, 9),
        )
        self._year_cb.pack(side="left")
        self._year_cb.bind("<<ComboboxSelected>>", self._on_year_change)

        PillButton(inner, "新建待办", self.new_todo, kind="primary", theme=self.theme,
                   icon="+").pack(side="right")
        PillButton(inner, "标记完成", self.mark_done, kind="soft", theme=self.theme,
                   icon="✓", font_size=9, bold=False).pack(side="right", padx=(0, 8))
        PillButton(inner, "删除", self.delete_selected, kind="danger", theme=self.theme,
                   icon="✕", font_size=9, bold=False).pack(side="right", padx=(0, 8))

        # 统计
        self.summary = tk.Frame(self.content, bg=c["bg"])
        self.summary.pack(fill="x", pady=(0, 10))
        self._stat_lbls = {}
        for key, label, color in (("open", "未完成", c["text"]),
                                  ("overdue", "已逾期", c["danger"]),
                                  ("done", "已完成", c["success"])):
            box = tk.Frame(self.summary, bg=c["bg"])
            box.pack(side="left", padx=(0, 26))
            tk.Label(box, text=label, bg=c["bg"], fg=c["text_muted"],
                     font=(self.theme.family, 8)).pack(side="left")
            lbl = tk.Label(box, text="0", bg=c["bg"], fg=color,
                           font=(self.theme.family, 11, "bold"))
            lbl.pack(side="left", padx=(6, 0))
            self._stat_lbls[key] = lbl

        self._scope_lbl = tk.Label(self.summary, text="", bg=c["bg"],
                                   fg=c["text_muted"], font=(self.theme.family, 8))
        self._scope_lbl.pack(side="right", pady=(4, 0))

        table_card = tk.Frame(self.content, bg=c["surface"],
                              highlightbackground=c["border"], highlightthickness=1)
        table_card.pack(fill="both", expand=True)

        cols = ("done", "title", "priority", "status", "project", "due", "remain", "detail")
        self.tree = ttk.Treeview(table_card, columns=cols, show="headings",
                                 selectmode="extended")
        heads = [("done", "✓", 40, "center"), ("title", "待办标题", 280, "w"),
                 ("priority", "优先级", 74, "center"), ("status", "状态", 82, "center"),
                 ("project", "关联项目", 190, "w"), ("due", "截止日期", 100, "center"),
                 ("remain", "剩余", 82, "center"), ("detail", "说明", 220, "w")]
        for col, text, width, anchor in heads:
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor,
                             stretch=col in ("title", "detail", "project"))
        self.tree.tag_configure("odd", background=c["row_alt"])
        self.tree.tag_configure("overdue", foreground=c["danger"])
        self.tree.tag_configure("done", foreground=c["text_muted"])

        vsb = ttk.Scrollbar(table_card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        vsb.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Button-3>", self._context)
        self.tree.bind("<space>", lambda e: self.toggle_done())

        self._menu = tk.Menu(self, tearoff=0, bg=c["surface"], fg=c["text"],
                             activebackground=c["primary"], activeforeground="#FFFFFF",
                             bd=0, font=(self.theme.family, 9))
        self._menu.add_command(label="标记完成 / 取消完成", command=self.toggle_done)
        self._menu.add_command(label="编辑", command=self.edit_selected)
        self._menu.add_separator()
        self._menu.add_command(label="删除", command=self.delete_selected)

        self.reload()

    # ------------------------------------------------------------ 数据
    def _year_text(self) -> str:
        return f"{self.year} 年" if self.year else "全部年度"

    def _on_year_change(self, _event=None) -> None:
        txt = self.year_var.get()
        self.year = None if txt.startswith("全部") else int(txt.split()[0])
        self.page_state()["year"] = self.year
        self.reload()

    def _debounced(self):
        if getattr(self, "_job", None):
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
        self._job = self.after(280, self.reload)

    def reload(self):
        self._job = None
        self._rows = DB.list_todos(self.app.uid, self.app.is_admin,
                                   keyword=self.keyword_var.get(),
                                   status=self.status_var.get(),
                                   priority=self.priority_var.get(),
                                   year=self.year)
        self.tree.delete(*self.tree.get_children())
        today = dt.date.today()
        open_cnt = overdue = done = 0
        for i, r in enumerate(self._rows):
            tags = ["odd"] if i % 2 else []
            remain, remain_text = "", ""
            if r["status"] == "已完成":
                done += 1
                tags.append("done")
                remain_text = "已完成"
            else:
                open_cnt += 1
                if r.get("due_date"):
                    try:
                        days = (dt.date.fromisoformat(r["due_date"]) - today).days
                    except ValueError:
                        days = None
                    if days is not None:
                        if days < 0:
                            overdue += 1
                            remain_text = f"逾期 {-days} 天"
                            tags = ["overdue"]
                        elif days == 0:
                            remain_text = "今天到期"
                        else:
                            remain_text = f"{days} 天后"
            proj = "—"
            if r.get("project_name"):
                proj = f"{r.get('project_seq') or ''} {r['project_name']}".strip()
            detail = (r.get("detail") or "").replace("\n", " ")
            self.tree.insert("", "end", iid=str(r["id"]), tags=tuple(tags), values=(
                "✔" if r["status"] == "已完成" else "○",
                r["title"], r["priority"], r["status"], proj,
                r.get("due_date") or "—", remain_text,
                detail[:30],
            ))
        if not self._rows:
            empty = (f"{self.year} 年度没有符合条件的待办，可在上方切换年度"
                     if self.year else "暂无待办，点击右上角「新建待办」")
            self.tree.insert("", "end", values=("", empty, "", "", "", "", "", ""))
        self._scope_lbl.configure(
            text=(f"统计范围：{self.year} 年度（按截止日期归集）"
                  if self.year else "统计范围：全部年度"))
        self._stat_lbls["open"].configure(text=str(open_cnt))
        self._stat_lbls["overdue"].configure(text=str(overdue))
        self._stat_lbls["done"].configure(text=str(done))

    # ------------------------------------------------------------ 操作
    def _selected_ids(self) -> list[int]:
        return [int(i) for i in self.tree.selection() if str(i).isdigit()]

    def new_todo(self):
        dlg = TodoDialog(self.winfo_toplevel(), self)
        if dlg.show():
            toast(self.winfo_toplevel(), "待办已创建", "success", self.theme)
            self.reload()
            self.app.notify_data_changed()

    def _on_double(self, event):
        col = self.tree.identify_column(event.x)
        if col == "#1":
            self.toggle_done()
        else:
            self.edit_selected()

    def edit_selected(self):
        ids = self._selected_ids()
        if not ids:
            return
        todo = next((r for r in self._rows if r["id"] == ids[0]), None)
        if not todo:
            return
        if not self._can_edit(todo):
            return
        dlg = TodoDialog(self.winfo_toplevel(), self, todo)
        if dlg.show():
            toast(self.winfo_toplevel(), "已保存", "success", self.theme)
            self.reload()

    def _can_edit(self, todo: dict) -> bool:
        if self.app.is_admin or todo.get("created_by") == self.app.uid:
            return True
        alert(self.winfo_toplevel(), "只能操作自己的待办", "权限不足", self.theme, "error")
        return False

    def toggle_done(self):
        ids = self._selected_ids()
        if not ids:
            return
        for tid in ids:
            todo = next((r for r in self._rows if r["id"] == tid), None)
            if not todo or not self._can_edit(todo):
                return
            new_status = "待办" if todo["status"] == "已完成" else "已完成"
            DB.update_todo(tid, status=new_status)
        toast(self.winfo_toplevel(), "状态已更新", "success", self.theme)
        self.reload()
        self.app.notify_data_changed()

    def mark_done(self):
        ids = self._selected_ids()
        if not ids:
            toast(self.winfo_toplevel(), "请先选择待办", "warning", self.theme)
            return
        for tid in ids:
            DB.update_todo(tid, status="已完成")
        toast(self.winfo_toplevel(), f"已完成 {len(ids)} 项", "success", self.theme)
        self.reload()
        self.app.notify_data_changed()

    def delete_selected(self):
        ids = self._selected_ids()
        if not ids:
            toast(self.winfo_toplevel(), "请先选择待办", "warning", self.theme)
            return
        if not confirm(self.winfo_toplevel(), "删除待办",
                       f"确定删除选中的 {len(ids)} 条待办吗？", self.theme, "删除",
                       danger=True):
            return
        for tid in ids:
            DB.delete_todo(tid)
        toast(self.winfo_toplevel(), "已删除", "success", self.theme)
        self.reload()
        self.app.notify_data_changed()

    def _context(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()
