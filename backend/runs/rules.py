"""规则快照：创建运行时把规则与梯度线冻结进 Run，执行期间不再读取可变配置。"""

from core.exceptions import ApiError
from simulation.models import RuleConfig
from simulation.services import (
    DEFAULT_CITY_CONTROL_LINE,
    DEFAULT_TIER_GAP,
    resolve_rule_values,
)


def freeze_rules(version):
    """返回可 JSON 序列化的规则快照；规则非法时记录 error，交由预检报 TIER_LINE_INVALID。"""
    config = RuleConfig.objects.filter(data_version=version).first()
    if config is None:
        city_line = DEFAULT_CITY_CONTROL_LINE
        g1_mode = 'top10_percent'
        first_tier_line = None
        tier_gap = DEFAULT_TIER_GAP
    else:
        city_line = config.city_control_line
        g1_mode = config.g1_mode
        first_tier_line = config.first_tier_line
        tier_gap = config.tier_gap

    base = {
        'city_control_line': _num(city_line),
        'g1_mode': g1_mode,
        'first_tier_line': _num(first_tier_line) if first_tier_line is not None else None,
        'tier_gap': int(tier_gap),
        'tier_lines': [],
        'g1_rank': None,
        'student_count': 0,
        'error': '',
        'error_message': '',
    }
    try:
        values = resolve_rule_values(city_line, g1_mode, first_tier_line, tier_gap, version)
    except ApiError as exc:
        base['error'] = exc.code
        base['error_message'] = exc.message
        return base

    values.pop('_g1_decimal', None)
    base.update(values)
    return base


def _num(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if number == int(number):
        return int(number)
    return round(number, 1)