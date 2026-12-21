"""阶段四接口：数据生成、规则参数、梯度预览。"""

from decimal import Decimal, InvalidOperation

from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import (
    ROLE_ADMIN,
    CanViewImports,
    CanViewRules,
    IsImportWriter,
    IsRuleApprover,
    IsRuleManager,
    resolve_role,
)
from catalog.models import DataVersion
from core.exceptions import ApiError
from core.idempotency import IdempotencyMixin

from .models import DataGeneration, RuleChangeLog, RuleConfig
from .services import (
    DEFAULT_CITY_CONTROL_LINE,
    DEFAULT_TIER_GAP,
    generate_data,
    generation_payload,
    rule_config_payload,
    resolve_rule_values,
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
    permission_classes = [IsAuthenticated, IsImportWriter]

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
        if version.data_frozen:
            raise ApiError(
                code='DATA_FROZEN',
                message='当前数据版本数据已冻结，不可生成数据；如需修改请先申请解冻',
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
    permission_classes = [IsAuthenticated, CanViewImports]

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


def _json_number(value):
    if value is None:
        return None
    return float(value)


def _effective_rule_snapshot(config, version):
    """把当前生效规则整理成可写入审计日志的 JSON。"""
    if config is None:
        return {
            'city_control_line': float(DEFAULT_CITY_CONTROL_LINE),
            'g1_mode': 'top10_percent',
            'first_tier_line': None,
            'g1_rank': None,
            'student_count': 0,
            'tier_gap': DEFAULT_TIER_GAP,
            'tier_lines': [],
        }
    payload = rule_config_payload(version, config)
    return {
        'city_control_line': payload['city_control_line'],
        'g1_mode': payload['g1_mode'],
        'first_tier_line': payload['first_tier_line'],
        'g1_rank': payload['g1_rank'],
        'student_count': payload['student_count'],
        'tier_gap': payload['tier_gap'],
        'tier_lines': payload['tier_lines'],
    }


def _result_snapshot(result):
    return {
        'city_control_line': result['city_control_line'],
        'g1_mode': result['g1_mode'],
        'first_tier_line': result['first_tier_line'],
        'g1_rank': result['g1_rank'],
        'student_count': result['student_count'],
        'tier_gap': result['tier_gap'],
        'tier_lines': result['tier_lines'],
    }


def _rule_log_payload(log):
    return {
        'id': log.id,
        'data_version_id': log.data_version_id,
        'action': log.action,
        'action_label': log.get_action_display(),
        'operator': log.operator.username if log.operator_id else None,
        'reviewer': log.reviewer.username if log.reviewer_id else None,
        'note': log.note,
        'before': log.before,
        'after': log.after,
        'created_at': log.created_at,
    }


def _pending_fields_from_result(result):
    return {
        'pending_city_control_line': Decimal(str(result['city_control_line'])),
        'pending_g1_mode': result['g1_mode'],
        'pending_first_tier_line': (
            Decimal(str(result['first_tier_line']))
            if result['first_tier_line'] is not None
            else None
        ),
        'pending_g1_rank': result['g1_rank'],
        'pending_student_count': result['student_count'],
        'pending_tier_gap': result['tier_gap'],
        'pending_tier_lines': result['tier_lines'],
    }


def _apply_pending_to_effective(config):
    config.city_control_line = config.pending_city_control_line
    config.g1_mode = config.pending_g1_mode
    config.first_tier_line = config.pending_first_tier_line
    config.g1_rank = config.pending_g1_rank
    config.student_count = config.pending_student_count
    config.tier_gap = config.pending_tier_gap


def _clear_pending_fields(config):
    config.pending_city_control_line = None
    config.pending_g1_mode = None
    config.pending_first_tier_line = None
    config.pending_g1_rank = None
    config.pending_student_count = None
    config.pending_tier_gap = None
    config.pending_tier_lines = None


class RuleConfigCurrentView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, CanViewRules]

    def get_permissions(self):
        if self.request.method == 'PUT':
            return [IsAuthenticated(), IsRuleManager()]
        return [IsAuthenticated(), CanViewRules()]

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
        config = RuleConfig.objects.filter(data_version=version).first()
        before = _effective_rule_snapshot(config, version)
        after = _result_snapshot(result)
        now = timezone.now()
        role = resolve_role(request.user)

        if role == ROLE_ADMIN:
            # 超级管理员直接保存：立即生效并视为已审批（留审计日志）。
            defaults = {
                'city_control_line': city_control_line,
                'g1_mode': g1_mode,
                'first_tier_line': (
                    Decimal(str(result['first_tier_line']))
                    if result['first_tier_line'] is not None
                    else None
                ),
                'g1_rank': result['g1_rank'],
                'student_count': result['student_count'],
                'tier_gap': tier_gap,
                'approval_status': RuleConfig.APPROVAL_APPROVED,
                'has_approved': True,
                'submitted_by': request.user,
                'submitted_at': now,
                'reviewed_by': request.user,
                'reviewed_at': now,
                'review_note': '管理员直接保存并生效',
                'updated_by': request.user,
            }
            config, _ = RuleConfig.objects.update_or_create(
                data_version=version, defaults=defaults
            )
            _clear_pending_fields(config)
            config.save()
            RuleChangeLog.objects.create(
                data_version=version,
                action=RuleChangeLog.ACTION_SAVE,
                operator=request.user,
                reviewer=request.user,
                note='管理员直接保存并生效',
                before=before,
                after=after,
            )
            payload = rule_config_payload(version, config)
            payload['direct_saved'] = True
            return Response(payload)

        # rule_manager：只写入待审批值，生效规则保持不变。
        pending = _pending_fields_from_result(result)
        if config is None:
            config = RuleConfig(
                data_version=version,
                approval_status=RuleConfig.APPROVAL_PENDING,
                has_approved=False,
                city_control_line=DEFAULT_CITY_CONTROL_LINE,
                g1_mode=RuleConfig.G1_MODE_TOP10,
                tier_gap=DEFAULT_TIER_GAP,
                student_count=0,
            )
        config.approval_status = RuleConfig.APPROVAL_PENDING
        config.submitted_by = request.user
        config.submitted_at = now
        config.reviewed_by = None
        config.reviewed_at = None
        config.review_note = ''
        config.updated_by = request.user
        for field, value in pending.items():
            setattr(config, field, value)
        config.save()
        RuleChangeLog.objects.create(
            data_version=version,
            action=RuleChangeLog.ACTION_SUBMIT,
            operator=request.user,
            note='规则管理员提交审批',
            before=before,
            after=after,
        )
        payload = rule_config_payload(version, config)
        payload['submitted'] = True
        return Response(payload)


class RuleConfigPreviewView(APIView):
    permission_classes = [IsAuthenticated, CanViewRules]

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


class RuleConfigReviewView(IdempotencyMixin, APIView):
    """超级管理员审批规则管理员的待审批规则：approve / reject。"""

    permission_classes = [IsAuthenticated, IsRuleApprover]

    def post(self, request, *args, **kwargs):
        return self._idempotent(self._handle_post, request, *args, **kwargs)

    def _handle_post(self, request):
        data = request.data or {}
        errors = {}
        version = _resolve_version(data.get('data_version_id'), errors, allow_latest=False)
        decision = (data.get('decision') or '').strip()
        if decision not in ('approve', 'reject'):
            errors['decision'] = ['只能是 approve 或 reject']
        note = (data.get('note') or '').strip()
        if len(note) > 200:
            errors['note'] = ['不能超过 200 个字符']
        if errors:
            _raise_validation(errors)

        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(
                code='DATA_VERSION_LOCKED',
                message='当前数据版本已锁定，不可审批规则',
                status_code=409,
            )
        config = RuleConfig.objects.filter(data_version=version).first()
        if (
            config is None
            or config.approval_status != RuleConfig.APPROVAL_PENDING
            or config.pending_city_control_line is None
        ):
            raise ApiError(
                code='NO_PENDING_RULE',
                message='当前没有待审批的规则修改',
                status_code=409,
            )

        before = _effective_rule_snapshot(config, version)
        pending_snapshot = rule_config_payload(version, config)['pending']
        now = timezone.now()
        if decision == 'approve':
            _apply_pending_to_effective(config)
            _clear_pending_fields(config)
            config.approval_status = RuleConfig.APPROVAL_APPROVED
            config.has_approved = True
            config.review_note = note or '审批通过'
            config.reviewed_by = request.user
            config.reviewed_at = now
            config.updated_by = request.user
            config.save()
            action = RuleChangeLog.ACTION_APPROVE
            log_note = note or '审批通过'
        else:
            config.approval_status = RuleConfig.APPROVAL_REJECTED
            config.review_note = note or '已驳回'
            config.reviewed_by = request.user
            config.reviewed_at = now
            config.updated_by = request.user
            config.save()
            action = RuleChangeLog.ACTION_REJECT
            log_note = note or '已驳回'

        RuleChangeLog.objects.create(
            data_version=version,
            action=action,
            operator=config.submitted_by or request.user,
            reviewer=request.user,
            note=log_note,
            before=before,
            after=pending_snapshot,
        )
        payload = rule_config_payload(version, config)
        payload['decision'] = decision
        return Response(payload)


class RuleChangeLogListView(APIView):
    permission_classes = [IsAuthenticated, CanViewRules]

    def get(self, request):
        errors = {}
        version = _resolve_version(request.query_params.get('data_version_id'), errors)
        if errors:
            _raise_validation(errors)
        queryset = RuleChangeLog.objects.filter(data_version=version).select_related(
            'operator', 'reviewer'
        )
        return Response(
            {
                'count': queryset.count(),
                'results': [_rule_log_payload(log) for log in queryset[:200]],
            }
        )
