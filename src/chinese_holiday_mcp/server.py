"""MCP Server：中国法定节假日与调休查询。

基于 FastMCP（官方 mcp SDK）。运行方式（stdio 传输）:

    python -m chinese_holiday_mcp.server

或在 MCP 客户端配置中使用:

    chinese-holiday-mcp
"""

from __future__ import annotations

import argparse
import json

from mcp.server.fastmcp import FastMCP

from . import core, data
from .core import YearNotSupported

mcp = FastMCP(
    'chinese-holiday',
    instructions=(
        '查询中国法定节假日、调休与工作日安排。'
        f"当前数据范围：{data.supported_years()[0]}-{data.supported_years()[-1]} 年。"
        '日期参数支持 2026-01-01 / 2026/1/1 / 20260101 / 今天 / 明天 等写法。'
    ),
)


def _info_to_json(info) -> str:
    return json.dumps(info.to_dict(), ensure_ascii=False, indent=2)


def _check_date_impl(date_str: str) -> str:
    """查询某一天是工作日、周末、法定节假日还是调休上班日。

    Args:
        date_str: 日期，支持 2026-01-01 / 2026/1/1 / 20260101 / 今天 / 明天

    Returns:
        JSON：日期、星期、类型、所属假期、是否休息
    """
    try:
        d = core.parse_date(date_str)
        return _info_to_json(core.get_day_info(d))
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


