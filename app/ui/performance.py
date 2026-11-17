"""业绩考核：按年度核对每个人的承担业绩、累计业绩与奖金计提。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..config import money, money_short
from ..db import DB, DatabaseError
from ..widgets import (BaseDialog, PillButton, PromptDialog, alert, toast)
from .base import BasePage


class PerformanceDetailDialog(BaseDialog):
    """某账号某年度的项目计提明细。"""

    def __init__(self, parent, theme, row: dict, year: int):
        self.row = row
        self.year = year
        self.theme = theme
        super().__init__(parent, f"{row['display_name']} · {year} 年度业绩明细",
                         width=940, height=620, theme=theme)
        c = theme.c
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=20, pady=(8, 0))

        # 概要
        summary = tk.Frame(body, bg=c["surface_alt"])
        summary.pack(fill="x", pady=(0, 10))
        items = [
            ("承担业绩", money(row["target"]), c["text"]),
            ("累计业绩", money(row["achieved"]), c["text"]),
            ("超额业绩", money(row["excess"]), c["success"] if row["excess"] else c["text_muted"]),
            ("年度奖金", money(row["bonus"]), c["primary"]),
        ]
        for label, value, color in items:
            box = tk.Frame(summary, bg=c["surface_alt"])
            box.pack(side="left", padx=18, pady=10)
            tk.Label(box, text=label, bg=c["surface_alt"], fg=c["text_muted"],
                     font=(theme.family, 8)).pack(anchor="w")
            tk.Label(box, text=f"¥ {value}", bg=c["surface_alt"], fg=color,
                     font=(theme.family, 12, "bold")).pack(anchor="w")

        cols = ("seq", "name", "amount", "cum", "rate", "base", "bonus", "status")
        holder = tk.Frame(body, bg=c["surface"])
        holder.pack(fill="both", expand=True)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        tree = ttk.Treeview(holder, columns=cols, show="headings")
        for col, text, width, anchor in (
            ("seq", "序号", 144, "w"),
            ("name", "项目名称", 180, "w"),
            ("amount", "项目金额", 106, "e"),
            ("cum", "累计业绩", 106, "e"),
            ("rate", "比例", 58, "center"),
            ("base", "计奖基数", 100, "e"),
            ("bonus", "奖金", 104, "e"),
            ("status", "状态", 76, "center"),
        ):
            tree.heading(col, text=text, anchor=anchor)
            tree.column(col, width=width, anchor=anchor,
                        stretch=col == "name", minwidth=50)
        vsb = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        tree.tag_configure("odd", background=c["row_alt"])
        tree.tag_configure("muted", foreground=c["text_muted"])

        projects = DB.performance_projects(row["uid"], year)
        cum = 0.0
        for i, p in enumerate(projects):
            tags = ["odd"] if i % 2 else []
            if p["status"] == "已取消":
                tags = ["muted"]
            elif p.get("assess_target") is not None:
                pass
            else:
                cum += float(p["amount"] or 0)
            tree.insert("", "end", tags=tuple(tags), values=(
                p["seq_no"], p["name"], f"{float(p['amount']):,.2f}",
                f"{cum:,.2f}" if p.get("assess_target") is None else "单项考核",
                f"{p['bonus_rate']:g}%",
                f"{float(p.get('bonus_base') or 0):,.2f}",
                f"{float(p['bonus_amount']):,.2f}", p["status"],
            ))

        tip = ("累计口径：按创建时间顺序逐笔累加，只有累计金额超过承担业绩的部分才计提奖金；"
               "已取消的项目不计业绩。标注「单项考核」的项目按自身承担业绩单独计提。")
        tk.Label(body, text=tip, bg=c["surface"], fg=c["text_muted"],
                 font=(theme.family, 8), justify="left", anchor="w",
                 wraplength=870).pack(fill="x", pady=(8, 0))

        self.footer.configure(height=58)
        PillButton(self.footer, "关闭", self.destroy, kind="primary"
                   ).pack(side="right", padx=18, pady=10)


class PerformancePage(BasePage):
    title = "业绩考核"
    subtitle = "先完成承担业绩，超出部分才计提奖金"

    def build(self):
        c = self.c
        self._rows: list[dict] = []

        # ---------- 工具栏 ----------
        bar = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(bar, bg=c["surface"])
        inner.pack(fill="x", padx=14, pady=12)

        tk.Label(inner, text="考核年度", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(0, 8))
        years = [str(y) for y in DB.available_years()]
        self.year_var = tk.StringVar(value=str(DB.current_year()))
        cb = ttk.Combobox(inner, textvariable=self.year_var, values=years,
                          state="readonly", width=8, font=(self.theme.family, 9))
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.reload())

        if self.app.is_admin:
            PillButton(inner, "设置承担业绩", self.set_target, kind="primary",
                       theme=self.theme, icon="✎").pack(side="right")
            PillButton(inner, "导出业绩表", self.export, kind="ghost", theme=self.theme,
                       icon="↓", font_size=9, bold=False).pack(side="right", padx=(0, 8))

        # ---------- 汇总 ----------
        self.summary = tk.Frame(self.content, bg=c["bg"])
        self.summary.pack(fill="x", pady=(0, 10))
        self._labels = {}
        for key, label in (("people", "考核人数"), ("target", "合计承担业绩"),
                           ("achieved", "合计累计业绩"), ("excess", "合计超额"),
                           ("bonus", "合计奖金")):
            box = tk.Frame(self.summary, bg=c["bg"])
            box.pack(side="left", padx=(0, 24))
            tk.Label(box, text=label, bg=c["bg"], fg=c["text_muted"],
                     font=(self.theme.family, 8)).pack(side="left")
            lbl = tk.Label(box, text="0", bg=c["bg"], fg=c["text"],
                           font=(self.theme.family, 11, "bold"))
            lbl.pack(side="left", padx=(6, 0))
            self._labels[key] = lbl

        # ---------- 表格 ----------
        card = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True)
        cols = ("name", "username", "target", "achieved", "rate", "excess",
                "bonus", "projects")
        self.tree = ttk.Treeview(card, columns=cols, show="headings")
        for col, text, width, anchor in (
            ("name", "姓名", 150, "w"),
            ("username", "登录账号", 130, "w"),
            ("target", "承担业绩(元)", 140, "e"),
            ("achieved", "累计业绩(元)", 140, "e"),
            ("rate", "达成率", 90, "center"),
            ("excess", "超额业绩(元)", 140, "e"),
            ("bonus", "年度奖金(元)", 140, "e"),
            ("projects", "项目数", 70, "center"),
        ):
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor,
                             stretch=col == "name", minwidth=50)
        self.tree.tag_configure("odd", background=c["row_alt"])
        self.tree.tag_configure("done", foreground=c["success"])
        self.tree.tag_configure("warn", foreground=c["warning"])
        self.tree.tag_configure("disabled", foreground=c["text_muted"])
        self.tree.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree.bind("<Double-1>", lambda e: self.show_detail())

        self._menu = tk.Menu(self, tearoff=0, bg=c["surface"], fg=c["text"],
                             activebackground=c["primary"], activeforeground="#FFFFFF",
                             bd=0, font=(self.theme.family, 9))
        self._menu.add_command(label="设置本年度承担业绩", command=self.set_target)
        self._menu.add_command(label="查看业绩明细", command=self.show_detail)
        self.tree.bind("<Button-3>", self._context)

        self.reload()

    # ------------------------------------------------------------ 数据
    def _year(self) -> int:
        try:
            return int(self.year_var.get())
        except ValueError:
            return DB.current_year()

    def reload(self):
        year = self._year()
        try:
            self._rows = DB.performance_summary(year, self.app.uid, self.app.is_admin)
        except DatabaseError as exc:
            alert(self, str(exc), "读取失败", self.theme, "error")
            return
        c = self.c
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self._rows):
            tags = ["odd"] if i % 2 else []
            if not r.get("is_active"):
                tags = ["disabled"]
            elif r["target"] <= 0:
                tags.append("warn")
            elif r["achieved"] >= r["target"]:
                tags.append("done")
            rate_text = f"{r['achieve_rate'] * 100:.1f}%" if r["target"] > 0 else "未设目标"
            self.tree.insert("", "end", iid=str(r["uid"]), tags=tuple(tags), values=(
                r["display_name"], r["username"],
                f"{r['target']:,.2f}", f"{r['achieved']:,.2f}", rate_text,
                f"{r['excess']:,.2f}", f"{r['bonus']:,.2f}", f"{r['projects']}",
            ))
        total_target = sum(r["target"] for r in self._rows)
        total_achieved = sum(r["achieved"] for r in self._rows)
        total_bonus = sum(r["bonus"] for r in self._rows)
        self._labels["people"].configure(text=f"{len(self._rows)} 人")
        self._labels["target"].configure(
            text=f"¥ {money_short(total_target)}" if total_target else "未设置",
            fg=c["text"] if total_target else c["warning"])
        self._labels["achieved"].configure(text=f"¥ {money_short(total_achieved)}")
        self._labels["excess"].configure(
            text=f"¥ {money_short(max(0.0, total_achieved - total_target))}",
            fg=c["success"] if total_achieved > total_target else c["text"])
        self._labels["bonus"].configure(text=f"¥ {money(total_bonus)}")

    def _selected(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            return None
        uid = int(sel[0])
        return next((r for r in self._rows if r["uid"] == uid), None)

    def _context(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()

    # ------------------------------------------------------------ 操作
    def set_target(self):
        row = self._selected()
        if not row:
            toast(self.winfo_toplevel(), "请先选择一个人", "warning", self.theme)
            return
        year = self._year()
        current = DB.get_target(row["uid"], year)

        def validate(v: str) -> str:
            try:
                value = float(v.replace(",", "").strip() or 0)
            except ValueError:
                return "请输入数字，例如 1000000"
            if value < 0:
                return "承担业绩不能为负数"
            return ""

        value = PromptDialog(
            self.winfo_toplevel(), f"设置 {year} 年度承担业绩",
            f"{row['display_name']} 在 {year} 年度的承担业绩（元）\n"
            "超出该额度的部分才计提奖金，填 0 表示不设门槛。",
            default=f"{current:.2f}", theme=self.theme, validate=validate,
        ).show()
        if value is None:
            return
        amount = float(value.replace(",", "").strip() or 0)
        try:
            DB.set_user_target(row["uid"], year, amount)
        except DatabaseError as exc:
            alert(self, str(exc), "保存失败", self.theme, "error")
            return
        DB.log(self.app.username, "设置年度承担业绩",
               f"{row['username']} {year} -> {amount:.2f}")
        toast(self.winfo_toplevel(), f"已更新 {row['display_name']} 的 {year} 年度业绩额",
              "success", self.theme)
        self.reload()
        self.app.notify_data_changed()

    def show_detail(self):
        row = self._selected()
        if not row:
            toast(self.winfo_toplevel(), "请先选择一个人", "warning", self.theme)
            return
        PerformanceDetailDialog(self.winfo_toplevel(), self.theme, row, self._year()).show()

    def export(self):
        from tkinter import filedialog
        import csv
        if not self._rows:
            toast(self.winfo_toplevel(), "当前没有可导出的数据", "warning", self.theme)
            return
        year = self._year()
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="导出业绩考核表",
            defaultextension=".csv",
            initialfile=f"业绩考核_{year}.csv",
            filetypes=[("Excel CSV 文件", "*.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["姓名", "登录账号", f"{year}年承担业绩", "累计业绩",
                            "达成率", "超额业绩", "年度奖金", "项目数"])
                for r in self._rows:
                    w.writerow([
                        r["display_name"], r["username"], f"{r['target']:.2f}",
                        f"{r['achieved']:.2f}",
                        f"{r['achieve_rate'] * 100:.1f}%" if r["target"] > 0 else "—",
                        f"{r['excess']:.2f}", f"{r['bonus']:.2f}", r["projects"],
                    ])
                w.writerow([])
                w.writerow(["合计", "", f"{sum(r['target'] for r in self._rows):.2f}",
                            f"{sum(r['achieved'] for r in self._rows):.2f}", "",
                            f"{sum(r['excess'] for r in self._rows):.2f}",
                            f"{sum(r['bonus'] for r in self._rows):.2f}", ""])
        except OSError as exc:
            alert(self, f"导出失败：{exc}", "错误", self.theme, "error")
            return
        DB.log(self.app.username, "导出业绩考核表", f"{len(self._rows)} 人 -> {path}")
        toast(self.winfo_toplevel(), "导出成功", "success", self.theme)
