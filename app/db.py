"""SQLite 数据访问层：建表、用户认证、项目/待办 CRUD、统计与审计日志。"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import secrets
import sqlite3
import threading
import time
from typing import Any, Iterable

from .config import (CONFIG, PAYMENT_STATUS, PAYMENT_TYPES, PROJECT_STATUS,
                     calc_bonus_on_excess, money)

def now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def _clean_ratio(value) -> float:
    """回款比例：百分数 0~100，非法值按 0 处理。"""
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return round(max(0.0, min(100.0, v)), 2)


def _clean_invoice(value) -> float:
    """开票金额：不得为负，非法值按 0 处理。"""
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return round(max(0.0, v), 2)


# ---------------------------------------------------------------- 项目变更字段
# field -> (中文标题, 值类型)；变更记录按此表翻译成中文并格式化前后值
CHANGE_FIELD_META: dict[str, tuple[str, str]] = {
    "seq_no": ("项目序号", "text"),
    "name": ("项目名称", "text"),
    "client": ("客户名称", "text"),
    "amount": ("项目金额", "money"),
    "bonus_rate": ("奖金比例", "rate"),
    "status": ("项目状态", "text"),
    "owner_name": ("项目负责人", "text"),
    "business_owner": ("商务负责人", "text"),
    "business_contact": ("商务联系方式", "text"),
    "design_owner": ("设计负责人", "text"),
    "design_contact": ("设计联系方式", "text"),
    "owner_user_id": ("业绩归属人", "user"),
    "assess_year": ("业绩年度", "year"),
    "assess_target": ("单项承担业绩", "target"),
    "start_date": ("开始日期", "text"),
    "due_date": ("截止日期", "text"),
    "received_amount": ("已回款金额", "money"),
    "progress": ("完成进度", "percent"),
    "remark": ("备注", "text"),
}


def _change_value(field: str, value, db: "Database | None" = None) -> str:
    """把变更前后值转成人类可读文本。"""
    kind = CHANGE_FIELD_META.get(field, (field, "text"))[1]
    if value is None or value == "":
        return "（空）"
    try:
        if kind == "money":
            return f"¥ {money(float(value))}"
        if kind in ("rate", "percent"):
            return f"{float(value):g}%"
        if kind == "year":
            return f"{int(value)} 年"
        if kind == "target":
            return f"¥ {money(float(value))}（单项考核）"
        if kind == "user" and db is not None:
            row = db.query_one(
                "SELECT display_name, username FROM users WHERE id = ?", (int(value),))
            if row:
                return f"{row['display_name'] or row['username']}（{row['username']}）"
    except (TypeError, ValueError):
        pass
    text = str(value).replace("\n", " ")
    return text if len(text) <= 200 else text[:200] + "…"


# ---------------------------------------------------------------- 密码工具

_PBKDF2_ROUNDS = 180_000


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """返回 (哈希HEX, 盐HEX)。使用 PBKDF2-HMAC-SHA256。"""
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ROUNDS
    )
    return digest.hex(), salt


def verify_password(password: str, pwd_hash: str, salt: str) -> bool:
    try:
        calc, _ = hash_password(password, salt)
        return secrets.compare_digest(calc, pwd_hash)
    except Exception:
        return False


# ---------------------------------------------------------------- 数据库

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    display_name  TEXT    NOT NULL DEFAULT '',
    pwd_hash      TEXT    NOT NULL,
    salt          TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'user',   -- admin / user
    is_active     INTEGER NOT NULL DEFAULT 1,
    annual_target REAL    NOT NULL DEFAULT 0,        -- 每年度承担业绩额（元）
    created_at    TEXT    NOT NULL,
    last_login    TEXT
);

CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    seq_no          TEXT    NOT NULL,                 -- 序号 XM-2026-0001
    name            TEXT    NOT NULL,
    client          TEXT    DEFAULT '',
    amount          REAL    NOT NULL DEFAULT 0,       -- 项目金额
    bonus_rate      REAL    NOT NULL DEFAULT 0,       -- 奖金计算比例(百分数)
    bonus_base      REAL    NOT NULL DEFAULT 0,       -- 计奖基数（扣除承担业绩后的金额）
    bonus_amount    REAL    NOT NULL DEFAULT 0,       -- 奖金 = 计奖基数 × 比例
    status          TEXT    NOT NULL DEFAULT '进行中',
    owner_name      TEXT    DEFAULT '',               -- 项目负责人（显示名）
    business_owner   TEXT   DEFAULT '',               -- 商务负责人
    business_contact TEXT   DEFAULT '',               -- 商务负责人联系方式
    design_owner     TEXT   DEFAULT '',               -- 设计负责人
    design_contact   TEXT   DEFAULT '',               -- 设计负责人联系方式
    owner_user_id   INTEGER,                          -- 业绩归属账号
    assess_year     INTEGER,                          -- 业绩年度
    assess_target   REAL,                             -- 单项目承担业绩；NULL 表示走年度累计
    start_date      TEXT    DEFAULT '',
    due_date        TEXT    DEFAULT '',
    received_amount REAL    NOT NULL DEFAULT 0,       -- 已回款金额
    progress        INTEGER NOT NULL DEFAULT 0,       -- 进度 0-100
    remark          TEXT    DEFAULT '',
    created_by      INTEGER,
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    FOREIGN KEY (created_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS user_targets (
    user_id    INTEGER NOT NULL,
    year       INTEGER NOT NULL,
    amount     REAL    NOT NULL DEFAULT 0,           -- 该年度的承担业绩额
    updated_at TEXT    NOT NULL,
    PRIMARY KEY (user_id, year)
);

CREATE TABLE IF NOT EXISTS todos (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT    NOT NULL,
    detail       TEXT    DEFAULT '',
    project_id   INTEGER,
    priority     TEXT    NOT NULL DEFAULT '中',
    status       TEXT    NOT NULL DEFAULT '待办',
    due_date     TEXT    DEFAULT '',
    created_by   INTEGER,
    created_at   TEXT    NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT,
    action     TEXT,
    detail     TEXT,
    created_at TEXT NOT NULL
);

-- 项目变更留痕：一次保存可产生多条字段级记录，batch_id 相同表示同一次操作
CREATE TABLE IF NOT EXISTS project_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    project_seq TEXT    DEFAULT '',
    project_name TEXT   DEFAULT '',
    batch_id    TEXT    NOT NULL,
    changed_at  TEXT    NOT NULL,
    changed_by  INTEGER,
    username    TEXT    DEFAULT '',
    action      TEXT    NOT NULL DEFAULT '修改',
    field       TEXT    DEFAULT '',
    field_label TEXT    DEFAULT '',
    old_value   TEXT    DEFAULT '',
    new_value   TEXT    DEFAULT '',
    note        TEXT    DEFAULT ''
);

-- 项目回款明细：一条记录对应一个回款节点（预付款 / 履约保证金 / 质保金 / 验收款 …）
CREATE TABLE IF NOT EXISTS project_payments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER NOT NULL,
    payment_type  TEXT    NOT NULL DEFAULT '预付款',
    amount        REAL    NOT NULL DEFAULT 0,
    ratio         REAL    NOT NULL DEFAULT 0,        -- 回款比例（百分数，如 30 表示 30%）
    invoice_amount REAL   NOT NULL DEFAULT 0,        -- 本次应开票金额
    pay_date      TEXT    NOT NULL DEFAULT '',       -- 实际回款日期
    expected_date TEXT    NOT NULL DEFAULT '',       -- 预计回款日期（待回款时用于提醒）
    status        TEXT    NOT NULL DEFAULT '已回款', -- 已回款 / 待回款
    remark        TEXT    DEFAULT '',
    created_by    INTEGER,
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_project_changes_project
    ON project_changes (project_id, id DESC);

CREATE INDEX IF NOT EXISTS idx_payments_project ON project_payments (project_id);
CREATE INDEX IF NOT EXISTS idx_payments_date ON project_payments (pay_date);
CREATE INDEX IF NOT EXISTS idx_payments_expected ON project_payments (expected_date);

CREATE INDEX IF NOT EXISTS idx_projects_created_by ON projects (created_by);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects (status);
CREATE INDEX IF NOT EXISTS idx_todos_created_by ON todos (created_by);
CREATE INDEX IF NOT EXISTS idx_todos_status ON todos (status);
"""


