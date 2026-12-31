"""核心逻辑单元测试"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp import core, data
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
        # 按真实的最后一年算，不写死年份：数据更新后这条测试仍然测的是「最后一天」。
        # （此前写死 2026-12-31，数据收录到 2027 之后它就不再是最后一天，测试名不副实。）
        last_year = data.supported_years()[-1]
        info = core.get_day_info(date(last_year, 12, 31))
        assert info is not None

    def test_unsupported_message_says_when_new_data_arrives(self):
        """答不了的时候要说清：已收录到哪年、新数据什么时候来。"""
        years = data.supported_years()
        with pytest.raises(YearNotSupported) as caught:
            core.get_day_info(date(years[-1] + 1, 1, 1))
        message = str(caught.value)
        assert str(years[-1] + 1) in message, '要点名缺的是哪一年'
        assert f'{years[0]}-{years[-1]}' in message, '要说清已收录到哪一年'
        assert '10-11' in message, '要说清新数据通常什么时候发布'


class TestAfterLastHolidayOfLastYear:
    """最后一个已收录年份里，最后一个假期之后的日子。

    这是每年都会出现的一段空档：以 2027 年为例，最后一个放假日是 10 月 7 日（国庆），
    从 10 月 8 日到年底，问「下一个假期」都找不到。此前这里的回答是「此后已无收录的
    假期数据」——准确，但少说了最有用的那半句：不是以后永远没有假期，而是下一年的安排
    还没收录。AI 助手拿到前一句，往往会对用户说「查不到之后的假期了」。
    不写死年份和日期，全部从已收录数据推出来，数据更新后自动跟着走。
    """

    @staticmethod
    def _last_year():
        return data.supported_years()[-1]

    @staticmethod
    def _day_after_last_holiday():
        last_day = max(p.end for p in data.HOLIDAY_PERIODS[data.supported_years()[-1]])
        return last_day + timedelta(days=1)

    def test_next_holiday_after_the_last_holiday_names_the_missing_year(self):
        y = self._last_year()
        for d in (self._day_after_last_holiday(), date(y, 12, 31)):
            with pytest.raises(YearNotSupported) as caught:
                core.next_holiday(d)
            message = str(caught.value)
            assert str(y + 1) in message, f'{d}: 缺的是下一年 {y + 1}，要点名它'
            assert '已收录' in message, f'{d}: 要说清已收录到哪一年'
            assert '10-11' in message, f'{d}: 要说清新数据通常什么时候发布'
            assert '此后已无' not in message, f'{d}: 不要再说「此后已无收录的假期数据」'

    def test_next_holiday_before_the_last_holiday_is_unaffected(self):
        """最后一个假期之前，照常找得到，且就是那个假期。"""
        last = max(data.HOLIDAY_PERIODS[self._last_year()], key=lambda p: p.start)
        the_day_before = last.start - timedelta(days=1)
        period, days = core.next_holiday(the_day_before)
        assert period is last
        assert days == 1

    def test_next_workday_on_the_last_day_when_it_is_a_weekend(self):
        """next_workday 走到数据尽头时也说同样的话。

        只有当最后一天恰好不是工作日（周末）时才走得到这里；如果是工作日，它直接返回当天。
        两种情况都断言，哪一种都不放过。
        """
        y = self._last_year()
        last_day = date(y, 12, 31)
        if core.is_workday(last_day):
            assert core.next_workday(last_day) == last_day
        else:
            with pytest.raises(YearNotSupported) as caught:
                core.next_workday(last_day)
            assert str(y + 1) in str(caught.value)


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

    def test_range_crossing_into_an_unsupported_year_is_refused(self):
        """区间跨进未收录的年份：整体拒绝，不给算了一半的答案。"""
        y = data.supported_years()[-1]
        with pytest.raises(YearNotSupported, match=str(y + 1)):
            core.count_workdays(date(y, 12, 25), date(y + 1, 1, 5))
        with pytest.raises(YearNotSupported, match=str(y + 1)):
            core.workdays_between_range(date(y, 12, 25), date(y + 1, 1, 5))
