"""数据完整性校验：防止年度数据录入错误（这是本工具的生命线）"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp import core, data


class TestDataConsistency:
    def test_every_year_has_all_structures(self):
        for year in data.supported_years():
            assert year in data.HOLIDAYS, f'{year} 缺 HOLIDAYS'
            assert year in data.ADJUSTED_WORKDAYS, f'{year} 缺 ADJUSTED_WORKDAYS'
            assert year in data.HOLIDAY_PERIODS, f'{year} 缺 HOLIDAY_PERIODS'
            expected = 6 if year == 2025 else 7  # 2025 中秋与国庆连休合并为 1 个
            assert len(data.HOLIDAY_PERIODS[year]) == expected, f'{year} 假期数量不符'

    def test_period_days_match_flat_holidays(self):
        """假期区间展开后的天数必须与扁平 HOLIDAYS 表中的对应日期一致"""
        for year in data.supported_years():
            flat = data.HOLIDAYS[year]
            for period in data.HOLIDAY_PERIODS[year]:
                for i in range(period.days):
                    d = period.start + timedelta(days=i)
                    assert d in flat, f'{year} {period.name} 区间内 {d} 不在 HOLIDAYS 表中'

    def test_adjusted_workdays_consistent_between_structures(self):
        """区间结构的调休日必须与扁平表完全一致"""
        for year in data.supported_years():
            flat = set(data.ADJUSTED_WORKDAYS[year])
            from_periods = set()
            for period in data.HOLIDAY_PERIODS[year]:
                from_periods.update(period.adjusted_workdays)
            assert flat == from_periods, (
                f'{year}: 扁平表 {flat - from_periods} / 区间 {from_periods - flat}')

    def test_no_duplicate_dates_within_year(self):
        """扁平表中日期键天然唯一，此校验确认区间结构无重复日期录入"""
        for year in data.supported_years():
            periods = data.HOLIDAY_PERIODS[year]
            starts = [p.start for p in periods]
            assert len(starts) == len(set(starts))

    def test_2026_matches_official_notice(self):
        """2026 年数据逐条对照国办发明电〔2025〕7 号原文"""
        periods = {p.name: (p.start, p.end, sorted(p.adjusted_workdays))
                   for p in data.HOLIDAY_PERIODS[2026]}
        assert periods['元旦'] == (date(2026, 1, 1), date(2026, 1, 3), [date(2026, 1, 4)])
        assert periods['春节'] == (date(2026, 2, 15), date(2026, 2, 23),
                                  [date(2026, 2, 14), date(2026, 2, 28)])
        assert periods['清明节'] == (date(2026, 4, 4), date(2026, 4, 6), [])
        assert periods['劳动节'] == (date(2026, 5, 1), date(2026, 5, 5), [date(2026, 5, 9)])
        assert periods['端午节'] == (date(2026, 6, 19), date(2026, 6, 21), [])
        assert periods['中秋节'] == (date(2026, 9, 25), date(2026, 9, 27), [])
        assert periods['国庆节'] == (date(2026, 10, 1), date(2026, 10, 7),
                                    [date(2026, 9, 20), date(2026, 10, 10)])

    def test_weekend_inside_holiday_is_holiday(self):
        """假期区间内的周末应标记为节假日而非普通周末"""
        for year in data.supported_years():
            for period in data.HOLIDAY_PERIODS[year]:
                for i in range(period.days):
                    d = period.start + timedelta(days=i)
                    if d.weekday() >= 5:
                        assert d in data.HOLIDAYS[year], \
                            f'{year} {period.name} 区间内周末 {d} 未录入'

    def test_day_info_holiday_names_nonempty(self):
        for year in data.supported_years():
            for _d, name in data.HOLIDAYS[year].items():
                assert name and isinstance(name, str)
            for _d, name in data.ADJUSTED_WORKDAYS[year].items():
                assert name and isinstance(name, str)


class TestBalance:
    """全年调休总账：周内放假日数 - 补班日数 == 法定假日总数。

    法定假日总数：《全国年节及纪念日放假办法》2024 年修订后为 13 天
    （元旦1 + 春节4 + 清明1 + 劳动节2 + 端午1 + 中秋1 + 国庆3），
    修订前（2024 年适用）为 11 天（春节3 + 劳动节1）。
    """

    EXPECTED_LEGAL_DAYS: ClassVar[dict[int, int]] = {2024: 11, 2025: 13, 2026: 13, 2027: 13}

    def test_annual_balance(self):
        for year in data.supported_years():
            off_weekdays = sum(
                1 for d in data.HOLIDAYS[year] if d.weekday() < 5)
            adjusted = len(data.ADJUSTED_WORKDAYS[year])
            legal = self.EXPECTED_LEGAL_DAYS[year]
            assert off_weekdays - adjusted == legal, (
                f'{year} 调休账目不平衡: 周内放假日 {off_weekdays} - '
                f'补班日 {adjusted} != 法定假日 {legal} 天'
            )

    def test_compensated_periods_local_balance(self):
        """单个有补班日的假期：区间内工作日数 == 法定日数 + 补班日数"""
        legal_per_period = {
            2025: {'元旦': 1, '春节': 4, '清明节': 1, '劳动节': 2,
                   '端午节': 1, '中秋节、国庆节': 4},
            2026: {'元旦': 1, '春节': 4, '清明节': 1, '劳动节': 2,
                   '端午节': 1, '中秋节': 1, '国庆节': 3},
        }
        for year, table in legal_per_period.items():
            for period in data.HOLIDAY_PERIODS[year]:
                weekdays_in_range = sum(
                    1 for i in range(period.days)
                    if (period.start + timedelta(days=i)).weekday() < 5)
                expected = table[period.name] + len(period.adjusted_workdays)
                assert weekdays_in_range == expected, (
                    f'{year} {period.name}: 区间工作日 {weekdays_in_range} != '
                    f'法定 {table[period.name]} + 补班 {len(period.adjusted_workdays)}'
                )


class TestServerTools:
    """MCP 工具实现函数测试（逻辑层与 MCP 注册层分离，直接调用 _impl）"""

    def test_check_date_tool(self):
        import json

        from chinese_holiday_mcp import server
        result = json.loads(server._check_date_impl('2026-01-01'))
        assert result['is_off_day'] is True
        assert result['holiday_name'] == '元旦'

    def test_is_workday_tool(self):
        import json

        from chinese_holiday_mcp import server
        result = json.loads(server._is_workday_impl('2026-02-28'))
        assert result['is_workday'] is True
        assert '调休上班日' in result['reason']

    def test_tools_handle_bad_input_gracefully(self):
        import json

        from chinese_holiday_mcp import server
        for tool in (server.check_date, server.is_workday, server.next_workday):
            result = json.loads(tool('not-a-date'))
            assert 'error' in result

    def test_get_holidays_tool(self):
        import json

        from chinese_holiday_mcp import server
        result = json.loads(server._get_holidays_impl(2026))
        assert len(result['holidays']) == 7
        assert result['holidays'][1]['total_days'] == 9

    def test_count_workdays_tool(self):
        import json

        from chinese_holiday_mcp import server
        result = json.loads(server._count_workdays_impl('2026-02-15', '2026-02-23'))
        assert result['workdays'] == 0
        assert result['total_days'] == 9

    def test_next_holiday_tool_default_today(self):
        import json

        from chinese_holiday_mcp import server
        result = json.loads(server._next_holiday_impl('2026-03-01'))
        assert result['holiday_name'] == '清明节'


class TestBatchCheck:
    """批量查询工具（v0.2.0 新增）"""

    def test_batch_basic(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._batch_check_impl(['2026-01-01', '2026-02-17', '2026-03-02']))
        assert result['count'] == 3
        r0, r1, r2 = result['results']
        assert r0['is_off_day'] is True and r0['holiday_name'] == '元旦'
        assert r1['holiday_name'] == '春节（初一）'
        assert r2['day_type'] == '工作日'

    def test_batch_supports_today_and_compact_formats(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._batch_check_impl(['今天', '20260217']))
        assert result['count'] == 2
        assert 'weekday' in result['results'][0]
        assert result['results'][1]['holiday_name'] == '春节（初一）'

    def test_batch_partial_failure_isolated(self):
        """单项解析失败不影响其他项"""
        from chinese_holiday_mcp import server
        result = json.loads(server._batch_check_impl(['bad-input', '2026-01-01']))
        assert 'error' in result['results'][0]
        assert result['results'][1]['holiday_name'] == '元旦'

    def test_batch_year_out_of_range_isolated(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._batch_check_impl(['2030-01-01', '2026-01-01']))
        assert 'error' in result['results'][0] and '2030' in result['results'][0]['error']
        assert result['results'][1]['is_off_day'] is True

    def test_batch_rejects_empty_and_over_limit(self):
        from chinese_holiday_mcp import server
        assert 'error' in json.loads(server._batch_check_impl([]))
        too_many = [f'2026-01-{(i % 28) + 1:02d}' for i in range(32)]
        assert '最多' in json.loads(server._batch_check_impl(too_many))['error']

    def test_batch_tool_registered(self):
        import asyncio

        from chinese_holiday_mcp import server
        tools = asyncio.run(server.mcp.list_tools())
        names = {t.name for t in tools}
        assert 'batch_check' in names


class TestGetToday:
    """get_today 工具（v0.2.0 新增）：今天状态 + 下一个假期一步到位"""

    def test_today_workday(self):
        import datetime as dt

        from chinese_holiday_mcp import server
        result = json.loads(server._get_today_impl(today=dt.date(2026, 3, 2)))
        assert result['day_type'] == '工作日'
        assert result['is_off_day'] is False
        assert result['next_holiday']['name'] == '清明节'
        assert result['next_holiday']['days_until_start'] == 33
        assert result['next_holiday']['in_holiday'] is False

    def test_today_in_holiday(self):
        import datetime as dt

        from chinese_holiday_mcp import server
        result = json.loads(server._get_today_impl(today=dt.date(2026, 2, 18)))
        assert result['is_off_day'] is True
        assert result['holiday_name'] == '春节'
        # 假期中：next_holiday 即当前假期，距离 0
        assert result['next_holiday']['in_holiday'] is True
        assert result['next_holiday']['days_until_start'] == 0

    def test_today_tool_registered(self):
        import asyncio

        from chinese_holiday_mcp import server
        tools = asyncio.run(server.mcp.list_tools())
        assert 'get_today' in {t.name for t in tools}


class TestWorkdaysBetweenRange:
    """区间工作日列表工具（v0.3.0 实用增强 1/3）"""

    def test_normal_week(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._workdays_between_range_impl('2026-03-02', '2026-03-06'))
        assert result['count'] == 5
        assert result['workdays'][0] == '2026-03-02'
        assert result['workdays'][-1] == '2026-03-06'

    def test_holiday_week_excluded(self):
        """春节 2/15-2/23 区间内零工作日"""
        from chinese_holiday_mcp import server
        result = json.loads(server._workdays_between_range_impl('2026-02-15', '2026-02-23'))
        assert result['count'] == 0 and result['workdays'] == []

    def test_adjusted_weekend_included(self):
        """补班周六（2/28）必须出现在列表里"""
        from chinese_holiday_mcp import server
        result = json.loads(server._workdays_between_range_impl('2026-02-27', '2026-03-01'))
        assert '2026-02-28' in result['workdays']

    def test_reversed_range_swapped(self):
        from chinese_holiday_mcp import server
        r1 = json.loads(server._workdays_between_range_impl('2026-03-09', '2026-03-06'))
        r2 = json.loads(server._workdays_between_range_impl('2026-03-06', '2026-03-09'))
        assert r1['workdays'] == r2['workdays']

    def test_year_boundary_rejected(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._workdays_between_range_impl('2029-12-01', '2030-01-15'))
        assert 'error' in result and '2029' in result['error']   # 区间首撞 2029 缺失年

    def test_tool_registered(self):
        import asyncio

        from chinese_holiday_mcp import server
        tools = asyncio.run(server.mcp.list_tools())
        assert 'workdays_between_range' in {t.name for t in tools}


class TestWeekStatus:
    """week_status 本周状态工具（v0.3.0 实用增强 2/3）"""

    def test_core_mid_week(self):
        """周三（含当天）：已过 3 天（周一二周三），剩余 2 天（周四五）"""
        import datetime as dt

        status = core.week_status(dt.date(2026, 3, 4))   # 周三
        assert status['workdays_total'] == 5
        assert status['workdays_elapsed'] == 3   # 含当天
        assert status['workdays_remaining'] == 2
        assert status['remaining_dates'] == [dt.date(2026, 3, 5), dt.date(2026, 3, 6)]

    def test_core_sunday_all_elapsed(self):
        import datetime as dt

        status = core.week_status(dt.date(2026, 3, 8))   # 周日
        assert status['workdays_elapsed'] == 5
        assert status['workdays_remaining'] == 0

    def test_core_holiday_week(self):
        """春节周（2/15-2/23 含周一 2/16）：整周工作日为 0"""
        import datetime as dt

        status = core.week_status(dt.date(2026, 2, 16))  # 周一，除夕假期
        assert status['workdays_total'] == 0
        assert status['workdays_remaining'] == 0

    def test_tool_registered_and_impl(self):
        import asyncio

        from chinese_holiday_mcp import server
        tools = asyncio.run(server.mcp.list_tools())
        assert 'week_status' in {t.name for t in tools}
        result = json.loads(server._week_status_impl('2026-03-02'))  # 周一（含当天）
        assert result['workdays_elapsed'] == 1
        assert result['workdays_remaining'] == 4


class TestResources:
    """MCP resources（v0.3.0 实用增强新增：data:// 原语）"""

    def test_year_resource_content(self):

        from chinese_holiday_mcp import server
        result = json.loads(server.holiday_year_resource(2026))
        assert result['year'] == 2026
        assert len(result['holidays']) == 7
        assert result['holidays'][1]['name'] == '春节'
        assert result['holidays'][1]['total_days'] == 9

    def test_supported_years_resource(self):

        from chinese_holiday_mcp import server
        result = json.loads(server.supported_years_resource())
        assert result['supported_years'] == [2024, 2025, 2026, 2027]

    def test_resources_registered(self):
        """静态资源与模板资源分别校验（{year} 是 resource template）"""
        import asyncio

        from chinese_holiday_mcp import server
        resources = asyncio.run(server.mcp.list_resources())
        templates = asyncio.run(server.mcp.list_resource_templates())
        uris = {str(r.uri) for r in resources}
        tmpl_uris = {t.uriTemplate for t in templates}
        assert 'data://supported-years' in uris
        assert 'data://holidays/{year}' in tmpl_uris


class Test2027CrossYear:
    """2026 → 2027 跨年查询（2027 数据入库后的边界增强）"""

    def test_workdays_range_spans_new_year(self):
        """2026-12-28 至 2027-01-08 跨年区间：元旦 3 天休 + 1/31 前无补班"""
        from chinese_holiday_mcp import server
        result = json.loads(
            server._workdays_between_range_impl('2026-12-28', '2027-01-08'))
        assert 'error' not in result
        assert '2027-01-01' not in result['workdays']   # 元旦放假
        assert '2027-01-04' in result['workdays']       # 1/4（周一）是工作日

    def test_check_date_2027_yuandan(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._check_date_impl('2027-01-01'))
        assert result['day_type'] == '法定节假日'
        assert result['holiday_name'] == '元旦'

    def test_check_date_2027_chunjie_eve(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._check_date_impl('2027-02-05'))
        assert result['day_type'] == '法定节假日'
        assert '除夕' in result['holiday_name']

    def test_check_date_2027_adjusted_workday(self):
        from chinese_holiday_mcp import server
        result = json.loads(server._check_date_impl('2027-01-31'))
        assert result['is_off_day'] is False   # 周日但调休上班
        assert '春节' in result.get('holiday_name', '') or '调休' in str(result)