def _is_workday_impl(date_str: str) -> str:
    """判断某一天是否需要上班/上学（考虑节假日与调休）。

    Args:
        date_str: 日期，支持多种写法与"今天/明天"

    Returns:
        JSON：is_workday 布尔结果及判定依据
    """
    try:
        d = core.parse_date(date_str)
        info = core.get_day_info(d)
        return json.dumps({
            'date': d.isoformat(),
            'is_workday': not info.is_off_day,
            'reason': info.day_type.value +
                (f'（{info.holiday_name}）' if info.holiday_name else ''),
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


def _next_holiday_impl(date_str: str = '今天') -> str:
    """查询距离下一个法定假期还有多少天。

    如果当天正在假期中，返回当前假期本身。

    Args:
        date_str: 起算日期，默认"今天"

    Returns:
        JSON：假期名称、起止日期、天数、距离
    """
    try:
        d = core.parse_date(date_str)
        period, days = core.next_holiday(d)
        return json.dumps({
            'from_date': d.isoformat(),
            'holiday_name': period.name,
            'start': period.start.isoformat(),
            'end': period.end.isoformat(),
            'total_days': period.days,
            'days_until_start': days,
            'adjusted_workdays': [x.isoformat() for x in period.adjusted_workdays],
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


def _next_workday_impl(date_str: str) -> str:
    """查询从某天开始（含当天）的下一个需要上班的日期。

    常用于"假期结束后哪天上班"这类问题。

    Args:
        date_str: 日期

    Returns:
        JSON：下一个工作日及星期
    """
    try:
        d = core.parse_date(date_str)
        result = core.next_workday(d)
        return json.dumps({
            'from_date': d.isoformat(),
            'next_workday': result.isoformat(),
            'weekday': core.WEEKDAY_NAMES_CN[result.weekday()],
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


def _get_holidays_impl(year: int) -> str:
    """获取某一年全部法定假期安排（含调休补班日）。

    Args:
        year: 年份，如 2026

    Returns:
        JSON：全年假期列表
    """
    try:
        periods = core.get_year_periods(year)
        return json.dumps({
            'year': year,
            'holidays': [
                {
                    'name': p.name,
                    'start': p.start.isoformat(),
                    'end': p.end.isoformat(),
                    'total_days': p.days,
                    'adjusted_workdays': [x.isoformat() for x in p.adjusted_workdays],
                }
                for p in periods
            ],
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except (ValueError, TypeError) as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


def _count_workdays_impl(start_date: str, end_date: str) -> str:
    """统计日期区间内的实际工作日天数（自动排除节假日与周末、计入调休补班日）。

    常用于计算请假策略："请 X 天假能连休 Y 天"、计算实际出勤天数等。

    Args:
        start_date: 开始日期（含）
        end_date: 结束日期（含）

    Returns:
        JSON：区间工作日/休息日天数统计
    """
    try:
        start = core.parse_date(start_date)
        end = core.parse_date(end_date)
        workdays = core.count_workdays(start, end)
        total = abs((end - start).days) + 1
        return json.dumps({
            'start': start.isoformat(),
            'end': end.isoformat(),
            'total_days': total,
            'workdays': workdays,
            'off_days': total - workdays,
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


# ---------------------------------------------------------------------------
# MCP 工具注册（薄壳，实际逻辑在 _*_impl，便于脱离 MCP 环境测试）
# ---------------------------------------------------------------------------

@mcp.tool()
def check_date(date_str: str) -> str:
    """查询某一天是工作日、周末、法定节假日还是调休上班日。

    Args:
        date_str: 日期，支持 2026-01-01 / 2026/1/1 / 20260101 / 今天 / 明天

    Returns:
        JSON：日期、星期、类型、所属假期、是否休息
    """
    return _check_date_impl(date_str)


@mcp.tool()
def is_workday(date_str: str) -> str:
    """判断某一天是否需要上班/上学（考虑节假日与调休）。

    Args:
        date_str: 日期，支持多种写法与"今天/明天"

    Returns:
        JSON：is_workday 布尔结果及判定依据
    """
    return _is_workday_impl(date_str)


@mcp.tool()
def next_holiday(date_str: str = '今天') -> str:
    """查询距离下一个法定假期还有多少天。如果当天正在假期中，返回当前假期本身。

    Args:
        date_str: 起算日期，默认"今天"

    Returns:
        JSON：假期名称、起止日期、天数、距离
    """
    return _next_holiday_impl(date_str)


@mcp.tool()
def next_workday(date_str: str) -> str:
    """查询从某天开始（含当天）的下一个需要上班的日期。

    Args:
        date_str: 日期

    Returns:
        JSON：下一个工作日及星期
    """
    return _next_workday_impl(date_str)


@mcp.tool()
def get_holidays(year: int) -> str:
    """获取某一年全部法定假期安排（含调休补班日）。

    Args:
        year: 年份，如 2026

    Returns:
        JSON：全年假期列表
    """
    return _get_holidays_impl(year)


@mcp.tool()
def count_workdays(start_date: str, end_date: str) -> str:
    """统计日期区间内的实际工作日天数（自动排除节假日、计入调休补班日）。

    Args:
        start_date: 开始日期（含）
        end_date: 结束日期（含）

    Returns:
        JSON：区间工作日/休息日天数统计
    """
    return _count_workdays_impl(start_date, end_date)


def _batch_check_impl(date_strs: list) -> str:
    """批量查询多个日期（最多 31 个），单个日期解析失败不影响其他项"""
    if not isinstance(date_strs, list) or not date_strs:
        return json.dumps({'error': '参数错误: dates 必须是非空日期数组，'
                                     '如 ["2026-01-01", "20260217"]'},
                          ensure_ascii=False)
    if len(date_strs) > 31:
        return json.dumps({'error': '参数错误: 单次最多查询 31 个日期'}, ensure_ascii=False)

    results = []
    for text in date_strs:
        try:
            d = core.parse_date(str(text))
            results.append({'query': str(text), **core.get_day_info(d).to_dict()})
        except YearNotSupported as e:
            results.append({'query': str(text), 'error': str(e)})
        except ValueError as e:
            results.append({'error': f'参数错误: {e}', 'query': str(text)})
    return json.dumps({'count': len(results), 'results': results},
                      ensure_ascii=False, indent=2)


@mcp.tool()
def batch_check(dates: list) -> str:
    """批量查询多个日期的类型（工作日/周末/节假日/调休上班日），单次最多 31 个。

    Args:
        dates: 日期字符串数组，如 ["2026-01-01", "2026-02-17", "今天"]，
               每项支持 2026-01-01 / 20260101 / 今天 / 明天 等写法

    Returns:
        JSON：逐项查询结果，解析失败的项单独标 error 不影响其他项
    """
    return _batch_check_impl(dates)


def _get_today_impl(today=None) -> str:
    """无参数：返回今天的类型 + 下一个假期倒计时（一步到位）"""
    d = core.parse_date('今天', today=today)
    info = core.get_day_info(d)
    result = info.to_dict()
    period, days = core.next_holiday(d)
    result['next_holiday'] = {
        'name': period.name,
        'start': period.start.isoformat(),
        'days_until_start': days,
        'in_holiday': days == 0,
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def get_today() -> str:
    """查询今天的类型与下一个假期倒计时（无需参数）。

    Returns:
        JSON：今天是否休息、类型、所属假期，以及下一个假期的名称/日期/倒计时
    """
    return _get_today_impl()


def _workdays_between_range_impl(start_date: str, end_date: str) -> str:
    """区间工作日日期列表（升序）。需要具体日期而非计数时用这个"""
    try:
        start = core.parse_date(start_date)
        end = core.parse_date(end_date)
        days = core.workdays_between_range(start, end)
        return json.dumps({
            'start': start.isoformat(),
            'end': end.isoformat(),
            'count': len(days),
            'workdays': [d.isoformat() for d in days],
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


@mcp.tool()
def workdays_between_range(start_date: str, end_date: str) -> str:
    """列出起止日期区间内的全部工作日（升序，自动排除节假日、计入调休补班日）。

    适用于"接下来两周哪几天要上班""这个月哪些天能约会议"这类需要具体日期的问题。

    Args:
        start_date: 开始日期（含），支持多种写法与"今天"
        end_date: 结束日期（含）

    Returns:
        JSON：区间起止、工作日数量与完整日期列表
    """
    return _workdays_between_range_impl(start_date, end_date)


def _week_status_impl(ref_date: str = '今天') -> str:
    """本周工作日状态：已过/剩余/合计 + 剩余日期列表"""
    try:
        d = core.parse_date(ref_date)
        status = core.week_status(d)
        return json.dumps({
            'ref': status['ref'].isoformat(),
            'weekday': core.WEEKDAY_NAMES_CN[status['ref'].weekday()],
            'week': f"{status['week_start'].isoformat()} ~ {status['week_end'].isoformat()}",
            'workdays_total': status['workdays_total'],
            'workdays_elapsed': status['workdays_elapsed'],
            'workdays_remaining': status['workdays_remaining'],
            'remaining_dates': [x.isoformat() for x in status['remaining_dates']],
        }, ensure_ascii=False, indent=2)
    except YearNotSupported as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)
    except ValueError as e:
        return json.dumps({'error': f'参数错误: {e}'}, ensure_ascii=False)


@mcp.tool()
def week_status(ref_date: str = '今天') -> str:
    """查询某天所在周的工作日状态：合计/已过/剩余 + 剩余日期列表。

    自动排除节假日、计入调休补班日（周一为一周起点）。

    Args:
        ref_date: 基准日期，默认"今天"，支持多种写法

    Returns:
        JSON：周区间、工作日统计与剩余日期
    """
    return _week_status_impl(ref_date)


# ---------------------------------------------------------------------------
# Resources：把全年数据作为可订阅资源暴露（tools 之外的第二类 MCP 原语）
# ---------------------------------------------------------------------------

@mcp.resource('data://holidays/{year}',
              name='全年假期安排',
              description='某一年全部法定假期与调休的 JSON 数据（2024-2026）',
              mime_type='application/json')
def holiday_year_resource(year: int) -> str:
    """data://holidays/{year} —— 全年假期数据资源"""
    return _get_holidays_impl(year)


@mcp.resource('data://supported-years',
              name='支持的年份范围',
              description='当前已收录数据的年份列表',
              mime_type='application/json')
def supported_years_resource() -> str:
    """data://supported-years —— 数据覆盖范围"""
    return json.dumps({'supported_years': data.supported_years()},
                      ensure_ascii=False, indent=2)


def main() -> None:
    """命令行入口（stdio 传输）"""
    parser = argparse.ArgumentParser(description='中国法定节假日 MCP Server')
    parser.add_argument('--version', action='version', version='%(prog)s 0.1.0')
    parser.parse_args()
    mcp.run()


if __name__ == '__main__':
    main()
