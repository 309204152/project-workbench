"""生成演示数据（仅用于开发自测与效果预览）。"""
from __future__ import annotations

import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import CONFIG
from app.db import DB

# (姓名, 登录账号, 年度承担业绩)
DEMO_USERS = [
    ("张三", "zhangsan", 800000),
    ("李四", "lisi", 600000),
    ("王五", "wangwu", 500000),
]

# (项目名称, 客户, 金额, 比例, 状态, 负责人, 开始, 截止, 已回款, 进度, 备注, 单项业绩)
# 注意：此处客户与项目名称均为虚构示例，请勿填入真实客户信息（本文件会随仓库公开）
DEMO_PROJECTS = [
    ("企业官网建设项目", "星海科技", 268000, 5, "进行中", "张三",
     "2026-09-01", "2026-12-31", 120000, 65, "含前端改版 + 后台管理系统", None),
    ("小程序会员系统二期", "云岭食品", 158000, 8, "已完成", "张三",
     "2026-06-01", "2026-09-30", 158000, 100, "已验收，尾款结清", None),
    ("内部 OA 流程升级", "星海科技", 96000, 3, "未开始", "王五",
     "2026-12-01", "2027-03-31", 0, 0, "待排期", None),
    ("智慧园区可视化大屏", "滨江产业园", 480000, 10, "进行中", "张三",
     "2026-10-10", "2027-02-28", 240000, 40, "含三维建模与大屏适配", None),
    ("数据中台运维服务", "远达交通集团", 320000, 6, "进行中", "李四",
     "2026-08-01", "2027-07-31", 160000, 50, "年度服务合同，按季度结算", None),
    ("电商小程序商城", "优选商城", 128000, 8, "已暂停", "王五",
     "2026-07-15", "2026-11-15", 64000, 35, "客户方预算调整，暂停中", None),
    ("企业官网改版", "恒通担保", 68000, 5, "已完成", "李四",
     "2026-05-01", "2026-07-31", 68000, 100, "", None),
    ("考勤系统对接", "云岭食品", 45000, 5, "已取消", "李四",
     "2026-04-01", "2026-06-30", 0, 0, "客户改用第三方产品", None),
    ("集团门户单点登录", "远达交通集团", 360000, 7, "进行中", "李四",
     "2026-03-01", "2026-08-31", 360000, 100, "单独考核：承担 20 万指标", 200000),
]

DEMO_TODOS = [
    ("整理官网项目验收材料", "高", "待办", -3, "包含验收报告、发票与交付清单"),
    ("与客户确认大屏二期需求", "高", "进行中", 1, "周一上午视频会议"),
    ("提交 11 月奖金结算表", "高", "待办", 0, "按项目金额 × 比例统计"),
    ("跟进电商商城项目暂停事宜", "中", "待办", 5, ""),
    ("运维服务季度回款催收", "中", "进行中", 7, "财务已开票"),
    ("整理运维值班排班表", "低", "待办", 12, ""),
    ("更新公司案例库文档", "低", "已完成", -8, ""),
    ("官网 SEO 关键词优化", "中", "已完成", -5, ""),
]


def main():
    DB.connect()
    DB.seed_admin()
    if DB.query_one("SELECT COUNT(*) AS c FROM projects")["c"] > 0:
        print("已存在项目数据，跳过演示数据生成")
        return
    admin = DB.query_one("SELECT id FROM users WHERE username = 'admin'")
    aid = int(admin["id"]) if admin else 1
    DB.update_user(aid, annual_target=1000000)

    # 业务员账号
    owner_ids = {"系统管理员": aid}
    for display, username, target in DEMO_USERS:
        row = DB.query_one("SELECT id FROM users WHERE username = ?", (username,))
        uid = int(row["id"]) if row else DB.create_user(
            username, "123456", display, "user", annual_target=target)
        if row:
            DB.update_user(uid, display_name=display, annual_target=target)
        owner_ids[display] = uid

    year = dt.date.today().year
    for (name, client, amount, rate, status, owner, start, due, received,
         progress, remark, single) in DEMO_PROJECTS:
        DB.create_project(
            name=name, amount=amount, bonus_rate=rate, created_by=owner_ids.get(owner, aid),
            client=client, status=status, owner_name=owner,
            business_owner="王敏", business_contact="13800001001",
            design_owner="李设计", design_contact="lisi@example.com",
            start_date=start, due_date=due, received_amount=received,
            progress=progress, remark=remark, assess_year=year,
            owner_user_id=owner_ids.get(owner, aid), assess_target=single,
        )
    projects = DB.list_projects(aid, True)
    for i, (title, priority, status, offset, detail) in enumerate(DEMO_TODOS):
        due = (dt.date.today() + dt.timedelta(days=offset)).isoformat()
        pid = projects[i % len(projects)]["id"] if projects and i % 3 != 2 else None
        DB.create_todo(title=title, created_by=aid, detail=detail, project_id=pid,
                       priority=priority, status=status, due_date=due)
    print("演示数据已写入:", DB.path)
    for r in DB.performance_summary(year, None, True):
        print(f"  {r['display_name']:<6} 承担 {r['target']:>12,.0f}  "
              f"业绩 {r['achieved']:>12,.0f}  奖金 {r['bonus']:>10,.2f}")


if __name__ == "__main__":
    main()
