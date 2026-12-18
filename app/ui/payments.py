"""项目回款：按回款节点登记到账与待回款计划。"""
from __future__ import annotations

import csv
import datetime as dt
import tkinter as tk
from tkinter import filedialog, ttk

from ..config import PAYMENT_RATIOS, PAYMENT_STATUS, PAYMENT_TYPES, money
from ..db import DB, DatabaseError, today_str
from ..widgets import (BaseDialog, DateField, MiniProgress, PillButton, alert, confirm,
                       styled_entry, styled_text, toast)
from .base import BasePage
from .projects import valid_date


def parse_ratio(text: str) -> float | None:
    """解析比例输入（可带 %），返回 0~100 的百分数；无法解析返回 None。"""
    raw = (text or "").strip().rstrip("%").strip()
    if not raw:
        return 0.0
    try:
        value = float(raw)
    except ValueError:
        return None
    if value < 0 or value > 100:
        return None
    return round(value, 2)


def calc_invoice(project_amount: float, ratio: float) -> float:
    """按比例计算本次应开票金额。"""
    return round(float(project_amount or 0) * float(ratio or 0) / 100.0, 2)


class PaymentDialog(BaseDialog):
    """新增 / 编辑一条项目回款记录。"""

    def __init__(self, parent, page: "PaymentsPage", payment: dict | None = None,
                 preset_project_id: int | None = None):
        self.page = page
        self.theme = page.theme
        self.c = self.theme.c
        self.payment = payment
        self.is_edit = payment is not None
        self.preset_project_id = preset_project_id
        super().__init__(parent, "编辑回款" if self.is_edit else "登记回款",
                         width=650, height=None, theme=self.theme)
        self._build()
        self.add_footer_buttons("保存" if not self.is_edit else "保存修改",
                               "取消", on_ok=self._save)

    def _build(self):
        c = self.c
        p = self.payment or {}

        try:
            screen_h = self.winfo_toplevel().winfo_screenheight()
        except Exception:
            screen_h = 900
        dlg_h = max(480, min(760, screen_h - 100))
        self.geometry(f"{self._dlg_w}x{dlg_h}+{self._x}+{self._y}")

        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=(10, 10))
        body.grid_columnconfigure(0, weight=1, uniform="f")
        body.grid_columnconfigure(1, weight=1, uniform="f")

        opts = DB.project_options(self.page.app.uid, self.page.app.is_admin)
        self._proj_map: dict[str, int] = {}
        self._proj_amount: dict[str, float] = {}
        values: list[str] = []
        for o in opts:
            label = f"{o['seq_no']} {o['name']}"
            self._proj_map[label] = int(o["id"])
            self._proj_amount[label] = float(o.get("amount") or 0)
            values.append(label)
        current = ""
        wanted = p.get("project_id") or self.preset_project_id
        for label, pid in self._proj_map.items():
            if pid == wanted:
                current = label
                break
        if not current and values:
            current = values[0]

        self.project_var = tk.StringVar(value=current)
        self.type_var = tk.StringVar(value=p.get("payment_type") or PAYMENT_TYPES[0])
        self.amount_var = tk.StringVar(
            value=f"{p['amount']:.2f}" if p.get("amount") is not None else "")
        ratio = float(p.get("ratio") or 0)
        invoice = float(p.get("invoice_amount") or 0)
        self.ratio_var = tk.StringVar(value=f"{ratio:g}" if ratio else "")
        self.invoice_var = tk.StringVar(value=f"{invoice:.2f}" if invoice else "")
        self.status_var = tk.StringVar(value=p.get("status") or "已回款")
        self.pay_var = tk.StringVar(value=p.get("pay_date") or today_str())
        self.expected_var = tk.StringVar(value=p.get("expected_date") or "")
        self._updating = False
        # 编辑时保留原有回款金额；新建时由比例自动带出，用户手动改过后不再覆盖
        self._amount_manual = self.is_edit

        r = 0
        self._label(body, "关联项目 *", r, 0, span=2)
        r += 1
        self._project_cb = ttk.Combobox(body, textvariable=self.project_var, values=values,
                                        state="readonly", font=(self.theme.family, 9))
        self._project_cb.grid(row=r, column=0, columnspan=2, sticky="ew", padx=2, ipady=4)
        self._project_cb.bind("<<ComboboxSelected>>", self._on_project)
        r += 1

        self._label(body, "回款类型 *", r, 0)
        self._label(body, "回款状态", r, 1)
        r += 1
        ttk.Combobox(body, textvariable=self.type_var, values=PAYMENT_TYPES,
                     state="readonly", font=(self.theme.family, 9)
                     ).grid(row=r, column=0, sticky="ew", padx=2, ipady=4)
        self._status_cb = ttk.Combobox(body, textvariable=self.status_var, values=PAYMENT_STATUS,
                                       state="readonly", font=(self.theme.family, 9))
        self._status_cb.grid(row=r, column=1, sticky="ew", padx=2, ipady=4)
        r += 1

        self._label(body, "回款比例（%）", r, 0)
        self._label(body, "本次开票金额（元）", r, 1)
        r += 1
        self._ratio_cb = ttk.Combobox(
            body, textvariable=self.ratio_var,
            values=[f"{x}%" for x in PAYMENT_RATIOS],
            font=(self.theme.family, 9))
        self._ratio_cb.grid(row=r, column=0, sticky="ew", padx=2, ipady=4)
        styled_entry(body, self.theme, width=10,
                     textvariable=self.invoice_var).grid(
                         row=r, column=1, sticky="ew", padx=2, ipady=5)
        r += 1

        self._label(body, "本次回款金额（元）*", r, 0, span=2)
        r += 1
        self.amount_entry = self._entry(body, self.amount_var, r, 0, span=2)
        r += 1

        self._label(body, "实际回款日期", r, 0)
        self._label(body, "预计回款日期", r, 1)
        r += 1
        DateField(body, self.pay_var, self.theme).grid(row=r, column=0, sticky="ew", padx=2)
        DateField(body, self.expected_var, self.theme).grid(row=r, column=1, sticky="ew", padx=2)
        r += 1

        self.hint_lbl = tk.Label(
            body, text="", bg=c["primary_soft"], fg=c["text_muted"],
            font=(self.theme.family, 8), anchor="w", padx=10, pady=6,
            justify="left", wraplength=560)
        self.hint_lbl.grid(row=r, column=0, columnspan=2, sticky="ew", padx=2, pady=(8, 0))
        r += 1

        # 输入联动：比例变化自动算开票金额并带出回款金额；用户手改金额后不再覆盖
        self.ratio_var.trace_add("write", lambda *_: self._on_ratio_change())
        self.invoice_var.trace_add("write", lambda *_: self._on_invoice_change())
        self.amount_var.trace_add("write", lambda *_: self._on_amount_change())
        self._update_hint()

        self._label(body, "备注（如合同节点、付款方、流水号）", r, 0, span=2)
        r += 1
        self.remark = styled_text(body, self.theme, height=3)
        self.remark.grid(row=r, column=0, columnspan=2, sticky="nsew", padx=2)
        if p.get("remark"):
            self.remark.insert("1.0", p["remark"])
        body.grid_rowconfigure(r, weight=1)

    def _label(self, parent, text: str, row: int, col: int, span: int = 1):
        tk.Label(parent, text=text, bg=self.c["surface"], fg=self.c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w"
                 ).grid(row=row, column=col, columnspan=span, sticky="w",
                        pady=(9, 3), padx=2)

    def _entry(self, parent, var, row: int, col: int, span: int = 1):
        from ..widgets import styled_entry
        e = styled_entry(parent, self.theme, width=10, textvariable=var)
        e.grid(row=row, column=col, columnspan=span, sticky="ew", padx=2, ipady=5)
        return e

    # -------------------------------------------------------- 比例 / 开票联动
    def _on_project(self, _event=None):
        self._update_hint()
        if not self._amount_manual:
            self._on_ratio_change()

    def _on_ratio_change(self):
        if self._updating:
            return
        ratio = parse_ratio(self.ratio_var.get())
        self._updating = True
        try:
            if ratio:
                inv = calc_invoice(self._proj_amount.get(self.project_var.get(), 0), ratio)
                self.invoice_var.set(f"{inv:.2f}")
                if not self._amount_manual:
                    self.amount_var.set(f"{inv:.2f}")
        finally:
            self._updating = False
        self._update_hint()

    def _on_invoice_change(self):
        if not self._updating:
            self._update_hint()

    def _on_amount_change(self):
        if not self._updating:
            self._amount_manual = True
            self._update_hint()

    def _update_hint(self):
        if not hasattr(self, "hint_lbl"):
            return
        amount = self._proj_amount.get(self.project_var.get(), 0)
        ratio = parse_ratio(self.ratio_var.get()) or 0
        invoice = calc_invoice(amount, ratio)
        text = (f"项目金额 ¥{money(amount)} · 比例 {ratio:g}% → 本次开票 ¥{money(invoice)}。"
                "开票金额可手动微调；回款金额可单独修改。\n"
                "已回款请填实际到账日期，待回款请填预计回款日期。")
        self.hint_lbl.configure(text=text)

    def _save(self):
        pid = self._proj_map.get(self.project_var.get())
        if not pid:
            alert(self, "请选择关联项目", "校验失败", self.theme, "error")
            return
        try:
            amount = float(self.amount_var.get().replace(",", "").strip() or 0)
        except ValueError:
            alert(self, "回款金额必须是数字", "校验失败", self.theme, "error")
            return
        if amount <= 0:
            alert(self, "回款金额必须大于 0", "校验失败", self.theme, "error")
            return
        ratio = parse_ratio(self.ratio_var.get())
        if ratio is None:
            alert(self, "回款比例必须是不超过 100 的数字，例如 30 或 30%",
                  "校验失败", self.theme, "error")
            return
        try:
            invoice = float(self.invoice_var.get().replace(",", "").strip() or 0)
        except ValueError:
            alert(self, "开票金额必须是数字", "校验失败", self.theme, "error")
            return
        if invoice < 0:
            alert(self, "开票金额不能为负数", "校验失败", self.theme, "error")
            return
        ptype = self.type_var.get().strip()
        if ptype not in PAYMENT_TYPES:
            alert(self, "请选择回款类型", "校验失败", self.theme, "error")
            return
        status = self.status_var.get().strip() or "已回款"
        pay_date = self.pay_var.get().strip()
        expected = self.expected_var.get().strip()
        if not valid_date(pay_date) or not valid_date(expected):
            alert(self, "日期格式应为 YYYY-MM-DD，也可以点日历按钮用鼠标选择。",
                  "校验失败", self.theme, "error")
            return
        if status == "已回款" and not pay_date:
            alert(self, "「已回款」请填写实际回款日期", "校验失败", self.theme, "error")
            return
        if status == "待回款" and not expected:
            alert(self, "「待回款」请填写预计回款日期，便于仪表盘提醒",
                  "校验失败", self.theme, "error")
            return
        payload = dict(
            project_id=pid, payment_type=ptype, amount=amount, ratio=ratio,
            invoice_amount=round(invoice, 2), pay_date=pay_date,
            expected_date=expected, status=status,
            remark=self.remark.get("1.0", "end").strip(),
        )
        try:
            if self.is_edit:
                DB.update_payment(self.payment["id"], **payload)
            else:
                payload["created_by"] = self.page.app.uid
                DB.create_payment(**payload)
            DB.log(self.page.app.username, "保存回款" if self.is_edit else "登记回款",
                   f"{ptype} {money(amount)}，比例 {ratio:g}%，开票 {money(invoice)}")
            self.result = True
        except DatabaseError as exc:
            alert(self, str(exc), "保存失败", self.theme, "error")
            return
        self.destroy()


