"""核心逻辑单元测试"""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp import core
from chinese_holiday_mcp.core import DayType, YearNotSupported

# ---------------------------------------------------------------------------
# 日期解析
# ---------------------------------------------------------------------------

class TestParseDate:
    def test_standard_formats(self):
        assert core.parse_date('2026-01-01') == date(2026, 1, 1)
        assert core.parse_date('2026/1/1') == date(2026, 1, 1)
        assert core.parse_date('2026.1.1') == date(2026, 1, 1)
        assert core.parse_date('20260101') == date(2026, 1, 1)
        assert core.parse_date(' 2026-01-01 ') == date(2026, 1, 1)

    def test_today_tomorrow(self):
        base = date(2026, 3, 15)
        assert core.parse_date('今天', today=base) == base
        assert core.parse_date('today', today=base) == base
        assert core.parse_date('明天', today=base) == date(2026, 3, 16)
        assert core.parse_date('tomorrow', today=base) == date(2026, 3, 16)

    def test_invalid_inputs(self):
        with pytest.raises(ValueError, match='无法解析'):
            core.parse_date('hello')
        with pytest.raises(ValueError, match='日期不存在'):
            core.parse_date('2026-13-01')  # 月份越界 → date() 构造失败
        with pytest.raises(ValueError, match='日期不存在'):
            core.parse_date('2026-02-30')
        with pytest.raises(ValueError, match='无法解析'):
            core.parse_date('')


# ---------------------------------------------------------------------------
# 单日判定（覆盖每类边界）
# ---------------------------------------------------------------------------

class TestDayInfo:
    def test_legal_holiday(self):
        info = core.get_day_info(date(2026, 1, 1))
        assert info.day_type is DayType.HOLIDAY
        assert info.is_off_day
        assert info.holiday_name == '元旦'

    def test_adjusted_workday_is_workday(self):
        """周末调休上班日必须判定为工作日（春节后 2/28 是周六但要上班）"""
        info = core.get_day_info(date(2026, 2, 28))
        assert info.day_type is DayType.ADJUSTED_WORKDAY
        assert not info.is_off_day
        assert core.is_workday(date(2026, 2, 28))

    def test_normal_weekday(self):
        info = core.get_day_info(date(2026, 3, 2))  # 周一
        assert info.day_type is DayType.WORKDAY
        assert not info.is_off_day

    def test_normal_weekend(self):
        info = core.get_day_info(date(2026, 3, 7))  # 周六
        assert info.day_type is DayType.WEEKEND
        assert info.is_off_day

    def test_chinese_new_year_eve(self):
        """2026 除夕（2/16，法定）"""
        info = core.get_day_info(date(2026, 2, 16))
        assert info.holiday_name == '春节（除夕）'
        assert info.is_off_day

    def test_spring_festival_full_range(self):
        """2026 春节 2/15-2/23 全部休息"""
        for day in range(15, 24):
            assert core.get_day_info(date(2026, 2, day)).is_off_day, f'2/{day}'

    def test_all_adjusted_workdays_are_weekends(self):
        """所有调休上班日必须落在周末（数据合理性）"""
        for year, days in __import__('chinese_holiday_mcp').data.ADJUSTED_WORKDAYS.items():
            for d in days:
                assert d.weekday() >= 5, f'{year} 调休日 {d} 不是周末'

    def test_holidays_never_overlap_adjusted_days(self):
        """放假日与补班日绝不重叠"""
        from chinese_holiday_mcp import data
        for year in data.supported_years():
            overlap = (set(data.HOLIDAYS[year]) & set(data.ADJUSTED_WORKDAYS[year]))
            assert not overlap, f'{year} 重叠: {overlap}'


class TestYearBoundary:
    def test_unsupported_year(self):
        with pytest.raises(YearNotSupported, match='2030'):
            core.get_day_info(date(2030, 1, 1))
        with pytest.raises(YearNotSupported, match='2023'):
            core.get_day_info(date(2023, 10, 1))

    def test_last_supported_day(self):
        """数据范围最后一天可查询"""
        info = core.get_day_info(date(2026, 12, 31))
        assert info is not None


# ---------------------------------------------------------------------------
# 假期区间查询
# ---------------------------------------------------------------------------

class TestPeriods:
    def test_next_holiday_from_workday(self):
        target, days = core.next_holiday(date(2026, 1, 19))  # 元旦之后
        assert target.name == '春节'
        assert target.start == date(2026, 2, 15)
        assert days == (date(2026, 2, 15) - date(2026, 1, 19)).days

    def test_next_holiday_inside_holiday(self):
        target, days = core.next_holiday(date(2026, 2, 18))
        assert target.name == '春节'
        assert days == 0

    def test_year_holidays_2026(self):
        periods = core.get_year_periods(2026)
        names = [p.name for p in periods]
        assert names == ['元旦', '春节', '清明节', '劳动节', '端午节', '中秋节', '国庆节']
        spring = periods[1]
        assert spring.days == 9
        assert spring.adjusted_workdays == [date(2026, 2, 14), date(2026, 2, 28)]

    def test_holiday_period_counts_match_notice(self):
        """假期天数与官方通知一致"""
        periods_2026 = {p.name: p.days for p in core.get_year_periods(2026)}
        assert periods_2026 == {'元旦': 3, '春节': 9, '清明节': 3,
                                '劳动节': 5, '端午节': 3, '中秋节': 3, '国庆节': 7}
        periods_2025 = {p.name: p.days for p in core.get_year_periods(2025)}
        assert periods_2025['春节'] == 8
        assert periods_2025['中秋节、国庆节'] == 8


# ---------------------------------------------------------------------------
# 工作日推算
# ---------------------------------------------------------------------------

class TestNextWorkday:
    def test_from_middle_of_holiday(self):
        """春节假期中问下一个工作日 → 2/24（周二）"""
        assert core.next_workday(date(2026, 2, 18)) == date(2026, 2, 24)

    def test_from_last_day_of_holiday(self):
        assert core.next_workday(date(2026, 2, 23)) == date(2026, 2, 24)

    def test_from_adjusted_workday_returns_itself(self):
        """2/28 本身是补班日 → 返回自身"""
        assert core.next_workday(date(2026, 2, 28)) == date(2026, 2, 28)

    def test_from_friday(self):
        assert core.next_workday(date(2026, 3, 6)) == date(2026, 3, 6)  # 周五

    def test_from_saturday(self):
        assert core.next_workday(date(2026, 3, 7)) == date(2026, 3, 9)  # 周六→周一


class TestCountWorkdays:
    def test_whole_spring_festival_2026(self):
        """2026 春节 9 天假期（2/15-2/23）工作日为 0"""
        assert core.count_workdays(date(2026, 2, 15), date(2026, 2, 23)) == 0

    def test_month_spanning_holiday(self):
        """2026 年 2 月整月：28 天，扣除春节 9 天与周末，含 2/14、2/28 两个补班日"""
        n = core.count_workdays(date(2026, 2, 1), date(2026, 2, 28))
        # 2/1(日)起：周末共 8 天(1,7,8,14,15,21,22,28)，其中 14/28 补班
        # 原工作日 20 天，春节 9 天中 5 天是工作日(16,17,18,19,20,23 中 6 天→减 6)…
        # 直接核对：2月工作日 = 20 - 春节占用工作日(2/16-20, 2/23 共6天) + 补班(2/14, 2/28) = 16
        assert n == 16

    def test_reversed_range(self):
        """区间颠倒自动交换"""
        assert core.count_workdays(date(2026, 3, 9), date(2026, 3, 6)) == \
            core.count_workdays(date(2026, 3, 6), date(2026, 3, 9))
