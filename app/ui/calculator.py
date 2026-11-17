"""奖金测算：扣除承担业绩后正算奖金、按目标反推金额、多档位对照。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..config import calc_bonus_on_excess, money
from ..widgets import PillButton, styled_entry
from .base import BasePage

QUICK_RATES = [3, 5, 8, 10, 15, 20]


def _num(text: str) -> float:
    try:
        return float(str(text).replace(",", "").replace("%", "").strip() or 0)
    except ValueError:
        return 0.0


class CalculatorPage(BasePage):
    title = "奖金测算"
    subtitle = "先扣除承担业绩，超出部分才按比例计提"

    def build(self):
        c = self.c
        top = tk.Frame(self.content, bg=c["bg"])
        top.pack(fill="x")
        top.grid_columnconfigure(0, weight=1, uniform="calc")
        top.grid_columnconfigure(1, weight=1, uniform="calc")

        self.amount_var = tk.StringVar(value="1000000")
        self.target_var = tk.StringVar(value="800000")
        self.rate_var = tk.StringVar(value="5")
        self.want_var = tk.StringVar(value="10000")
        self.reverse_target_var = tk.StringVar(value="800000")
        self.reverse_rate_var = tk.StringVar(value="5")

        # ---------------- 正算 ----------------
        left = self._card(top, "项目奖金测算",
                          "奖金 =（项目金额 − 承担业绩）× 奖金比例")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        box = tk.Frame(left, bg=c["surface"])
        box.pack(fill="both", expand=True, padx=18, pady=12)

        tk.Label(box, text="项目金额（元）", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(fill="x")
        styled_entry(box, self.theme, width=24, textvariable=self.amount_var).pack(
            fill="x", ipady=7, pady=(4, 10))

        row = tk.Frame(box, bg=c["surface"])
        row.pack(fill="x")
        tk.Label(row, text="承担业绩（元）", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(side="left")
        tk.Label(row, text="填 0 表示不设门槛", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 8)).pack(side="right")
        styled_entry(box, self.theme, width=24, textvariable=self.target_var).pack(
            fill="x", ipady=7, pady=(4, 10))

        tk.Label(box, text="奖金比例（%）", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(fill="x")
        styled_entry(box, self.theme, width=10, textvariable=self.rate_var).pack(
            fill="x", ipady=7, pady=(4, 8))

        chips = tk.Frame(box, bg=c["surface"])
        chips.pack(fill="x")
        for r in QUICK_RATES:
            b = PillButton(chips, f"{r}%", lambda v=r: self.rate_var.set(str(v)),
                           kind="ghost", theme=self.theme, font_size=9,
                           padx=10, pady=4, bold=False)
            b.pack(side="left", padx=(0, 6))

        result = tk.Frame(box, bg=c["primary_soft"])
        result.pack(fill="x", pady=(14, 0))
        tk.Label(result, text="应得项目奖金", bg=c["primary_soft"], fg=c["primary"],
                 font=(self.theme.family, 9), anchor="w").pack(fill="x", padx=16,
                                                               pady=(12, 0))
        self.result_lbl = tk.Label(result, text="¥ 0.00", bg=c["primary_soft"],
                                   fg=c["primary"], font=(self.theme.family, 24, "bold"),
                                   anchor="w")
        self.result_lbl.pack(fill="x", padx=16)
        self.formula = tk.Label(result, text="", bg=c["primary_soft"],
                                fg=c["text_muted"], font=(self.theme.family, 8),
                                anchor="w", justify="left", wraplength=380)
        self.formula.pack(fill="x", padx=16, pady=(2, 12))

        # ---------------- 反算 ----------------
        right = self._card(top, "奖金反推", "已知期望奖金与比例，反推需要做到多少业绩")
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        rbox = tk.Frame(right, bg=c["surface"])
        rbox.pack(fill="both", expand=True, padx=18, pady=12)

        tk.Label(rbox, text="期望奖金（元）", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(fill="x")
        styled_entry(rbox, self.theme, width=24, textvariable=self.want_var).pack(
            fill="x", ipady=7, pady=(4, 10))
        tk.Label(rbox, text="承担业绩（元）", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(fill="x")
        styled_entry(rbox, self.theme, width=24,
                     textvariable=self.reverse_target_var).pack(fill="x", ipady=7,
                                                                pady=(4, 10))
        tk.Label(rbox, text="奖金比例（%）", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(fill="x")
        styled_entry(rbox, self.theme, width=24,
                     textvariable=self.reverse_rate_var).pack(fill="x", ipady=7,
                                                              pady=(4, 8))

        rres = tk.Frame(rbox, bg=c["success_soft"])
        rres.pack(fill="x", pady=(14, 0))
        tk.Label(rres, text="所需项目金额（含承担业绩）", bg=c["success_soft"],
                 fg=c["success"], font=(self.theme.family, 9), anchor="w").pack(
            fill="x", padx=16, pady=(12, 0))
        self.reverse_lbl = tk.Label(rres, text="¥ 0.00", bg=c["success_soft"],
                                    fg=c["success"],
                                    font=(self.theme.family, 24, "bold"), anchor="w")
        self.reverse_lbl.pack(fill="x", padx=16)
        self.reverse_formula = tk.Label(rres, text="", bg=c["success_soft"],
                                        fg=c["text_muted"], font=(self.theme.family, 8),
                                        anchor="w", justify="left", wraplength=380)
        self.reverse_formula.pack(fill="x", padx=16, pady=(2, 12))

        # ---------------- 多档位对照 ----------------
        card = self._card(self.content, "多档位对照",
                          "以（项目金额 − 承担业绩）为计奖基数，查看不同比例下的奖金")
        card.pack(fill="both", expand=True, pady=(14, 0))

        cols = ("rate", "bonus", "after")
        wrap = tk.Frame(card, bg=c["surface"])
        wrap.pack(fill="both", expand=True, padx=14, pady=(4, 14))
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(wrap, columns=cols, show="headings", height=5)
        for col, text, width, anchor, stretch in (
            ("rate", "奖金比例", 140, "center", False),
            ("bonus", "项目奖金（元）", 300, "e", True),
            ("after", "扣除奖金后金额（元）", 300, "e", True),
        ):
            self.table.heading(col, text=text, anchor=anchor)
            self.table.column(col, width=width, anchor=anchor, stretch=stretch)
        self.table.tag_configure("odd", background=c["row_alt"])
        self.table.tag_configure("highlight", background=c["primary_soft"])
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=vsb.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        for var in (self.amount_var, self.target_var, self.rate_var, self.want_var,
                    self.reverse_target_var, self.reverse_rate_var):
            var.trace_add("write", lambda *_: self.recalc())
        self.recalc()

    # ------------------------------------------------------------ 组件
    def _card(self, parent, title: str, subtitle: str):
        c = self.c
        card = tk.Frame(parent, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        head = tk.Frame(card, bg=c["surface"])
        head.pack(fill="x", padx=18, pady=(14, 0))
        tk.Label(head, text=title, bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 12, "bold"), anchor="w").pack(anchor="w")
        tk.Label(head, text=subtitle, bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 8), anchor="w").pack(anchor="w", pady=(2, 0))
        return card

    # ------------------------------------------------------------ 计算
    def recalc(self):
        amount = _num(self.amount_var.get())
        target = _num(self.target_var.get())
        rate = _num(self.rate_var.get())
        base, bonus = calc_bonus_on_excess(amount, target, rate)
        self.result_lbl.configure(text=f"¥ {money(bonus)}")
        if amount <= target and target > 0:
            self.formula.configure(
                text=f"项目金额 {money(amount)} 未超过承担业绩 {money(target)}，"
                     f"还差 {money(target - amount)}，暂不计奖")
        elif target > 0:
            self.formula.configure(
                text=f"（{money(amount)} − {money(target)}）= 计奖 {money(base)}"
                     f" × {rate:g}% = {money(bonus)}")
        else:
            self.formula.configure(
                text=f"{money(amount)} × {rate:g}% = {money(bonus)}（未设承担业绩）")

        want = _num(self.want_var.get())
        rtarget = _num(self.reverse_target_var.get())
        rrate = _num(self.reverse_rate_var.get())
        need_extra = want / (rrate / 100.0) if rrate > 0 else 0.0
        need = rtarget + need_extra
        self.reverse_lbl.configure(text=f"¥ {money(need)}")
        self.reverse_formula.configure(
            text=(f"承担业绩 {money(rtarget)} + {money(want)} ÷ {rrate:g}% "
                  f"= {money(need)}") if rrate > 0 else "比例需大于 0"
        )

        # 对照表
        self.table.delete(*self.table.get_children())
        for i, r in enumerate([1, 2, 3, 5, 8, 10, 12, 15, 20]):
            _, b = calc_bonus_on_excess(amount, target, r)
            tags = ["odd"] if i % 2 else []
            if abs(r - rate) < 0.001:
                tags = ["highlight"]
            self.table.insert("", "end", tags=tuple(tags),
                              values=(f"{r}%", f"{b:,.2f}", f"{amount - b:,.2f}"))
