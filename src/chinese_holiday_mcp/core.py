"""核心查询逻辑（纯 Python，不依赖 MCP，可独立复用）。

判定规则（优先级从高到低）：
1. 日期在 HOLIDAYS 中 → 休息日（法定假期/调休连休）
2. 日期在 ADJUSTED_WORKDAYS 中 → 工作日（周末调休上班）
3. 周一至周五 → 工作日
4. 周六/周日 → 休息日（普通周末）
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import Enum

from . import data


class YearNotSupported(ValueError):
    """请求的年份不在已收录数据范围内"""


class NextYearNotYetAvailable(YearNotSupported):
    """查询的日期本身有数据，但再往后那一年还没有。

    每年最后一个假期之后、下一年的安排发布之前都会出现（以 2027 年为例：
    10 月 8 日到年底，问「下一个假期」都是这种情况）。单独成一个类型，
    是因为它和「问了一个超出范围的日期」对调用方意味着不同的事：
    这里不是输入有问题，重试没有用，该做的是告诉用户明年的安排还没发布。
    """

    # 服务端把它放进错误负载的 hint 字段。只定义这一处，两个「往后找」的工具共用。
    HINT = (
        '这不是日期输入有误：该日期本身在数据范围内，只是下一年的放假安排尚未发布、本工具尚未收录。'
        '换一个日期重试没有用。请直接告诉用户：明年的安排还没出来，'
        '通常每年 10-11 月由国务院办公厅发布，届时更新本工具后即可查询。'
    )


class DayType(Enum):
    """日期类型"""
    WORKDAY = '工作日'          # 周一至周五（未受调休影响）
    WEEKEND = '周末'            # 普通周六/周日
    HOLIDAY = '法定节假日'      # 放假日（含调休连休日）
    ADJUSTED_WORKDAY = '调休上班日'  # 因调休在周末上班


@dataclass(frozen=True)
class DayInfo:
    """单日查询结果"""
    date: date
    day_type: DayType
    holiday_name: str | None = None   # 属于哪个假期（放假日/补班日均有值）
    is_off_day: bool = False          # True 表示不用上班/上学

    def to_dict(self) -> dict:
        return {
            'date': self.date.isoformat(),
            'weekday': WEEKDAY_NAMES_CN[self.date.weekday()],
            'day_type': self.day_type.value,
            'holiday_name': self.holiday_name,
            'is_off_day': self.is_off_day,
        }


WEEKDAY_NAMES_CN = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']


# ---------------------------------------------------------------------------
# 日期解析
# ---------------------------------------------------------------------------

_DATE_PATTERNS = [
    re.compile(r'^(\d{4})-(\d{1,2})-(\d{1,2})$'),
    re.compile(r'^(\d{4})/(\d{1,2})/(\d{1,2})$'),
    re.compile(r'^(\d{4})\.(\d{1,2})\.(\d{1,2})$'),
    re.compile(r'^(\d{4})(\d{2})(\d{2})$'),
]

_TODAY_ALIASES = {'今天', 'today', 'now', 'now今天'}
_TOMORROW_ALIASES = {'明天', 'tomorrow'}

# ---------------------------------------------------------------------------
# 「今天」的时钟：固定北京时间（UTC+8）
# ---------------------------------------------------------------------------

# 中国大陆自 1991 年起不实行夏令时，全年 UTC+8——固定偏移即可，无需引入 tzdata 依赖。
# 本服务常被装到海外服务器 / 云主机上：机器的本地时区不是用户的日历，
# 「今天 / 明天」必须按北京时间算，否则华盛顿的服务器会在北京时间的早上答错一天。
_TZ_CN = timezone(timedelta(hours=8))


def _now_cn() -> datetime:
    """当前北京时间（timezone-aware；测试注入假时钟用）"""
    return datetime.now(_TZ_CN)


def today_cn() -> date:
    """北京时间下的今天——相对日期（今天/明天/本月）统一以它为基准"""
    return _now_cn().date()


def parse_date(text: str, today: date | None = None) -> date:
    """解析多种常见日期写法，支持 今天/明天。

    Args:
        text: 日期字符串，如 2026-01-01 / 2026/1/1 / 20260101 / 今天
        today: "今天" 的基准日期；缺省按北京时间（机器所在时区不影响结果），
             测试可显式注入以冻结日期

    Raises:
        ValueError: 无法解析或日期不存在（如 2 月 30 日）
    """
    if not isinstance(text, str):
        raise ValueError(f"日期参数必须是字符串，收到: {type(text).__name__}")

    normalized = text.strip().lower()
    base = today or today_cn()

    if normalized in _TODAY_ALIASES:
        return base
    if normalized in _TOMORROW_ALIASES:
        return base + timedelta(days=1)

    stripped = text.strip()
    for pattern in _DATE_PATTERNS:
        m = pattern.match(stripped)
        if m:
            year, month, day = (int(g) for g in m.groups())
            try:
                return date(year, month, day)
            except ValueError as e:
                raise ValueError(f"日期不存在: {stripped}（{e}）") from None

    raise ValueError(
        f"无法解析日期: {stripped!r}。"
        f"支持格式：2026-01-01 / 2026/1/1 / 2026.1.1 / 20260101 / 今天 / 明天"
    )


# ---------------------------------------------------------------------------
# 单日判定
# ---------------------------------------------------------------------------

def _unsupported_message(year: int) -> str:
    """「这一年的数据还没收录」的完整说法：说清已收录到哪年、新数据什么时候来。

    凡是因为年份未收录而答不了，都用这一句——包括「查询的日期本身有数据，
    只是再往后的那一年还没有」（见 next_holiday / next_workday）。
    """
    years = data.supported_years()
    return (
        f"暂无 {year} 年数据（已收录: {years[0]}-{years[-1]}）。"
        f"国务院办公厅通常于每年 10-11 月发布次年安排，"
        f"请等待本工具更新数据。"
    )


def _require_supported(d: date) -> None:
    years = data.supported_years()
    if not (years[0] <= d.year <= years[-1]):
        raise YearNotSupported(_unsupported_message(d.year))


def _require_next_year(d: date) -> None:
    """往后找不到时调用：d 本身有数据，缺的是下一年的。

    此前这里只说「此后已无收录的假期数据」——这句话是准确的，但少说了对用户最有用的
    那半句：不是以后永远没有假期，而是下一年的安排还没收录。AI 助手拿到前一句，
    往往会对用户说「查不到之后的假期了」。每年年底（最后一个假期之后）都会走到这里。
    """
    raise NextYearNotYetAvailable(_unsupported_message(d.year + 1))


def get_day_info(d: date) -> DayInfo:
    """判定某一天的类型"""
    _require_supported(d)

    holidays = data.HOLIDAYS.get(d.year, {})
    adjusted = data.ADJUSTED_WORKDAYS.get(d.year, {})

    if d in holidays:
        return DayInfo(d, DayType.HOLIDAY, holidays[d], is_off_day=True)

    if d in adjusted:
        return DayInfo(d, DayType.ADJUSTED_WORKDAY, adjusted[d], is_off_day=False)

    if d.weekday() >= 5:
        return DayInfo(d, DayType.WEEKEND, is_off_day=True)

    return DayInfo(d, DayType.WORKDAY, is_off_day=False)


def is_workday(d: date) -> bool:
    """是否需要上班/上学"""
    return not get_day_info(d).is_off_day


# ---------------------------------------------------------------------------
# 假期区间
# ---------------------------------------------------------------------------

def get_year_periods(year: int) -> list:
    """返回某年全部假期区间"""
    _require_supported(date(year, 6, 1))
    return data.HOLIDAY_PERIODS.get(year, [])


def next_holiday(d: date) -> tuple[object, int]:
    """返回 (下一个假期区间, 距假期首日还有几天)。

    如果 d 本身就在假期中，返回当前假期、距离 0。
    """
    _require_supported(d)
    periods = []
    for year in range(d.year, data.supported_years()[-1] + 1):
        periods.extend(p for p in data.HOLIDAY_PERIODS.get(year, []) if p.end >= d)

    if not periods:
        _require_next_year(d)

    periods.sort(key=lambda p: p.start)
    target = periods[0]
    if target.contains(d):
        return target, 0
    return target, (target.start - d).days


def next_workday(d: date) -> date:
    """返回从 d 开始（含当天）的下一个工作日"""
    _require_supported(d)
    current = d
    last_supported = date(data.supported_years()[-1], 12, 31)
    while current <= last_supported:
        if is_workday(current):
            return current
        current += timedelta(days=1)
    # 走到这里说明从 d 到已收录的最后一天都不是工作日（只可能是最后一天恰逢周末）。
    _require_next_year(d)


def workdays_between_range(start: date, end: date) -> list[date]:
    """返回区间 [start, end] 内全部工作日日期列表（升序）。

    与 count_workdays 的计数版互补：需要具体日期时用它
    （如"接下来两周哪些天要上班"）。
    """
    if start > end:
        start, end = end, start
    _require_supported(start)
    _require_supported(end)
    out = []
    current = start
    while current <= end:
        if is_workday(current):
            out.append(current)
        current += timedelta(days=1)
    return out


def week_status(ref: date) -> dict:
    """本周工作日状态：已过/剩余/合计（周一为一周起点）。

    结合节假日与调休计算真实工作日，返回结果可直接呈现给用户。
    """
    _require_supported(ref)
    monday = ref - timedelta(days=ref.weekday())
    friday = monday + timedelta(days=4)
    workdays = workdays_between_range(monday, friday)
    elapsed = [d for d in workdays if d <= ref]
    remaining = [d for d in workdays if d > ref]
    return {
        'ref': ref,
        'week_start': monday,
        'week_end': friday,
        'workdays_total': len(workdays),
        'workdays_elapsed': len(elapsed),
        'workdays_remaining': len(remaining),
        'remaining_dates': remaining,
    }


def count_workdays(start: date, end: date) -> int:
    """统计区间 [start, end] 内的工作日天数（含两端）"""
    if start > end:
        start, end = end, start
    _require_supported(start)
    _require_supported(end)
    count, current = 0, start
    while current <= end:
        if is_workday(current):
            count += 1
        current += timedelta(days=1)
    return count
