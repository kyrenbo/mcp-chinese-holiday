"""版本号一致性守口——pyproject 与 __init__.__version__ 两处手动同步，防漂移"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _pyproject_version() -> str:
    text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    match = re.search(r'^version = "([^"]+)"', text, re.M)
    assert match, 'pyproject.toml 缺 version 字段'
    return match.group(1)


def _dunder_version() -> str:
    text = (ROOT / 'src' / 'chinese_holiday_mcp' / '__init__.py').read_text(
        encoding='utf-8')
    match = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", text)
    assert match, '__init__.py 缺 __version__'
    return match.group(1)


def test_versions_in_sync():
    assert _pyproject_version() == _dunder_version(), (
        f'版本号漂移：pyproject={_pyproject_version()} '
        f'__init__={_dunder_version()}——发版时两处必须一起改')


def test_version_is_triple():
    """x.y.z 形式（PyPI/twine check 都依赖）"""
    for v in (_pyproject_version(), _dunder_version()):
        assert len(v.split('.')) == 3
