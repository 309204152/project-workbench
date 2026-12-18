"""项目管理：台账列表、筛选排序、新增/编辑/删除、导出。"""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
import tkinter as tk
from tkinter import filedialog, ttk

from ..config import (CONFIG, PROJECT_STATUS, calc_bonus_on_excess, history_list,
                      money, remember_inputs)
from ..db import DB, DatabaseError, today_str, now_str
from ..theme import status_style
from ..widgets import (BaseDialog, DateField, PillButton, PlaceholderEntry, ScrollFrame,
                       SuggestEntry, alert, confirm, make_status_badge, styled_entry,
                       styled_text, toast)
from .base import BasePage

STATUS_COLORS_KEY = "status"


def valid_date(text: str) -> bool:
    if not text:
        return True
    try:
        dt.date.fromisoformat(text)
        return True
    except ValueError:
        return False


# 联系方式允许：手机号 / 座机 / 邮箱 / 微信号等自由文本
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_CONTACT_LEN = 60


def valid_contact(text: str) -> bool:
    """联系方式校验：留空视为未填；邮箱、电话或一般文本均可，限制长度。"""
    text = (text or "").strip()
    if not text:
        return True
    if len(text) > MAX_CONTACT_LEN:
        return False
    if "@" in text:
        return bool(_EMAIL_RE.fullmatch(text))
    # 纯数字/+-()空格的串按电话校验，避免只填 1 位数字这类无效输入
    if re.fullmatch(r"[0-9+\-() ]+", text):
        digits = re.sub(r"\D", "", text)
        return 6 <= len(digits) <= 15
    return True


