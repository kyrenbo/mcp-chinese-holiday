"""双语 docstring 守口——每个公开 MCP 原语的 docstring 必须中文首行 + 英文摘要行。

docstring 是模型可见的工具说明；双语提升跨语言查询可发现性。
新原语只写中文会被这里咬住。
"""
import inspect
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

import chinese_holiday_mcp.server as srv  # noqa: E402

# 纯可打印 ASCII 的整行（30+ 字符，足以承载一句摘要）
ASCII_LINE = re.compile(r'^[ -~]{30,}$', re.M)
# 非原语的辅助函数（命令行入口等）
EXCLUDE = {'main'}


def _public_docstrings():
    for name, fn in inspect.getmembers(srv, inspect.isfunction):
        if getattr(fn, '__module__', '') != srv.__name__:
            continue
        if fn.__name__.startswith('_') or fn.__name__ in EXCLUDE:
            continue
        yield name, inspect.getdoc(fn) or ''


def test_every_public_docstring_has_english_line():
    for name, doc in _public_docstrings():
        assert ASCII_LINE.search(doc), f'{name} docstring 缺英文摘要行'


def test_first_line_stays_chinese():
    """首行保持中文（中文主用户）；英文是补充行不是替代"""
    for name, doc in _public_docstrings():
        first = doc.splitlines()[0]
        assert re.search(r'[\u4e00-\u9fff]', first), f'{name} 首行不是中文'


def test_originals_all_covered():
    """本功能落地时的 14 个原语全部仍在守口范围内（防名单外漏增）"""
    names = {name for name, _ in _public_docstrings()}
    expected = {
        'check_date', 'is_workday', 'next_holiday', 'next_workday',
        'get_holidays', 'count_workdays', 'batch_check', 'get_today',
        'workdays_between_range', 'week_status',
        'holiday_year_resource', 'supported_years_resource',
        'leave_planner', 'month_brief',
    }
    assert expected <= names, f'守口范围缺原语: {expected - names}'
