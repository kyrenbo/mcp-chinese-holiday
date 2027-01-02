"""MCP Server：中国法定节假日与调休查询。

基于 FastMCP（官方 mcp SDK）。运行方式（stdio 传输）:

    python -m chinese_holiday_mcp.server

或在 MCP 客户端配置中使用:

    chinese-holiday-mcp
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, timedelta

from mcp.server.fastmcp import FastMCP

from . import core, data
from .core import DayType, NextYearNotYetAvailable, YearNotSupported

mcp = FastMCP(
    'chinese-holiday',
    instructions=(
        '查询中国法定节假日、调休与工作日安排。'
        f"当前数据范围：{data.supported_years()[0]}-{data.supported_years()[-1]} 年。"
        '日期参数支持 2026-01-01 / 2026/1/1 / 20260101 / 今天 / 明天 等写法。'
    ),
)


def _error(message: str, hint: str = '') -> str:
    """统一错误负载：{"error", "hint"?}——hint 可选，供模型自行纠正重试"""
    payload = {'error': message}
    if hint:
        payload['hint'] = hint
    return json.dumps(payload, ensure_ascii=False)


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
        return _error(str(e), hint='请使用 data://supported-years 覆盖范围内的日期')
    except ValueError as e:
        return _error(f'参数错误: {e}')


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
        return _error(str(e))
    except ValueError as e:
        return _error(f'参数错误: {e}')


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
    except NextYearNotYetAvailable as e:
        # 查询的日期本身有数据，只是下一年的安排还没发布。这不是输入错误，换个日期重试没有用，
        # 所以 hint 不叫模型「使用覆盖范围内的日期」，而是告诉它该怎么跟用户说。
        return _error(str(e), hint=NextYearNotYetAvailable.HINT)
    except YearNotSupported as e:
        return _error(str(e))
    except ValueError as e:
        return _error(f'参数错误: {e}')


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
    except NextYearNotYetAvailable as e:
        return _error(str(e), hint=NextYearNotYetAvailable.HINT)
    except YearNotSupported as e:
        return _error(str(e))
    except ValueError as e:
        return _error(f'参数错误: {e}')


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
        return _error(str(e), hint='请使用 data://supported-years 覆盖范围内的日期')
    except (ValueError, TypeError) as e:
        return _error(f'参数错误: {e}')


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
        return _error(str(e), hint='请使用 data://supported-years 覆盖范围内的日期')
    except ValueError as e:
        return _error(f'参数错误: {e}')


# ---------------------------------------------------------------------------
# MCP 工具注册（薄壳，实际逻辑在 _*_impl，便于脱离 MCP 环境测试）
# ---------------------------------------------------------------------------

@mcp.tool()
def check_date(date_str: str) -> str:
    """查询某一天是工作日、周末、法定节假日还是调休上班日。

    Check what type a date is: workday, weekend, statutory holiday, or makeup workday.
    Args:
        date_str: 日期，支持 2026-01-01 / 2026/1/1 / 20260101 / 今天 / 明天

    Returns:
        JSON：日期、星期、类型、所属假期、是否休息
    """
    return _check_date_impl(date_str)


@mcp.tool()
def is_workday(date_str: str) -> str:
    """判断某一天是否需要上班/上学（考虑节假日与调休）。

    Tell whether people go to work/school on a date (holidays and makeup days considered).
    Args:
        date_str: 日期，支持多种写法与"今天/明天"

    Returns:
        JSON：is_workday 布尔结果及判定依据
    """
    return _is_workday_impl(date_str)


@mcp.tool()
def next_holiday(date_str: str = '今天') -> str:
    """查询距离下一个法定假期还有多少天。如果当天正在假期中，返回当前假期本身。

    Days until the next statutory holiday; returns the ongoing holiday if today is one.
    Args:
        date_str: 起算日期，默认"今天"

    Returns:
        JSON：假期名称、起止日期、天数、距离
    """
    return _next_holiday_impl(date_str)


@mcp.tool()
def next_workday(date_str: str) -> str:
    """查询从某天开始（含当天）的下一个需要上班的日期。

    The next workday starting from the given date (inclusive).
    Args:
        date_str: 日期

    Returns:
        JSON：下一个工作日及星期
    """
    return _next_workday_impl(date_str)


@mcp.tool()
def get_holidays(year: int) -> str:
    """获取某一年全部法定假期安排（含调休补班日）。

    Full statutory holiday arrangement of a year, including makeup workdays.
    Args:
        year: 年份，如 2026

    Returns:
        JSON：全年假期列表
    """
    return _get_holidays_impl(year)


@mcp.tool()
def count_workdays(start_date: str, end_date: str) -> str:
    """统计日期区间内的实际工作日天数（自动排除节假日、计入调休补班日）。

    Count actual workdays in a range (holidays excluded, makeup days included).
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
        return _error('参数错误: dates 必须是非空日期数组',
                      hint='如 ["2026-01-01", "20260217"]')
    if len(date_strs) > 31:
        return _error('参数错误: 单次最多查询 31 个日期')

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

    Batch-check date types (workday/weekend/holiday/makeup), up to 31 dates per call.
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

    Today's type and countdown to the next holiday (no arguments).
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
        return _error(str(e))
    except ValueError as e:
        return _error(f'参数错误: {e}')