class ProjectDialog(BaseDialog):
    """新增 / 编辑项目。"""

    def __init__(self, parent, page: "ProjectsPage", project: dict | None = None):
        self.page = page
        self.theme = page.theme
        self.c = self.theme.c
        self.project = project
        self.is_edit = project is not None
        title = "编辑项目" if self.is_edit else "新建项目"
        # 表单字段较多，固定一个不超过屏幕的高度，配合内部滚动容器显示
        try:
            screen_h = parent.winfo_toplevel().winfo_screenheight()
        except Exception:
            screen_h = 900
        dlg_h = max(520, min(820, screen_h - 100))
        super().__init__(parent, title, width=700, height=dlg_h, theme=self.theme)
        self._build()
        self.add_footer_buttons("保存" if not self.is_edit else "保存修改",
                               "取消", on_ok=self._save)

    # ------------------------------------------------------------ UI
    def _build(self):
        c = self.c
        p = self.project or {}
        # 字段增多后内容可能高于屏幕，用滚动容器包住表单，避免底部字段被裁掉
        scroll = ScrollFrame(self.body, self.theme, bg_key="surface")
        scroll.pack(fill="both", expand=True)
        body = tk.Frame(scroll.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=(10, 12))
        body.grid_columnconfigure(0, weight=1, uniform="f")
        body.grid_columnconfigure(1, weight=1, uniform="f")

        self.seq_var = tk.StringVar(value=p.get("seq_no") or DB.next_seq_no())
        self.status_var = tk.StringVar(value=p.get("status") or "进行中")
        self.name_var = tk.StringVar(value=p.get("name") or "")
        self.client_var = tk.StringVar(value=p.get("client") or "")
        self.owner_var = tk.StringVar(value=p.get("owner_name") or "")
        self.business_owner_var = tk.StringVar(value=p.get("business_owner") or "")
        self.business_contact_var = tk.StringVar(value=p.get("business_contact") or "")
        self.design_owner_var = tk.StringVar(value=p.get("design_owner") or "")
        self.design_contact_var = tk.StringVar(value=p.get("design_contact") or "")
        self.amount_var = tk.StringVar(
            value=f"{p.get('amount'):.2f}" if p.get("amount") is not None else "")
        default_rate = float(CONFIG.get("default_bonus_rate", 0.05) or 0.05) * 100
        self.rate_var = tk.StringVar(
            value=f"{p.get('bonus_rate'):g}" if p.get("bonus_rate") is not None
            else f"{default_rate:g}")
        self.start_var = tk.StringVar(value=p.get("start_date") or today_str())
        self.due_var = tk.StringVar(value=p.get("due_date") or "")
        self.received_var = tk.StringVar(
            value=f"{p.get('received_amount'):.2f}" if p.get("received_amount") else "")
        self.progress_var = tk.StringVar(value=str(p.get("progress") or 0))
        self.change_note_var = tk.StringVar(value="")
        self.assess_target_var = tk.StringVar(
            value=f"{p.get('assess_target'):.2f}"
            if p.get("assess_target") is not None else "")
        # 新建时默认沿用列表当前筛选的年度，避免「在 2025 年度里新建，却落到 2026 后看不见」
        self.year_var = tk.StringVar(
            value=str(p.get("assess_year") or getattr(self.page, "year", None)
                      or DB.current_year()))

        # 业绩归属人下拉选项
        self._user_map: dict[str, int] = {}
        values = []
        current_label = ""
        me = self.page.app.uid
        for u in DB.list_users():
            label = f"{u.get('display_name') or u['username']}（{u['username']}）"
            self._user_map[label] = int(u["id"])
            values.append(label)
            if int(u["id"]) == int(p.get("owner_user_id") or me):
                current_label = label
        self.belong_var = tk.StringVar(value=current_label or (values[0] if values else ""))

        r = 0
        # 序号 + 状态
        self._label(body, "项目序号", r, 0)
        self._label(body, "项目状态", r, 1)
        r += 1
        self.seq_entry = self._entry(body, self.seq_var, r, 0)
        self._combo(body, self.status_var, PROJECT_STATUS, r, 1)
        r += 1

        # 项目名称
        self._label(body, "项目名称 *", r, 0, span=2)
        r += 1
        self.name_entry = self._entry(body, self.name_var, r, 0, span=2)
        r += 1

        # 客户 + 负责人（带历史建议，输过一次就能下拉选）
        self._label(body, "客户名称", r, 0)
        self._label(body, "项目负责人", r, 1)
        r += 1
        self._client_hints = self._suggest_values("client", "client")
        self._owner_hints = self._suggest_values("owner", "owner_name")
        self.client_suggest = SuggestEntry(body, self.client_var, self.theme,
                                           source=lambda: self._client_hints)
        self.client_suggest.grid(row=r, column=0, sticky="ew", padx=2)
        self.owner_suggest = SuggestEntry(body, self.owner_var, self.theme,
                                          source=lambda: self._owner_hints)
        self.owner_suggest.grid(row=r, column=1, sticky="ew", padx=2)
        r += 1

        # 商务负责人 + 联系方式（历史联想，输过一次下次可直接选）
        self._label(body, "商务负责人", r, 0)
        self._label(body, "商务负责人联系方式", r, 1)
        r += 1
        self._business_owner_hints = self._suggest_values("business_owner", "business_owner")
        self._business_contact_hints = self._suggest_values("business_contact", "business_contact")
        self.business_owner_suggest = SuggestEntry(
            body, self.business_owner_var, self.theme,
            source=lambda: self._business_owner_hints)
        self.business_owner_suggest.grid(row=r, column=0, sticky="ew", padx=2)
        self.business_contact_suggest = SuggestEntry(
            body, self.business_contact_var, self.theme,
            source=lambda: self._business_contact_hints)
        self.business_contact_suggest.grid(row=r, column=1, sticky="ew", padx=2)
        r += 1

        # 设计负责人 + 联系方式
        self._label(body, "设计负责人", r, 0)
        self._label(body, "设计负责人联系方式", r, 1)
        r += 1
        self._design_owner_hints = self._suggest_values("design_owner", "design_owner")
        self._design_contact_hints = self._suggest_values("design_contact", "design_contact")
        self.design_owner_suggest = SuggestEntry(
            body, self.design_owner_var, self.theme,
            source=lambda: self._design_owner_hints)
        self.design_owner_suggest.grid(row=r, column=0, sticky="ew", padx=2)
        self.design_contact_suggest = SuggestEntry(
            body, self.design_contact_var, self.theme,
            source=lambda: self._design_contact_hints)
        self.design_contact_suggest.grid(row=r, column=1, sticky="ew", padx=2)
        r += 1

        # 金额 + 比例
        self._label(body, "项目金额（元）*", r, 0)
        self._label(body, "奖金计算比例（%）*", r, 1)
        r += 1
        self._entry(body, self.amount_var, r, 0)
        self._entry(body, self.rate_var, r, 1)
        r += 1

        # 业绩归属 + 业绩年度
        self._label(body, "业绩归属人", r, 0)
        self._label(body, "业绩年度", r, 1)
        r += 1
        self._belong_combo = self._combo(body, self.belong_var, values, r, 0)
        self._combo(body, self.year_var, self._year_options(), r, 1)
        r += 1

        # 单项承担业绩
        self._label(body, "单项承担业绩（元，留空则按年度累计扣减）", r, 0, span=2)
        r += 1
        self._entry(body, self.assess_target_var, r, 0, span=2)
        r += 1

        # 奖金实时预览
        preview = tk.Frame(body, bg=c["primary_soft"])
        preview.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(12, 4), padx=2)
        top = tk.Frame(preview, bg=c["primary_soft"])
        top.pack(fill="x", padx=16, pady=(10, 0))
        tk.Label(top, text="预计项目奖金", bg=c["primary_soft"], fg=c["primary"],
                 font=(self.theme.family, 9)).pack(side="left")
        self.bonus_lbl = tk.Label(top, text="¥ 0.00", bg=c["primary_soft"],
                                  fg=c["primary"], font=(self.theme.family, 18, "bold"))
        self.bonus_lbl.pack(side="left", padx=10)
        self.formula_lbl = tk.Label(preview, text="", bg=c["primary_soft"],
                                    fg=c["text_muted"], font=(self.theme.family, 8),
                                    anchor="w", justify="left", wraplength=610)
        self.formula_lbl.pack(fill="x", padx=16, pady=(2, 10))
        r += 1

        # 日期（可直接键入，也可点右侧日历按钮选取）
        self._label(body, "开始日期", r, 0)
        self._label(body, "截止日期", r, 1)
        r += 1
        self.start_field = DateField(body, self.start_var, self.theme)
        self.start_field.grid(row=r, column=0, sticky="ew", padx=2)
        self.due_field = DateField(body, self.due_var, self.theme)
        self.due_field.grid(row=r, column=1, sticky="ew", padx=2)
        r += 1

        # 回款 + 进度
        self._label(body, "已回款金额（元）", r, 0)
        self._label(body, "完成进度（0-100）", r, 1)
        r += 1
        self._entry(body, self.received_var, r, 0)
        self._entry(body, self.progress_var, r, 1)
        r += 1

        # 备注
        self._label(body, "备注", r, 0, span=2)
        r += 1
        self.remark = styled_text(body, self.theme, height=2)
        self.remark.grid(row=r, column=0, columnspan=2, sticky="nsew", padx=2)
        if p.get("remark"):
            self.remark.insert("1.0", p["remark"])
        body.grid_rowconfigure(r, weight=1)
        r += 1

        # 变更原因：编辑时填写，随字段级变更记录一起保存
        self._label(body, "本次变更原因（选填，例如：客户追加预算 / 更换项目经理）", r, 0, span=2)
        r += 1
        self.change_note = self._entry(body, self.change_note_var, r, 0, span=2)

        for var in (self.amount_var, self.rate_var, self.assess_target_var,
                    self.year_var, self.belong_var):
            var.trace_add("write", lambda *_: self._update_bonus())
        self._update_bonus()
        self.after(120, lambda: self.name_entry.focus_set())

    def _year_options(self) -> list[str]:
        this = DB.current_year()
        years = {this + 1, this, this - 1, this - 2, this - 3, this - 4}
        if self.project and self.project.get("assess_year"):
            years.add(int(self.project["assess_year"]))
        if getattr(self.page, "year", None):
            years.add(int(self.page.year))
        return [str(y) for y in sorted(years, reverse=True)]

    def _suggest_values(self, field: str, column: str) -> list[str]:
        """下拉候选：本机输入历史 + 系统用户（负责人）+ 库里已用过的值。"""
        try:
            used = DB.distinct_project_text(column, self.page.app.uid, self.page.app.is_admin)
        except Exception:
            used = []
        seeds: list[str] = list(history_list(field))
        if field == "owner":
            # 负责人通常就是系统里的使用者，直接把用户名字放进候选
            try:
                for user in DB.list_users():
                    name = (user.get("display_name") or "").strip() or str(
                        user.get("username") or "").strip()
                    if name:
                        seeds.append(name)
            except Exception:
                pass
        merged: list[str] = []
        for item in seeds + list(used):
            text = str(item).strip()
            if text and text not in merged:
                merged.append(text)
        return merged

    # -- 表单构件 ---------------------------------------------------
    def _label(self, parent, text: str, row: int, col: int, span: int = 1):
        c = self.c
        tk.Label(parent, text=text, bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9, "bold"), anchor="w"
                 ).grid(row=row, column=col, columnspan=span, sticky="w",
                        pady=(6, 3), padx=(2, 0))

    def _entry(self, parent, var, row: int, col: int, span: int = 1):
        c = self.c
        e = tk.Entry(
            parent, textvariable=var, bg=c["surface_alt"], fg=c["text"],
            insertbackground=c["text"], relief="flat", bd=0, highlightthickness=1,
            highlightbackground=c["border"], highlightcolor=c["primary"],
            font=(self.theme.family, 10),
        )
        e.grid(row=row, column=col, columnspan=span, sticky="ew", padx=2, ipady=5)
        return e

    def _combo(self, parent, var, values, row: int, col: int):
        cb = ttk.Combobox(parent, textvariable=var, values=list(values),
                          state="readonly", font=(self.theme.family, 10))
        cb.grid(row=row, column=col, sticky="ew", padx=2, ipady=4)
        return cb
    # ------------------------------------------------------------ 计算
    def _num(self, var: tk.StringVar) -> float:
        try:
            return float(var.get().replace(",", "").replace("%", "").strip() or 0)
        except ValueError:
            return 0.0

    def _update_bonus(self):
        c = self.c
        amount = self._num(self.amount_var)
        rate = self._num(self.rate_var)
        single_text = self.assess_target_var.get().strip()
        try:
            single = float(single_text.replace(",", "")) if single_text else None
        except ValueError:
            single = None
        uid = self._user_map.get(self.belong_var.get())
        try:
            year = int(self.year_var.get())
        except ValueError:
            year = DB.current_year()

        if single is not None:
            base, bonus = calc_bonus_on_excess(amount, single, rate)
            formula = (f"单项考核：{money(amount)} − 承担业绩 {money(single)} "
                       f"= 计奖 {money(base)} × {rate:g}% = {money(bonus)}")
            color = c["primary"]
        else:
            exclude = (self.project or {}).get("id")
            before = DB.ytd_amount(uid, year, exclude_pid=exclude) if uid else 0.0
            target = DB.get_target(uid, year) if uid else 0.0
            after = before + amount
            base = max(0.0, after - target) - max(0.0, before - target)
            base = round(base, 2)
            bonus = round(base * rate / 100.0, 2)
            if target <= 0:
                formula = (f"未设置 {year} 年度承担业绩，当前按全额计提："
                           f"{money(amount)} × {rate:g}% = {money(bonus)}")
                color = c["warning"]
            elif after <= target:
                formula = (f"年度累计 {money(before)} → {money(after)}，承担业绩 "
                           f"{money(target)}，还差 {money(target - after)}，本笔暂不计奖")
                color = c["text_muted"]
            else:
                formula = (f"年度累计 {money(before)} → {money(after)}，超出承担业绩 "
                           f"{money(max(0.0, after - target))}，其中本笔计奖基数 "
                           f"{money(base)} × {rate:g}% = {money(bonus)}")
                color = c["primary"]

        self.bonus_lbl.configure(text=f"¥ {money(bonus)}", fg=color)
        self.formula_lbl.configure(text=formula)

    # ------------------------------------------------------------ 保存
    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            alert(self, "请填写项目名称", "校验失败", self.theme, "error")
            return
        try:
            amount = float(self.amount_var.get().replace(",", "").strip() or 0)
        except ValueError:
            alert(self, "项目金额必须是数字", "校验失败", self.theme, "error")
            return
        try:
            rate = float(self.rate_var.get().replace("%", "").strip() or 0)
        except ValueError:
            alert(self, "奖金比例必须是数字", "校验失败", self.theme, "error")
            return
        if amount < 0:
            alert(self, "项目金额不能为负数", "校验失败", self.theme, "error")
            return
        if not (0 <= rate <= 100):
            alert(self, "奖金比例应在 0 ~ 100 之间", "校验失败", self.theme, "error")
            return
        try:
            received = float(self.received_var.get().replace(",", "").strip() or 0)
        except ValueError:
            alert(self, "已回款金额必须是数字", "校验失败", self.theme, "error")
            return
        try:
            progress = int(float(self.progress_var.get().strip() or 0))
        except ValueError:
            progress = 0
        progress = max(0, min(100, progress))
        start, due = self.start_var.get().strip(), self.due_var.get().strip()
        if not valid_date(start) or not valid_date(due):
            alert(self, "日期格式应为 YYYY-MM-DD，例如 2026-11-17。\n"
                        "也可以点日期框右侧的日历按钮，用鼠标直接选。",
                  "校验失败", self.theme, "error")
            return
        if start and due and due < start:
            alert(self, "截止日期不能早于开始日期", "校验失败", self.theme, "error")
            return
        remark = self.remark.get("1.0", "end").strip()
        seq = self.seq_var.get().strip() or DB.next_seq_no()

        # 商务 / 设计负责人及联系方式：均为选填，联系方式做基本格式校验
        business_owner = self.business_owner_var.get().strip()
        business_contact = self.business_contact_var.get().strip()
        design_owner = self.design_owner_var.get().strip()
        design_contact = self.design_contact_var.get().strip()
        if not valid_contact(business_contact):
            alert(self, "商务负责人联系方式格式不正确或过长（最多 60 字）。\n"
                        "可填手机号、座机、邮箱或微信号。",
                  "校验失败", self.theme, "error")
            return
        if not valid_contact(design_contact):
            alert(self, "设计负责人联系方式格式不正确或过长（最多 60 字）。\n"
                        "可填手机号、座机、邮箱或微信号。",
                  "校验失败", self.theme, "error")
            return

        single_text = self.assess_target_var.get().strip()
        assess_target = None
        if single_text:
            try:
                assess_target = float(single_text.replace(",", ""))
            except ValueError:
                alert(self, "单项承担业绩必须是数字，留空表示按年度累计扣减", "校验失败",
                      self.theme, "error")
                return
            if assess_target < 0:
                alert(self, "单项承担业绩不能为负数", "校验失败", self.theme, "error")
                return
        try:
            assess_year = int(self.year_var.get())
        except ValueError:
            assess_year = DB.current_year()
        owner_uid = self._user_map.get(self.belong_var.get()) or self.page.app.uid

        payload = dict(
            seq_no=seq, name=name, client=self.client_var.get().strip(),
            amount=amount, bonus_rate=rate, status=self.status_var.get(),
            owner_name=self.owner_var.get().strip(), start_date=start, due_date=due,
            received_amount=received, progress=progress, remark=remark,
            owner_user_id=owner_uid, assess_year=assess_year,
            assess_target=assess_target,
            business_owner=business_owner, business_contact=business_contact,
            design_owner=design_owner, design_contact=design_contact,
        )
        try:
            if self.is_edit:
                DB.update_project(
                    self.project["id"], **payload,
                    change_note=self.change_note_var.get().strip(),
                    changed_by=self.page.app.uid,
                    username=self.page.app.username,
                )
                DB.log(self.page.app.username, "修改项目", name)
                self.result = True
            else:
                DB.create_project(created_by=self.page.app.uid, **payload)
                DB.log(self.page.app.username, "新增项目", f"{seq} {name}")
                self.result = True
        except DatabaseError as exc:
            alert(self, str(exc), "保存失败", self.theme, "error")
            return
        # 客户名称、负责人及联系方式记进历史，下次新建时可直接下拉选择
        remember_inputs({
            "client": payload["client"], "owner": payload["owner_name"],
            "business_owner": business_owner, "business_contact": business_contact,
            "design_owner": design_owner, "design_contact": design_contact,
        })
        self.destroy()


