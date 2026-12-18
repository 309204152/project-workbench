"""核心业务逻辑自动化测试（不依赖界面）。"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import calc_bonus, money
from app.db import DB, Database, DatabaseError, hash_password, verify_password


class TestPassword(unittest.TestCase):
    def test_hash_and_verify(self):
        h, salt = hash_password("admin123")
        self.assertTrue(verify_password("admin123", h, salt))
        self.assertFalse(verify_password("admin124", h, salt))
        # 相同密码不同盐应产生不同哈希
        h2, salt2 = hash_password("admin123")
        self.assertNotEqual(h, h2)
        self.assertNotEqual(salt, salt2)


class TestBonus(unittest.TestCase):
    def test_calc(self):
        self.assertAlmostEqual(calc_bonus(100000, 5), 5000.0)
        self.assertAlmostEqual(calc_bonus(123456.78, 8.5), 10493.83, places=2)
        self.assertAlmostEqual(calc_bonus(0, 10), 0.0)
        self.assertEqual(calc_bonus("abc", 5), 0.0)
        self.assertEqual(money(1234567.891), "1,234,567.89")


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        os.unlink(self.tmp.name)
        self.db = Database(self.tmp.name)
        self.db.connect()
        self.admin_id = self.db.create_user("admin", "admin123", "管理员", "admin")
        self.user_id = self.db.create_user("zhang", "pass1234", "张三", "user")

    def tearDown(self):
        self.db.close()
        try:
            os.unlink(self.tmp.name)
        except OSError:
            pass

    # -- 用户 -------------------------------------------------------
    def test_auth(self):
        u = self.db.authenticate("admin", "admin123")
        self.assertIsNotNone(u)
        self.assertEqual(u["role"], "admin")
        self.assertIsNone(self.db.authenticate("admin", "wrong"))
        self.assertIsNone(self.db.authenticate("nobody", "admin123"))

    def test_duplicate_user(self):
        with self.assertRaises(DatabaseError):
            self.db.create_user("admin", "another123")

    def test_short_password(self):
        with self.assertRaises(DatabaseError):
            self.db.create_user("short", "123")

    def test_disabled_user_cannot_login(self):
        self.db.update_user(self.user_id, is_active=False)
        with self.assertRaises(DatabaseError):
            self.db.authenticate("zhang", "pass1234")

    def test_cannot_delete_last_admin(self):
        with self.assertRaises(DatabaseError):
            self.db.delete_user(self.admin_id)

    # -- 项目 -------------------------------------------------------
    def test_create_and_bonus(self):
        pid = self.db.create_project("官网开发", 200000, 5, self.user_id,
                                     client="示例客户")
        p = self.db.get_project(pid)
        self.assertEqual(p["name"], "官网开发")
        self.assertAlmostEqual(p["bonus_amount"], 10000.0)
        self.assertTrue(p["seq_no"].startswith("XM-"))
        self.assertRegex(p["seq_no"], r"^XM-\d{4}-\d{4}$")

    def test_seq_increment(self):
        a = self.db.create_project("A", 1000, 5, self.user_id)
        b = self.db.create_project("B", 2000, 5, self.user_id)
        sa = self.db.get_project(a)["seq_no"]
        sb = self.db.get_project(b)["seq_no"]
        self.assertEqual(int(sb.rsplit("-", 1)[1]), int(sa.rsplit("-", 1)[1]) + 1)

    def test_update_recalculates_bonus(self):
        pid = self.db.create_project("A", 100000, 5, self.user_id)
        self.db.update_project(pid, amount=300000, bonus_rate=8)
        p = self.db.get_project(pid)
        self.assertAlmostEqual(p["bonus_amount"], 24000.0)
        # 只改比例也应重算
        self.db.update_project(pid, bonus_rate=10)
        self.assertAlmostEqual(self.db.get_project(pid)["bonus_amount"], 30000.0)

    def test_invalid_project(self):
        with self.assertRaises(DatabaseError):
            self.db.create_project("", 100, 5, self.user_id)
        with self.assertRaises(DatabaseError):
            self.db.create_project("负值", -100, 5, self.user_id)
        with self.assertRaises(DatabaseError):
            self.db.create_project("比例越界", 100, 150, self.user_id)

    def test_owner_contact_fields(self):
        """商务 / 设计负责人及联系方式随创建、读取、更新正确落库。"""
        pid = self.db.create_project(
            "负责人字段测试", 100000, 5, self.user_id,
            business_owner="王敏", business_contact="13800001001",
            design_owner="李设计", design_contact="lisi@example.com",
        )
        p = self.db.get_project(pid)
        self.assertEqual(p["business_owner"], "王敏")
        self.assertEqual(p["business_contact"], "13800001001")
        self.assertEqual(p["design_owner"], "李设计")
        self.assertEqual(p["design_contact"], "lisi@example.com")

        self.db.update_project(pid, business_contact="13300002222", design_owner="张设计")
        p = self.db.get_project(pid)
        self.assertEqual(p["business_contact"], "13300002222")
        self.assertEqual(p["design_owner"], "张设计")
        # 其他字段不应被更新语句破坏
        self.assertEqual(p["business_owner"], "王敏")
        self.assertEqual(p["design_contact"], "lisi@example.com")

        # 关键字搜索覆盖新字段
        rows = self.db.list_projects(self.user_id, False, keyword="王敏")
        self.assertEqual(len(rows), 1)
        rows = self.db.list_projects(self.user_id, False, keyword="lisi@example.com")
        self.assertEqual(len(rows), 1)

    def test_owner_contact_fields_default_empty(self):
        """不填新字段时应为空字符串，不影响奖金与旧调用。"""
        pid = self.db.create_project("默认字段", 50000, 5, self.user_id)
        p = self.db.get_project(pid)
        self.assertEqual(p["business_owner"], "")
        self.assertEqual(p["business_contact"], "")
        self.assertEqual(p["design_owner"], "")
        self.assertEqual(p["design_contact"], "")
        self.assertAlmostEqual(p["bonus_amount"], 2500.0)

    def test_migration_adds_owner_contact_columns(self):
        """模拟 v1.1.10 旧库：缺列时升级应补齐且不丢数据。"""
        import sqlite3
        old = tempfile.mktemp(suffix=".db")
        con = sqlite3.connect(old)
        con.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " username TEXT, display_name TEXT, pwd_hash TEXT, salt TEXT,"
            " role TEXT, is_active INTEGER, created_at TEXT, last_login TEXT)")
        con.execute(
            "CREATE TABLE user_targets (user_id INTEGER, year INTEGER,"
            " amount REAL, updated_at TEXT, PRIMARY KEY (user_id, year))")
        con.execute(
            "CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " seq_no TEXT, name TEXT, client TEXT, amount REAL, bonus_rate REAL,"
            " bonus_base REAL, bonus_amount REAL, status TEXT, owner_name TEXT,"
            " owner_user_id INTEGER, assess_year INTEGER, assess_target REAL,"
            " start_date TEXT, due_date TEXT, received_amount REAL, progress INTEGER,"
            " remark TEXT, created_by INTEGER, created_at TEXT, updated_at TEXT)")
        con.execute(
            "INSERT INTO projects (seq_no, name, amount, bonus_rate, status, created_at)"
            " VALUES ('XM-2025-0001','旧项目',1000,5,'进行中','2025-01-01 00:00:00')")
        con.commit()
        con.close()

        db = Database(old)
        try:
            db.connect()
            cols = db._column_names("projects")
            for name in ("business_owner", "business_contact",
                         "design_owner", "design_contact"):
                self.assertIn(name, cols)
            p = db.get_project(1)
            self.assertEqual(p["name"], "旧项目")
            self.assertEqual(p["business_owner"], "")
        finally:
            db.close()
            try:
                os.unlink(old)
            except OSError:
                pass

    def test_project_change_history(self):
        """金额、项目负责人等改动应逐字段留痕，并记录原因与操作人。"""
        pid = self.db.create_project(
            "变更测试", 200000, 5, self.user_id,
            client="甲客户", owner_name="王经理")
        created = self.db.project_changes(pid)
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["action"], "创建")
        self.assertEqual(created[0]["new_value"], "变更测试")

        self.db.update_project(
            pid, amount=280000, owner_name="李经理", bonus_rate=6,
            change_note="客户追加预算并更换项目经理",
            changed_by=self.user_id, username="zhang")
        rows = self.db.project_changes(pid)
        updates = [r for r in rows if r["action"] == "修改"]
        self.assertEqual(len(updates), 3)
        by_field = {r["field"]: r for r in updates}
        self.assertEqual(by_field["amount"]["old_value"], "¥ 200,000.00")
        self.assertEqual(by_field["amount"]["new_value"], "¥ 280,000.00")
        self.assertEqual(by_field["owner_name"]["old_value"], "王经理")
        self.assertEqual(by_field["owner_name"]["new_value"], "李经理")
        self.assertEqual(by_field["bonus_rate"]["new_value"], "6%")
        self.assertTrue(all(r["note"] == "客户追加预算并更换项目经理" for r in updates))
        self.assertTrue(all(r["username"] == "zhang" for r in updates))
        self.assertEqual(len({r["batch_id"] for r in updates}), 1)

    def test_unchanged_fields_not_recorded(self):
        pid = self.db.create_project("无变更测试", 100000, 5, self.user_id)
        before = len(self.db.project_changes(pid))
        self.db.update_project(pid, amount=100000, bonus_rate=5)
        self.assertEqual(len(self.db.project_changes(pid)), before)
        self.db.update_project(pid, amount=100000.001)
        self.assertEqual(len(self.db.project_changes(pid)), before)

    def test_delete_project_change_kept(self):
        pid = self.db.create_project("删除留痕", 100000, 5, self.user_id)
        self.db.delete_project(pid, username="admin", uid=self.admin_id)
        rows = self.db.project_changes(pid)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["action"], "删除")
        self.assertEqual(rows[0]["username"], "admin")
        self.assertEqual(rows[0]["old_value"], "删除留痕")

    def test_permission_isolation(self):
        self.db.create_project("张三的项目", 1000, 5, self.user_id)
        self.db.create_project("管理员的项目", 2000, 5, self.admin_id)
        user_rows = self.db.list_projects(self.user_id, is_admin=False)
        admin_rows = self.db.list_projects(self.admin_id, is_admin=True)
        self.assertEqual(len(user_rows), 1)
        self.assertEqual(user_rows[0]["name"], "张三的项目")
        self.assertEqual(len(admin_rows), 2)

    def test_search_and_filter(self):
        self.db.create_project("本地官网", 1000, 5, self.user_id, status="进行中")
        self.db.create_project("小程序改造", 2000, 5, self.user_id, status="已完成")
        self.assertEqual(len(self.db.list_projects(self.user_id, False, keyword="官网")), 1)
        self.assertEqual(
            len(self.db.list_projects(self.user_id, False, status="已完成")), 1)

    def test_sort(self):
        self.db.create_project("小", 100, 5, self.user_id)
        self.db.create_project("大", 9000, 5, self.user_id)
        rows = self.db.list_projects(self.user_id, False, sort_key="amount", desc=True)
        self.assertEqual(rows[0]["amount"], 9000)

    # -- 待办 -------------------------------------------------------
    def test_todo_lifecycle(self):
        pid = self.db.create_project("A", 1000, 5, self.user_id)
        tid = self.db.create_todo("写方案", self.user_id, project_id=pid,
                                  priority="高", due_date="2026-01-01")
        rows = self.db.list_todos(self.user_id, False)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["project_name"], "A")
        self.db.update_todo(tid, status="已完成")
        self.assertIsNotNone(self.db.list_todos(self.user_id, False)[0]["completed_at"])
        self.db.update_todo(tid, status="待办")
        self.assertIsNone(self.db.list_todos(self.user_id, False)[0]["completed_at"])
        self.db.delete_todo(tid)
        self.assertEqual(len(self.db.list_todos(self.user_id, False)), 0)

    def test_overdue_detection(self):
        past = (dt.date.today() - dt.timedelta(days=3)).isoformat()
        self.db.create_todo("逾期任务", self.user_id, due_date=past)
        self.db.create_todo("未来任务", self.user_id,
                            due_date=(dt.date.today() + dt.timedelta(days=3)).isoformat())
        stats = self.db.stats(self.user_id, False)
        self.assertEqual(stats["todos_overdue"], 1)
        self.assertEqual(stats["todos_open"], 2)
        self.assertEqual(len(self.db.overdue_todos(self.user_id, False)), 1)

    # -- 统计 -------------------------------------------------------
    def test_stats(self):
        self.db.create_project("A", 100000, 5, self.user_id, status="进行中",
                               received_amount=30000)
        self.db.create_project("B", 200000, 10, self.user_id, status="已完成",
                               received_amount=200000)
        s = self.db.stats(self.user_id, False)
        self.assertEqual(s["projects"], 2)
        self.assertAlmostEqual(s["amount"], 300000)
        self.assertAlmostEqual(s["bonus"], 25000.0)   # 5000 + 20000
        self.assertAlmostEqual(s["received"], 230000)
        self.assertEqual(s["doing"], 1)
        self.assertEqual(s["done"], 1)

    def test_status_distribution(self):
        self.db.create_project("A", 1000, 5, self.user_id, status="进行中")
        self.db.create_project("B", 1000, 5, self.user_id, status="已完成")
        dist = dict(self.db.status_distribution(self.user_id, False))
        self.assertEqual(dist["进行中"], 1)
        self.assertEqual(dist["已完成"], 1)
        self.assertEqual(dist["未开始"], 0)

    def test_monthly_trend(self):
        self.db.create_project("A", 50000, 5, self.user_id)
        trend = self.db.monthly_trend(6, self.user_id, False)
        self.assertEqual(len(trend), 6)
        self.assertAlmostEqual(sum(v for _, v in trend), 50000)

    # -- 项目回款 ---------------------------------------------------
    def test_payment_lifecycle(self):
        pid = self.db.create_project("回款测试项目", 500000, 5, self.user_id)
        p1 = self.db.create_payment(
            pid, "预付款", 100000, "2026-01-10", "", "已回款", "首付款", self.user_id)
        self.db.create_payment(
            pid, "履约保证金", 50000, "", "2026-12-31", "待回款", "待验收", self.user_id)
        self.assertEqual(self.db.get_project(pid)["received_amount"], 100000)
        s = self.db.payment_summary()
        self.assertEqual(s["received"], 100000)
        self.assertEqual(s["pending"], 50000)
        self.assertEqual(s["by_type"]["预付款"]["received"], 100000)
        self.assertEqual(s["by_type"]["履约保证金"]["pending"], 50000)
        # 组合筛选
        self.assertEqual(len(self.db.list_payments(payment_type="预付款")), 1)
        self.assertEqual(len(self.db.list_payments(status="待回款")), 1)
        self.assertEqual(len(self.db.list_payments(year=2026)), 2)
        self.assertEqual(len(self.db.list_payments(keyword="首付款")), 1)
        # 待回款转已回款 → 项目汇总同步
        self.db.update_payment(p1 + 1, status="已回款", pay_date="2026-02-01")
        self.assertEqual(self.db.get_project(pid)["received_amount"], 150000)
        self.assertEqual(len(self.db.upcoming_payments()), 0)
        # 删除 → 汇总重算
        self.db.delete_payment(p1)
        self.assertEqual(self.db.get_project(pid)["received_amount"], 50000)

    def test_payment_sync_with_project_form(self):
        pid = self.db.create_project("表单联动项目", 300000, 5, self.user_id)
        self.assertEqual(self.db.get_project(pid)["received_amount"], 0)
        self.db.update_project(pid, received_amount=80000)
        rows = self.db.list_payments(project_id=pid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 80000)
        self.assertEqual(self.db.get_project(pid)["received_amount"], 80000)
        # 从表单调小金额 → 生成负数调整明细
        self.db.update_project(pid, received_amount=50000)
        rows = self.db.list_payments(project_id=pid)
        self.assertEqual(len(rows), 2)
        self.assertLess(rows[0]["amount"], 0)
        self.assertEqual(self.db.get_project(pid)["received_amount"], 50000)

    def test_payment_migration_from_legacy(self):
        pid = self.db.create_project("老库项目", 200000, 5, self.user_id,
                                     received_amount=60000)
        self.assertEqual(len(self.db.list_payments(project_id=pid)), 1)
        # 模拟老数据库：只有项目表里的金额，没有任何回款明细
        self.db._execute("DELETE FROM project_payments")
        self.db.close()
        self.db.connect()
        rows = self.db.list_payments(project_id=pid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 60000)
        self.assertEqual(rows[0]["payment_type"], "其他")
        self.assertIn("历史数据迁移", rows[0]["remark"])
        self.assertEqual(self.db.get_project(pid)["received_amount"], 60000)

    def test_payment_permission_isolation(self):
        pid_a = self.db.create_project("我的项目", 100000, 5, self.user_id)
        pid_b = self.db.create_project("他人项目", 100000, 5, self.admin_id)
        self.db.create_payment(pid_a, "验收款", 20000, "2026-03-01", "", "已回款",
                               created_by=self.user_id)
        self.db.create_payment(pid_b, "验收款", 30000, "2026-03-01", "", "已回款",
                               created_by=self.admin_id)
        mine = self.db.list_payments(self.user_id, is_admin=False)
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["project_id"], pid_a)
        self.assertEqual(len(self.db.list_payments(self.admin_id, is_admin=True)), 2)

    def test_payment_ratio_and_invoice(self):
        pid = self.db.create_project("比例项目", 400000, 5, self.user_id)
        p1 = self.db.create_payment(
            pid, "预付款", 120000, pay_date="2026-01-01", status="已回款",
            ratio=30, invoice_amount=120000, created_by=self.user_id)
        p2 = self.db.create_payment(
            pid, "验收款", 80000, pay_date="2026-02-01", status="已回款",
            ratio=20, created_by=self.user_id)
        r1 = next(r for r in self.db.list_payments() if r["id"] == p1)
        r2 = next(r for r in self.db.list_payments() if r["id"] == p2)
        self.assertEqual(r1["ratio"], 30)
        self.assertEqual(r1["invoice_amount"], 120000)
        # 未显式给开票金额时，按「项目金额 × 比例」兜底
        self.assertEqual(r2["invoice_amount"], 80000)
        self.assertEqual(self.db.payment_summary()["invoice"], 200000)
        prog = self.db.project_payment_progress(pid)
        self.assertEqual(prog["progress"], 50.0)
        self.assertEqual(prog["received"], 200000)
        self.db.update_payment(p1, ratio=25, invoice_amount=100000)
        r1 = next(r for r in self.db.list_payments() if r["id"] == p1)
        self.assertEqual(r1["ratio"], 25)
        self.assertEqual(r1["invoice_amount"], 100000)
        self.assertEqual(self.db.payment_summary()["invoice"], 180000)

    def test_payment_ratio_bounds(self):
        pid = self.db.create_project("边界项目", 100000, 5, self.user_id)
        p = self.db.create_payment(pid, "预付款", 20000, pay_date="2026-01-01",
                                   status="已回款", ratio=150, invoice_amount=-500,
                                   created_by=self.user_id)
        row = next(r for r in self.db.list_payments() if r["id"] == p)
        self.assertEqual(row["ratio"], 100)
        # 非法开票金额按 0 处理，再按夹紧后的比例兜底（100000 × 100%）
        self.assertEqual(row["invoice_amount"], 100000)

    def test_payment_ratio_migration(self):
        pid = self.db.create_project("迁移项目", 200000, 5, self.user_id)
        self.db.create_payment(pid, "预付款", 60000, pay_date="2026-01-01",
                               status="已回款", created_by=self.user_id)
        # 模拟老库：重建为不含比例/开票列的表
        self.db._execute("ALTER TABLE project_payments RENAME TO project_payments_old")
        self.db._execute(
            "CREATE TABLE project_payments ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,"
            " payment_type TEXT NOT NULL DEFAULT '预付款', amount REAL NOT NULL DEFAULT 0,"
            " pay_date TEXT NOT NULL DEFAULT '', expected_date TEXT NOT NULL DEFAULT '',"
            " status TEXT NOT NULL DEFAULT '已回款', remark TEXT DEFAULT '',"
            " created_by INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,"
            " FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE)")
        self.db._execute(
            "INSERT INTO project_payments (id, project_id, payment_type, amount,"
            " pay_date, expected_date, status, remark, created_by, created_at, updated_at)"
            " SELECT id, project_id, payment_type, amount, pay_date, expected_date,"
            " status, remark, created_by, created_at, updated_at FROM project_payments_old")
        self.db._execute("DROP TABLE project_payments_old")
        self.db.close()
        self.db.connect()
        row = self.db.list_payments(project_id=pid)[0]
        self.assertEqual(row["invoice_amount"], 60000)
        self.assertEqual(row["ratio"], 30)

    def test_delete_project_keeps_todo(self):
        pid = self.db.create_project("A", 1000, 5, self.user_id)
        self.db.create_todo("任务", self.user_id, project_id=pid)
        self.db.delete_project(pid)
        rows = self.db.list_todos(self.user_id, False)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["project_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
