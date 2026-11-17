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

    def test_delete_project_keeps_todo(self):
        pid = self.db.create_project("A", 1000, 5, self.user_id)
        self.db.create_todo("任务", self.user_id, project_id=pid)
        self.db.delete_project(pid)
        rows = self.db.list_todos(self.user_id, False)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["project_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
