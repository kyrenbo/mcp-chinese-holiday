"""错误 hint 一致性守口：所有触碰 YearNotSupported 的路径都要给模型指路。

此前各工具的 hint 各自为政：有的带「请使用 data://supported-years 覆盖范围内的
日期」，有的干脆没有——模型拿到没有 hint 的错误就少一条可以行动的信息。
本文件把每个工具在未收录年份上的回包形态钉住（对齐 0.7.1 之后的确立语义）。
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp.server import (
    _check_date_impl,
    _count_workdays_impl,
    _get_holidays_impl,
    _month_brief_impl,
)

RANGE_HINT = '请使用 data://supported-years 覆盖范围内的日期'


def _payload(text):
    return json.loads(text)


class TestHintConsistency:
    @pytest.mark.parametrize('args, out_of_range', [
        (('2028-01-01',), True),
        (('2027-12-25',), False),
    ])
    def test_check_date_payload_shape(self, args, out_of_range):
        """范围内回包是 DayInfo（无 error）；范围外必须带指路 hint"""
        out = _payload(_check_date_impl(*args))
        if out_of_range:
            assert 'error' in out and RANGE_HINT in out['hint']
        else:
            assert 'error' not in out and out['date'] == args[0]

    def test_holidays_resource_error_has_hint(self):
        out = _payload(_get_holidays_impl(2028))
        assert 'error' in out and RANGE_HINT in out['hint']

    def test_holidays_resource_in_range_has_no_hint(self):
        out = _payload(_get_holidays_impl(2027))
        assert 'error' not in out and 'holidays' in out

    def test_count_workdays_error_has_hint(self):
        out = _payload(_count_workdays_impl('2027-12-25', '2028-01-05'))
        assert 'error' in out and RANGE_HINT in out['hint']

    def test_month_brief_error_has_hint(self):
        out = _payload(_month_brief_impl('2028-01'))
        assert 'error' in out and 'supported-years' in out['hint']
