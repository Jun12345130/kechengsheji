"""阶段四接口：数据生成、规则参数、梯度预览。"""

from decimal import Decimal, InvalidOperation

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsOperator
from catalog.models import DataVersion
from core.exceptions import ApiError
from core.idempotency import IdempotencyMixin

from .models import DataGeneration, RuleConfig
from .services import (
    DEFAULT_CITY_CONTROL_LINE,
    DEFAULT_TIER_GAP,
    generate_data,
    generation_payload,
    resolve_rule_values,
    rule_config_payload,
)


def _int_value(value, field, errors):
    """宽松解析整数字段；失败写入 errors 并返回 None。"""
    if isinstance(value, bool):
        errors[field] = ['必须是整数']
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            pass
    errors[field] = ['必须是整数']
    return None


def _decimal_value(value, field, errors):
    if value is None or value == '':
        return None
    if isinstance(value, bool):
        errors[field] = ['必须是数字']
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        errors[field] = ['必须是数字']
        return None


def _raise_validation(errors):
    raise ApiError(
        code='VALIDATION_ERROR',
        message='请求参数不合法',
        status_code=400,
        field_errors=errors,
    )


def _latest_version():
    return DataVersion.objects.order_by('-id').first()


def _resolve_version(raw_id, errors, allow_latest=True):
    if raw_id in (None, ''):
        if not allow_latest:
            errors['data_version_id'] = ['该字段为必填项。']
            return None
        version = _latest_version()
        if version is None:
            raise ApiError(code='NOT_FOUND', message='尚无数据版本', status_code=404)
        return version
    version_id = _int_value(raw_id, 'data_version_id', errors)
    if version_id is None:
        return None
    version = DataVersion.objects.filter(pk=version_id).first()
    if version is None:
        errors['data_version_id'] = ['数据版本不存在']
        return None
    return version


class DataGenerationCreateView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, IsOperator]

    def post(self, request, *args, **kwargs):
        return self._idempotent(self._handle_post, request, *args, **kwargs)

    def _handle_post(self, request):
        data = request.data
        errors = {}

        version = _resolve_version(data.get('data_version_id'), errors, allow_latest=False)
        seed = _int_value(data.get('seed'), 'seed', errors)

        scale = data.get('scale')
        if not isinstance(scale, dict):
            errors['scale'] = ['该字段为必填对象']
            scale = {}
        junior_schools = _int_value(scale.get('junior_schools'), 'scale.junior_schools', errors)
        high_schools = _int_value(scale.get('high_schools'), 'scale.high_schools', errors)
        students = _int_value(scale.get('students'), 'scale.students', errors)

        options = data.get('options')
        if not isinstance(options, dict):
            errors['options'] = ['该字段为必填对象']
            options = {}
        batch3_count = _int_value(
            options.get('batch3_school_count'), 'options.batch3_school_count', errors
        )
        batch4_count = _int_value(
            options.get('batch4_school_count'), 'options.batch4_school_count', errors
        )
        quota_per_junior = _int_value(
            options.get('quota_per_junior'), 'options.quota_per_junior', errors
        )

        if junior_schools is not None and junior_schools < 1:
            errors['scale.junior_schools'] = ['必须大于等于 1']
        if high_schools is not None and high_schools < 1:
            errors['scale.high_schools'] = ['必须大于等于 1']
        if students is not None and students < 1:
            errors['scale.students'] = ['必须大于等于 1']
        if batch3_count is not None and batch3_count < 0:
            errors['options.batch3_school_count'] = ['必须大于等于 0']
        if batch4_count is not None and batch4_count < 0:
            errors['options.batch4_school_count'] = ['必须大于等于 0']
        if quota_per_junior is not None and quota_per_junior < 1:
            errors['options.quota_per_junior'] = ['必须大于等于 1']
        if (
            batch3_count is not None
            and batch4_count is not None
            and high_schools is not None
            and batch3_count + batch4_count != high_schools
        ):
            errors['options'] = ['batch3_school_count 与 batch4_school_count 之和必须等于 high_schools']

        if errors:
            _raise_validation(errors)

        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(
                code='DATA_VERSION_LOCKED',
                message='当前数据版本已锁定，不可生成数据',
                status_code=409,
            )
        if version.is_derived:
            raise ApiError(
                code='DERIVED_VERSION_READ_ONLY',
                message='派生版本仅允许修改志愿与规则参数，不可重新生成基础数据',
                status_code=409,
                detail={
                    'data_version_id': version.id,
                    'source_version_id': version.source_version_id,
                },
            )

        generation = generate_data(
            version,
            seed,
            {
                'junior_schools': junior_schools,
                'high_schools': high_schools,
                'students': students,
            },
            {
                'batch3_school_count': batch3_count,
                'batch4_school_count': batch4_count,
                'quota_per_junior': quota_per_junior,
            },
            request.user,
        )
        return Response(generation_payload(generation), status=201)


class DataGenerationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        generation = DataGeneration.objects.filter(pk=pk).first()
        if generation is None:
            raise ApiError(code='NOT_FOUND', message='生成记录不存在', status_code=404)
        return Response(generation_payload(generation))


def _parse_rule_input(data, errors):
    city_control_line = _decimal_value(
        data.get('city_control_line', DEFAULT_CITY_CONTROL_LINE), 'city_control_line', errors
    )
    first_tier_line = _decimal_value(data.get('first_tier_line'), 'first_tier_line', errors)
    tier_gap = _int_value(data.get('tier_gap', DEFAULT_TIER_GAP), 'tier_gap', errors)

    g1_mode = data.get('g1_mode') or 'top10_percent'
    if g1_mode not in ('manual', 'top10_percent'):
        errors['g1_mode'] = ['只能是 manual 或 top10_percent']

    if city_control_line is None and 'city_control_line' not in errors:
        errors['city_control_line'] = ['该字段为必填项']
    if tier_gap is None and 'tier_gap' not in errors:
        errors['tier_gap'] = ['该字段为必填项']

    return city_control_line, g1_mode, first_tier_line, tier_gap


class RuleConfigCurrentView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == 'PUT':
            return [IsAuthenticated(), IsOperator()]
        return [IsAuthenticated()]

    def get(self, request):
        errors = {}
        version = _resolve_version(request.query_params.get('data_version_id'), errors)
        if errors:
            _raise_validation(errors)
        config = RuleConfig.objects.filter(data_version=version).first()
        return Response(rule_config_payload(version, config))

    def put(self, request, *args, **kwargs):
        return self._idempotent(self._handle_put, request, *args, **kwargs)

    def _handle_put(self, request):
        data = request.data
        errors = {}
        version = _resolve_version(data.get('data_version_id'), errors)
        city_control_line, g1_mode, first_tier_line, tier_gap = _parse_rule_input(data, errors)
        if errors:
            _raise_validation(errors)

        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(
                code='DATA_VERSION_LOCKED',
                message='当前数据版本已锁定，不可修改规则参数',
                status_code=409,
            )

        result = resolve_rule_values(city_control_line, g1_mode, first_tier_line, tier_gap, version)
        config, _ = RuleConfig.objects.update_or_create(
            data_version=version,
            defaults={
                'city_control_line': city_control_line,
                'g1_mode': g1_mode,
                'first_tier_line': Decimal(str(result['first_tier_line']))
                if result['first_tier_line'] is not None
                else None,
                'g1_rank': result['g1_rank'],
                'student_count': result['student_count'],
                'tier_gap': tier_gap,
            },
        )
        payload = {key: value for key, value in result.items() if not key.startswith('_')}
        payload['id'] = config.id
        payload['data_version_id'] = version.id
        return Response(payload)


class RuleConfigPreviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data
        errors = {}
        city_control_line, g1_mode, first_tier_line, tier_gap = _parse_rule_input(data, errors)

        raw_version_id = data.get('data_version_id')
        version = None
        if raw_version_id not in (None, ''):
            version = _resolve_version(raw_version_id, errors, allow_latest=False)
        elif g1_mode == 'top10_percent':
            errors['data_version_id'] = ['top10_percent 模式该字段为必填项']
        if errors:
            _raise_validation(errors)

        result = resolve_rule_values(city_control_line, g1_mode, first_tier_line, tier_gap, version)
        result.pop('_g1_decimal', None)
        return Response(result)