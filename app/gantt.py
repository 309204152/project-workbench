"""甘特图引擎：任务模型、内置模版、布局计算，以及图片 / PDF / Excel 导出。

与界面无关，纯数据 + 计算 + 导出，方便单独测试。
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

# ---------------------------------------------------------------- 常量

KIND_TASK = "task"
KIND_GROUP = "group"
KIND_MILESTONE = "milestone"
KIND_LABEL = {KIND_TASK: "任务", KIND_GROUP: "阶段", KIND_MILESTONE: "里程碑"}

SCALE_AUTO = "auto"
SCALE_DAY = "day"
SCALE_WEEK = "week"
SCALE_MONTH = "month"
SCALE_LABEL = {SCALE_AUTO: "自动", SCALE_DAY: "按天", SCALE_WEEK: "按周",
               SCALE_MONTH: "按月"}

# 左侧信息列：任务 | 负责人 | 开始 | 结束 | 工期
LEFT_NAME_W = 190
LEFT_OWNER_W = 72
LEFT_START_W = 68
LEFT_END_W = 68
LEFT_DAYS_W = 52
LEFT_OWNER_X = LEFT_NAME_W
LEFT_START_X = LEFT_OWNER_X + LEFT_OWNER_W
LEFT_END_X = LEFT_START_X + LEFT_START_W
LEFT_DAYS_X = LEFT_END_X + LEFT_END_W
LEFT_W = LEFT_DAYS_X + LEFT_DAYS_W


def fmt_date(day: dt.date, base_year: int | None = None) -> str:
    """列宽有限：与计划基准同年只显示 MM-DD，跨年用两位年份 27-01-02。"""
    if base_year and day.year != base_year:
        return f"{day:%y-%m-%d}"
    return f"{day:%m-%d}"

HEADER_H = 46          # 两段式表头总高
ROW_H = 30
PAD_BOTTOM = 12

# 打印用的浅色色板（导出图片 / PDF / Excel 都用它，保证白底可打印）
PRINT = {
    "bg": "#FFFFFF",
    "panel": "#FBFCFE",
    "head": "#F1F3F9",
    "head_text": "#4A5164",
    "border": "#DDE2EC",
    "grid": "#EEF1F7",
    "grid_strong": "#DCE2EE",
    "weekend": "#F7F9FD",
    "text": "#1B1F2A",
    "muted": "#7A8194",
    "primary": "#5B5BD6",
    "bar": "#C9C9F2",
    "bar_done": "#5B5BD6",
    "group": "#9AA1B4",
    "group_soft": "#E7EAF2",
    "milestone": "#E0A100",
    "today": "#DC2B33",
    "band": "#F4F6FB",
}


# ---------------------------------------------------------------- 模型

@dataclass
class Task:
    """一行甘特任务。"""

    name: str
    start: dt.date
    end: dt.date
    owner: str = ""
    progress: int = 0
    kind: str = KIND_TASK

    @property
    def days(self) -> int:
        return max(1, (self.end - self.start).days + 1)

    @property
    def is_group(self) -> bool:
        return self.kind == KIND_GROUP

    @property
    def is_milestone(self) -> bool:
        return self.kind == KIND_MILESTONE

    def done_date(self) -> dt.date:
        """按进度推算完成到哪一天（用于双色条的切换点）。"""
        if self.progress <= 0:
            return self.start
        if self.progress >= 100:
            return self.end
        span = max(0, self.days - 1)
        return self.start + dt.timedelta(days=int(round(span * self.progress / 100)))


def auto_progress(start: dt.date, end: dt.date, today: dt.date | None = None) -> int:
    """按今天的日期推算进度：已过期=100，未开始=0，进行中按天数比例。"""
    today = today or dt.date.today()
    if end < today:
        return 100
    if start > today:
        return 0
    span = max(1, (end - start).days + 1)
    return max(0, min(100, int((today - start).days + 1) * 100 // span))


# ---------------------------------------------------------------- 内置模版

@dataclass
class Template:
    key: str
    name: str
    desc: str
    phases: list[tuple[str, list[tuple]]] = field(default_factory=list)


# 行格式：(任务名, 相对起始日的偏移, 持续天数, 负责人) 或
#         (任务名, 偏移, 持续天数, 负责人, KIND_MILESTONE)
TEMPLATES: list[Template] = [
    Template(
        key="purchase",
        name="采购类 · 招标采购",
        desc="需求立项 → 招标准备 → 开标评标 → 合同履约",
        phases=[
            ("阶段一 · 需求与立项", [
                ("需求确认", 0, 5, "需求部门"),
                ("预算审批", 5, 3, "财务部"),
                ("采购方式确认", 8, 2, "采购部"),
            ]),
            ("阶段二 · 招标准备", [
                ("编制招标文件", 10, 6, "采购部"),
                ("招标文件审核", 16, 2, "法务部"),
                ("发布招标公告", 18, 1, "采购部", KIND_MILESTONE),
                ("投标答疑", 19, 5, "采购部"),
            ]),
            ("阶段三 · 开标与定标", [
                ("开标", 24, 1, "评标组", KIND_MILESTONE),
                ("评标与谈判", 25, 4, "评标组"),
                ("定标审批", 29, 3, "管理层"),
            ]),
            ("阶段四 · 合同与履约", [
                ("合同签订", 32, 3, "采购部"),
                ("生产与备货", 35, 20, "供应商"),
                ("到货验收", 55, 3, "仓储部"),
                ("入库与付款", 58, 5, "财务部"),
            ]),
        ],
    ),
    Template(
        key="engineering",
        name="工程类 · 施工建设",
        desc="前期设计 → 招标采购 → 土建安装 → 竣工验收",
        phases=[
            ("阶段一 · 前期工作", [
                ("项目立项", 0, 5, "项目部"),
                ("可行性研究", 5, 10, "技术部"),
                ("方案设计", 15, 12, "设计院"),
                ("施工图设计", 27, 15, "设计院"),
                ("图审与报建", 42, 8, "项目部"),
            ]),
            ("阶段二 · 招标采购", [
                ("施工招标", 50, 15, "采购部"),
                ("合同签订", 65, 5, "项目部"),
            ]),
            ("阶段三 · 土建施工", [
                ("施工准备", 70, 7, "施工单位"),
                ("基础工程", 77, 25, "施工单位"),
                ("主体结构", 102, 40, "施工单位"),
            ]),
            ("阶段四 · 安装与收尾", [
                ("安装工程", 130, 30, "安装单位"),
                ("装饰装修", 150, 25, "施工单位"),
                ("系统调试", 175, 10, "技术部"),
                ("竣工验收", 185, 7, "项目部", KIND_MILESTONE),
                ("结算移交", 192, 8, "财务部"),
            ]),
        ],
    ),
    Template(
        key="integration",
        name="系统集成 · 交付实施",
        desc="售前调研 → 方案投标 → 到货部署 → 联调验收",
        phases=[
            ("阶段一 · 售前", [
                ("客户需求调研", 0, 7, "售前"),
                ("方案编制", 7, 8, "售前"),
                ("投标报价", 15, 4, "商务"),
                ("合同签订", 19, 5, "商务", KIND_MILESTONE),
            ]),
            ("阶段二 · 采购到货", [
                ("设备采购下单", 24, 3, "采购部"),
                ("厂商生产备货", 27, 25, "供应商"),
                ("到场开箱验收", 52, 3, "仓储部"),
            ]),
            ("阶段三 · 实施部署", [
                ("机房环境准备", 55, 8, "实施组"),
                ("设备上架安装", 63, 10, "实施组"),
                ("系统配置部署", 73, 12, "实施组"),
                ("数据迁移", 85, 8, "实施组"),
            ]),
            ("阶段四 · 测试验收", [
                ("联调测试", 93, 10, "测试组"),
                ("试运行", 103, 20, "运维组"),
                ("项目验收", 123, 5, "项目经理", KIND_MILESTONE),
                ("运维交接", 128, 7, "运维组"),
            ]),
        ],
    ),
    Template(
        key="software",
        name="研发类 · 软件开发",
        desc="需求调研 → 设计开发 → 测试上线 → 运维交接",
        phases=[
            ("阶段一 · 需求与设计", [
                ("需求调研", 0, 8, "产品"),
                ("原型设计", 8, 7, "产品"),
                ("UI 设计", 15, 8, "设计"),
                ("架构设计", 20, 6, "架构师"),
            ]),
            ("阶段二 · 开发", [
                ("接口开发", 26, 20, "后端"),
                ("前端开发", 26, 25, "前端"),
                ("代码评审", 51, 4, "技术负责人"),
            ]),
            ("阶段三 · 测试", [
                ("集成自测", 55, 6, "开发组"),
                ("系统测试", 61, 10, "测试组"),
                ("UAT 验收", 71, 8, "客户"),
            ]),
            ("阶段四 · 上线", [
                ("上线部署", 79, 2, "运维"),
                ("正式发布", 81, 1, "项目经理", KIND_MILESTONE),
                ("试运行观察", 82, 14, "运维"),
                ("运维交接", 96, 5, "运维"),
            ]),
        ],
    ),
    Template(
        key="marketing",
        name="市场类 · 活动推广",
        desc="目标设定 → 方案策划 → 物料准备 → 执行复盘",
        phases=[
            ("阶段一 · 策划", [
                ("目标与预算", 0, 3, "市场部"),
                ("方案策划", 3, 6, "市场部"),
                ("渠道对接", 9, 5, "市场部"),
            ]),
            ("阶段二 · 准备", [
                ("物料设计", 14, 8, "设计"),
                ("物料制作", 22, 7, "供应商"),
                ("预热宣传", 25, 10, "运营"),
            ]),
            ("阶段三 · 执行", [
                ("活动执行", 35, 5, "市场部"),
                ("现场支持", 35, 5, "执行组"),
                ("线索跟进", 40, 10, "销售部"),
            ]),
            ("阶段四 · 复盘", [
                ("数据统计", 50, 4, "运营"),
                ("效果复盘", 54, 3, "市场部", KIND_MILESTONE),
            ]),
        ],
    ),
    Template(
        key="blank",
        name="空白模板",
        desc="从零开始，自己添加任务",
        phases=[
            ("阶段一 · 任务分解", [
                ("任务一", 0, 5, ""),
                ("任务二", 5, 7, ""),
                ("任务三", 12, 5, ""),
            ]),
        ],
    ),
]

TEMPLATE_MAP = {t.key: t for t in TEMPLATES}


def template_names() -> list[str]:
    return [t.name for t in TEMPLATES]


def template_by_name(name: str) -> Template | None:
    for t in TEMPLATES:
        if t.name == name:
            return t
    return TEMPLATES[0]


def build_tasks(tpl: Template, base: dt.date, today: dt.date | None = None) -> list[Task]:
    """把模版展开成任务列表（阶段行自动取子任务的时间范围）。"""
    today = today or dt.date.today()
    tasks: list[Task] = []
    for phase_name, rows in tpl.phases:
        children: list[Task] = []
        for row in rows:
            name, offset, duration, owner = row[0], row[1], row[2], row[3]
            kind = row[4] if len(row) > 4 else KIND_TASK
            start = base + dt.timedelta(days=int(offset))
            end = start + dt.timedelta(days=max(1, int(duration)) - 1)
            children.append(Task(name=name, start=start, end=end, owner=owner,
                                 progress=auto_progress(start, end, today), kind=kind))
        if not children:
            continue
        g_start = min(c.start for c in children)
        g_end = max(c.end for c in children)
        total = sum(c.days for c in children) or 1
        g_prog = int(sum(c.days * c.progress for c in children) / total)
        tasks.append(Task(name=phase_name, start=g_start, end=g_end,
                          progress=g_prog, kind=KIND_GROUP))
        tasks.extend(children)
    return tasks


# ---------------------------------------------------------------- 布局

@dataclass
class Band:
    """表头色带 / 刻度。label 放不下时可退化为 short。"""

    x1: float
    x2: float
    label: str
    strong: bool = False
    short: str = ""


class GanttLayout:
    """把任务列表换算成可绘制的坐标（Tk 与 PIL 共用）。"""

    def __init__(self, tasks: Sequence[Task], width: int, scale: str = SCALE_AUTO,
                 top: float = 0.0, today: dt.date | None = None):
        self.tasks = list(tasks)
        self.width = max(420, int(width))
        self.top = top
        self.today = today or dt.date.today()
        self.scale = self.resolve_scale(scale)

        if self.tasks:
            first = min(t.start for t in self.tasks)
            last = max(t.end for t in self.tasks)
        else:
            first = last = self.today
        self.data_start, self.data_end = first, last
        # 左侧日期列只在跨年时显示年份，用数据起始年做基准
        self.base_year = first.year

        # 时间范围：两侧留白，并按刻度对齐到整周 / 整月
        pad = 2 if self.scale == SCALE_DAY else 0
        start = first - dt.timedelta(days=pad)
        end = last + dt.timedelta(days=pad)
        if self.scale == SCALE_WEEK:
            start -= dt.timedelta(days=start.weekday())
            end += dt.timedelta(days=6 - end.weekday())
        elif self.scale == SCALE_MONTH:
            start = start.replace(day=1)
            nxt = (end.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
            end = nxt - dt.timedelta(days=1)
        self.range_start, self.range_end = start, end

        self.total_days = max(1, (self.range_end - self.range_start).days + 1)
        self.left_w = LEFT_W
        self.chart_x0 = self.left_w
        self.chart_w = max(160, self.width - self.left_w)
        self.day_w = self.chart_w / self.total_days
        self.row_h = ROW_H
        self.header_h = HEADER_H

    # -- 基础换算 ---------------------------------------------------
    def resolve_scale(self, scale: str) -> str:
        if scale and scale != SCALE_AUTO:
            return scale
        days = 0
        if self.tasks:
            days = (max(t.end for t in self.tasks) - min(t.start for t in self.tasks)).days + 1
        if days <= 45:
            return SCALE_DAY
        if days <= 240:
            return SCALE_WEEK
        return SCALE_MONTH

    @property
    def height(self) -> float:
        return self.top + self.header_h + len(self.tasks) * self.row_h + PAD_BOTTOM

    @property
    def body_top(self) -> float:
        return self.top + self.header_h

    def x_of(self, day: dt.date) -> float:
        return self.chart_x0 + (day - self.range_start).days * self.day_w

    def row_top(self, index: int) -> float:
        return self.body_top + index * self.row_h

    def bar_rect(self, index: int) -> tuple[float, float, float, float]:
        t = self.tasks[index]
        x1 = self.x_of(t.start)
        x2 = self.x_of(t.end + dt.timedelta(days=1))
        if x2 - x1 < 4:
            x2 = x1 + 4
        y1 = self.row_top(index) + 8
        y2 = self.row_top(index) + self.row_h - 8
        return x1, y1, x2, y2

    # -- 表头 -------------------------------------------------------
    def bands(self) -> list[Band]:
        """上层色带：按自然月（按月刻度时按年份）。"""
        out: list[Band] = []
        day = self.range_start
        while day <= self.range_end:
            if self.scale == SCALE_MONTH:
                nxt = dt.date(day.year + 1, 1, 1)
                label, short = f"{day.year} 年", str(day.year)
            else:
                nxt = (day.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
                label = f"{day.year} 年 {day.month} 月"
                short = f"{day.month} 月"
            x1 = max(self.x_of(day), self.chart_x0)
            x2 = min(self.x_of(nxt), self.width)
            out.append(Band(x1, x2, label, strong=day.month == 1, short=short))
            day = nxt
        if self.scale == SCALE_MONTH:
            merged: list[Band] = []
            for b in out:
                if merged and merged[-1].label == b.label:
                    merged[-1].x2 = b.x2
                elif b.x2 - b.x1 > 0.5:
                    merged.append(b)
            out = merged
        return [b for b in out if b.x2 - b.x1 > 0.5]

    def ticks(self) -> list[Band]:
        """下层刻度：日号 / 周一日期 / 月份。"""
        out: list[Band] = []
        if self.scale == SCALE_DAY:
            step = self._day_label_step()
            day = self.range_start
            while day <= self.range_end:
                if day.day == 1 or (day - self.range_start).days % step == 0:
                    x = self.x_of(day)
                    out.append(Band(x, x + self.day_w, str(day.day),
                                    strong=day.day == 1 or day.weekday() == 0))
                day += dt.timedelta(days=1)
        elif self.scale == SCALE_WEEK:
            col = self.day_w * 7
            step = max(1, int(38 / max(col, 1) + 0.99))
            idx = 0
            day = self.range_start
            while day <= self.range_end:
                if idx % step == 0:
                    x = self.x_of(day)
                    # 标签落在对应那一周上，不跨列居中，避免日期读错
                    out.append(Band(x, x + col, f"{day.month}/{day.day}",
                                    strong=day.month == 1))
                day += dt.timedelta(days=7)
                idx += 1
        else:
            step = max(1, int(46 / max(self.day_w * 30, 1) + 0.99))
            idx = 0
            day = self.range_start.replace(day=1)
            while day <= self.range_end:
                if idx % step == 0:
                    x = self.x_of(day)
                    nxt = (day + dt.timedelta(days=32)).replace(day=1)
                    out.append(Band(x, self.x_of(min(nxt, self.range_end +
                                                     dt.timedelta(days=1))),
                                    f"{day.month} 月", strong=day.month == 1))
                day = (day + dt.timedelta(days=32)).replace(day=1)
                idx += 1
        return out

    def _day_label_step(self) -> int:
        """按列宽决定每隔几天标一个日号，避免文字叠在一起。"""
        need = 26
        if self.day_w >= need:
            return 1
        step = max(1, int(need / max(self.day_w, 1) + 0.99))
        for candidate in (2, 3, 5, 7, 10, 14):
            if step <= candidate:
                return candidate
        return 14

    def grid_lines(self) -> list[tuple[float, bool]]:
        """竖向网格线：(x, 是否加重)。"""
        out: list[tuple[float, bool]] = []
        if self.scale == SCALE_DAY:
            day = self.range_start
            while day <= self.range_end:
                out.append((self.x_of(day), day.weekday() == 0 or day.day == 1))
                day += dt.timedelta(days=1)
        elif self.scale == SCALE_WEEK:
            day = self.range_start
            while day <= self.range_end:
                out.append((self.x_of(day), day.month == 1 or day.day <= 7))
                day += dt.timedelta(days=7)
        else:
            day = self.range_start.replace(day=1)
            while day <= self.range_end:
                out.append((self.x_of(day), day.month == 1))
                day = (day + dt.timedelta(days=32)).replace(day=1)
        return out

    def weekend_spans(self) -> list[tuple[float, float]]:
        """周末底色块（按天 / 按周刻度才画，按月刻度意义不大）。"""
        if self.scale == SCALE_MONTH:
            return []
        out: list[tuple[float, float]] = []
        day = self.range_start
        while day <= self.range_end:
            if day.weekday() >= 5:
                # 连续周末合并
                end = day
                while end + dt.timedelta(days=1) <= self.range_end and \
                        (end + dt.timedelta(days=1)).weekday() >= 5:
                    end += dt.timedelta(days=1)
                out.append((self.x_of(day), self.x_of(end + dt.timedelta(days=1))))
                day = end + dt.timedelta(days=1)
            else:
                day += dt.timedelta(days=1)
        return out

    def today_x(self) -> float | None:
        if self.range_start <= self.today <= self.range_end:
            return self.x_of(self.today) + self.day_w / 2
        return None

    # -- 统计 -------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        real = [t for t in self.tasks if not t.is_group]
        span = (self.data_end - self.data_start).days + 1
        done = sum(1 for t in real if t.progress >= 100)
        total_w = sum(t.days for t in real) or 1
        overall = int(sum(t.days * t.progress for t in real) / total_w)
        return {"count": len(real), "phases": len(self.tasks) - len(real),
                "span": span, "done": done, "overall": overall}


# ---------------------------------------------------------------- 导出：图片

_FONT_CACHE: dict[tuple[int, bool], Any] = {}


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    key = (max(6, int(size)), bold)
    if key not in _FONT_CACHE:
        name = "msyhbd.ttc" if bold else "msyh.ttc"
        try:
            _FONT_CACHE[key] = ImageFont.truetype(f"C:/Windows/Fonts/{name}", key[0])
        except Exception:
            try:
                _FONT_CACHE[key] = ImageFont.truetype("C:/Windows/Fonts/simhei.ttf", key[0])
            except Exception:
                _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def _fit_text(draw, text: str, font, max_w: float) -> str:
    """超宽文字按像素宽度截断加省略号。"""
    if not text:
        return ""
    if draw.textlength(text, font=font) <= max_w:
        return text
    cut = text
    while cut and draw.textlength(cut + "…", font=font) > max_w:
        cut = cut[:-1]
    return (cut + "…") if cut else ""


def render_image(tasks: Sequence[Task], title: str = "", subtitle: str = "",
                 width: int = 1600, scale: int = 2, view_scale: str = SCALE_AUTO,
                 colors: dict[str, str] | None = None,
                 today: dt.date | None = None):
    """把甘特图渲染成 PIL 图片（白底，适合打印 / 插入文档）。"""
    from PIL import Image, ImageDraw

    c = dict(PRINT)
    if colors:
        c.update(colors)
    S = max(1, int(scale))

    def P(v: float) -> int:
        return int(round(v * S))

    title_h = 66 if title else 16
    legend_h = 42
    lay = GanttLayout(tasks, width, view_scale, top=title_h, today=today)
    total_h = lay.height + legend_h

    img = Image.new("RGB", (P(width), P(total_h)), c["bg"])
    d = ImageDraw.Draw(img)

    f_title = _font(P(22), True)
    f_sub = _font(P(11))
    f_head = _font(P(10), True)
    f_head2 = _font(P(9))
    f_name = _font(P(10))
    f_name_b = _font(P(10), True)
    f_meta = _font(P(9))
    f_tiny = _font(P(8))

    # ---- 标题
    if title:
        d.text((P(16), P(14)), title, font=f_title, fill=c["text"], anchor="lm")
        if subtitle:
            d.text((P(16), P(44)), subtitle, font=f_sub, fill=c["muted"], anchor="lm")

    # ---- 表头底色
    d.rectangle([P(0), P(lay.top), P(lay.width), P(lay.body_top)], fill=c["head"])
    d.line([P(0), P(lay.top + 23), P(lay.width), P(lay.top + 23)], fill=c["border"],
           width=max(1, S // 2))
    # 左侧列表头文字（两行表头垂直居中）
    mid = P(lay.top + 23)
    d.text((P(14), mid), "任务", font=f_head, fill=c["head_text"], anchor="lm")
    d.text((P(LEFT_OWNER_X + 10), mid), "负责人", font=f_head,
           fill=c["head_text"], anchor="lm")
    d.text((P(LEFT_START_X + 6), mid), "开始", font=f_head,
           fill=c["head_text"], anchor="lm")
    d.text((P(LEFT_END_X + 6), mid), "结束", font=f_head,
           fill=c["head_text"], anchor="lm")
    d.text((P(LEFT_DAYS_X + 6), mid), "工期", font=f_head,
           fill=c["head_text"], anchor="lm")

    # ---- 上层月份带
    for b in lay.bands():
        x1, x2 = P(b.x1), P(b.x2)
        inner = (x2 - x1) - P(8)
        label = b.label
        if d.textlength(label, font=f_head2) > inner:
            label = b.short
        if d.textlength(label, font=f_head2) > inner:
            label = ""
        if label:
            d.text(((x1 + x2) // 2, P(lay.top + 12)), label, font=f_head2,
                   fill=c["head_text"], anchor="mm")
        d.line([x1, P(lay.top), x1, P(lay.body_top)], fill=c["border"], width=max(1, S // 2))

    # ---- 下层刻度（避开「今天」标签占用的位置）
    tx = lay.today_x()
    for b in lay.ticks():
        x1, x2 = P(b.x1), P(b.x2)
        if x2 - x1 < P(16):
            continue
        if tx is not None and abs((b.x1 + b.x2) / 2 - tx) < 36:
            continue
        d.text(((x1 + x2) // 2, P(lay.body_top - 11)), b.label, font=f_tiny,
               fill=c["head_text"] if b.strong else c["muted"], anchor="mm")

    d.line([P(0), P(lay.body_top), P(lay.width), P(lay.body_top)], fill=c["border"],
           width=max(1, S))

    # ---- 周末底色
    for x1, x2 in lay.weekend_spans():
        d.rectangle([P(x1), P(lay.body_top), P(x2), P(lay.height - PAD_BOTTOM)],
                    fill=c["weekend"])

    # ---- 行底色（阶段行浅灰）
    for i, t in enumerate(lay.tasks):
        y1 = P(lay.row_top(i))
        y2 = P(lay.row_top(i) + lay.row_h)
        if t.is_group:
            d.rectangle([P(0), y1, P(lay.width), y2], fill=c["group_soft"])

    # ---- 网格线
    for x, strong in lay.grid_lines():
        d.line([P(x), P(lay.top), P(x), P(lay.height - PAD_BOTTOM)],
               fill=c["grid_strong"] if strong else c["grid"], width=max(1, S // 2))

    # ---- 行分隔线
    for i in range(len(lay.tasks) + 1):
        y = P(lay.row_top(i))
        d.line([P(0), y, P(lay.width), y], fill=c["grid"], width=max(1, S // 2))

    # ---- 左侧文字
    for i, t in enumerate(lay.tasks):
        cy = P(lay.row_top(i) + lay.row_h / 2)
        name_font = f_name_b if t.is_group else f_name
        indent = 14 if t.is_group else 30
        name = _fit_text(d, t.name, name_font, P(LEFT_NAME_W - indent - 8))
        d.text((P(indent), cy), name, font=name_font, fill=c["text"], anchor="lm")
        if not t.is_group:
            d.text((P(LEFT_OWNER_X + 10), cy),
                   _fit_text(d, t.owner, f_meta, P(LEFT_OWNER_W - 12)),
                   font=f_meta, fill=c["muted"], anchor="lm")
        # 开始 / 结束日期（阶段行显示子任务汇总区间）
        d.text((P(LEFT_START_X + 6), cy), fmt_date(t.start, lay.base_year), font=f_meta,
               fill=c["text"] if not t.is_group else c["muted"], anchor="lm")
        d.text((P(LEFT_END_X + 6), cy), fmt_date(t.end, lay.base_year), font=f_meta,
               fill=c["text"] if not t.is_group else c["muted"], anchor="lm")
        if not t.is_group:
            d.text((P(LEFT_DAYS_X + 6), cy), f"{t.days}天", font=f_meta,
                   fill=c["muted"], anchor="lm")

    # ---- 条形
    for i, t in enumerate(lay.tasks):
        x1, y1, x2, y2 = lay.bar_rect(i)
        if t.is_group:
            # 摘要条：细灰条 + 两端下垂小角
            mid = (y1 + y2) / 2
            d.rectangle([P(x1), P(mid - 2.5), P(x2), P(mid + 2.5)], fill=c["group"])
            for xe in (x1, x2):
                d.polygon([P(xe - 4), P(mid + 6), P(xe + 4), P(mid + 6), P(xe), P(mid - 1)],
                          fill=c["group"])
            continue

        if t.is_milestone:
            cx, cy = P(x1 + 1), P((y1 + y2) / 2)
            r = P(6)
            d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)],
                      fill=c["milestone"], outline=c["bg"])
            continue

        r = max(2, P(3))
        d.rounded_rectangle([P(x1), P(y1), P(x2), P(y2)], radius=r, fill=c["bar"])
        dx = lay.x_of(t.done_date() + dt.timedelta(days=1)) if 0 < t.progress < 100 else None
        if t.progress >= 100:
            d.rounded_rectangle([P(x1), P(y1), P(x2), P(y2)], radius=r, fill=c["bar_done"])
        elif t.progress > 0:
            d.rounded_rectangle([P(x1), P(y1), P(max(x1 + 2, dx)), P(y2)], radius=r,
                                fill=c["bar_done"])
        # 条内进度文字
        if P(x2) - P(x1) > P(34) and t.progress > 0:
            d.text(((P(x1) + P(x2)) // 2, (P(y1) + P(y2)) // 2), f"{int(t.progress)}%",
                   font=f_tiny, fill=c["bg"] if t.progress >= 50 else c["muted"], anchor="mm")

    # ---- 今日线：线在图表区内，标签放在表头刻度行，避免压住第一行任务
    if tx is not None:
        d.line([P(tx), P(lay.body_top), P(tx), P(lay.height - PAD_BOTTOM)],
               fill=c["today"], width=max(1, S))
        label = "今天"
        tw = d.textlength(label, font=f_tiny)
        y = P(lay.body_top - 11)
        d.rounded_rectangle([P(tx) - tw / 2 - P(9), y - P(11),
                             P(tx) + tw / 2 + P(9), y + P(11)],
                            radius=P(8), fill=c["today"])
        d.text((P(tx), y), label, font=f_tiny, fill="#FFFFFF", anchor="mm")

    # ---- 外框
    d.rectangle([P(0), P(lay.top), P(lay.width - 1), P(lay.height - PAD_BOTTOM - 1)],
                outline=c["border"], width=max(1, S))

    # ---- 图例
    ly = P(lay.height - PAD_BOTTOM + 20)
    items = [("已完成", c["bar_done"]), ("未完成", c["bar"]),
             ("里程碑", c["milestone"]), ("今天", c["today"])]
    lx = P(16)
    for label, color in items:
        d.rectangle([lx, ly - P(5), lx + P(14), ly + P(5)], fill=color)
        d.text((lx + P(20), ly), label, font=f_meta, fill=c["muted"], anchor="lm")
        lx += P(20) + int(d.textlength(label, font=f_meta)) + P(18)

    s = lay.summary()
    stat = (f"共 {s['count']} 项任务 · {s['phases']} 个阶段 · 跨度 {s['span']} 天 · "
            f"整体进度 {s['overall']}%")
    d.text((P(width) - P(16), ly), stat, font=f_meta, fill=c["muted"], anchor="rm")
    return img


def export_image(path: str, tasks: Sequence[Task], title: str = "", subtitle: str = "",
                 today: dt.date | None = None, scale: int = 2) -> str:
    img = render_image(tasks, title, subtitle, width=1600, scale=scale, today=today)
    if path.lower().endswith((".jpg", ".jpeg")):
        img.convert("RGB").save(path, "JPEG", quality=92)
    else:
        img.save(path, "PNG")
    return path


def export_pdf(path: str, tasks: Sequence[Task], title: str = "", subtitle: str = "",
               today: dt.date | None = None) -> str:
    """PDF 用 200 DPI 渲染，页面宽度约等于 A4 横向（842pt）。"""
    img = render_image(tasks, title, subtitle, width=1600, scale=2, today=today)
    img.save(path, "PDF", resolution=200.0)
    return path


# ---------------------------------------------------------------- 导出：Excel

def export_excel(path: str, tasks: Sequence[Task], title: str = "",
                 subtitle: str = "", today: dt.date | None = None) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    today = today or dt.date.today()
    if not tasks:
        tasks = [Task("（暂无任务）", today, today)]
    first = min(t.start for t in tasks)
    last = max(t.end for t in tasks)
    span = (last - first).days + 1
    daily = span <= 120

    if daily:
        col_start = first - dt.timedelta(days=1)
        col_end = last + dt.timedelta(days=1)
        slots = [(col_start + dt.timedelta(days=i), col_start + dt.timedelta(days=i))
                 for i in range((col_end - col_start).days + 1)]
    else:
        col_start = first - dt.timedelta(days=first.weekday())
        col_end = last + dt.timedelta(days=6 - last.weekday())
        slots = []
        day = col_start
        while day <= col_end:
            slots.append((day, day + dt.timedelta(days=6)))
            day += dt.timedelta(days=7)

    HEAD = ["任务名称", "负责人", "开始日期", "结束日期", "工期(天)", "进度"]
    n_cols = len(HEAD) + len(slots)
    last_col = get_column_letter(n_cols)

    wb = Workbook()
    ws = wb.active
    ws.title = "甘特图"

    base_font = Font(name="微软雅黑", size=10)
    title_font = Font(name="微软雅黑", size=15, bold=True)
    sub_font = Font(name="微软雅黑", size=9, color="FF7A8194")
    head_font = Font(name="微软雅黑", size=9, bold=True, color="FFFFFFFF")
    head_fill = PatternFill("solid", fgColor="FF5B5BD6")
    thin = Side(style="thin", color="FFE1E5EF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center")

    def fill(hex_color: str) -> PatternFill:
        return PatternFill("solid", fgColor="FF" + hex_color.replace("#", ""))

    r = 1
    ws.merge_cells(f"A{r}:{last_col}{r}")
    c0 = ws.cell(row=r, column=1, value=title or "项目甘特图")
    c0.font = title_font
    c0.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[r].height = 30
    r += 1
    ws.merge_cells(f"A{r}:{last_col}{r}")
    c1 = ws.cell(row=r, column=1,
                 value=subtitle or f"{first:%Y-%m-%d} ~ {last:%Y-%m-%d}　共 {span} 天")
    c1.font = sub_font
    c1.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[r].height = 18
    r += 1

    head_row = r
    for i, text in enumerate(HEAD, start=1):
        cell = ws.cell(row=r, column=i, value=text)
        cell.font = head_font
        cell.fill = head_fill
        cell.alignment = center
        cell.border = border
    for j, (slot_start, slot_end) in enumerate(slots, start=len(HEAD) + 1):
        label = f"{slot_start.day}" if daily else f"{slot_start.month}/{slot_start.day}"
        cell = ws.cell(row=r, column=j, value=label)
        cell.font = Font(name="微软雅黑", size=7, color="FF4A5164",
                         bold=slot_start.weekday() == 0)
        cell.fill = PatternFill("solid", fgColor="FFF1F3F9")
        cell.alignment = center
        cell.border = border
    ws.row_dimensions[r].height = 22
    r += 1

    bar_done = fill("#5B5BD6")
    bar_todo = fill("#C9C9F2")
    group_fill = PatternFill("solid", fgColor="FFE7EAF2")
    group_font = Font(name="微软雅黑", size=10, bold=True)
    for i, t in enumerate(tasks):
        ws.row_dimensions[r].height = 20
        values = [t.name, "—" if t.is_group else t.owner,
                  t.start.strftime("%Y-%m-%d"), t.end.strftime("%Y-%m-%d"),
                  t.days, "" if t.is_group else f"{int(t.progress)}%"]
        for col, v in enumerate(values, start=1):
            cell = ws.cell(row=r, column=col, value=v)
            cell.font = group_font if t.is_group else base_font
            cell.border = border
            cell.alignment = Alignment(
                horizontal="left" if col == 1 else "center", vertical="center")
            if t.is_group:
                cell.fill = group_fill
        done = t.done_date()
        for j, (slot_start, slot_end) in enumerate(slots, start=len(HEAD) + 1):
            cell = ws.cell(row=r, column=j)
            cell.border = border
            if t.end < slot_start or t.start > slot_end:
                continue
            if t.is_group:
                cell.fill = PatternFill("solid", fgColor="FF9AA1B4")
            elif t.is_milestone:
                if slot_start <= t.start <= slot_end:
                    cell.fill = fill("#E0A100")
            elif slot_start <= done:
                cell.fill = bar_done
            else:
                cell.fill = bar_todo
        r += 1

    # 图例 + 统计
    r += 1
    s = GanttLayout(tasks, 1200).summary()
    ws.cell(row=r, column=1,
            value=(f"共 {s['count']} 项任务、{s['phases']} 个阶段，跨度 {span} 天，"
                   f"整体进度 {s['overall']}%")).font = sub_font
    ws.cell(row=r + 1, column=1,
            value="图例：深紫=已完成　浅紫=未完成　金色=里程碑　灰带=阶段汇总").font = sub_font

    # 列宽 / 视图
    widths = [30, 11, 12.5, 12.5, 9, 7]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for j in range(len(HEAD) + 1, n_cols + 1):
        ws.column_dimensions[get_column_letter(j)].width = 3.1 if daily else 4.6

    ws.freeze_panes = f"G{head_row + 1}"
    ws.sheet_view.zoomScale = 85
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{head_row}:{head_row}"
    wb.save(path)
    return path
