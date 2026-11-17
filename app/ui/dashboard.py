"""仪表盘：关键指标、趋势图、状态分布、最近项目与逾期提醒。"""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import ttk

from ..config import money
from ..db import DB
from ..theme import status_style
from ..widgets import (Badge, Card, DonutChart, LineChart, MiniProgress, PillButton,
                       make_status_badge, toast)
from .base import BasePage


class MetricCard(tk.Frame):
    def __init__(self, master, page: BasePage, title: str, value: str, sub: str,
                 accent: str, icon: str):
        self.page = page
        self.theme = page.theme
        c = self.theme.c
        super().__init__(master, bg=c["surface"], highlightbackground=c["border"],
                         highlightthickness=1)
        inner = tk.Frame(self, bg=c["surface"])
        inner.pack(fill="both", expand=True, padx=16, pady=12)

        top = tk.Frame(inner, bg=c["surface"])
        top.pack(fill="x")
        tk.Label(top, text=title, bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9), anchor="w").pack(side="left")
        chip = tk.Label(top, text=icon, bg=c["surface"], fg=accent,
                        font=("Segoe UI Symbol", 13))
        chip.pack(side="right")

        tk.Label(inner, text=value, bg=c["surface"], fg=c["text"], anchor="w",
                 font=(self.theme.family, 18, "bold")).pack(fill="x", pady=(6, 0))
        tk.Label(inner, text=sub, bg=c["surface"], fg=accent, anchor="w",
                 font=(self.theme.family, 9)).pack(fill="x", pady=(2, 0))


