"""全局配置：应用信息、路径管理、用户偏好持久化。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "项目管理工作台"
APP_NAME_EN = "ProjectWorkbench"
APP_VERSION = "1.1.14"

# ---------------------------------------------------------------- 路径解析


def app_dir() -> Path:
    """程序所在目录（打包后为 exe 所在目录）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def user_config_dir() -> Path:
    """每台电脑独立的用户级配置目录。"""
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home()
    d = root / APP_NAME_EN
    d.mkdir(parents=True, exist_ok=True)
    return d


def asset_path(name: str) -> Path:
    """资源文件路径，兼容 PyInstaller 单文件解包目录。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = Path(base) / "assets" / name
        if p.exists():
            return p
    return app_dir() / "assets" / name


def config_file() -> Path:
    """配置文件路径。

    可用环境变量 PM_CONFIG_FILE 覆盖，自动化测试/自检脚本用它把配置写到
    临时目录，避免污染用户真实的 config.json。
    """
    override = (os.environ.get("PM_CONFIG_FILE") or "").strip()
    if override:
        return Path(override)
    return user_config_dir() / "config.json"


CONFIG_FILE = config_file()

DEFAULT_CONFIG: dict = {
    # 数据库文件路径，可填写局域网共享路径，例如 r"\\192.168.1.10\share\pm\data.db"
    "db_path": "",
    "db_configured": False,        # 是否已完成首次启动的数据库位置设置
    "theme": "light",              # light / dark
    "default_bonus_rate": 0.05,    # 新建项目默认奖金比例
    "seq_prefix": "XM",            # 项目序号前缀
    "remember_user": "",
    "remember_password": False,    # 是否记住密码（密码用 Windows DPAPI 加密后保存）
    "saved_password": "",          # DPAPI 密文，仅本机当前用户可解
    "minimize_to_tray": True,      # 关闭窗口时最小化到系统托盘
    "tray_hint_shown": False,      # 是否已提示过「已最小化到托盘」
    # 仪表盘金额默认打码，避免旁人从屏幕直接看到金额；可在右上角一键切换
    "dashboard_hide_amounts": True,
    "window_geometry": "1360x860",
    # 常用输入的历史记录，形如 {"client": ["某公司", ...], "owner": ["张三", ...]}
    "input_history": {},
}


class Config:
    """轻量配置对象，读写 JSON 文件。"""

    def __init__(self) -> None:
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    # -- 文件读写 ---------------------------------------------------
    def load(self) -> None:
        try:
            if CONFIG_FILE.exists():
                raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._data.update(raw)
        except Exception:
            # 配置损坏时回退默认值，不影响启动
            self._data = dict(DEFAULT_CONFIG)

    def save(self) -> None:
        try:
            CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    # -- 访问器 -----------------------------------------------------
    def get(self, key: str, default=None):
        return self._data.get(key, DEFAULT_CONFIG.get(key, default))

    def set(self, key: str, value, autosave: bool = True) -> None:
        self._data[key] = value
        if autosave:
            self.save()

    def update(self, values: dict, autosave: bool = True) -> None:
        """批量写入多个键，只落盘一次。"""
        self._data.update(values)
        if autosave:
            self.save()

    # -- 数据库路径 -------------------------------------------------
    @property
    def db_path(self) -> Path:
        raw = (self._data.get("db_path") or "").strip()
        if raw:
            return Path(raw)
        return user_config_dir() / "data.db"

    @db_path.setter
    def db_path(self, value: str) -> None:
        self.set("db_path", value.strip())

    @property
    def is_shared_db(self) -> bool:
        p = str(self.db_path)
        return p.startswith("\\\\") or (len(p) > 2 and p[1] == ":" and not p.lower().startswith(str(user_config_dir())[:2].lower()))


CONFIG = Config()


# ---------------------------------------------------------------- 业务常量

PROJECT_STATUS = ["未开始", "进行中", "已暂停", "已完成", "已取消"]
TODO_STATUS = ["待办", "进行中", "已完成"]
PRIORITY = ["高", "中", "低"]
# 项目回款：类型覆盖常见的合同节点；状态用于区分已到账与待回款计划
PAYMENT_TYPES = ["预付款", "履约保证金", "质保金", "验收款", "进度款", "尾款", "其他"]
PAYMENT_STATUS = ["已回款", "待回款"]
# 登记回款时常用的比例快捷选项（百分比数值）；也可在表单里手动输入任意比例
PAYMENT_RATIOS = [10, 20, 30, 50, 80, 100]
ROLES = {"admin": "管理员", "user": "普通用户"}


def money(value: float) -> str:
    """金额格式化：千分位 + 两位小数。"""
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "0.00"


def calc_bonus(amount: float, rate: float) -> float:
    """奖金 = 金额 × 比例（比例以百分比数值保存，如 5 表示 5%）。"""
    try:
        return round(float(amount) * float(rate) / 100.0, 2)
    except (TypeError, ValueError):
        return 0.0


def calc_bonus_on_excess(amount: float, target: float, rate: float) -> tuple[float, float]:
    """按「先完成承担业绩，超出部分才计提」的口径计算。

    返回 (计奖基数, 奖金)。计奖基数 = max(0, 金额 - 承担业绩)。
    """
    try:
        base = float(amount) - max(0.0, float(target or 0))
    except (TypeError, ValueError):
        base = 0.0
    base = max(0.0, round(base, 2))
    try:
        bonus = round(base * float(rate or 0) / 100.0, 2)
    except (TypeError, ValueError):
        bonus = 0.0
    return base, bonus


def money_short(value: float) -> str:
    """金额简写：1,234,567 -> 123.5万。用于卡片副标题等窄空间。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "0"
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 100_000_000:
        return f"{sign}{v / 100_000_000:.2f}亿"
    if v >= 10_000:
        return f"{sign}{v / 10_000:.1f}万"
    return f"{sign}{v:,.0f}"


# ---------------------------------------------------------------- 输入历史

HISTORY_LIMIT = 60


def history_list(field: str) -> list[str]:
    """读取某类输入的历史候选（最近使用的排在前面）。"""
    data = CONFIG.get("input_history")
    if not isinstance(data, dict):
        return []
    items = data.get(field)
    if not isinstance(items, list):
        return []
    return [str(x) for x in items if str(x).strip()]


def remember_inputs(values: dict[str, str], limit: int = HISTORY_LIMIT) -> None:
    """把本次输入的多个字段值记进历史，一次落盘。

    已存在的值会被移动到最前（最近使用优先），不产生重复项。
    """
    data = CONFIG.get("input_history")
    data = dict(data) if isinstance(data, dict) else {}
    changed = False
    for field, raw in values.items():
        value = (raw or "").strip()
        if not value:
            continue
        items = [x for x in data.get(field, []) if isinstance(x, str) and x != value]
        items.insert(0, value)
        new_items = items[:limit]
        if new_items != data.get(field):
            data[field] = new_items
            changed = True
    if changed:
        CONFIG.set("input_history", data)

