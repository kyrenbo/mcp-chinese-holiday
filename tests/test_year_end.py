"""年末边界一致性守口：0.7.1 确立的 NextYear 语义必须覆盖所有「往后找」的工具。

0.7.1 修复了 next_holiday 在年底的误导性报错（只说「无数据」，不说「是明年的安排
尚未发布」），并给了独立类型 NextYearNotYetAvailable + HINT。当时只接了
next_holiday / next_workday 两个工具——本轮审计发现 leave_planner 的年末拼假
（起始日在范围内、拼假窗口跨到未收录的下一年）返回的仍是通用 hint（「请使用
supported-years 覆盖范围内的日期」），对「日期明明在范围内」的场景是误导。

一致性判定（以 0.7.1 设计为准）：
- 日期本身在范围内、缺失的是下一年的安排 → NextYearNotYetAvailable + HINT
- 日期本身超出收录范围（如 2028-xx） → 通用「暂无数据」即可
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp.server import (
    _batch_check_impl,
    _check_date_impl,
    _count_workdays_impl,
    _leave_planner_impl,
    _month_brief_impl,
    _next_holiday_impl,
    _next_workday_impl,
    _week_status_impl,
)

YEAR_END = '2027-12-20'   # 国庆之后、2027 全部假期已过——所有「往后找」都会落到 2028

HINT_MARK = '不是日期输入有误'


def _payload(text):
    return json.loads(text)


class TestYearEndConsistency:
    def test_next_holiday_carries_the_hint(self):
        out = _payload(_next_holiday_impl(YEAR_END))
        assert 'error' in out and HINT_MARK in out['hint']

    def test_next_workday_in_range_still_works(self):
        """年末仍有工作日（12-31 是工作日）时 next_workday 正常返回，不误报 NextYear"""
        out = _payload(_next_workday_impl(YEAR_END))
        assert out.get('error') is None
        assert out.get('next_workday', '').startswith('2027-')

    def test_leave_planner_carries_the_hint(self):
        """年末拼假：起始日在范围内，缺的是下一年的安排——同一语义同一提示"""
        out = _payload(_leave_planner_impl(YEAR_END, 10))
        assert 'error' in out and HINT_MARK in out['hint']

    def test_out_of_range_dates_keep_the_generic_error(self):
        """日期本身超出收录范围：通用「暂无数据」是正确语义，不得误用 NextYear hint"""
        out = _payload(_check_date_impl('2028-01-01'))
        assert 'error' in out and HINT_MARK not in out.get('hint', '')

    def test_month_brief_of_next_year_keeps_generic_error(self):
        out = _payload(_month_brief_impl('2028-01'))
        assert 'error' in out and HINT_MARK not in out.get('hint', '')

    def test_count_workdays_in_range_still_works(self):
        """年末在范围内的一切正常查询不受影响（不因修复产生回归）"""
        out = _payload(_count_workdays_impl('2027-12-21', '2027-12-25'))
        assert out.get('error') is None

    def test_batch_check_reports_per_item_errors(self):
        """批量查询里混合在用/越界日期：越界项逐项带 error，在用项正常（互不拖垮）"""
        out = _payload(_batch_check_impl([YEAR_END, '2028-01-01']))
        assert len(out['results']) == 2
        by_query = {r['query']: r for r in out['results']}
        assert 'error' not in by_query[YEAR_END]
        assert 'error' in by_query['2028-01-01']

    def test_week_status_error_has_hint(self):
        out = _payload(_week_status_impl('2028-01-01'))
        assert 'error' in out and 'supported-years' in out['hint']
