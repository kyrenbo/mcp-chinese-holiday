"""MCP prompts 原语测试（v0.4.0）：注册/事实注入/参数注入/错误路径"""
import asyncio
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp import core, data, server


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


# ---------------------------------------------------------------------------
# 「往后找不到」时 AI 读到什么（核心逻辑抛 NextYearNotYetAvailable，服务层给出 hint）
# ---------------------------------------------------------------------------


def _last_year():
    return data.supported_years()[-1]


def _day_after_last_holiday():
    last_day = max(p.end for p in data.HOLIDAY_PERIODS[data.supported_years()[-1]])
    return last_day + timedelta(days=1)


class TestWhatTheAISeesWhenNextYearIsMissing:
    """每年最后一个假期之后，问「下一个假期」找不到。

    此前 AI 只读到「此后已无收录的假期数据」，往往会告诉用户「查不到之后的假期了」。
    现在 error 说清缺的是下一年，hint 明确告诉模型：这不是输入错误、重试没有用、该怎么说。
    """

    def test_next_holiday_at_year_end_carries_a_do_not_retry_hint(self):
        out = json.loads(server._next_holiday_impl(_day_after_last_holiday().isoformat()))
        y = _last_year()
        assert str(y + 1) in out['error'], 'error 要点名缺的是下一年'
        assert '此后已无' not in out['error']
        hint = out['hint']
        assert '重试没有用' in hint, '要明确告诉模型不要换个日期重试'
        assert '10-11' in hint, '要说清明年的安排通常什么时候发布'
        assert 'data://supported-years' not in hint, (
            '这条 hint 不能叫模型「使用覆盖范围内的日期」：查询的日期本来就在范围内，重试没有用'
        )

    def test_out_of_range_date_does_not_get_that_hint(self):
        """问了一个超出范围的日期：是另一回事，不给「明年的安排还没发布」这条 hint。"""
        out = json.loads(server._next_holiday_impl(f'{_last_year() + 3}-05-01'))
        assert str(_last_year() + 3) in out['error']
        assert 'hint' not in out

    def test_next_holiday_before_the_last_holiday_returns_a_normal_result(self):
        """最后一个假期之前照常返回结果，没有 error 也没有 hint。"""
        last = max(data.HOLIDAY_PERIODS[_last_year()], key=lambda p: p.start)
        out = json.loads(server._next_holiday_impl((last.start - timedelta(days=1)).isoformat()))
        assert 'error' not in out
        assert out['holiday_name'] == last.name
        assert out['days_until_start'] == 1

    def test_next_workday_at_year_end_gets_the_same_hint_when_it_runs_out(self):
        """next_workday 只有在已收录的最后一天不是工作日时才会走到尽头；两种情况都断言。"""
        last_day = date(_last_year(), 12, 31)
        out = json.loads(server._next_workday_impl(last_day.isoformat()))
        if core.is_workday(last_day):
            assert out['next_workday'] == last_day.isoformat()
        else:
            assert str(_last_year() + 1) in out['error']
            assert '重试没有用' in out['hint']