@mcp.tool()
def workdays_between_range(start_date: str, end_date: str) -> str:
    """列出起止日期区间内的全部工作日（升序，自动排除节假日、计入调休补班日）。

    List all workdays in a range (holidays excluded, makeup days included).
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
        return _error(str(e), hint='请使用 data://supported-years 覆盖范围内的日期')
    except ValueError as e:
        return _error(f'参数错误: {e}')


@mcp.tool()
def week_status(ref_date: str = '今天') -> str:
    """查询某天所在周的工作日状态：合计/已过/剩余 + 剩余日期列表。

    Workday stats of the week containing a date: total/past/remaining plus the rest list.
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
              description='某一年全部法定假期与调休的 JSON 数据（年份范围见 data://supported-years）',
              mime_type='application/json')
def holiday_year_resource(year: int) -> str:
    """data://holidays/{year} —— 全年假期数据资源

    Full-year holiday data resource (JSON) for the given year."""
    return _get_holidays_impl(year)


@mcp.resource('data://supported-years',
              name='支持的年份范围',
              description='当前已收录数据的年份列表',
              mime_type='application/json')
def supported_years_resource() -> str:
    """data://supported-years —— 数据覆盖范围

    List of years covered by the embedded holiday data."""
    return json.dumps({'supported_years': data.supported_years()},
                      ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Prompts：拼假规划提示模板（tools/resources 之外的第三类 MCP 原语）
# 事实数据（下一个假期/日历构成/调休补班日）由本 server 计算注入，
# 模型只负责规划与解释——避免凭记忆瞎编日历。
# ---------------------------------------------------------------------------

def _leave_planner_impl(start_date: str = '今天', days: int = 1) -> str:
    """拼假规划提示模板：注入起点日历事实 + 未来 30 天休班构成"""
    try:
        d = core.parse_date(start_date)
        info = core.get_day_info(d)
        period, days_until = core.next_holiday(d)

        horizon_end = min(d + timedelta(days=29),
                          date(data.supported_years()[-1], 12, 31))
        window = []
        cur = d
        while cur <= horizon_end:
            di = core.get_day_info(cur)
            mark = '休' if di.is_off_day else '班'
            if di.day_type == DayType.ADJUSTED_WORKDAY:
                mark = '补班'   # 假期里的调休上班日，拼假规划最容易踩的坑
            window.append(f'{cur.isoformat()}({mark}{di.holiday_name or ""})')
            cur += timedelta(days=1)

        return f"""你是拼假规划助手。基于下面【已核实的日历事实】给出请假拼假建议，
不要自己推断任何节假日日期——一切以上下文为准。

【用户输入】
- 拟请假天数：{days} 天
- 起始日期：{d.isoformat()}（{'休息日' if info.is_off_day else '工作日'}\
{('，' + info.holiday_name) if info.holiday_name else ''}）

【日历事实（自动计算，可信）】
- 下一个假期：{period.name}（{period.start.isoformat()} ~ {period.end.isoformat()}），
  距起始日 {days_until} 天{"（起始日已在假期中）" if days_until == 0 else ''}
- 未来窗口逐日标注（休=放假，班=工作日，补班=调休上班日）：
{chr(10).join(window)}

【任务】
1. 给出 1-3 个请假 {days} 天的拼假方案，优先贴合 {period.name} 形成更长连休
2. 每个方案列出：请假日期、总连休天数、一句话理由
3. 明确提示方案涉及区间内的「补班」日，避免"休了还要补"被忽略
4. 若拟请假天数与假期组合无增益，如实说明并给出替代建议"""
    except NextYearNotYetAvailable as e:
        # 年末拼假（起始日在范围内、拼假窗口跨到未收录的下一年）与 next_holiday 同语义：
        # 告诉模型「不是日期有误，是明年的安排尚未发布」，而不是让它换一个范围内日期重试
        return _error(str(e), hint=NextYearNotYetAvailable.HINT)
    except YearNotSupported as e:
        return _error(str(e), hint='请使用 data://supported-years 覆盖范围内的日期')
    except ValueError as e:
        return _error(f'参数错误: {e}', hint='start_date 支持 YYYY-MM-DD 或"今天/明天"等相对表达')


@mcp.prompt()
def leave_planner(start_date: str = '今天', days: int = 1) -> str:
    """生成拼假规划提示：注入下一个假期与未来日历构成，让模型给出请假方案。

    Build a holiday-bridging plan prompt: injects the next holiday and calendar structure.

    Args:
        start_date: 起始日期（YYYY-MM-DD 或"今天"等相对表达）
        days: 拟请假天数
    """
    return _leave_planner_impl(start_date, days)


def _month_brief_impl(month: str = '') -> str:
    """月度假期速览提示模板：注入整月休/班/补班构成与假期区间。

    month：'YYYY-MM'；空/'本月' = 今天所在月。事实由 server 计算，
    模型只做排版与提醒——不推断任何日期。
    """
    try:
        text = (month or '').strip() or '本月'
        if text in ('本月', '这个月', '当月'):
            # 「本月」按北京时间算——机器在海外时区时 date.today() 会取错月份
            today = core.today_cn()
            year, mon = today.year, today.month
        else:
            m = re.fullmatch(r'(\d{4})-(\d{1,2})', text)
            if not m:
                raise ValueError(f'month 需为 YYYY-MM 格式: {text}')
            year, mon = int(m.group(1)), int(m.group(2))
            if not 1 <= mon <= 12:
                raise ValueError(f'月份越界: {mon}')

        first = date(year, mon, 1)
        last = date(year + (mon == 12), (mon % 12) + 1, 1) - timedelta(days=1)
        days_rows = []
        holidays_in_month = []
        cur = first
        while cur <= last:
            info = core.get_day_info(cur)
            mark = '休' if info.is_off_day else '班'
            if info.day_type == DayType.ADJUSTED_WORKDAY:
                mark = '补班'
            if info.holiday_name and info.day_type == DayType.HOLIDAY:
                label = f"{mark}({info.holiday_name})"
            else:
                label = mark
            days_rows.append(f'{cur.isoformat()}({label})')
            cur += timedelta(days=1)

        period, _until = None, None
        try:
            period, _until = core.next_holiday(first)
            if period.start <= last:
                holidays_in_month.append(
                    f"{period.name} {period.start.isoformat()}~{period.end.isoformat()}")
        except YearNotSupported:
            holidays_in_month.append('本月及之后暂无已收录假期数据')

        return f"""你是日历速览助手。基于下面【已核实的 {year}-{mon:02d} 日历事实】
生成一份当月假期速览，不要推断任何日期——一切以上下文为准。

【{year}-{mon:02d} 逐日标注（休=放假，班=工作日，补班=调休上班日）】
{chr(10).join(days_rows)}

【本月假期区间】
{chr(10).join(holidays_in_month) if holidays_in_month else '本月无法定假期区间'}

【任务】
1. 按周排版一份当月速览（每周一行：日期范围 + 放电日/补班日高亮）
2. 显式列出本月全部「补班」日及其所属假期（最容易忘的坑）
3. 给出下一个小长假/长假的倒计时提示"""
    except YearNotSupported as e:
        return _error(str(e), hint='请使用 data://supported-years 覆盖范围内的月份')
    except ValueError as e:
        return _error(f'参数错误: {e}', hint='month 支持 YYYY-MM；空或"本月"= 当月')


@mcp.prompt()
def month_brief(month: str = '') -> str:
    """生成月度假期速览提示：整月休/班/补班构成 + 假期区间，由 server 计算注入。

    Build a monthly holiday brief prompt: full-month rest/work/makeup composition.

    Args:
        month: 'YYYY-MM'；空或"本月"= 当月
    """
    return _month_brief_impl(month)


def main() -> None:
    """命令行入口（stdio 传输）"""
    parser = argparse.ArgumentParser(description='中国法定节假日 MCP Server')
    parser.add_argument('--version', action='version', version='%(prog)s 0.1.0')
    parser.parse_args()
    mcp.run()


if __name__ == '__main__':
    main()