class ChangeHistoryDialog(BaseDialog):
    """查看单个项目的字段级变更历史。"""

    # 快捷筛选：金额/比例/业绩相关、负责人相关
    _MONEY_FIELDS = {"amount", "bonus_rate", "bonus_base", "bonus_amount",
                     "received_amount", "assess_target", "assess_year", "owner_user_id"}
    _OWNER_FIELDS = {"owner_name", "business_owner", "business_contact",
                     "design_owner", "design_contact"}

    def __init__(self, parent, page: "ProjectsPage", project: dict):
        self.page = page
        self.theme = page.theme
        self.c = self.theme.c
        self.project = project
        super().__init__(parent, f"变更记录 · {project.get('seq_no') or ''}",
                         width=960, height=580, theme=self.theme)
        self.changes = DB.project_changes(int(project["id"]))
        self._build()
        self.add_footer_buttons("关闭", "", on_ok=self.ok)

    def _build(self):
        c = self.c
        body = tk.Frame(self.body, bg=c["surface"])
        body.pack(fill="both", expand=True, padx=18, pady=(14, 4))

        head = tk.Frame(body, bg=c["surface"])
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head, text=self.project.get("name") or "（未命名项目）",
                 bg=c["surface"], fg=c["text"],
                 font=(self.theme.family, 12, "bold"), anchor="w").pack(side="left")
        count = len(self.changes)
        tk.Label(head, text=f"共 {count} 条变更", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="right")

        bar = tk.Frame(body, bg=c["surface"])
        bar.pack(fill="x", pady=(0, 8))
        tk.Label(bar, text="筛选", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(0, 6))
        self.filter_var = tk.StringVar(value="全部变更")
        cb = ttk.Combobox(
            bar, textvariable=self.filter_var, state="readonly", width=18,
            values=["全部变更", "金额与业绩", "负责人", "状态与备注"],
            font=(self.theme.family, 9))
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self._fill())

        cols = ("when", "who", "action", "field", "old", "new", "note")
        self.tree = ttk.Treeview(body, columns=cols, show="headings", height=16)
        heads = {
            "when": ("变更时间", 118), "who": ("操作人", 62), "action": ("操作", 46),
            "field": ("变更项", 86), "old": ("原值", 130), "new": ("新值", 130),
            "note": ("变更原因", 148),
        }
        for key, (text, width) in heads.items():
            self.tree.heading(key, text=text, anchor="w")
            self.tree.column(key, width=width, minwidth=50,
                             anchor="w", stretch=(key == "note"))
        for tag, color in (("create", c["success"]), ("delete", c["danger"])):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.tag_configure("odd", background=c["row_alt"])

        vsb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(body, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        self._fill()

    def _visible(self) -> list[dict]:
        f = self.filter_var.get()
        if f == "金额与业绩":
            keys = self._MONEY_FIELDS
        elif f == "负责人":
            keys = self._OWNER_FIELDS
        elif f == "状态与备注":
            keys = {"status", "remark", "start_date", "due_date", "progress", "seq_no", "name"}
        else:
            return self.changes
        return [x for x in self.changes if x.get("field") in keys]

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self._visible()):
            tag = "create" if r["action"] == "创建" else "delete" if r["action"] == "删除" \
                else "odd" if i % 2 else ""
            self.tree.insert("", "end", tags=(tag,) if tag else (),
                             values=(
                                 (r.get("changed_at") or "")[5:],  # 省去年份，列宽更紧凑
                                 r.get("username") or "—",
                                 r.get("action") or "修改",
                                 r.get("field_label") or r.get("field") or "",
                                 r.get("old_value") or "",
                                 r.get("new_value") or "",
                                 r.get("note") or "",
                             ))


