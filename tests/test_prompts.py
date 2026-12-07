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
        text = server.leave_planner('2027-01-01', 1)
        payload = json.loads(text)
        assert 'error' in payload and 'hint' in payload

    def test_bad_date_error_payload(self):
        text = server.leave_planner('不是日期', 1)
        payload = json.loads(text)
        assert '参数错误' in payload['error']