class DatabaseError(Exception):
    pass


class Database:
    """封装 SQLite 访问。支持把库文件放在局域网共享目录。"""

    def __init__(self, path: str | os.PathLike | None = None) -> None:
        self._path = str(path) if path else str(CONFIG.db_path)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    # -- 连接管理 ---------------------------------------------------
    @property
    def path(self) -> str:
        return self._path

    def connect(self, path: str | None = None) -> None:
        if path:
            self._path = path
        try:
            parent = os.path.dirname(os.path.abspath(self._path))
            if parent and not os.path.isdir(parent):
                os.makedirs(parent, exist_ok=True)
        except Exception:
            pass
        try:
            self._conn = sqlite3.connect(
                self._path, timeout=15, check_same_thread=False
            )
        except sqlite3.Error as exc:
            raise DatabaseError(f"无法打开数据库：{exc}") from exc
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        # WAL 在网络共享盘上不可靠，统一使用 DELETE 日志模式
        self._conn.execute("PRAGMA journal_mode = DELETE")
        self._conn.execute("PRAGMA synchronous = NORMAL")
        self._init_schema()

    def close(self) -> None:
        if self._conn:
            try:
                self._conn.commit()
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.connect()
        assert self._conn is not None
        return self._conn

    # -- 基础执行 ---------------------------------------------------
    def _execute(self, sql: str, params: Iterable = (), retries: int = 4):
        """带锁与重试的执行，应对局域网共享盘的短暂争用。"""
        last: Exception | None = None
        for attempt in range(retries):
            try:
                with self._lock:
                    cur = self.conn.execute(sql, tuple(params))
                    self.conn.commit()
                    return cur
            except sqlite3.OperationalError as exc:
                last = exc
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    time.sleep(0.25 * (attempt + 1))
                    continue
                raise DatabaseError(str(exc)) from exc
            except sqlite3.IntegrityError:
                raise
            except sqlite3.Error as exc:
                raise DatabaseError(str(exc)) from exc
        raise DatabaseError(f"数据库繁忙，请稍后重试：{last}")

    def query(self, sql: str, params: Iterable = ()) -> list[sqlite3.Row]:
        with self._lock:
            try:
                return list(self.conn.execute(sql, tuple(params)).fetchall())
            except sqlite3.Error as exc:
                raise DatabaseError(str(exc)) from exc

    def query_one(self, sql: str, params: Iterable = ()) -> sqlite3.Row | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def _init_schema(self) -> None:
        with self._lock:
            assert self._conn is not None
            self._conn.executescript(SCHEMA)
            self._conn.commit()
        self._migrate()

    def _column_names(self, table: str) -> set[str]:
        return {r["name"] for r in self.query(f"PRAGMA table_info({table})")}

    def _migrate(self) -> None:
        """老版本数据库平滑升级：补字段、回填业绩归属与年度，并重算奖金。"""
        with self._lock:
            assert self._conn is not None
            try:
                cols = self._column_names("users")
                if "annual_target" not in cols:
                    self._conn.execute(
                        "ALTER TABLE users ADD COLUMN annual_target REAL NOT NULL DEFAULT 0")
                cols = self._column_names("projects")
                added = False
                for name, ddl in (
                    ("bonus_base", "REAL NOT NULL DEFAULT 0"),
                    ("owner_user_id", "INTEGER"),
                    ("assess_year", "INTEGER"),
                    ("assess_target", "REAL"),
                    # v1.1.11：商务 / 设计负责人及各自联系方式
                    ("business_owner", "TEXT DEFAULT ''"),
                    ("business_contact", "TEXT DEFAULT ''"),
                    ("design_owner", "TEXT DEFAULT ''"),
                    ("design_contact", "TEXT DEFAULT ''"),
                ):
                    if name not in cols:
                        self._conn.execute(f"ALTER TABLE projects ADD COLUMN {name} {ddl}")
                        added = True
                self._conn.commit()
                # 索引必须在补列之后创建，否则老库升级会失败
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_projects_year ON projects (assess_year)")
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_projects_owner"
                    " ON projects (owner_user_id)")
                self._conn.commit()
                if added or self._needs_backfill():
                    self._backfill_performance_fields()
                # v1.1.14：回款比例与开票金额
                pcols = self._column_names("project_payments")
                pay_added = False
                for name, ddl in (
                    ("ratio", "REAL NOT NULL DEFAULT 0"),
                    ("invoice_amount", "REAL NOT NULL DEFAULT 0"),
                ):
                    if name not in pcols:
                        self._conn.execute(
                            f"ALTER TABLE project_payments ADD COLUMN {name} {ddl}")
                        pay_added = True
                self._conn.commit()
                self._migrate_legacy_payments()
                if pay_added:
                    # 老记录：开票金额按回款金额；比例按 回款金额 / 项目金额 反推
                    self._conn.execute(
                        "UPDATE project_payments SET invoice_amount = amount"
                        " WHERE invoice_amount IS NULL OR invoice_amount = 0")
                    self._conn.execute(
                        "UPDATE project_payments SET ratio = ROUND(amount * 100.0 /"
                        " (SELECT amount FROM projects WHERE id = project_payments.project_id), 2)"
                        " WHERE (ratio IS NULL OR ratio = 0) AND EXISTS"
                        " (SELECT 1 FROM projects WHERE id = project_payments.project_id"
                        " AND amount > 0)")
                    self._conn.commit()
            except sqlite3.Error:
                # 迁移失败不阻断启动，保持旧数据可用
                pass
        try:
            self.recalc_bonuses()
        except Exception:
            pass

    def _needs_backfill(self) -> bool:
        row = self.query_one(
            "SELECT COUNT(*) AS c FROM projects"
            " WHERE owner_user_id IS NULL OR assess_year IS NULL")
        return bool(row and int(row["c"]) > 0)

    def _backfill_performance_fields(self) -> None:
        year = dt.date.today().year
        with self._lock:
            assert self._conn is not None
            self._conn.execute(
                "UPDATE projects SET owner_user_id = created_by WHERE owner_user_id IS NULL")
            self._conn.execute(
                "UPDATE projects SET assess_year = CAST(substr(created_at, 1, 4) AS INTEGER)"
                " WHERE assess_year IS NULL AND created_at IS NOT NULL"
                " AND length(created_at) >= 4")
            self._conn.execute(
                "UPDATE projects SET assess_year = ? WHERE assess_year IS NULL", (year,))
            self._conn.commit()

    def _migrate_legacy_payments(self) -> None:
        """老库升级：项目表里已填的「已回款金额」转成一条回款明细。

        新版本统一以回款明细为准，若不迁移，老数据会在第一次增删明细时归零。
        """
        rows = self.query(
            "SELECT p.id, p.received_amount, p.created_at FROM projects p"
            " WHERE COALESCE(p.received_amount, 0) > 0"
            " AND NOT EXISTS (SELECT 1 FROM project_payments pp WHERE pp.project_id = p.id)"
        )
        if not rows:
            return
        ts = now_str()
        inserts = []
        for r in rows:
            amt = round(float(r["received_amount"] or 0), 2)
            day = str(r["created_at"] or "")[:10] or today_str()
            inserts.append((
                int(r["id"]), "其他", amt, day, "", "已回款",
                "历史数据迁移：原项目表单登记的已回款金额", None, ts, ts,
            ))
        with self._lock:
            assert self._conn is not None
            try:
                self._conn.executemany(
                    "INSERT INTO project_payments (project_id, payment_type, amount,"
                    " pay_date, expected_date, status, remark, created_by,"
                    " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    inserts,
                )
                self._conn.commit()
            except sqlite3.Error:
                pass

    # -- 首次启动：种子数据 -----------------------------------------
    def user_count(self) -> int:
        row = self.query_one("SELECT COUNT(*) AS c FROM users")
        return int(row["c"]) if row else 0

    def seed_admin(self, username: str = "admin", password: str = "admin123") -> None:
        if self.user_count() > 0:
            return
        self.create_user(username, password, "系统管理员", "admin")

    # ---------------------------------------------------------------- 用户
    def create_user(
        self, username: str, password: str, display_name: str = "", role: str = "user",
        annual_target: float = 0.0,
    ) -> int:
        username = username.strip()
        if not username:
            raise DatabaseError("用户名不能为空")
        if len(password) < 6:
            raise DatabaseError("密码至少 6 位")
        if self.query_one("SELECT id FROM users WHERE username = ?", (username,)):
            raise DatabaseError(f"用户名「{username}」已存在")
        pwd_hash, salt = hash_password(password)
        cur = self._execute(
            "INSERT INTO users (username, display_name, pwd_hash, salt, role, is_active,"
            " annual_target, created_at) VALUES (?,?,?,?,?,1,?,?)",
            (username, display_name or username, pwd_hash, salt, role,
             max(0.0, float(annual_target or 0)), now_str()),
        )
        return int(cur.lastrowid)

    def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        row = self.query_one(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),)
        )
        if not row:
            return None
        if not row["is_active"]:
            raise DatabaseError("该账号已被停用，请联系管理员")
        if not verify_password(password, row["pwd_hash"], row["salt"]):
            return None
        self._execute(
            "UPDATE users SET last_login = ? WHERE id = ?", (now_str(), row["id"])
        )
        return dict(row)

    def list_users(self) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM users ORDER BY role = 'admin' DESC, id")
        out = []
        for r in rows:
            d = dict(r)
            d.pop("pwd_hash", None)
            d.pop("salt", None)
            out.append(d)
        return out

    def update_user(
        self,
        uid: int,
        display_name: str | None = None,
        role: str | None = None,
        is_active: bool | None = None,
        annual_target: float | None = None,
    ) -> None:
        sets, params = [], []
        if display_name is not None:
            sets.append("display_name = ?")
            params.append(display_name)
        if role is not None:
            sets.append("role = ?")
            params.append(role)
        if is_active is not None:
            sets.append("is_active = ?")
            params.append(1 if is_active else 0)
        if annual_target is not None:
            sets.append("annual_target = ?")
            params.append(max(0.0, float(annual_target)))
        if not sets:
            return
        params.append(uid)
        self._execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", params)
        if annual_target is not None:
            self.recalc_bonuses()

    def change_password(self, uid: int, old_pwd: str, new_pwd: str) -> None:
        row = self.query_one("SELECT * FROM users WHERE id = ?", (uid,))
        if not row:
            raise DatabaseError("用户不存在")
        if not verify_password(old_pwd, row["pwd_hash"], row["salt"]):
            raise DatabaseError("原密码不正确")
        if len(new_pwd) < 6:
            raise DatabaseError("新密码至少 6 位")
        pwd_hash, salt = hash_password(new_pwd)
        self._execute(
            "UPDATE users SET pwd_hash = ?, salt = ? WHERE id = ?",
            (pwd_hash, salt, uid),
        )

    def reset_password(self, uid: int, new_pwd: str) -> None:
        if len(new_pwd) < 6:
            raise DatabaseError("新密码至少 6 位")
        pwd_hash, salt = hash_password(new_pwd)
        self._execute(
            "UPDATE users SET pwd_hash = ?, salt = ? WHERE id = ?",
            (pwd_hash, salt, uid),
        )

    def delete_user(self, uid: int) -> None:
        row = self.query_one("SELECT * FROM users WHERE id = ?", (uid,))
        if not row:
            return
        if row["role"] == "admin":
            admins = self.query_one(
                "SELECT COUNT(*) AS c FROM users WHERE role='admin' AND is_active=1"
            )
            if admins and admins["c"] <= 1:
                raise DatabaseError("至少需要保留一个启用的管理员账号")
        self._execute("DELETE FROM users WHERE id = ?", (uid,))

    # ---------------------------------------------------------------- 序号
    def next_seq_no(self, prefix: str | None = None) -> str:
        prefix = (prefix or CONFIG.get("seq_prefix") or "XM").strip() or "XM"
        year = dt.date.today().year
        like = f"{prefix}-{year}-%"
        row = self.query_one(
            "SELECT seq_no FROM projects WHERE seq_no LIKE ? ORDER BY seq_no DESC LIMIT 1",
            (like,),
        )
        nxt = 1
        if row and row["seq_no"]:
            try:
                nxt = int(str(row["seq_no"]).rsplit("-", 1)[-1]) + 1
            except ValueError:
                nxt = 1
        return f"{prefix}-{year}-{nxt:04d}"

    # ---------------------------------------------------------------- 业绩与奖金
    @staticmethod
    def current_year() -> int:
        return dt.date.today().year

    def get_target(self, uid: int | None, year: int) -> float:
        """某账号在某年度的承担业绩额：优先取该年度单独设置值，否则用账号默认值。"""
        if not uid:
            return 0.0
        row = self.query_one(
            "SELECT amount FROM user_targets WHERE user_id = ? AND year = ?", (uid, year))
        if row:
            return float(row["amount"] or 0)
        row = self.query_one("SELECT annual_target FROM users WHERE id = ?", (uid,))
        return float(row["annual_target"] or 0) if row else 0.0

    def set_user_target(self, uid: int, year: int, amount: float) -> None:
        self._execute(
            "INSERT INTO user_targets (user_id, year, amount, updated_at) VALUES (?,?,?,?)"
            " ON CONFLICT(user_id, year) DO UPDATE SET amount = excluded.amount,"
            " updated_at = excluded.updated_at",
            (uid, int(year), float(amount), now_str()),
        )
        self.recalc_bonuses()

    def target_rows(self, uid: int) -> list[dict]:
        return [dict(r) for r in self.query(
            "SELECT year, amount FROM user_targets WHERE user_id = ? ORDER BY year DESC",
            (uid,))]

    def ytd_amount(self, uid: int | None, year: int, exclude_pid: int | None = None) -> float:
        """年度口径累计业绩：不含已取消项目与单项目独立考核的项目。"""
        sql = (
            "SELECT COALESCE(SUM(amount), 0) AS s FROM projects"
            " WHERE COALESCE(owner_user_id, created_by) = ? AND assess_year = ?"
            " AND status != '已取消' AND assess_target IS NULL"
        )
        params: list = [uid or 0, int(year)]
        if exclude_pid:
            sql += " AND id != ?"
            params.append(exclude_pid)
        row = self.query_one(sql, params)
        return float(row["s"]) if row else 0.0

    def recalc_bonuses(self) -> None:
        """按业绩口径重算全部项目奖金。

        规则：
        1. 已取消项目不计业绩、不计奖金；
        2. 项目填了「单项承担业绩」的，独立考核：奖金 = max(0, 金额 - 单项业绩) × 比例，
           不参与年度累计；
        3. 其余项目按业绩归属人 + 年度累计，逐笔按创建时间排序计算增量：
           奖金 = [max(0, 累计后 - 承担业绩) - max(0, 累计前 - 承担业绩)] × 比例，
           即只有超出承担业绩的部分才计提。
        """
        rows = self.query(
            "SELECT id, amount, bonus_rate, status, assess_target, assess_year,"
            " owner_user_id, created_by, created_at FROM projects"
            " ORDER BY created_at ASC, id ASC"
        )
        cumulative: dict[tuple[int, int], float] = {}
        targets: dict[tuple[int, int], float] = {}
        updates: list[tuple[float, float, int]] = []
        default_year = dt.date.today().year

        for r in rows:
            amount = float(r["amount"] or 0)
            rate = float(r["bonus_rate"] or 0)
            if r["status"] == "已取消":
                updates.append((0.0, 0.0, int(r["id"])))
                continue
            assess_target = r["assess_target"]
            if assess_target is not None:
                base, bonus = calc_bonus_on_excess(amount, float(assess_target), rate)
            else:
                uid = int(r["owner_user_id"] or r["created_by"] or 0)
                year = int(r["assess_year"] or 0) or default_year
                key = (uid, year)
                if key not in targets:
                    targets[key] = self.get_target(uid, year)
                target = targets[key]
                before = cumulative.get(key, 0.0)
                after = before + amount
                base = max(0.0, after - target) - max(0.0, before - target)
                base = round(base, 2)
                bonus = round(base * rate / 100.0, 2)
                cumulative[key] = after
            updates.append((round(base, 2), round(bonus, 2), int(r["id"])))

        if not updates:
            return
        with self._lock:
            try:
                self.conn.executemany(
                    "UPDATE projects SET bonus_base = ?, bonus_amount = ? WHERE id = ?",
                    updates,
                )
                self.conn.commit()
            except sqlite3.Error as exc:
                raise DatabaseError(str(exc)) from exc

    def performance_summary(self, year: int, user_id: int | None = None,
                            is_admin: bool = False) -> list[dict[str, Any]]:
        """业绩考核汇总：每人一行（承担业绩 / 累计业绩 / 达成率 / 超额 / 奖金）。"""
        users = self.list_users()
        if not is_admin and user_id is not None:
            users = [u for u in users if int(u["id"]) == int(user_id)]
        rows = self.query(
            "SELECT COALESCE(owner_user_id, created_by) AS uid,"
            " COUNT(*) AS cnt,"
            " COALESCE(SUM(CASE WHEN status != '已取消' AND assess_target IS NULL"
            "   THEN amount ELSE 0 END), 0) AS achieved,"
            " COALESCE(SUM(CASE WHEN assess_target IS NOT NULL AND status != '已取消'"
            "   THEN 1 ELSE 0 END), 0) AS single_cnt,"
            " COALESCE(SUM(bonus_base), 0) AS base,"
            " COALESCE(SUM(bonus_amount), 0) AS bonus"
            " FROM projects WHERE assess_year = ? GROUP BY uid",
            (int(year),),
        )
        found = {int(r["uid"] or 0): dict(r) for r in rows}
        out = []
        for u in users:
            uid = int(u["id"])
            d = found.get(uid, {})
            achieved = float(d.get("achieved") or 0)
            target = self.get_target(uid, year)
            excess = max(0.0, achieved - target)
            rate = (achieved / target) if target > 0 else 0.0
            out.append({
                "uid": uid,
                "username": u["username"],
                "display_name": u.get("display_name") or u["username"],
                "role": u.get("role"),
                "is_active": u.get("is_active"),
                "target": target,
                "achieved": achieved,
                "excess": excess,
                "achieve_rate": rate,
                "bonus_base": float(d.get("base") or 0),
                "bonus": float(d.get("bonus") or 0),
                "projects": int(d.get("cnt") or 0),
                "single_projects": int(d.get("single_cnt") or 0),
            })
        out.sort(key=lambda x: (-x["achieved"], x["display_name"]))
        return out

    def performance_projects(self, uid: int, year: int) -> list[dict[str, Any]]:
        """某账号某年度的项目计算明细（按累计顺序）。"""
        rows = self.query(
            "SELECT id, seq_no, name, amount, bonus_rate, bonus_base, bonus_amount,"
            " status, assess_target, created_at FROM projects"
            " WHERE COALESCE(owner_user_id, created_by) = ? AND assess_year = ?"
            " ORDER BY created_at ASC, id ASC",
            (uid, int(year)),
        )
        return [dict(r) for r in rows]

    def available_years(self, kind: str = "projects") -> list[int]:
        """有数据的年度列表。

        projects：按项目业绩年度（assess_year）归集，与奖金计提口径一致。
        todos：按截止日期所在年度归集；没有截止日期的退回按创建时间所在年度，
               避免「无截止日期」的待办在任何年度里都查不到。
        """
        if kind == "todos":
            rows = self.query(
                "SELECT DISTINCT substr(COALESCE(NULLIF(due_date, ''), created_at), 1, 4)"
                " AS y FROM todos ORDER BY y DESC")
        elif kind == "payments":
            # 回款按实际回款日期归集；待回款还没有实际日期时退回预计日期
            rows = self.query(
                "SELECT DISTINCT substr(COALESCE(NULLIF(pay_date, ''),"
                " NULLIF(expected_date, ''), created_at), 1, 4) AS y"
                " FROM project_payments ORDER BY y DESC")
        else:
            rows = self.query("SELECT DISTINCT assess_year AS y FROM projects"
                              " WHERE assess_year IS NOT NULL ORDER BY y DESC")
        years: list[int] = []
        for r in rows:
            try:
                years.append(int(r["y"]))
            except (TypeError, ValueError):
                continue
        this = dt.date.today().year
        for y in (this, this - 1, this + 1):
            if y not in years:
                years.append(y)
        return sorted(set(years), reverse=True)

    # ---------------------------------------------------------------- 项目变更记录
    def _record_project_changes(
        self,
        project_id: int,
        project: dict | None,
        changes: list[tuple[str, object, object]],
        *,
        action: str = "修改",
        username: str = "",
        uid: int | None = None,
        note: str = "",
        batch_id: str | None = None,
    ) -> None:
        """写入字段级变更。记录失败不影响主业务，只静默跳过。"""
        if not changes:
            return
        ts = now_str()
        batch = batch_id or f"{ts}-{uid or 0}-{secrets.token_hex(3)}"
        meta = project or {}
        seq, name = meta.get("seq_no") or "", meta.get("name") or ""
        rows = []
        for field, old, new in changes:
            label = CHANGE_FIELD_META.get(field, (field, "text"))[0]
            rows.append((
                int(project_id), seq, name, batch, ts, uid, username or "", action,
                field, label,
                _change_value(field, old, self), _change_value(field, new, self),
                (note or "")[:500],
            ))
        try:
            with self._lock:
                assert self._conn is not None
                self._conn.executemany(
                    "INSERT INTO project_changes (project_id, project_seq, project_name,"
                    " batch_id, changed_at, changed_by, username, action, field,"
                    " field_label, old_value, new_value, note)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    rows,
                )
                self._conn.commit()
        except sqlite3.Error:
            pass

    def project_changes(self, pid: int, limit: int = 300) -> list[dict[str, Any]]:
        """读取某项目的变更历史（新到旧）。"""
        return [dict(r) for r in self.query(
            "SELECT * FROM project_changes WHERE project_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (int(pid), int(limit)),
        )]

    def clear_project_changes(self, pid: int) -> None:
        self._execute("DELETE FROM project_changes WHERE project_id = ?", (pid,))

    # ---------------------------------------------------------------- 项目
    def create_project(
        self,
        name: str,
        amount: float,
        bonus_rate: float,
        created_by: int,
        client: str = "",
        status: str = "进行中",
        owner_name: str = "",
        business_owner: str = "",
        business_contact: str = "",
        design_owner: str = "",
        design_contact: str = "",
        start_date: str = "",
        due_date: str = "",
        received_amount: float = 0.0,
        progress: int = 0,
        remark: str = "",
        seq_no: str = "",
        assess_year: int | None = None,
        owner_user_id: int | None = None,
        assess_target: float | None = None,
    ) -> int:
        name = (name or "").strip()
        if not name:
            raise DatabaseError("项目名称不能为空")
        if amount < 0:
            raise DatabaseError("项目金额不能为负数")
        if not (0 <= bonus_rate <= 100):
            raise DatabaseError("奖金比例应在 0 ~ 100 之间")
        if status not in PROJECT_STATUS:
            status = "进行中"
        seq_no = (seq_no or "").strip() or self.next_seq_no()
        ts = now_str()
        year = int(assess_year or 0) or dt.date.today().year
        owner = int(owner_user_id or created_by or 0) or None
        cur = self._execute(
            "INSERT INTO projects (seq_no, name, client, amount, bonus_rate, bonus_base,"
            " bonus_amount, status, owner_name, business_owner, business_contact,"
            " design_owner, design_contact, owner_user_id, assess_year, assess_target,"
            " start_date, due_date, received_amount, progress, remark,"
            " created_by, created_at, updated_at)"
            " VALUES (?,?,?,?,?,0,0,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                seq_no, name, client, amount, bonus_rate, status, owner_name,
                business_owner, business_contact, design_owner, design_contact,
                owner, year, assess_target, start_date, due_date, received_amount,
                max(0, min(100, int(progress))), remark, created_by, ts, ts,
            ),
        )
        new_id = int(cur.lastrowid)
        # 变更留痕：记录创建事件，后续每次修改都能在同一条时间线上看到
        urow = self.query_one("SELECT username FROM users WHERE id = ?", (created_by,))
        self._record_project_changes(
            new_id, {"seq_no": seq_no, "name": name}, [("name", "", name)],
            action="创建", username=(urow["username"] if urow else ""), uid=created_by)
        # 新建时若直接填了已回款金额，同步生成一条回款明细，保证两处口径一致
        if received_amount and float(received_amount) > 0:
            self.create_payment(
                new_id, "其他", float(received_amount), today_str(), "", "已回款",
                "项目创建时登记的初始回款", created_by)
        self.recalc_bonuses()
        return new_id

    def update_project(
        self,
        pid: int,
        *,
        change_note: str = "",
        changed_by: int | None = None,
        username: str = "",
        **fields,
    ) -> None:
        """更新项目并自动留下字段级变更记录。

        change_note / changed_by / username 为变更留痕元信息，不会被当作项目字段写入。
        """
        allowed = set(CHANGE_FIELD_META)
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        old_row = self.query_one("SELECT * FROM projects WHERE id = ?", (pid,))
        changes: list[tuple[str, object, object]] = []
        if old_row:
            old = dict(old_row)
            for k, new in updates.items():
                prev = old.get(k)
                if k in ("amount", "bonus_rate", "received_amount", "assess_target"):
                    try:
                        same = abs(float(prev or 0) - float(new or 0)) < 0.005
                    except (TypeError, ValueError):
                        same = str(prev) == str(new)
                else:
                    same = prev == new
                if not same:
                    changes.append((k, prev, new))

        sets, params = [], []
        for k, v in updates.items():
            sets.append(f"{k} = ?")
            params.append(v)
        sets.append("updated_at = ?")
        params.append(now_str())
        params.append(pid)
        self._execute(f"UPDATE projects SET {', '.join(sets)} WHERE id = ?", params)
        # 项目表单里直接改「已回款金额」时，用一条调整明细对齐回款台账
        if "received_amount" in updates and old_row:
            try:
                before_amt = float(old_row["received_amount"] or 0)
                after_amt = float(updates["received_amount"] or 0)
                delta = round(after_amt - before_amt, 2)
            except (TypeError, ValueError):
                delta = 0.0
            if abs(delta) >= 0.005:
                self._insert_adjustment(
                    pid, delta,
                    f"项目表单修改：{money(before_amt)} → {money(after_amt)}",
                    changed_by,
                )
        self.recalc_bonuses()
        if changes:
            self._record_project_changes(
                pid, old_row and dict(old_row), changes,
                action="修改", username=username, uid=changed_by, note=change_note)

    def delete_project(
        self, pid: int, *, username: str = "", uid: int | None = None
    ) -> None:
        old = self.query_one("SELECT seq_no, name FROM projects WHERE id = ?", (pid,))
        if old:
            self._record_project_changes(
                pid, dict(old), [("name", old["name"], "")],
                action="删除", username=username, uid=uid, note="项目已删除")
        self._execute("DELETE FROM projects WHERE id = ?", (pid,))
        self.recalc_bonuses()

    def get_project(self, pid: int) -> dict[str, Any] | None:
        row = self.query_one(
            "SELECT p.*, u.username AS creator FROM projects p"
            " LEFT JOIN users u ON u.id = p.created_by WHERE p.id = ?",
            (pid,),
        )
        return dict(row) if row else None

    def list_projects(
        self,
        user_id: int | None = None,
        is_admin: bool = False,
        keyword: str = "",
        status: str = "",
        sort_key: str = "created_at",
        desc: bool = True,
        year: int | None = None,
    ) -> list[dict[str, Any]]:
        where, params = [], []
        if not is_admin and user_id is not None:
            where.append("p.created_by = ?")
            params.append(user_id)
        if year:
            where.append("p.assess_year = ?")
            params.append(int(year))
        if status and status != "全部":
            where.append("p.status = ?")
            params.append(status)
        kw = (keyword or "").strip()
        if kw:
            where.append(
                "(p.name LIKE ? OR p.seq_no LIKE ? OR p.client LIKE ?"
                " OR p.owner_name LIKE ? OR p.remark LIKE ?"
                " OR p.business_owner LIKE ? OR p.business_contact LIKE ?"
                " OR p.design_owner LIKE ? OR p.design_contact LIKE ?)")
            like = f"%{kw}%"
            params.extend([like] * 9)
        sort_col = sort_key if sort_key in {
            "seq_no", "name", "amount", "bonus_rate", "bonus_base", "bonus_amount",
            "status", "created_at", "due_date", "progress", "received_amount",
            "assess_year", "business_owner", "business_contact", "design_owner",
            "design_contact",
        } else "created_at"
        order = "DESC" if desc else "ASC"
        sql = (
            "SELECT p.*, u.username AS creator FROM projects p"
            " LEFT JOIN users u ON u.id = p.created_by"
        )
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY p.{sort_col} {order}, p.id DESC"
        return [dict(r) for r in self.query(sql, params)]

    def project_options(self, user_id: int | None = None, is_admin: bool = False) -> list[dict]:
        sql = "SELECT id, seq_no, name, amount FROM projects"
        params: list = []
        if not is_admin and user_id is not None:
            sql += " WHERE created_by = ?"
            params.append(user_id)
        sql += " ORDER BY id DESC"
        return [dict(r) for r in self.query(sql, params)]

    def distinct_project_text(self, field: str, user_id: int | None = None,
                              is_admin: bool = False, limit: int = 300) -> list[str]:
        """取某个文本字段已经用过的值，用于输入建议。"""
        if field not in ("client", "owner_name", "business_owner", "business_contact",
                         "design_owner", "design_contact"):
            raise ValueError(f"不支持的字段：{field}")
        where = [f"{field} IS NOT NULL", f"TRIM({field}) <> ''"]
        params: list = []
        if not is_admin and user_id is not None:
            where.append("created_by = ?")
            params.append(user_id)
        rows = self.query(
            f"SELECT DISTINCT TRIM({field}) AS v FROM projects WHERE {' AND '.join(where)}"
            f" ORDER BY v COLLATE NOCASE LIMIT {int(limit)}",
            params,
        )
        return [str(r["v"]) for r in rows if r["v"]]

    # ---------------------------------------------------------------- 项目回款
    def _sync_project_received(self, pid: int) -> None:
        """按已到账明细重算项目「已回款金额」，避免两处口径不一致。"""
        row = self.query_one(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM project_payments"
            " WHERE project_id = ? AND status = '已回款'", (int(pid),))
        total = round(float(row["s"]) if row else 0.0, 2)
        self._execute(
            "UPDATE projects SET received_amount = ?, updated_at = ? WHERE id = ?",
            (total, now_str(), int(pid)),
        )

    def _insert_adjustment(self, pid: int, delta: float, note: str,
                           uid: int | None) -> None:
        """项目表单直接改已回款金额时的调整明细；delta 可为负数。"""
        ts = now_str()
        self._execute(
            "INSERT INTO project_payments (project_id, payment_type, amount, pay_date,"
            " expected_date, status, remark, created_by, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (int(pid), "其他", round(float(delta), 2), today_str(), "", "已回款",
             (note or "")[:300], uid, ts, ts),
        )
        self._sync_project_received(int(pid))

    def create_payment(
        self,
        project_id: int,
        payment_type: str,
        amount: float,
        pay_date: str = "",
        expected_date: str = "",
        status: str = "已回款",
        remark: str = "",
        created_by: int | None = None,
        ratio: float = 0,
        invoice_amount: float = 0,
    ) -> int:
        """新增一条回款记录（预付款 / 履约保证金 / 质保金 / 验收款 …）。"""
        pid = int(project_id)
        project = self.query_one("SELECT id, amount FROM projects WHERE id = ?", (pid,))
        if not project:
            raise DatabaseError("关联项目不存在，请先创建项目")
        ptype = (payment_type or "").strip() or "其他"
        if ptype not in PAYMENT_TYPES:
            ptype = "其他"
        st = (status or "").strip() or "已回款"
        if st not in PAYMENT_STATUS:
            st = "已回款"
        try:
            amt = round(float(amount or 0), 2)
        except (TypeError, ValueError) as exc:
            raise DatabaseError("回款金额必须是数字") from exc
        if amt <= 0:
            raise DatabaseError("回款金额必须大于 0")
        ratio_val = _clean_ratio(ratio)
        invoice = _clean_invoice(invoice_amount)
        if not invoice:
            # 未显式填开票金额时：有比例按「项目金额 × 比例」，无比例按回款金额
            invoice = (round(float(project["amount"] or 0) * ratio_val / 100.0, 2)
                       if ratio_val else amt)
        ts = now_str()
        cur = self._execute(
            "INSERT INTO project_payments (project_id, payment_type, amount, ratio,"
            " invoice_amount, pay_date, expected_date, status, remark, created_by,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, ptype, amt, ratio_val, invoice, (pay_date or "").strip(),
             (expected_date or "").strip(), st, (remark or "").strip(),
             created_by, ts, ts),
        )
        if st == "已回款":
            self._sync_project_received(pid)
        return int(cur.lastrowid)

    def update_payment(self, pid: int, **fields) -> None:
        allowed = {"payment_type", "amount", "pay_date", "expected_date", "status",
                   "remark", "ratio", "invoice_amount"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        old = self.query_one("SELECT * FROM project_payments WHERE id = ?", (int(pid),))
        if not old:
            return
        if "payment_type" in updates:
            ptype = str(updates["payment_type"] or "").strip()
            updates["payment_type"] = ptype if ptype in PAYMENT_TYPES else "其他"
        if "status" in updates:
            st = str(updates["status"] or "").strip()
            updates["status"] = st if st in PAYMENT_STATUS else "已回款"
        if "amount" in updates:
            try:
                amt = round(float(updates["amount"] or 0), 2)
            except (TypeError, ValueError) as exc:
                raise DatabaseError("回款金额必须是数字") from exc
            if amt <= 0:
                raise DatabaseError("回款金额必须大于 0")
            updates["amount"] = amt
        if "ratio" in updates:
            updates["ratio"] = _clean_ratio(updates["ratio"])
        if "invoice_amount" in updates:
            updates["invoice_amount"] = _clean_invoice(updates["invoice_amount"])
        sets, params = [], []
        for k, v in updates.items():
            sets.append(f"{k} = ?")
            params.append(v)
        sets.append("updated_at = ?")
        params.append(now_str())
        params.append(int(pid))
        self._execute(f"UPDATE project_payments SET {', '.join(sets)} WHERE id = ?", params)
        self._sync_project_received(int(old["project_id"]))

    def delete_payment(self, pid: int) -> None:
        old = self.query_one("SELECT project_id FROM project_payments WHERE id = ?", (int(pid),))
        if not old:
            return
        self._execute("DELETE FROM project_payments WHERE id = ?", (int(pid),))
        self._sync_project_received(int(old["project_id"]))

    def list_payments(
        self,
        user_id: int | None = None,
        is_admin: bool = False,
        keyword: str = "",
        project_id: int | None = None,
        payment_type: str = "",
        status: str = "",
        year: int | None = None,
    ) -> list[dict[str, Any]]:
        where, params = [], []
        if not is_admin and user_id is not None:
            where.append("p.created_by = ?")
            params.append(user_id)
        if project_id:
            where.append("pp.project_id = ?")
            params.append(int(project_id))
        if payment_type and payment_type != "全部":
            where.append("pp.payment_type = ?")
            params.append(payment_type)
        if status and status != "全部":
            where.append("pp.status = ?")
            params.append(status)
        if year:
            # 回款按实际到账日期归集；待回款还没有到账日期时用预计日期
            where.append(
                "substr(COALESCE(NULLIF(pp.pay_date, ''),"
                " NULLIF(pp.expected_date, ''), pp.created_at), 1, 4) = ?")
            params.append(str(int(year)))
        kw = (keyword or "").strip()
        if kw:
            where.append("(p.name LIKE ? OR p.seq_no LIKE ? OR p.client LIKE ?"
                         " OR pp.remark LIKE ? OR pp.payment_type LIKE ?)")
            like = f"%{kw}%"
            params.extend([like] * 5)
        sql = (
            "SELECT pp.*, p.name AS project_name, p.seq_no AS project_seq,"
            " p.client AS client, p.amount AS project_amount,"
            " COALESCE((SELECT SUM(x.amount) FROM project_payments x"
            "  WHERE x.project_id = pp.project_id AND x.status = '已回款'), 0)"
            " AS project_received,"
            " CASE WHEN COALESCE(p.amount, 0) > 0 THEN ROUND("
            "  COALESCE((SELECT SUM(x.amount) FROM project_payments x"
            "   WHERE x.project_id = pp.project_id AND x.status = '已回款'), 0)"
            "  * 100.0 / p.amount, 2) ELSE 0 END AS project_progress,"
            " u.username AS creator FROM project_payments pp"
            " LEFT JOIN projects p ON p.id = pp.project_id"
            " LEFT JOIN users u ON u.id = pp.created_by"
        )
        if where:
            sql += " WHERE " + " AND ".join(where)
        # 待回款排在最前，方便跟进；其余按登记时间倒序
        sql += " ORDER BY CASE pp.status WHEN '待回款' THEN 0 ELSE 1 END, pp.id DESC"
        return [dict(r) for r in self.query(sql, params)]

    def payment_summary(self, rows: list[dict] | None = None, **filters) -> dict[str, Any]:
        """回款汇总：已到账 / 待回款 / 笔数 / 分类型统计。

        直接传 rows 可对当前筛选结果做汇总；否则按 filters 重新查询。
        """
        data = rows if rows is not None else self.list_payments(**filters)
        received = round(sum(float(r.get("amount") or 0) for r in data
                             if r.get("status") == "已回款"), 2)
        pending = round(sum(float(r.get("amount") or 0) for r in data
                            if r.get("status") == "待回款"), 2)
        by_type: dict[str, dict[str, float | int]] = {
            t: {"received": 0.0, "pending": 0.0, "count": 0} for t in PAYMENT_TYPES
        }
        for r in data:
            t = r.get("payment_type") or "其他"
            bucket = by_type.setdefault(t, {"received": 0.0, "pending": 0.0, "count": 0})
            amt = float(r.get("amount") or 0)
            bucket["count"] = int(bucket["count"]) + 1
            if r.get("status") == "待回款":
                bucket["pending"] = round(float(bucket["pending"]) + amt, 2)
            else:
                bucket["received"] = round(float(bucket["received"]) + amt, 2)
        return {
            "received": received,
            "pending": pending,
            "total": round(received + pending, 2),
            "invoice": round(sum(float(r.get("invoice_amount") or 0) for r in data), 2),
            "count": len(data),
            "received_count": sum(1 for r in data if r.get("status") == "已回款"),
            "pending_count": sum(1 for r in data if r.get("status") == "待回款"),
            "by_type": by_type,
        }

    def project_payment_progress(self, pid: int) -> dict[str, float]:
        """单个项目的回款进度：累计已到账 / 项目金额。"""
        row = self.query_one(
            "SELECT p.amount AS project_amount,"
            " COALESCE(SUM(CASE WHEN pp.status = '已回款' THEN pp.amount ELSE 0 END), 0)"
            " AS received,"
            " COALESCE(SUM(CASE WHEN pp.status = '待回款' THEN pp.amount ELSE 0 END), 0)"
            " AS pending,"
            " COALESCE(SUM(pp.invoice_amount), 0) AS invoice"
            " FROM projects p LEFT JOIN project_payments pp ON pp.project_id = p.id"
            " WHERE p.id = ? GROUP BY p.id", (int(pid),))
        if not row:
            return {"project_amount": 0.0, "received": 0.0, "pending": 0.0,
                    "invoice": 0.0, "progress": 0.0}
        amount = round(float(row["project_amount"] or 0), 2)
        received = round(float(row["received"] or 0), 2)
        progress = round(received * 100.0 / amount, 2) if amount > 0 else 0.0
        return {
            "project_amount": amount,
            "received": received,
            "pending": round(float(row["pending"] or 0), 2),
            "invoice": round(float(row["invoice"] or 0), 2),
            "progress": min(progress, 100.0),
        }

    def upcoming_payments(self, user_id=None, is_admin=False,
                          limit: int = 5) -> list[dict[str, Any]]:
        """待回款计划：预计日期近的排前面，便于仪表盘提醒。"""
        cond, params = " WHERE pp.status = '待回款'", []
        if not is_admin and user_id is not None:
            cond += " AND p.created_by = ?"
            params.append(user_id)
        rows = self.query(
            "SELECT pp.*, p.name AS project_name, p.seq_no AS project_seq"
            " FROM project_payments pp"
            " LEFT JOIN projects p ON p.id = pp.project_id" + cond +
            " ORDER BY CASE WHEN pp.expected_date IS NULL OR pp.expected_date = ''"
            " THEN 1 ELSE 0 END, pp.expected_date ASC, pp.id ASC LIMIT ?",
            params + [int(limit)],
        )
        return [dict(r) for r in rows]

    def payment_years(self) -> list[int]:
        """回款筛选可用的年度（复用 available_years 的回款口径）。"""
        return self.available_years("payments")

    # ---------------------------------------------------------------- 待办
    def create_todo(
        self,
        title: str,
        created_by: int,
        detail: str = "",
        project_id: int | None = None,
        priority: str = "中",
        due_date: str = "",
        status: str = "待办",
    ) -> int:
        title = (title or "").strip()
        if not title:
            raise DatabaseError("待办标题不能为空")
        cur = self._execute(
            "INSERT INTO todos (title, detail, project_id, priority, status, due_date,"
            " created_by, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (title, detail, project_id, priority, status, due_date, created_by, now_str()),
        )
        return int(cur.lastrowid)

    def update_todo(self, tid: int, **fields) -> None:
        allowed = {"title", "detail", "project_id", "priority", "status", "due_date"}
        sets, params = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k} = ?")
                params.append(v)
        if fields.get("status") == "已完成":
            sets.append("completed_at = ?")
            params.append(now_str())
        elif fields.get("status") in {"待办", "进行中"}:
            sets.append("completed_at = NULL")
        if not sets:
            return
        params.append(tid)
        self._execute(f"UPDATE todos SET {', '.join(sets)} WHERE id = ?", params)

    def delete_todo(self, tid: int) -> None:
        self._execute("DELETE FROM todos WHERE id = ?", (tid,))

    def list_todos(
        self,
        user_id: int | None = None,
        is_admin: bool = False,
        keyword: str = "",
        status: str = "",
        priority: str = "",
        year: int | None = None,
    ) -> list[dict[str, Any]]:
        where, params = [], []
        if not is_admin and user_id is not None:
            where.append("t.created_by = ?")
            params.append(user_id)
        if year:
            # 年度口径：截止日期所在年；无截止日期时退回创建时间所在年
            where.append(
                "substr(COALESCE(NULLIF(t.due_date, ''), t.created_at), 1, 4) = ?")
            params.append(str(int(year)))
        if status and status != "全部":
            where.append("t.status = ?")
            params.append(status)
        if priority and priority != "全部":
            where.append("t.priority = ?")
            params.append(priority)
        kw = (keyword or "").strip()
        if kw:
            where.append("(t.title LIKE ? OR t.detail LIKE ?)")
            params.extend([f"%{kw}%", f"%{kw}%"])
        sql = (
            "SELECT t.*, p.name AS project_name, p.seq_no AS project_seq,"
            " u.username AS creator FROM todos t"
            " LEFT JOIN projects p ON p.id = t.project_id"
            " LEFT JOIN users u ON u.id = t.created_by"
        )
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += (
            " ORDER BY CASE t.status WHEN '进行中' THEN 0 WHEN '待办' THEN 1 ELSE 2 END,"
            " CASE t.priority WHEN '高' THEN 0 WHEN '中' THEN 1 ELSE 2 END,"
            " t.due_date = '', t.due_date ASC, t.id DESC"
        )
        return [dict(r) for r in self.query(sql, params)]

    # ---------------------------------------------------------------- 统计
    def stats(self, user_id: int | None = None, is_admin: bool = False,
              year: int | None = None) -> dict[str, Any]:
        # year 为空表示全部年度；给定时项目类指标只统计该业绩年度
        conds, params = [], []
        if not is_admin and user_id is not None:
            conds.append("created_by = ?")
            params.append(user_id)
        if year:
            conds.append("assess_year = ?")
            params.append(int(year))
        cond = (" WHERE " + " AND ".join(conds)) if conds else ""
        row = dict(self.query_one(
            "SELECT COUNT(*) AS total,"
            " COALESCE(SUM(amount),0) AS amount,"
            " COALESCE(SUM(bonus_base),0) AS bonus_base,"
            " COALESCE(SUM(bonus_amount),0) AS bonus,"
            " COALESCE(SUM(received_amount),0) AS received,"
            " COALESCE(SUM(CASE WHEN status='进行中' THEN 1 ELSE 0 END),0) AS doing,"
            " COALESCE(SUM(CASE WHEN status='已完成' THEN 1 ELSE 0 END),0) AS done,"
            " COALESCE(SUM(CASE WHEN status='未开始' THEN 1 ELSE 0 END),0) AS todo_cnt"
            f" FROM projects{cond}",
            params,
        ) or {})
        tcond, tparams = "", []
        if not is_admin and user_id is not None:
            tcond = " WHERE created_by = ?"
            tparams = [user_id]
        trow = dict(self.query_one(
            "SELECT COUNT(*) AS total,"
            " COALESCE(SUM(CASE WHEN status!='已完成' THEN 1 ELSE 0 END),0) AS open_cnt,"
            " COALESCE(SUM(CASE WHEN status='已完成' THEN 1 ELSE 0 END),0) AS done_cnt,"
            " COALESCE(SUM(CASE WHEN status!='已完成' AND due_date!='' AND due_date < ? THEN 1 ELSE 0 END),0) AS overdue"
            f" FROM todos{tcond}",
            [today_str()] + tparams,
        ) or {})
        # 业绩口径统计：未指定年度时按当前年度
        yscope = int(year) if year else dt.date.today().year
        uids = self.visible_user_ids(user_id, is_admin)
        year_target = sum(self.get_target(u, yscope) for u in uids)
        placeholders = ",".join("?" for _ in uids) or "NULL"
        yrow = self.query_one(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM projects"
            " WHERE assess_year = ? AND status != '已取消' AND assess_target IS NULL"
            f" AND COALESCE(owner_user_id, created_by) IN ({placeholders})",
            [yscope] + list(uids),
        ) if uids else None
        year_achieved = float(yrow["s"]) if yrow else 0.0
        return {
            "year": yscope,
            "scope_year": int(year) if year else None,
            "year_target": year_target,
            "year_achieved": year_achieved,
            "year_excess": max(0.0, year_achieved - year_target),
            "projects": int(row.get("total", 0) or 0),
            "amount": float(row.get("amount", 0) or 0),
            "bonus_base": float(row.get("bonus_base", 0) or 0),
            "bonus": float(row.get("bonus", 0) or 0),
            "received": float(row.get("received", 0) or 0),
            "doing": int(row.get("doing", 0) or 0),
            "done": int(row.get("done", 0) or 0),
            "not_started": int(row.get("todo_cnt", 0) or 0),
            "todos": int(trow.get("total", 0) or 0),
            "todos_open": int(trow.get("open_cnt", 0) or 0),
            "todos_done": int(trow.get("done_cnt", 0) or 0),
            "todos_overdue": int(trow.get("overdue", 0) or 0),
        }

    def visible_user_ids(self, user_id: int | None, is_admin: bool) -> list[int]:
        if is_admin:
            return [int(u["id"]) for u in self.list_users()]
        return [int(user_id)] if user_id else []

    def status_distribution(self, user_id=None, is_admin=False,
                            year: int | None = None) -> list[tuple[str, int]]:
        conds, params = [], []
        if not is_admin and user_id is not None:
            conds.append("created_by = ?")
            params.append(user_id)
        if year:
            conds.append("assess_year = ?")
            params.append(int(year))
        cond = (" WHERE " + " AND ".join(conds)) if conds else ""
        rows = self.query(
            f"SELECT status, COUNT(*) AS c FROM projects{cond} GROUP BY status", params
        )
        found = {r["status"]: int(r["c"]) for r in rows}
        return [(s, found.get(s, 0)) for s in PROJECT_STATUS]

    def monthly_trend(self, months: int = 6, user_id=None, is_admin=False,
                      year: int | None = None) -> list[tuple[str, float]]:
        cond, params = "", []
        if not is_admin and user_id is not None:
            cond = " AND created_by = ?"
            params = [user_id]
        result: list[tuple[str, float]] = []
        if year:
            # 指定年度：固定 12 个月
            buckets = [dt.date(int(year), m, 1) for m in range(1, 13)]
        else:
            today = dt.date.today().replace(day=1)
            buckets = []
            for i in range(months - 1, -1, -1):
                y, m = today.year, today.month - i
                while m <= 0:
                    m += 12
                    y -= 1
                buckets.append(dt.date(y, m, 1))
        for start in buckets:
            m = start.month
            end = dt.date(start.year + (m == 12), (m % 12) + 1, 1)
            row = self.query_one(
                "SELECT COALESCE(SUM(amount),0) AS s FROM projects"
                f" WHERE created_at >= ? AND created_at < ?{cond}",
                [start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")] + params,
            )
            result.append((f"{m}月", float(row["s"]) if row else 0.0))
        return result

    def overdue_todos(self, user_id=None, is_admin=False, limit: int = 8) -> list[dict]:
        cond = " WHERE t.status != '已完成' AND t.due_date != '' AND t.due_date < ?"
        params: list = [today_str()]
        if not is_admin and user_id is not None:
            cond += " AND t.created_by = ?"
            params.append(user_id)
        rows = self.query(
            "SELECT t.*, p.name AS project_name FROM todos t"
            " LEFT JOIN projects p ON p.id = t.project_id" + cond +
            " ORDER BY t.due_date ASC LIMIT ?",
            params + [limit],
        )
        return [dict(r) for r in rows]

    # ---------------------------------------------------------------- 日志
    def log(self, username: str, action: str, detail: str = "") -> None:
        try:
            self._execute(
                "INSERT INTO audit_logs (username, action, detail, created_at) VALUES (?,?,?,?)",
                (username, action, detail, now_str()),
            )
        except Exception:
            pass

    def list_logs(self, limit: int = 200) -> list[dict]:
        return [
            dict(r)
            for r in self.query(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            )
        ]

    # ---------------------------------------------------------------- 设置
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.query_one("SELECT value FROM app_settings WHERE key = ?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self._execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


DB = Database()