class ProjectsPage(BasePage):
    title = "项目管理"
    subtitle = "维护项目台账，自动计算项目奖金"

    def build(self):
        c = self.c
        self.keyword_var = tk.StringVar()
        self.status_var = tk.StringVar(value="全部")
        self.sort_key = "created_at"
        self.sort_desc = True
        self._rows: list[dict] = []
        # 年度筛选：None 表示全部年度；选择结果跨主题重建保留
        self.year = self.page_state().get("year")
        self.year_var = tk.StringVar(value=self._year_text())

        # ---------- 工具栏 ----------
        bar = tk.Frame(self.content, bg=c["surface"], highlightbackground=c["border"],
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(bar, bg=c["surface"])
        inner.pack(fill="x", padx=14, pady=12)

        search_box = tk.Frame(inner, bg=c["surface_alt"], highlightbackground=c["border"],
                              highlightthickness=1)
        search_box.pack(side="left")
        tk.Label(search_box, text="⌕", bg=c["surface_alt"], fg=c["text_muted"],
                 font=(self.theme.family, 11)).pack(side="left", padx=(8, 0))
        self.search = tk.Entry(
            search_box, textvariable=self.keyword_var, bg=c["surface_alt"], fg=c["text"],
            insertbackground=c["text"], relief="flat", bd=0, width=26,
            font=(self.theme.family, 10),
        )
        self.search.pack(side="left", ipady=6, padx=(4, 10))
        self.search.bind("<Return>", lambda e: self.reload())
        self.keyword_var.trace_add("write", lambda *_: self._debounced_reload())

        tk.Label(inner, text="状态", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(14, 6))
        cb = ttk.Combobox(inner, textvariable=self.status_var,
                          values=["全部"] + PROJECT_STATUS, state="readonly",
                          width=9, font=(self.theme.family, 9))
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.reload())

        tk.Label(inner, text="年度", bg=c["surface"], fg=c["text_muted"],
                 font=(self.theme.family, 9)).pack(side="left", padx=(14, 6))
        years = DB.available_years()
        if self.year and self.year not in years:
            years = sorted(set(list(years) + [self.year]), reverse=True)
        self._year_cb = ttk.Combobox(
            inner, textvariable=self.year_var, state="readonly", width=9,
            values=[f"{y} 年" for y in years] + ["全部年度"],
            font=(self.theme.family, 9),
        )
        self._year_cb.pack(side="left")
        self._year_cb.bind("<<ComboboxSelected>>", self._on_year_change)

        PillButton(inner, "新建项目", self.new_project, kind="primary",
                   theme=self.theme, icon="+").pack(side="right")
        PillButton(inner, "变更记录", self.show_changes, kind="ghost", theme=self.theme,
                   icon="◷", font_size=9, bold=False).pack(side="right", padx=(0, 8))
        PillButton(inner, "导出", self.export, kind="ghost", theme=self.theme,
                   icon="↓", font_size=9, bold=False).pack(side="right", padx=(0, 8))
        PillButton(inner, "删除", self.delete_selected, kind="danger", theme=self.theme,
                   icon="✕", font_size=9, bold=False).pack(side="right", padx=(0, 8))

        # ---------- 汇总 ----------
        self.summary = tk.Frame(self.content, bg=c["bg"])
        self.summary.pack(fill="x", pady=(0, 10))
        self._summary_labels = {}
        self._summary_caps = {}
        for key, label in [("count", "项目数"), ("amount", "合计金额"),
                           ("achieved", "年度业绩"), ("target", "承担业绩"),
                           ("bonus", "合计奖金"), ("received", "已回款")]:
            box = tk.Frame(self.summary, bg=c["bg"])
            box.pack(side="left", padx=(0, 20))
            cap = tk.Label(box, text=label, bg=c["bg"], fg=c["text_muted"],
                           font=(self.theme.family, 8))
            cap.pack(side="left")
            lbl = tk.Label(box, text="0", bg=c["bg"], fg=c["text"],
                           font=(self.theme.family, 11, "bold"))
            lbl.pack(side="left", padx=(6, 0))
            self._summary_caps[key] = cap
            self._summary_labels[key] = lbl

        self._scope_lbl = tk.Label(self.summary, text="", bg=c["bg"],
                                   fg=c["text_muted"], font=(self.theme.family, 8))
        self._scope_lbl.pack(side="right", pady=(4, 0))

        # ---------- 表格 ----------
        table_card = tk.Frame(self.content, bg=c["surface"],
                              highlightbackground=c["border"], highlightthickness=1)
        table_card.pack(fill="both", expand=True)

        cols = ("seq", "name", "client", "amount", "rate", "base", "bonus", "status",
                "year", "owner", "business_owner", "business_contact",
                "design_owner", "design_contact", "due", "progress", "remark")
        holder = tk.Frame(table_card, bg=c["surface"])
        holder.pack(fill="both", expand=True)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(holder, columns=cols, show="headings",
                                 selectmode="extended")
        heads = [
            ("seq", "序号", 144, "w", False),
            ("name", "项目名称", 196, "w", True),
            ("client", "客户", 112, "w", False),
            ("amount", "项目金额(元)", 120, "e", False),
            ("rate", "比例", 66, "center", False),
            ("base", "计奖基数(元)", 118, "e", False),
            ("bonus", "项目奖金(元)", 118, "e", False),
            ("status", "状态", 80, "center", False),
            ("year", "年度", 62, "center", False),
            ("owner", "项目负责人", 96, "center", False),
            ("business_owner", "商务负责人", 96, "center", False),
            ("business_contact", "商务联系方式", 130, "w", False),
            ("design_owner", "设计负责人", 96, "center", False),
            ("design_contact", "设计联系方式", 130, "w", False),
            ("due", "截止日期", 102, "center", False),
            ("progress", "进度", 58, "center", False),
            ("remark", "备注", 140, "w", True),
        ]
        for col, text, width, anchor, stretch in heads:
            self.tree.heading(col, text=text, anchor=anchor,
                              command=lambda c=col: self._sort_by(c))
            self.tree.column(col, width=width, anchor=anchor, stretch=stretch,
                             minwidth=50)
        self.tree.tag_configure("odd", background=c["row_alt"])
        self.tree.tag_configure("overdue", foreground=c["danger"])
        self.tree.tag_configure("cancelled", foreground=c["text_muted"])

        vsb = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(holder, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=(1, 0))
        vsb.grid(row=0, column=1, sticky="ns", pady=(1, 0))
        hsb.grid(row=1, column=0, sticky="ew", padx=(1, 0))

        self.tree.bind("<Double-1>", lambda e: self.edit_selected())
        self.tree.bind("<Delete>", lambda e: self.delete_selected())
        self.tree.bind("<Return>", lambda e: self.edit_selected())
        self.tree.bind("<Button-3>", self._context_menu)

        self._menu = tk.Menu(self, tearoff=0, bg=c["surface"], fg=c["text"],
                             activebackground=c["primary"], activeforeground="#FFFFFF",
                             bd=0, font=(self.theme.family, 9))
        self._menu.add_command(label="编辑项目", command=self.edit_selected)
        self._menu.add_command(label="变更记录", command=self.show_changes)
        self._menu.add_command(label="标记为已完成", command=lambda: self._set_status("已完成"))
        self._menu.add_separator()
        self._menu.add_command(label="删除项目", command=self.delete_selected)

        self.reload()

    # ------------------------------------------------------------ 数据
    def _year_text(self) -> str:
        return f"{self.year} 年" if self.year else "全部年度"

    def _on_year_change(self, _event=None) -> None:
        txt = self.year_var.get()
        self.year = None if txt.startswith("全部") else int(txt.split()[0])
        self.page_state()["year"] = self.year
        self.reload()

    def _debounced_reload(self):
        if getattr(self, "_job", None):
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
        self._job = self.after(280, self.reload)

    def reload(self):
        self._job = None
        try:
            self._rows = DB.list_projects(
                self.app.uid, self.app.is_admin,
                keyword=self.keyword_var.get(),
                status=self.status_var.get(),
                sort_key=self.sort_key, desc=self.sort_desc,
                year=self.year,
            )
        except DatabaseError as exc:
            alert(self, str(exc), "读取失败", self.theme, "error")
            return
        self._fill_tree()
        self._update_summary()

    def _fill_tree(self):
        c = self.c
        self.tree.delete(*self.tree.get_children())
        today = today_str()
        for i, r in enumerate(self._rows):
            tags = ["odd"] if i % 2 else []
            if r["status"] == "已取消":
                tags = ["cancelled"]
            elif r.get("due_date") and r["due_date"] < today and r["status"] not in (
                    "已完成", "已取消"):
                tags = ["overdue"]
            self.tree.insert("", "end", iid=str(r["id"]), tags=tuple(tags), values=(
                r["seq_no"], r["name"], r.get("client") or "—",
                f"{r['amount']:,.2f}", f"{r['bonus_rate']:g}%",
                f"{float(r.get('bonus_base') or 0):,.2f}",
                f"{r['bonus_amount']:,.2f}", r["status"],
                str(r.get("assess_year") or "—"),
                r.get("owner_name") or "—",
                r.get("business_owner") or "—", r.get("business_contact") or "—",
                r.get("design_owner") or "—", r.get("design_contact") or "—",
                r.get("due_date") or "—",
                f"{r['progress']}%",
                (r.get("remark") or "").replace("\n", " ")[:26],
            ))
        if not self._rows:
            empty = (f"{self.year} 年度没有符合条件的项目，可在上方切换年度"
                     if self.year else "没有符合条件的项目")
            self.tree.insert("", "end", values=(
                "—", empty, "", "", "", "", "", "", "", "", "", "",
                "", "", "", "", ""))

    def _update_summary(self):
        total_amount = sum(r["amount"] for r in self._rows)
        total_bonus = sum(r["bonus_amount"] for r in self._rows)
        total_received = sum(r["received_amount"] for r in self._rows)
        try:
            stats = DB.stats(self.app.uid, self.app.is_admin, year=self.year)
        except DatabaseError:
            stats = {"year": DB.current_year(), "year_target": 0, "year_achieved": 0}
        # 业绩口径始终是某个具体年度：选了年度按该年度，选「全部年度」时按当前年度
        yscope = stats.get("year") or dt.date.today().year
        self._summary_caps["achieved"].configure(text=f"{yscope} 年度业绩")
        self._summary_caps["target"].configure(text=f"{yscope} 承担业绩")
        self._scope_lbl.configure(
            text=(f"列表与合计：{self.year} 年度（按业绩年度归集）"
                  if self.year else "列表与合计：全部年度"))
        self._summary_labels["count"].configure(text=f"{len(self._rows)}")
        self._summary_labels["amount"].configure(text=f"¥ {money(total_amount)}")
        self._summary_labels["bonus"].configure(text=f"¥ {money(total_bonus)}")
        self._summary_labels["received"].configure(text=f"¥ {money(total_received)}")
        self._summary_labels["achieved"].configure(
            text=f"¥ {money(stats.get('year_achieved', 0))}",
            fg=self.c["text"])
        target = stats.get("year_target", 0)
        self._summary_labels["target"].configure(
            text=f"¥ {money(target)}" if target else "未设置",
            fg=self.c["text"] if target else self.c["warning"])

    def _sort_by(self, col: str):
        if self.sort_key == col:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_key, self.sort_desc = col, True
        self.reload()

    # ------------------------------------------------------------ 操作
    def _selected_ids(self) -> list[int]:
        return [int(i) for i in self.tree.selection() if str(i).isdigit()]

    def new_project(self):
        dlg = ProjectDialog(self.winfo_toplevel(), self)
        if dlg.show():
            toast(self.winfo_toplevel(), "项目已创建", "success", self.theme)
            self.reload()
            self.app.notify_data_changed()

    def edit_selected(self):
        ids = self._selected_ids()
        if not ids:
            toast(self.winfo_toplevel(), "请先选择要编辑的项目", "warning", self.theme)
            return
        proj = DB.get_project(ids[0])
        if not proj:
            return
        if not self._can_edit(proj):
            return
        dlg = ProjectDialog(self.winfo_toplevel(), self, proj)
        if dlg.show():
            toast(self.winfo_toplevel(), "已保存修改", "success", self.theme)
            self.reload()
            self.app.notify_data_changed()

    def show_changes(self):
        """查看选中项目的字段级变更历史。"""
        ids = self._selected_ids()
        if not ids:
            toast(self.winfo_toplevel(), "请先选择要查看变更记录的项目", "warning",
                  self.theme)
            return
        proj = DB.get_project(ids[0])
        if not proj:
            return
        ChangeHistoryDialog(self.winfo_toplevel(), self, proj).show()

    def _can_edit(self, proj: dict) -> bool:
        if self.app.is_admin or proj.get("created_by") == self.app.uid:
            return True
        alert(self.winfo_toplevel(), "只能操作自己创建的项目", "权限不足",
              self.theme, "error")
        return False

    def delete_selected(self):
        ids = self._selected_ids()
        if not ids:
            toast(self.winfo_toplevel(), "请先选择要删除的项目", "warning", self.theme)
            return
        for pid in ids:
            proj = DB.get_project(pid)
            if proj and not self._can_edit(proj):
                return
        names = [r["name"] for r in self._rows if r["id"] in ids]
        msg = f"确定删除项目「{names[0]}」吗？" if len(ids) == 1 else \
            f"确定删除选中的 {len(ids)} 个项目吗？"
        if not confirm(self.winfo_toplevel(), "删除确认", msg + "\n删除后不可恢复。",
                       self.theme, "删除", danger=True):
            return
        try:
            for pid in ids:
                DB.delete_project(pid, username=self.app.username, uid=self.app.uid)
        except DatabaseError as exc:
            alert(self, str(exc), "删除失败", self.theme, "error")
            return
        DB.log(self.app.username, "删除项目", ", ".join(names))
        toast(self.winfo_toplevel(), f"已删除 {len(ids)} 个项目", "success", self.theme)
        self.reload()
        self.app.notify_data_changed()

    def _set_status(self, status: str):
        ids = self._selected_ids()
        if not ids:
            return
        ok = 0
        for pid in ids:
            proj = DB.get_project(pid)
            if proj and self._can_edit(proj):
                fields = {"status": status}
                if status == "已完成":
                    fields["progress"] = 100
                DB.update_project(pid, **fields,
                                  change_note=f"快捷标记为{status}",
                                  changed_by=self.app.uid,
                                  username=self.app.username)
                ok += 1
        toast(self.winfo_toplevel(), f"已将 {ok} 个项目标记为{status}", "success",
              self.theme)
        self.reload()
        self.app.notify_data_changed()

    def _context_menu(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            if row not in self.tree.selection():
                self.tree.selection_set(row)
            try:
                self._menu.tk_popup(event.x_root, event.y_root)
            finally:
                self._menu.grab_release()

    # ------------------------------------------------------------ 导出
    def export(self):
        if not self._rows:
            toast(self.winfo_toplevel(), "当前没有可导出的数据", "warning", self.theme)
            return
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="导出项目台账",
            defaultextension=".csv",
            initialfile=f"项目台账_{self._year_text().replace(' ', '')}_"
                        f"{dt.date.today():%Y%m%d}.csv",
            filetypes=[("Excel CSV 文件", "*.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return
        headers = ["序号", "项目名称", "客户", "项目金额(元)", "奖金比例(%)",
                   "计奖基数(元)", "项目奖金(元)", "业绩年度", "状态", "项目负责人",
                   "商务负责人", "商务联系方式", "设计负责人", "设计联系方式",
                   "开始日期", "截止日期", "已回款(元)", "进度(%)", "备注",
                   "创建人", "创建时间"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(headers)
                for r in self._rows:
                    w.writerow([
                        r["seq_no"], r["name"], r.get("client") or "",
                        f"{r['amount']:.2f}", f"{r['bonus_rate']:g}",
                        f"{float(r.get('bonus_base') or 0):.2f}",
                        f"{r['bonus_amount']:.2f}", r.get("assess_year") or "",
                        r["status"],
                        r.get("owner_name") or "",
                        r.get("business_owner") or "", r.get("business_contact") or "",
                        r.get("design_owner") or "", r.get("design_contact") or "",
                        r.get("start_date") or "", r.get("due_date") or "",
                        f"{r['received_amount']:.2f}",
                        r["progress"], (r.get("remark") or "").replace("\n", " "),
                        r.get("creator") or "", r.get("created_at") or "",
                    ])
                w.writerow([])
                w.writerow([f"合计（{self._year_text()}）", f"{len(self._rows)} 个项目", "",
                            f"{sum(r['amount'] for r in self._rows):.2f}", "",
                            f"{sum(float(r.get('bonus_base') or 0) for r in self._rows):.2f}",
                            f"{sum(r['bonus_amount'] for r in self._rows):.2f}"])
        except OSError as exc:
            alert(self, f"导出失败：{exc}", "错误", self.theme, "error")
            return
        DB.log(self.app.username, "导出项目台账", f"{len(self._rows)} 条 -> {path}")
        toast(self.winfo_toplevel(), "导出成功", "success", self.theme)
        try:
            os.startfile(os.path.dirname(path))  # type: ignore[attr-defined]
        except Exception:
            pass
