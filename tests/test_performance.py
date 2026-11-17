"""业绩口径测试：先完成承担业绩，超出部分才计提奖金。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import calc_bonus_on_excess
from app.db import Database

YEAR = 2026


class TestExcessCalc(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(calc_bonus_on_excess(600000, 1000000, 10), (0.0, 0.0))
        self.assertEqual(calc_bonus_on_excess(1000000, 1000000, 10), (0.0, 0.0))
        self.assertEqual(calc_bonus_on_excess(1100000, 1000000, 10),
                         (100000.0, 10000.0))
        self.assertEqual(calc_bonus_on_excess(150000, 0, 8), (150000.0, 12000.0))

    def test_negative_target(self):
        base, bonus = calc_bonus_on_excess(100000, -5000, 5)
        self.assertEqual(base, 100000.0)
        self.assertEqual(bonus, 5000.0)

class TestPerformance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mktemp(suffix=".db")
        self.db = Database(self.tmp)
        self.db.connect()
        self.uid = self.db.create_user("sales", "pass1234", "销售甲", "user")
        self.db.update_user(self.uid, annual_target=1_000_000)

    def tearDown(self):
        self.db.close()
        try:
            os.unlink(self.tmp)
        except OSError:
            pass

    def _p(self, name, amount, rate=10, **kw):
        return self.db.create_project(name=name, amount=amount, bonus_rate=rate,
                                      created_by=self.uid, assess_year=YEAR, **kw)

    def test_cumulative_until_threshold(self):
        a = self._p("A", 600000)
        b = self._p("B", 500000)
        c = self._p("C", 300000)
        pa, pb, pc = (self.db.get_project(x) for x in (a, b, c))
        self.assertEqual(pa["bonus_base"], 0.0)
        self.assertEqual(pa["bonus_amount"], 0.0)
        self.assertEqual(pb["bonus_base"], 100000.0)
        self.assertEqual(pb["bonus_amount"], 10000.0)
        self.assertEqual(pc["bonus_base"], 300000.0)
        self.assertEqual(pc["bonus_amount"], 30000.0)

        total = float(self.db.query_one(
            "SELECT SUM(bonus_amount) AS s FROM projects")["s"])
        self.assertAlmostEqual(total, 40000.0)   # (1200000-1000000) × 10%

    def test_single_project_override(self):
        self._p("A", 600000)
        d = self.db.create_project(name="D", amount=200000, bonus_rate=10,
                                   created_by=self.uid, assess_year=YEAR,
                                   assess_target=50000)
        pd = self.db.get_project(d)
        self.assertEqual(pd["bonus_base"], 150000.0)
        self.assertEqual(pd["bonus_amount"], 15000.0)
        # 单项项目不参与年度累计
        self.assertEqual(self.db.ytd_amount(self.uid, YEAR), 600000.0)

    def test_cancelled_excluded(self):
        self._p("A", 600000)
        b = self._p("B", 500000)
        c = self._p("C", 300000)
        self.db.update_project(c, status="已取消")
        self.assertEqual(self.db.get_project(c)["bonus_amount"], 0.0)
        self.assertEqual(self.db.get_project(b)["bonus_amount"], 10000.0)
        self.assertEqual(self.db.ytd_amount(self.uid, YEAR), 1100000.0)

    def test_update_amount_recalculates_chain(self):
        a = self._p("A", 600000)
        b = self._p("B", 500000)
        # 把 A 改成 120 万：A 计提 20 万，B 的 50 万全部落在业绩线以上
        self.db.update_project(a, amount=1_200_000)
        self.assertEqual(self.db.get_project(a)["bonus_amount"], 20000.0)
        self.assertEqual(self.db.get_project(b)["bonus_amount"], 50000.0)
        # 再把 A 改小回 60 万，B 只剩 10 万超额
        self.db.update_project(a, amount=600000)
        self.assertEqual(self.db.get_project(a)["bonus_amount"], 0.0)
        self.assertEqual(self.db.get_project(b)["bonus_amount"], 10000.0)

    def test_year_scope_separate(self):
        self._p("A", 600000)
        self.db.create_project(name="去年", amount=900000, bonus_rate=10,
                               created_by=self.uid, assess_year=YEAR - 1)
        self.db.set_user_target(self.uid, YEAR - 1, 500000)
        prev = self.db.list_projects(self.uid, False, sort_key="amount", desc=False)
        target_prev = next(p for p in prev if p["name"] == "去年")
        self.assertEqual(target_prev["bonus_base"], 400000.0)

    def test_summary(self):
        self._p("A", 600000)
        self._p("B", 500000)
        self._p("C", 300000)
        rows = self.db.performance_summary(YEAR, self.uid, False)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["target"], 1_000_000.0)
        self.assertEqual(r["achieved"], 1_400_000.0)
        self.assertEqual(r["excess"], 400_000.0)
        self.assertAlmostEqual(r["bonus"], 40000.0)
        self.assertAlmostEqual(r["achieve_rate"], 1.4)

    def test_stats_year_fields(self):
        self._p("A", 600000)
        s = self.db.stats(self.uid, False)
        self.assertEqual(s["year_target"], 1_000_000.0)
        self.assertEqual(s["year_achieved"], 600000.0)
        self.assertEqual(s["year_excess"], 0.0)

    def test_stats_scope_by_year(self):
        """仪表盘默认只看当前年度，往前年度不应混入。"""
        self._p("本年", 600000)
        self.db.create_project(name="去年", amount=900000, bonus_rate=10,
                               created_by=self.uid, assess_year=YEAR - 1)
        cur = self.db.stats(self.uid, False, year=YEAR)
        self.assertEqual(cur["projects"], 1)
        self.assertEqual(cur["amount"], 600000.0)
        self.assertEqual(cur["scope_year"], YEAR)
        prev = self.db.stats(self.uid, False, year=YEAR - 1)
        self.assertEqual(prev["projects"], 1)
        self.assertEqual(prev["amount"], 900000.0)
        alltime = self.db.stats(self.uid, False)
        self.assertIsNone(alltime["scope_year"])
        self.assertEqual(alltime["projects"], 2)
        self.assertEqual(alltime["amount"], 1_500_000.0)

    def test_distribution_list_trend_scope_by_year(self):
        self._p("本年", 600000, status="已完成")
        self.db.create_project(name="去年", amount=900000, bonus_rate=10,
                               created_by=self.uid, assess_year=YEAR - 1,
                               status="进行中")
        dist = dict(self.db.status_distribution(self.uid, False, year=YEAR))
        self.assertEqual(dist["已完成"], 1)
        self.assertEqual(dist["进行中"], 0)
        rows = self.db.list_projects(self.uid, False, year=YEAR)
        self.assertEqual([r["name"] for r in rows], ["本年"])
        trend = self.db.monthly_trend(6, self.uid, False, year=YEAR - 1)
        self.assertEqual(len(trend), 12)
        self.assertEqual(trend[0][0], "1月")

    def test_user_target_override_per_year(self):
        self._p("A", 600000)
        self.db.set_user_target(self.uid, YEAR, 300000)
        p = self.db.list_projects(self.uid, False)[0]
        self.assertEqual(p["bonus_base"], 300000.0)
        self.assertEqual(p["bonus_amount"], 30000.0)

    def test_legacy_rows_backfilled(self):
        """模拟 v1.0 数据：没有业绩归属与年度，重新打开时自动补齐并重算。"""
        self._p("A", 600000)
        self.db._execute(
            "UPDATE projects SET owner_user_id = NULL, assess_year = NULL,"
            " bonus_base = 0, bonus_amount = 0")
        self.db.close()
        self.db = Database(self.tmp)
        self.db.connect()
        p = self.db.list_projects(self.uid, False)[0]
        self.assertEqual(p["owner_user_id"], self.uid)
        self.assertEqual(p["assess_year"], YEAR)
        self.assertEqual(p["bonus_base"], 0.0)
        self.assertEqual(p["bonus_amount"], 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
