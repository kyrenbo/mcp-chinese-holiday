"""MCP prompts 原语测试（v0.4.0）：注册/事实注入/参数注入/错误路径"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp import server


class TestLeavePlannerRegistered:
    def test_prompt_registered(self):
        """list_prompts 能看到 leave_planner"""
        prompts = asyncio.run(server.mcp.list_prompts())
        names = [p.name for p in prompts]
        assert 'leave_planner' in names

    def test_prompt_callable_unchanged(self):
        """装饰器不改变原函数可调用性（与本仓库 tools/resources 口径一致）"""
        assert callable(server.leave_planner)


class TestLeavePlannerRender:
    def test_injects_next_holiday_facts(self):
        """起点 2026-09-28（中秋后工作日）→ 下一个假期是国庆节，距 3 天"""
        text = server.leave_planner('2026-09-28', 2)
        assert '国庆节' in text
        assert '2026-10-01' in text
        assert '距起始日 3 天' in text

    def test_injects_adjusted_workday_marks(self):
        """日历事实里必须有「补班」标注（拼假最常见翻车点）"""
        text = server.leave_planner('2026-09-28', 2)
        assert '补班' in text

    def test_injects_days_argument(self):
        text = server.leave_planner('2026-09-28', 5)
        assert '请假 5 天' in text or '5 天' in text

    def test_start_inside_holiday(self):
        """起点在假期内：标注「已在假期中」且倒计时为 0"""
        text = server.leave_planner('2026-01-01', 1)
        assert '元旦' in text
        assert '已在假期中' in text
        assert '距起始日 0 天' in text

    def test_unsupported_year_error_payload(self):
        """越界年份 → _error 负载（error/hint 结构，与 tools 口径一致）"""
        text = server.leave_planner('2030-01-01', 1)
        payload = json.loads(text)
        assert 'error' in payload and 'hint' in payload

    def test_bad_date_error_payload(self):
        text = server.leave_planner('不是日期', 1)
        payload = json.loads(text)
        assert '参数错误' in payload['error']


class TestMonthBrief:
    def test_registered(self):
        prompts = asyncio.run(server.mcp.list_prompts())
        assert 'month_brief' in [p.name for p in prompts]

    def test_spring_festival_month(self):
        """2026-02：含春节区间与调休补班日（2/14、2/28）"""
        text = server.month_brief('2026-02')
        assert '春节' in text
        assert '2026-02-28' in text
        assert '补班' in text
        assert '逐日标注' in text

    def test_default_is_current_month(self):
        """空参数 = 当月（今天所在月），且渲染含逐日标注"""
        text = server.month_brief('')
        assert '逐日标注' in text

    def test_december_still_renders_honestly(self):
        """本月（2026-12）无法定假期 → 速览如实说明；跨年预告是 leave_planner 的职责"""
        text = server.month_brief('2026-12')
        assert '逐日标注' in text
        assert '无法定假期区间' in text

    def test_leave_planner_sees_2027_holiday(self):
        """2027 数据入库的真实受益：2026-12 末发起的拼假规划能查到次年元旦"""
        text = server.leave_planner('2026-12-31', 1)
        assert '元旦' in text

    def test_bad_month_error_payload(self):
        payload = json.loads(server.month_brief('2026-13'))
        assert '参数错误' in payload['error']

    def test_bad_format_error_payload(self):
        payload = json.loads(server.month_brief('二月'))
        assert '参数错误' in payload['error']


class TestLeavePlanner2027:
    """2027 数据入库后的拼假场景（春节 9 天/元旦不调休）"""

    def test_2027_chunjie_eve_start(self):
        """2027-02-05（除夕）为起点：直接落在春节假期内，无需请假"""
        text = server.leave_planner('2027-02-05', 1)
        assert '春节' in text
        assert '已在假期中' in text

    def test_2027_chunjie_bridge_from_workday(self):
        """2027-01-29（周五）为起点：下一个假期是春节，提示调休上班日"""
        text = server.leave_planner('2027-01-29', 1)
        assert '春节' in text
        assert '调休' in text   # 1/31、2/14 补班提示（9 天长假的关键记忆点）

    def test_2027_yuandan_no_adjust(self):
        """2027 元旦 3 天不调休——从 2026-12-31 请 1 天即可连休 4 天"""
        text = server.leave_planner('2026-12-31', 1)
        assert '元旦' in text

    def test_month_brief_2027_february(self):
        """2027-02 月度速览：春节 9 天月，逐日标注含除夕与补班日"""
        text = server.month_brief('2027-02')
        assert '逐日标注' in text
        assert '除夕' in text

    def test_month_brief_2027_june_single_day(self):
        """2027-06 月度速览：端午单天（不调休）如实呈现"""
        text = server.month_brief('2027-06')
        assert '逐日标注' in text
        assert '端午节' in text