class DashboardPage(BasePage):
    title = "仪表盘"
    subtitle = "项目与奖金的整体概览"

    def build(self):
        c = self.c
        # 默认统计当前年度；用户切换后在整个会话内保持所选年度
        if not hasattr(self, "year"):
            self.year = dt.date.today().year
        self.stats = DB.stats(self.app.uid, self.app.is_admin, year=self.year)

        # 金额单位换算：超过 1 亿显示亿，超过 1 万显示万
        def fmt(v: float) -> str:
            if abs(v) >= 100_000_000:
                return f"¥ {v / 100_000_000:.2f} 亿"
            if abs(v) >= 10_000:
                return f"¥ {v / 10_000:.2f} 万"
            return f"¥ {money(v)}"

        # 右上角：统计年度 + 刷新
        PillButton(self.actions, "刷新数据", self.refresh, kind="ghost",
                   theme=self.theme, icon="↻", font_size=9, bold=False).pack(side="right")

        years = DB.available_years()
        if self.year and self.year not in years:
            years = sorted(set(list(years) + [self.year]), reverse=True)
        self.year_var = tk.StringVar(
            value=f"{self.year} 年" if self.year else "全部年度")
        ybox = tk.Frame(self.actions, bg=c["bg"])
        ybox.pack(side="right", padx=(0, 10), pady=(1, 0))
        tk.Label(ybox, text="统计年度", bg=c["bg"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(0, 6))
        ycb = ttk.Combobox(
            ybox, textvariable=self.year_var, state="readonly", width=9,
            values=[f"{y} 年" for y in years] + ["全部年度"],
            font=(self.theme.family, 9),
        )
        ycb.pack(side="left")
        ycb.bind("<<ComboboxSelected>>", self._on_year_change)

        # ---------- 指标卡片 ----------
        scope_text = f"{self.year} 年度" if self.year else "全部年度"
        cap = tk.Frame(self.content, bg=c["bg"])
        cap.pack(fill="x", pady=(0, 8))
        tk.Label(cap, text=f"统计范围：{scope_text} · 项目金额、奖金与状态分布按业绩年度归集",
                 bg=c["bg"], fg=c["text_muted"],
                 font=(self.theme.family, 8)).pack(side="left")

        row = tk.Frame(self.content, bg=c["bg"])
        row.pack(fill="x", pady=(0, 14))
        for i in range(5):
            row.grid_columnconfigure(i, weight=1, uniform="metric")

        year = self.stats.get("year", dt.date.today().year)
        year_target = float(self.stats.get("year_target", 0) or 0)
        year_achieved = float(self.stats.get("year_achieved", 0) or 0)
        if year_target > 0:
            rate = year_achieved / year_target * 100
            sub_perf = f"承担 {fmt(year_target)} · 达成 {rate:.1f}%"
            perf_color = c["success"] if rate >= 100 else c["warning"]
        else:
            sub_perf = "尚未设置承担业绩"
            perf_color = c["text_muted"]

        cards = [
            ("项目总数", str(self.stats["projects"]),
             f"进行中 {self.stats['doing']} · 已完成 {self.stats['done']}",
             c["info"], "▤"),
            ("项目总金额", fmt(self.stats["amount"]),
             f"已回款 {fmt(self.stats['received'])}", c["primary"], "¥"),
            (f"{year} 年度业绩", fmt(year_achieved), sub_perf, perf_color, "◎"),
            ("奖金总额", fmt(self.stats["bonus"]),
             f"计奖基数 {fmt(self.stats.get('bonus_base', 0))}", c["success"], "∑"),
            ("待办未完成", f"{self.stats['todos_open']} 项",
             f"逾期 {self.stats['todos_overdue']} 项" if self.stats["todos_overdue"]
             else "均在计划内",
             c["danger"] if self.stats["todos_overdue"] else c["text_muted"], "✓"),
        ]
        for i, (t, v, s, color, icon) in enumerate(cards):
            card = MetricCard(row, self, t, v, s, color, icon)
            card.grid(row=0, column=i, sticky="nsew",
                      padx=(0 if i == 0 else 6, 0 if i == len(cards) - 1 else 6))

        # ---------- 图表区 ----------
        mid = tk.Frame(self.content, bg=c["bg"])
        mid.pack(fill="both", expand=True)
        mid.grid_columnconfigure(0, weight=3, uniform="")
        mid.grid_columnconfigure(1, weight=2)
        mid.grid_rowconfigure(0, weight=1)

        # 趋势
        trend_card = tk.Frame(mid, bg=c["surface"], highlightbackground=c["border"],
                              highlightthickness=1)
        trend_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        head = tk.Frame(trend_card, bg=c["surface"])
        head.pack(fill="x", padx=16, pady=(14, 0))
        tk.Label(head, text="月度项目金额趋势", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold")).pack(side="left")
        tk.Label(head, text=f"{scope_text}各月新增项目金额" if self.year
                 else "近 6 个月新增项目金额", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 8)).pack(side="right")
        self.trend = LineChart(trend_card,
                               DB.monthly_trend(6, self.app.uid, self.app.is_admin,
                                                year=self.year),
                               self.theme, height=200)
        self.trend.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        # 状态分布
        dist_card = tk.Frame(mid, bg=c["surface"], highlightbackground=c["border"],
                             highlightthickness=1)
        dist_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(dist_card, text="项目状态分布", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold"), anchor="w"
                 ).pack(fill="x", padx=16, pady=(14, 0))
        dist = DB.status_distribution(self.app.uid, self.app.is_admin, year=self.year)
        colors = [c["info"], c["success"], c["warning"], c["text_muted"], c["danger"]]
        data = [(s, n, colors[i % len(colors)]) for i, (s, n) in enumerate(dist)]
        DonutChart(dist_card, data, self.theme, size=140).pack(
            fill="both", expand=True, padx=8, pady=(0, 8))

        # ---------- 列表区 ----------
        bottom = tk.Frame(self.content, bg=c["bg"])
        bottom.pack(fill="both", expand=True, pady=(14, 0))
        bottom.grid_columnconfigure(0, weight=3)
        bottom.grid_columnconfigure(1, weight=2)
        bottom.grid_rowconfigure(0, weight=1)

        self._build_recent(bottom)
        self._build_todos(bottom)

    # ------------------------------------------------------------ 年度切换
    def _on_year_change(self, _event=None) -> None:
        txt = self.year_var.get()
        self.year = None if txt.startswith("全部") else int(txt.split()[0])
        # 在 combobox 自己的事件回调里重建页面会销毁该控件，交给事件循环下一拍执行
        self.after(10, self.refresh)

    # ------------------------------------------------------------ 最近项目
    def _build_recent(self, parent):
        c = self.c
        card = tk.Frame(parent, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        head = tk.Frame(card, bg=c["surface"])
        head.pack(fill="x", padx=16, pady=(12, 6))
        tk.Label(head, text="最近项目", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold")).pack(side="left")
        PillButton(head, "查看全部", lambda: self.app.navigate("projects"),
                   kind="soft", theme=self.theme, font_size=9, padx=10, pady=4
                   ).pack(side="right")

        cols = ("seq", "name", "amount", "bonus", "status", "progress")
        tree = ttk.Treeview(card, columns=cols, show="headings", height=6)
        heads = {"seq": ("序号", 122), "name": ("项目名称", 190), "amount": ("项目金额", 104),
                 "bonus": ("奖金", 96), "status": ("状态", 82), "progress": ("进度", 62)}
        for col, (text, width) in heads.items():
            tree.heading(col, text=text,
                         anchor="w" if col in ("name", "seq") else "e" if col in
                         ("amount", "bonus") else "center")
            tree.column(col, width=width, anchor="w" if col in ("name", "seq") else
                        "e" if col in ("amount", "bonus") else "center")
        tree.tag_configure("odd", background=c["row_alt"])
        tree.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        rows = DB.list_projects(self.app.uid, self.app.is_admin, sort_key="created_at",
                                year=self.year)[:8]
        if not rows:
            empty = (f"{self.year} 年度还没有项目，可切换统计年度查看历史"
                     if self.year else "还没有项目，去「项目管理」新建一个吧")
            tree.insert("", "end", values=("—", empty, "", "", "", ""))
        for i, r in enumerate(rows):
            tree.insert("", "end", tags=("odd",) if i % 2 else (), values=(
                r["seq_no"], r["name"], f"{r['amount']:,.2f}",
                f"{r['bonus_amount']:,.2f}", r["status"], f"{r['progress']}%",
            ))

    # ------------------------------------------------------------ 待办提醒
    def _build_todos(self, parent):
        c = self.c
        card = tk.Frame(parent, bg=c["surface"], highlightbackground=c["border"],
                        highlightthickness=1)
        card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        head = tk.Frame(card, bg=c["surface"])
        head.pack(fill="x", padx=16, pady=(12, 4))
        tk.Label(head, text="待办提醒", bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 11, "bold")).pack(side="left")
        PillButton(head, "全部待办", lambda: self.app.navigate("todos"),
                   kind="soft", theme=self.theme, font_size=9, padx=10, pady=4
                   ).pack(side="right")

        body = tk.Frame(card, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=16, pady=(4, 12))

        items = []
        seen = set()
        for t in DB.overdue_todos(self.app.uid, self.app.is_admin, limit=4):
            days = (dt.date.today() - dt.date.fromisoformat(t["due_date"])).days
            items.append((t["title"], f"逾期 {days} 天", c["danger"], t["priority"]))
            seen.add(t["id"])
        if len(items) < 4:
            for t in [x for x in DB.list_todos(self.app.uid, self.app.is_admin)
                      if x["status"] != "已完成" and x["id"] not in seen][: 4 - len(items)]:
                items.append((t["title"], t["due_date"] or "无截止日期",
                              c["text_muted"], t["priority"]))

        if not items:
            tk.Label(body, text="暂无待办事项\n保持这个状态 🎉", bg=c["surface"],
                     fg=c["text_muted"], font=(self.theme.family, 10),
                     justify="center").pack(expand=True)

        for title, meta, color, priority in items:
            r = tk.Frame(body, bg=c["surface"])
            r.pack(fill="x", pady=5)
            dot_color = {"高": c["danger"], "中": c["warning"],
                         "低": c["text_muted"]}.get(priority, c["text_muted"])
            tk.Label(r, text="●", bg=c["surface"], fg=dot_color,
                     font=(self.theme.family, 8)).pack(side="left", padx=(0, 6))
            text = title if len(title) <= 12 else title[:12] + "…"
            tk.Label(r, text=text, bg=c["surface"], fg=c["text"],
                     font=(self.theme.family, 10), anchor="w").pack(side="left")
            tk.Label(r, text=meta, bg=c["surface"], fg=color,
                     font=(self.theme.family, 8)).pack(side="right")
