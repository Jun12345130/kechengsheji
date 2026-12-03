"""筛选与排序参数解析（契约 0.4）。"""

from decimal import Decimal, InvalidOperation

from django.db.models import Q

from core.exceptions import ApiError


def int_param(request, name):
    raw = request.query_params.get(name)
    if raw in (None, ''):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ApiError(
            code='VALIDATION_ERROR',
            message='筛选参数有误',
            status_code=400,
            field_errors={name: ['必须是整数']},
        )


def decimal_param(request, name):
    raw = request.query_params.get(name)
    if raw in (None, ''):
        return None
    try:
        return Decimal(raw)
    except (TypeError, ValueError, InvalidOperation):
        raise ApiError(
            code='VALIDATION_ERROR',
            message='筛选参数有误',
            status_code=400,
            field_errors={name: ['必须是数字']},
        )


def keyword_filter(queryset, request, fields):
    keyword = (request.query_params.get('keyword') or '').strip()
    if not keyword:
        return queryset
    condition = Q()
    for field in fields:
        condition |= Q(**{f'{field}__icontains': keyword})
    return queryset.filter(condition)


def apply_ordering(queryset, request, allowed, default):
    ordering = (request.query_params.get('ordering') or default).strip()
    if ordering not in allowed:
        raise ApiError(
            code='VALIDATION_ERROR',
            message='排序参数有误',
            status_code=400,
            field_errors={'ordering': [f'不支持的排序字段：{ordering}']},
        )
    return queryset.order_by(ordering)