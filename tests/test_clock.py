"""「今天」的时钟契约：相对日期必须按北京时间解析。

此前 parse_date 用 date.today()（机器本地时区）——服务装到海外服务器上，
北京时间的早上会答错一天（机器还停在「昨天」）。month_brief 的「本月」
同理。_now_cn 是注入点：测试冻结假时钟，验证 UTC 时刻与北京日期的换算。
"""
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from chinese_holiday_mcp import core
from chinese_holiday_mcp.server import _get_today_impl, _month_brief_impl


def _freeze_cn_now(monkeypatch, utc_when: datetime):
    monkeypatch.setattr(core, '_now_cn', lambda: utc_when.astimezone(core._TZ_CN))


class TestParseDateClock:
    def test_utc_1559_is_still_previous_beijing_day(self, monkeypatch):
        # UTC 15:59 = 北京 23:59——还是 3 月 1 日
        _freeze_cn_now(monkeypatch, datetime(2026, 3, 1, 15, 59, tzinfo=timezone.utc))
        assert core.parse_date('今天') == date(2026, 3, 1)

    def test_utc_1601_flips_to_next_beijing_day(self, monkeypatch):
        # UTC 16:01 = 北京 3 月 2 日 00:01——本地时区是 UTC 的机器此前会答错
        _freeze_cn_now(monkeypatch, datetime(2026, 3, 1, 16, 1, tzinfo=timezone.utc))
        assert core.parse_date('今天') == date(2026, 3, 2)

    def test_tomorrow_follows_the_same_clock(self, monkeypatch):
        _freeze_cn_now(monkeypatch, datetime(2026, 3, 1, 16, 1, tzinfo=timezone.utc))
        assert core.parse_date('明天') == date(2026, 3, 3)

    def test_explicit_today_beats_the_clock(self, monkeypatch):
        """显式注入优先级最高（既有测试与调用方依赖这一行为）"""
        _freeze_cn_now(monkeypatch, datetime(2026, 3, 1, 16, 1, tzinfo=timezone.utc))
        assert core.parse_date('今天', today=date(2020, 1, 1)) == date(2020, 1, 1)

    def test_fixed_offset_is_utc8(self):
        assert core._TZ_CN.utcoffset(None).total_seconds() == 8 * 3600


class TestServerToolsUseSameClock:
    def test_get_today_reports_beijing_date(self, monkeypatch):
        _freeze_cn_now(monkeypatch, datetime(2026, 3, 1, 16, 1, tzinfo=timezone.utc))
        assert '"date": "2026-03-02"' in _get_today_impl()

    def test_month_brief_resolves_current_month_in_beijing(self, monkeypatch):
        # UTC 3 月 1 日 16:00 → 北京已是 3 月：「本月」必须是 2026-03（本地时区 UTC 会取 2026-02）
        _freeze_cn_now(monkeypatch, datetime(2026, 3, 1, 16, 0, tzinfo=timezone.utc))
        brief = _month_brief_impl('本月')
        assert '2026-03' in brief and '2026-02' not in brief