class PaymentsPage(BasePage):
    title = "项目回款"
    subtitle = "登记预付款、履约保证金、验收款等回款节点，跟踪到账与待回款计划"

    def build(self):
        c = self.c
        state = self.page_state()
        self.year = state.get("year")
        self.project_filter = state.get("project_id")
        self.type_var = tk.StringVar(value=state.get("payment_type", "全部"))
        self.status_var = tk.StringVar(value=state.get("status", "全部"))
        self.keyword_var = tk.StringVar()
        self._rows: list[dict] = []

        bar = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 10))
        inner = tk.Frame(bar, bg=c["surface"])
        inner.pack(fill="x", padx=14, pady=11)

        search = tk.Frame(inner, bg=c["surface_alt"], highlightbackground=c["border"],
                          highlightthickness=1)
        search.pack(side="left")
        tk.Label(search, text="⌕", bg=c["surface_alt"], fg=c["text_muted"],
                 font=(self.theme.family, 11)).pack(side="left", padx=(8, 0))
        e = tk.Entry(search, textvariable=self.keyword_var, bg=c["surface_alt"],
                     fg=c["text"], insertbackground=c["text"], relief="flat", bd=0,
                     width=18, font=(self.theme.family, 10))
        e.pack(side="left", ipady=6, padx=(4, 9))
        self.keyword_var.trace_add("write", lambda *_: self._debounced())

        # 项目下拉
        opts = DB.project_options(self.app.uid, self.app.is_admin)
        self._project_map: dict[str, int | None] = {"全部项目": None}
        proj_values = ["全部项目"]
        for o in opts:
            label = f"{o['seq_no']} {o['name']}"
            self._project_map[label] = int(o["id"])
            proj_values.append(label)
        proj_current = "全部项目"
        for label, pid in self._project_map.items():
            if pid == self.project_filter:
                proj_current = label
                break
        self.project_var = tk.StringVar(value=proj_current)

        combos = [
            ("项目", self.project_var, proj_values, 19, self._on_project),
            ("类型", self.type_var, ["全部"] + PAYMENT_TYPES, 10, self._on_filter),
            ("状态", self.status_var, ["全部"] + PAYMENT_STATUS, 9, self._on_filter),
        ]
        for label, var, vals, width, cmd in combos:
            tk.Label(inner, text=label, bg=c["surface"], fg=c["text_muted"],
                     font=(self.theme.family, 9)).pack(side="left", padx=(12, 5))
            cb = ttk.Combobox(inner, textvariable=var, values=vals, state="readonly",
                              width=width, font=(self.theme.family, 9))
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", cmd)

        years = DB.payment_years()
        if self.year and self.year not in years:
            years = sorted(set(list(years) + [self.year]), reverse=True)
        self.year_var = tk.StringVar(value=f"{self.year} 年" if self.year else "全部年度")
        tk.Label(inner, text="年度", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(12, 5))
        ycb = ttk.Combobox(inner, textvariable=self.year_var, state="readonly", width=9,
                           values=[f"{y} 年" for y in years] + ["全部年度"],
                           font=(self.theme.family, 9))
        ycb.pack(side="left")
        ycb.bind("<<ComboboxSelected>>", self._on_year)

        PillButton(inner, "登记回款", self.new_payment, kind="primary",
                   theme=self.theme, icon="+").pack(side="right")
        PillButton(inner, "导出", self.export, kind="ghost", theme=self.theme,
                   icon="⇩", font_size=9, bold=False).pack(side="right", padx=(0, 8))

        # 汇总
        self.summary = tk.Frame(self.content, bg=c["bg"])
        self.summary.pack(fill="x", pady=(0, 9))
        self._sum_labels = {}
        for key, label, color in (("received", "已到账", c["success"]),
                                  ("pending", "待回款", c["warning"]),
                                  ("invoice", "开票金额", c["info"]),
                                  ("progress", "回款进度", c["primary"]),
                                  ("count", "回款笔数", c["text"])):
            box = tk.Frame(self.summary, bg=c["bg"])
            box.pack(side="left", padx=(0, 22))
            tk.Label(box, text=label, bg=c["bg"], fg=c["text_muted"],
                     font=(self.theme.family, 9)).pack(side="left")
            lbl = tk.Label(box, text="0", bg=c["bg"], fg=color,
                           font=(self.theme.family, 11, "bold"))
            lbl.pack(side="left", padx=(6, 0))
            self._sum_labels[key] = lbl
            if key == "progress":
                self._sum_bar = MiniProgress(box, value=0, width=84, height=6,
                                             theme=self.theme)
                self._sum_bar.pack(side="left", padx=(8, 0))
        self._scope_lbl = tk.Label(self.summary, text="", bg=c["bg"],
                                   fg=c["text_muted"],
                                   font=(self.theme.family, 8))
        self._scope_lbl.pack(side="right", pady=(4, 0))

        card = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True)
        cols = ("project", "type", "ratio", "amount", "invoice", "progress",
                "status", "pay_date", "expected", "days", "remark", "creator")
        self.tree = ttk.Treeview(card, columns=cols, show="headings", selectmode="extended")
        heads = [
            ("project", "关联项目", 190, "w"),
            ("type", "回款类型", 90, "center"),
            ("ratio", "比例", 62, "center"),
            ("amount", "回款金额(元)", 104, "e"),
            ("invoice", "开票金额(元)", 108, "e"),
            ("progress", "项目进度", 78, "center"),
            ("status", "状态", 72, "center"),
            ("pay_date", "实际回款日期", 100, "center"),
            ("expected", "预计回款日期", 100, "center"),
            ("days", "距今天", 76, "center"),
            ("remark", "备注", 140, "w"),
            ("creator", "登记人", 70, "center"),
        ]
        for col, text, width, anchor in heads:
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor,
                             stretch=col in ("project", "remark"))
        self.tree.tag_configure("odd", background=c["row_alt"])
        self.tree.tag_configure("pending", foreground=c["warning"])
        self.tree.tag_configure("done", foreground=c["text"])
        vsb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _e: self.edit_selected())
        self.tree.bind("<Button-3>", self._context)

        self._menu = tk.Menu(self, tearoff=0, bg=c["surface"], fg=c["text"],
                             activebackground=c["primary"], activeforeground="#FFFFFF",
                             bd=0, font=(self.theme.family, 9))
        self._menu.add_command(label="编辑回款", command=self.edit_selected)
        self._menu.add_command(label="删除回款", command=self.delete_selected)

        self.reload()

    # ------------------------------------------------------------ 数据
    def _debounced(self):
        if getattr(self, "_job", None):
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
        self._job = self.after(280, self.reload)

    def _on_filter(self, _event=None):
        state = self.page_state()
        state["payment_type"] = self.type_var.get()
        state["status"] = self.status_var.get()
        self.reload()

    def _on_project(self, _event=None):
        self.project_filter = self._project_map.get(self.project_var.get())
        self.page_state()["project_id"] = self.project_filter
        self.reload()

    def _on_year(self, _event=None):
        txt = self.year_var.get()
        self.year = None if txt.startswith("全部") else int(txt.split()[0])
        self.page_state()["year"] = self.year
        self.reload()

    def reload(self):
        self._job = None
        self._rows = DB.list_payments(
            self.app.uid, self.app.is_admin,
            keyword=self.keyword_var.get(),
            project_id=self.project_filter,
            payment_type=self.type_var.get(),
            status=self.status_var.get(),
            year=self.year,
        )
        summary = DB.payment_summary(self._rows)
        self._sum_labels["received"].configure(text=f"¥ {money(summary['received'])}")
        self._sum_labels["pending"].configure(text=f"¥ {money(summary['pending'])}")
        self._sum_labels["invoice"].configure(text=f"¥ {money(summary['invoice'])}")
        # 回款进度按项目全周期口径：涉及项目的累计已到账 ÷ 项目金额合计
        progresses = [DB.project_payment_progress(int(r["project_id"]))
                      for r in self._rows if r.get("project_id")]
        base = sum(p["project_amount"] for p in progresses)
        got = sum(p["received"] for p in progresses)
        rate = round(got * 100.0 / base, 1) if base > 0 else 0.0
        self._sum_labels["progress"].configure(text=f"{rate:.1f}%")
        self._sum_bar.set(rate)
        self._sum_labels["count"].configure(text=str(summary["count"]))
        self._scope_lbl.configure(text=(
            f"统计范围：{self.year} 年度（按实际回款日期归集）" if self.year
            else "统计范围：全部年度"))

        self.tree.delete(*self.tree.get_children())
        today = dt.date.today()
        for i, r in enumerate(self._rows):
            tags = ["odd"] if i % 2 else []
            tags.append("pending" if r["status"] == "待回款" else "done")
            days = ""
            target = r.get("pay_date") or r.get("expected_date") or ""
            if target:
                try:
                    diff = (dt.date.fromisoformat(target) - today).days
                    if r["status"] == "待回款":
                        days = ("今天" if diff == 0 else f"逾期 {-diff} 天" if diff < 0
                                else f"{diff} 天后")
                    else:
                        days = f"{abs(diff)} 天前" if diff < 0 else ("今天" if diff == 0 else "—")
                except ValueError:
                    pass
            project = f"{r.get('project_seq') or ''} {r.get('project_name') or ''}".strip() or "—"
            ratio = float(r.get("ratio") or 0)
            self.tree.insert("", "end", iid=str(r["id"]), tags=tuple(tags), values=(
                project, r["payment_type"],
                f"{ratio:g}%" if ratio else "—",
                f"{r['amount']:,.2f}",
                f"{float(r.get('invoice_amount') or 0):,.2f}",
                f"{float(r.get('project_progress') or 0):.1f}%",
                r["status"], r.get("pay_date") or "—", r.get("expected_date") or "—",
                days or "—", (r.get("remark") or "").replace("\n", " ")[:40],
                r.get("creator") or "—",
            ))
        if not self._rows:
            self.tree.insert("", "end", values=(
                "—", "", "", "", "", "", "", "", "", "",
                "暂无回款记录，点右上角「登记回款」", ""))

    # ------------------------------------------------------------ 操作
    def _selected_ids(self) -> list[int]:
        return [int(i) for i in self.tree.selection() if str(i).isdigit()]

    def new_payment(self, preset_project_id: int | None = None):
        dlg = PaymentDialog(self.winfo_toplevel(), self,
                            preset_project_id=preset_project_id)
        if dlg.show():
            toast(self.winfo_toplevel(), "回款已登记", "success", self.theme)
            self.reload()
            self.app.notify_data_changed()

    def edit_selected(self):
        ids = self._selected_ids()
        if not ids:
            return
        row = next((r for r in self._rows if r["id"] == ids[0]), None)
        if not row:
            return
        dlg = PaymentDialog(self.winfo_toplevel(), self, row)
        if dlg.show():
            toast(self.winfo_toplevel(), "回款已更新", "success", self.theme)
            self.reload()
            self.app.notify_data_changed()

    def delete_selected(self):
        ids = self._selected_ids()
        if not ids:
            toast(self.winfo_toplevel(), "请先选择回款记录", "warning", self.theme)
            return
        if not confirm(self.winfo_toplevel(), "删除回款",
                       f"确定删除选中的 {len(ids)} 条回款记录吗？\n"
                       "项目「已回款金额」会同步重算。",
                       self.theme, "删除", danger=True):
            return
        for pid in ids:
            DB.delete_payment(pid)
        toast(self.winfo_toplevel(), "已删除", "success", self.theme)
        self.reload()
        self.app.notify_data_changed()

    def export(self):
        if not self._rows:
            toast(self.winfo_toplevel(), "当前没有可导出的回款记录", "warning", self.theme)
            return
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="导出回款明细",
            defaultextension=".csv", filetypes=[("CSV 文件", "*.csv")],
            initialfile=f"项目回款-{dt.date.today():%Y%m%d}.csv")
        if not path:
            return
        headers = ["项目序号", "项目名称", "客户", "回款类型", "回款比例(%)",
                   "回款金额(元)", "本次开票金额(元)", "项目回款进度(%)", "状态",
                   "实际回款日期", "预计回款日期", "备注", "登记人", "登记时间", "更新时间"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(headers)
                for r in self._rows:
                    w.writerow([
                        r.get("project_seq") or "", r.get("project_name") or "",
                        r.get("client") or "", r["payment_type"],
                        f"{float(r.get('ratio') or 0):g}", f"{r['amount']:.2f}",
                        f"{float(r.get('invoice_amount') or 0):.2f}",
                        f"{float(r.get('project_progress') or 0):.2f}",
                        r["status"], r.get("pay_date") or "", r.get("expected_date") or "",
                        (r.get("remark") or "").replace("\n", " "),
                        r.get("creator") or "", r.get("created_at") or "",
                        r.get("updated_at") or "",
                    ])
            toast(self.winfo_toplevel(), "已导出 CSV", "success", self.theme)
        except OSError as exc:
            alert(self.winfo_toplevel(), f"导出失败：{exc}", "错误", self.theme, "error")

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
