"""基础数据域接口：元数据、数据版本、六类基础数据。"""

from django.db import transaction
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import (
    ROLE_RULE_MANAGER,
    CanViewBasicData,
    CanViewDataVersions,
    CanViewImports,
    CanViewMetaOptions,
    CanViewRuns,
    CanViewStudentHistory,
    CanViewVersionList,
    IsAdmin,
    IsBasicDataWriter,
    IsDataAdmin,
    IsImportWriter,
    IsOperator,
    IsRuleManager,
    IsRunManager,
    resolve_role,
)
from core.exceptions import ApiError
from core.idempotency import IdempotencyMixin
from core.masking import mask_for_viewer
from core.pagination import StandardPagination
from results.constants import REASON_CODE_ENUM

from . import filters
from .audit import (
    STUDENT_AUDIT_FIELDS,
    diff_student_snapshots,
    format_student_value,
    log_student_changes,
    log_student_create,
    log_student_delete,
    log_student_update,
    snapshot_student,
)
from .models import (
    Choice,
    DataVersion,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
    StudentChangeLog,
    UnfreezeRequest,
)
from .serializers import (
    ChoiceSerializer,
    DataVersionBriefSerializer,
    DataVersionSerializer,
    HighSchoolSerializer,
    JuniorSchoolSerializer,
    PlanSerializer,
    QualificationSerializer,
    StudentChangeLogSerializer,
    StudentSerializer,
)

ENUMS = {
    'batch': [
        {'value': 1, 'label': '第一批次'},
        {'value': 2, 'label': '第二批次'},
        {'value': 3, 'label': '第三批次'},
        {'value': 4, 'label': '第四批次'},
    ],
    'category': [
        {'value': 'self_recruit', 'label': '自主招生'},
        {'value': 'quota', 'label': '名额分配'},
        {'value': 'unified', 'label': '统一招生'},
    ],
    'school_type': [
        {'value': 'batch3', 'label': '第三批次'},
        {'value': 'batch4', 'label': '第四批次'},
    ],
    'status': [
        {'value': 'active', 'label': '启用'},
        {'value': 'inactive', 'label': '停用'},
    ],
    'qualification_status': [
        {'value': 'valid', 'label': '有效'},
        {'value': 'invalid', 'label': '无效'},
    ],
    'data_version_status': [
        {'value': 'draft', 'label': '草稿'},
        {'value': 'locked', 'label': '已锁定'},
    ],
    'reason_code': REASON_CODE_ENUM,
}


def latest_version():
    return DataVersion.objects.order_by('-id').first()


def read_version(request):
    """读作用域：显式 data_version_id 优先，否则取最新版本；不存在返回 None。"""
    raw = request.query_params.get('data_version_id')
    if raw in (None, ''):
        return latest_version()
    try:
        version_id = int(raw)
    except (TypeError, ValueError):
        raise ApiError(
            code='VALIDATION_ERROR',
            message='数据版本参数有误',
            status_code=400,
            field_errors={'data_version_id': ['必须是整数']},
        )
    return DataVersion.objects.filter(pk=version_id).first()


def write_version(request):
    """写作用域：显式 data_version_id 优先，否则取最新版本；锁定或无版本即冲突。"""
    raw = request.data.get('data_version_id') if hasattr(request, 'data') else None
    if raw not in (None, ''):
        try:
            version_id = int(raw)
        except (TypeError, ValueError):
            raise ApiError(
                code='VALIDATION_ERROR',
                message='数据版本参数有误',
                status_code=400,
                field_errors={'data_version_id': ['必须是整数']},
            )
        version = DataVersion.objects.filter(pk=version_id).first()
        if version is None:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='数据版本不存在',
                status_code=400,
                field_errors={'data_version_id': ['数据版本不存在']},
            )
    else:
        version = latest_version()
        if version is None:
            raise ApiError(
                code='CONFLICT',
                message='请先创建数据版本',
                status_code=409,
            )
    if version.status == DataVersion.STATUS_LOCKED:
        raise ApiError(
            code='CONFLICT',
            message='当前数据版本已锁定，不可修改',
            status_code=409,
        )
    if version.data_frozen:
        raise ApiError(
            code='DATA_FROZEN',
            message='当前数据版本数据已冻结，不可修改；如需修改请由数据管理员申请解冻并经管理员审批',
            status_code=409,
        )
    return version


# 派生版本（由其他版本复制而来）只允许修改志愿与规则参数，其余基础数据只读。
DERIVED_WRITE_ALLOWED_MODELS = (Choice,)


def ensure_model_writable(version, model, action='修改'):
    """派生版本的写白名单校验：不在白名单内的模型一律 409。"""
    if version.is_derived and model not in DERIVED_WRITE_ALLOWED_MODELS:
        raise ApiError(
            code='DERIVED_VERSION_READ_ONLY',
            message='派生版本仅允许修改志愿与规则参数，其余基础数据只读',
            status_code=409,
            detail={
                'data_version_id': version.id,
                'source_version_id': version.source_version_id,
                'action': action,
            },
        )


def ensure_version_writable(version, action='修改'):
    """版本级写保护：锁定或数据冻结都拒绝写操作。"""
    if version.status == DataVersion.STATUS_LOCKED:
        raise ApiError(
            code='CONFLICT',
            message=f'当前数据版本已锁定，不可{action}',
            status_code=409,
        )
    if version.data_frozen:
        raise ApiError(
            code='DATA_FROZEN',
            message=f'当前数据版本的数据已冻结，不可{action}；如需修改请先申请解冻',
            status_code=409,
        )


class MetaEnumsView(APIView):
    # 枚举只是前端展示用的中文标签，不含学校/考生数据，五个角色都可读。
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ENUMS)


class MetaOptionsView(APIView):
    permission_classes = [IsAuthenticated, CanViewMetaOptions]

    def get(self, request):
        version = read_version(request)
        if version is None:
            return Response({'high_schools': [], 'junior_schools': [], 'plans': []})

        high_schools = [
            {'id': item.id, 'code': item.code, 'name': item.name}
            for item in HighSchool.objects.filter(data_version=version).order_by('id')
        ]
        junior_schools = [
            {'id': item.id, 'code': item.code, 'name': item.name}
            for item in JuniorSchool.objects.filter(data_version=version).order_by('id')
        ]
        plans = Plan.objects.filter(data_version=version)
        year = filters.int_param(request, 'year')
        if year is not None:
            plans = plans.filter(year=year)
        category_labels = {
            'self_recruit': '自主招生',
            'quota': '名额分配',
            'unified': '统一招生',
        }
        plan_options = []
        for item in plans.select_related('high_school', 'junior_school').order_by('id'):
            parts = [f'第{item.batch}批', category_labels.get(item.category, item.category), item.high_school.name]
            if item.junior_school_id:
                parts.append(item.junior_school.name)
            plan_options.append(
                {
                    'id': item.id,
                    'code': f'P{item.id}',
                    'name': f'{item.year} 第{item.batch}批 {item.high_school.name}',
                    'label': ' · '.join(parts),
                    'batch': item.batch,
                    'category': item.category,
                    'high_school_id': item.high_school_id,
                    'junior_school_id': item.junior_school_id,
                    'junior_school_name': item.junior_school.name if item.junior_school_id else None,
                }
            )
        return Response(
            {
                'high_schools': high_schools,
                'junior_schools': junior_schools,
                'plans': plan_options,
            }
        )


class BaseListCreateView(IdempotencyMixin, generics.ListCreateAPIView):
    """六类基础数据的列表与创建：读放行、写限 operator。"""

    model = None
    select_related = ()
    ordering_fields = ('id',)
    default_ordering = 'id'
    # 含考生姓名/考生编号的接口（学生、资格、志愿）对 viewer 响应脱敏。
    mask_students_for_viewer = False

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if (
            self.mask_students_for_viewer
            and request.method == 'GET'
            and response.status_code == 200
        ):
            response.data = mask_for_viewer(response.data, request)
        return response

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), CanViewBasicData()]
        return [IsAuthenticated(), IsBasicDataWriter()]

    def get_queryset(self):
        version = read_version(self.request)
        if version is None:
            return self.model.objects.none()
        queryset = self.model.objects.filter(data_version=version)
        if self.select_related:
            queryset = queryset.select_related(*self.select_related)
        queryset = self.apply_filters(queryset)
        return filters.apply_ordering(
            queryset, self.request, self.ordering_fields, self.default_ordering
        )

    def apply_filters(self, queryset):
        return queryset

    def resolve_write_version(self):
        if not hasattr(self, '_write_version'):
            version = write_version(self.request)
            ensure_model_writable(version, self.model, '写入')
            self._write_version = version
        return self._write_version

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.method == 'POST':
            context['data_version'] = self.resolve_write_version()
        return context

    def perform_create(self, serializer):
        serializer.save(data_version=self.resolve_write_version())


class BaseDetailView(IdempotencyMixin, generics.RetrieveUpdateDestroyAPIView):
    """六类基础数据的详情、更新与删除。"""

    model = None
    select_related = ()
    mask_students_for_viewer = False

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if (
            self.mask_students_for_viewer
            and request.method == 'GET'
            and response.status_code == 200
        ):
            response.data = mask_for_viewer(response.data, request)
        return response

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), CanViewBasicData()]
        return [IsAuthenticated(), IsBasicDataWriter()]

    def get_queryset(self):
        queryset = self.model.objects.all()
        if self.select_related:
            queryset = queryset.select_related(*self.select_related)
        return queryset

    def perform_update(self, serializer):
        ensure_version_writable(serializer.instance.data_version, '修改')
        ensure_model_writable(serializer.instance.data_version, self.model, '修改')
        serializer.save()

    def perform_destroy(self, instance):
        ensure_version_writable(instance.data_version, '删除')
        ensure_model_writable(instance.data_version, self.model, '删除')
        instance.delete()


class HighSchoolListView(BaseListCreateView):
    model = HighSchool
    serializer_class = HighSchoolSerializer
    ordering_fields = ('id', 'code', 'name')
    default_ordering = 'id'

    def apply_filters(self, queryset):
        return filters.keyword_filter(queryset, self.request, ('code', 'name'))


class HighSchoolDetailView(BaseDetailView):
    model = HighSchool
    serializer_class = HighSchoolSerializer


class JuniorSchoolListView(BaseListCreateView):
    model = JuniorSchool
    serializer_class = JuniorSchoolSerializer
    ordering_fields = ('id', 'code', 'name')
    default_ordering = 'id'

    def apply_filters(self, queryset):
        return filters.keyword_filter(queryset, self.request, ('code', 'name'))


class JuniorSchoolDetailView(BaseDetailView):
    model = JuniorSchool
    serializer_class = JuniorSchoolSerializer


class StudentListView(BaseListCreateView):
    model = Student
    serializer_class = StudentSerializer
    select_related = ('junior_school',)
    ordering_fields = ('id', 'student_no', 'total_score', '-total_score', 'tie_break_no')
    default_ordering = '-total_score'
    mask_students_for_viewer = True

    def apply_filters(self, queryset):
        queryset = filters.keyword_filter(queryset, self.request, ('student_no', 'name'))
        junior_school_id = filters.int_param(self.request, 'junior_school_id')
        if junior_school_id is not None:
            queryset = queryset.filter(junior_school_id=junior_school_id)
        min_score = filters.decimal_param(self.request, 'min_score')
        if min_score is not None:
            queryset = queryset.filter(total_score__gte=min_score)
        max_score = filters.decimal_param(self.request, 'max_score')
        if max_score is not None:
            queryset = queryset.filter(total_score__lte=max_score)
        return queryset

    def perform_create(self, serializer):
        version = self.resolve_write_version()
        instance = serializer.save(data_version=version)
        reason = str(self.request.data.get('change_reason') or '').strip() or '页面新增考生'
        log_student_create(version, instance, 'api', self.request.user, reason)


class StudentDetailView(BaseDetailView):
    model = Student
    serializer_class = StudentSerializer
    select_related = ('junior_school',)
    mask_students_for_viewer = True

    def perform_update(self, serializer):
        version = serializer.instance.data_version
        ensure_version_writable(version, '修改')
        ensure_model_writable(version, self.model, '修改')
        before = snapshot_student(serializer.instance)
        reason = str(self.request.data.get('change_reason') or '').strip()
        after_candidate = dict(before)
        for field in STUDENT_AUDIT_FIELDS:
            if field in serializer.validated_data:
                after_candidate[field] = format_student_value(
                    field, serializer.validated_data[field]
                )
        if diff_student_snapshots(before, after_candidate) and not reason:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='修改考生成绩、同分序号或公办资格必须填写原因',
                status_code=400,
                field_errors={'change_reason': ['该字段为必填项。']},
            )
        instance = serializer.save()
        log_student_update(version, instance, before, 'api', self.request.user, reason)

    def perform_destroy(self, instance):
        version = instance.data_version
        ensure_version_writable(version, '删除')
        ensure_model_writable(version, self.model, '删除')
        reason = str(
            self.request.data.get('change_reason')
            or self.request.query_params.get('change_reason')
            or ''
        ).strip()
        if not reason:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='删除考生必须填写原因',
                status_code=400,
                field_errors={'change_reason': ['该字段为必填项。']},
            )
        before = snapshot_student(instance)
        log_student_delete(version, instance, 'api', self.request.user, reason, before)
        instance.delete()


class StudentHistoryView(APIView):
    """学生关键字段修改历史（含已删除考生：按版本 + 考生号追溯）。"""

    permission_classes = [IsAuthenticated, CanViewStudentHistory]

    def get(self, request, pk):
        student = Student.objects.filter(pk=pk).first()
        if student is None:
            raise ApiError(code='NOT_FOUND', message='考生不存在', status_code=404)
        queryset = (
            StudentChangeLog.objects.filter(
                data_version=student.data_version, student_no=student.student_no
            )
            .select_related('changed_by')
            .order_by('-changed_at', '-id')
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = StudentChangeLogSerializer(page, many=True)
        return paginator.get_paginated_response(mask_for_viewer(serializer.data, request))


class PlanListView(BaseListCreateView):
    model = Plan
    serializer_class = PlanSerializer
    select_related = ('high_school', 'junior_school')
    ordering_fields = ('id', '-id', 'batch', 'initial_quota')
    default_ordering = '-id'

    def apply_filters(self, queryset):
        year = filters.int_param(self.request, 'year')
        if year is not None:
            queryset = queryset.filter(year=year)
        batch = filters.int_param(self.request, 'batch')
        if batch is not None:
            queryset = queryset.filter(batch=batch)
        high_school_id = filters.int_param(self.request, 'high_school_id')
        if high_school_id is not None:
            queryset = queryset.filter(high_school_id=high_school_id)
        junior_school_id = filters.int_param(self.request, 'junior_school_id')
        if junior_school_id is not None:
            queryset = queryset.filter(junior_school_id=junior_school_id)
        category = (self.request.query_params.get('category') or '').strip()
        if category:
            queryset = queryset.filter(category=category)
        return queryset


class PlanDetailView(BaseDetailView):
    model = Plan
    serializer_class = PlanSerializer
    select_related = ('high_school', 'junior_school')


class QualificationListView(BaseListCreateView):
    model = Qualification
    serializer_class = QualificationSerializer
    select_related = ('student', 'high_school')
    ordering_fields = ('id', 'exam_rank', '-exam_rank')
    default_ordering = 'exam_rank'
    mask_students_for_viewer = True

    def apply_filters(self, queryset):
        queryset = filters.keyword_filter(
            queryset, self.request, ('student__student_no', 'student__name', 'remark')
        )
        high_school_id = filters.int_param(self.request, 'high_school_id')
        if high_school_id is not None:
            queryset = queryset.filter(high_school_id=high_school_id)
        status_value = (self.request.query_params.get('status') or '').strip()
        if status_value:
            queryset = queryset.filter(status=status_value)
        return queryset


class QualificationDetailView(BaseDetailView):
    model = Qualification
    serializer_class = QualificationSerializer
    select_related = ('student', 'high_school')
    mask_students_for_viewer = True


class ChoiceListView(BaseListCreateView):
    model = Choice
    serializer_class = ChoiceSerializer
    select_related = ('student', 'high_school', 'plan', 'plan__junior_school')
    ordering_fields = ('id', 'batch', 'order_no')
    default_ordering = 'id'
    mask_students_for_viewer = True

    def apply_filters(self, queryset):
        queryset = filters.keyword_filter(
            queryset, self.request, ('student__student_no', 'student__name')
        )
        batch = filters.int_param(self.request, 'batch')
        if batch is not None:
            queryset = queryset.filter(batch=batch)
        return queryset


class ChoiceDetailView(BaseDetailView):
    model = Choice
    serializer_class = ChoiceSerializer
    select_related = ('student', 'high_school', 'plan', 'plan__junior_school')
    mask_students_for_viewer = True


class ChoiceBulkView(IdempotencyMixin, APIView):
    """整体覆盖某考生某批次的志愿。"""

    permission_classes = [IsAuthenticated, IsBasicDataWriter]

    def post(self, request):
        version = write_version(request)
        student_id = request.data.get('student_id')
        batch = request.data.get('batch')
        items = request.data.get('choices') or []

        field_errors = {}
        if not student_id:
            field_errors['student_id'] = ['该字段是必填项。']
        if batch in (None, ''):
            field_errors['batch'] = ['该字段是必填项。']
        else:
            try:
                batch = int(batch)
            except (TypeError, ValueError):
                field_errors['batch'] = ['必须是整数']
            else:
                if batch < 1 or batch > 4:
                    field_errors['batch'] = ['批次必须在 1–4 之间']
        if not isinstance(items, list):
            field_errors['choices'] = ['必须是数组']
        if field_errors:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='请求校验失败',
                status_code=400,
                field_errors=field_errors,
            )

        student = Student.objects.filter(pk=student_id, data_version=version).first()
        if student is None:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='请求校验失败',
                status_code=400,
                field_errors={'student_id': ['考生不存在或不属于当前数据版本']},
            )

        order_numbers = set()
        resolved = []
        for index, item in enumerate(items):
            prefix = f'choices.{index}'
            plan = Plan.objects.filter(pk=item.get('plan_id'), data_version=version).first()
            high_school = HighSchool.objects.filter(
                pk=item.get('high_school_id'), data_version=version
            ).first()
            order_no = item.get('order_no')
            if plan is None:
                field_errors[f'{prefix}.plan_id'] = ['招生计划不存在']
            if high_school is None:
                field_errors[f'{prefix}.high_school_id'] = ['高中不存在']
            if order_no in (None, ''):
                field_errors[f'{prefix}.order_no'] = ['该字段是必填项。']
            else:
                try:
                    order_no = int(order_no)
                except (TypeError, ValueError):
                    field_errors[f'{prefix}.order_no'] = ['必须是整数']
                    order_no = None
                else:
                    if order_no < 1:
                        field_errors[f'{prefix}.order_no'] = ['必须大于 0']
                    elif order_no in order_numbers:
                        field_errors[f'{prefix}.order_no'] = ['志愿序号重复']
                    else:
                        order_numbers.add(order_no)
            if plan is not None and plan.batch != batch:
                field_errors[f'{prefix}.plan_id'] = ['招生计划与志愿批次不一致']
            if (
                plan is not None
                and high_school is not None
                and plan.high_school_id != high_school.id
            ):
                field_errors[f'{prefix}.high_school_id'] = ['志愿高中与招生计划不一致']
            if plan is not None and high_school is not None and order_no is not None:
                resolved.append((order_no, high_school, plan))

        if field_errors:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='请求校验失败',
                status_code=400,
                field_errors=field_errors,
            )

        with transaction.atomic():
            Choice.objects.filter(student=student, batch=batch).delete()
            Choice.objects.bulk_create(
                [
                    Choice(
                        data_version=version,
                        student=student,
                        batch=batch,
                        order_no=order_no,
                        high_school=high_school,
                        plan=plan,
                    )
                    for order_no, high_school, plan in resolved
                ]
            )
        return Response({'written': len(resolved)})


class DataVersionListView(IdempotencyMixin, generics.ListCreateAPIView):
    queryset = DataVersion.objects.order_by('-id')
    serializer_class = DataVersionSerializer
    pagination_class = StandardPagination

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), CanViewVersionList()]
        return [IsAuthenticated(), IsDataAdmin()]

    def get_serializer_class(self):
        if (
            self.request.method == 'GET'
            and resolve_role(self.request.user) == ROLE_RULE_MANAGER
        ):
            return DataVersionBriefSerializer
        return DataVersionSerializer

    def perform_create(self, serializer):
        today = timezone.localdate().strftime('%Y%m%d')
        prefix = f'v{today}-'
        last = (
            DataVersion.objects.filter(version_no__startswith=prefix)
            .order_by('-version_no')
            .first()
        )
        sequence = 1
        if last is not None:
            sequence = int(last.version_no.rsplit('-', 1)[-1]) + 1
        serializer.save(version_no=f'{prefix}{sequence:02d}', status=DataVersion.STATUS_DRAFT)


class DataVersionDetailView(generics.RetrieveDestroyAPIView):
    """数据版本详情（除规则管理员外）与删除（仅 admin，且仅 draft）。"""

    queryset = DataVersion.objects.all()
    serializer_class = DataVersionSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), CanViewDataVersions()]
        return [IsAuthenticated(), IsAdmin()]

    def perform_destroy(self, instance):
        if instance.status == DataVersion.STATUS_LOCKED or instance.data_frozen:
            raise ApiError(
                code='CONFLICT',
                message='已锁定或已冻结的数据版本不可删除',
                status_code=409,
            )
        # 子表按依赖顺序清理，避免 Plan/Choice 的 PROTECT 关系阻断级联删除（D4）。
        from imports.models import ImportJob
        from simulation.models import DataGeneration, RuleChangeLog, RuleConfig

        for model in (
            Choice,
            Qualification,
            StudentChangeLog,
            Student,
            Plan,
            HighSchool,
            JuniorSchool,
            UnfreezeRequest,
            RuleConfig,
            RuleChangeLog,
            DataGeneration,
            ImportJob,
        ):
            model.objects.filter(data_version=instance).delete()
        instance.delete()


class DataVersionLockView(IdempotencyMixin, APIView):
    """手动锁定数据版本：仅超级管理员；锁定同时冻结数据。"""

    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        version = DataVersion.objects.filter(pk=pk).first()
        if version is None:
            raise ApiError(code='NOT_FOUND', message='数据版本不存在', status_code=404)
        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(code='CONFLICT', message='该数据版本已锁定', status_code=409)
        version.status = DataVersion.STATUS_LOCKED
        update_fields = ['status']
        if not version.data_frozen:
            version.data_frozen = True
            version.data_frozen_at = timezone.now()
            version.data_frozen_by = request.user
            version.freeze_note = (version.freeze_note or '管理员手动锁定')[:200]
            update_fields += ['data_frozen', 'data_frozen_at', 'data_frozen_by', 'freeze_note']
        version.save(update_fields=update_fields)
        return Response(DataVersionSerializer(version).data)


def _copy_basic_data(source, target):
    """把源版本的基础数据复制到目标版本，返回各表新旧 id 映射。"""
    high_school_map = {}
    for item in source.high_schools.all():
        high_school_map[item.id] = HighSchool.objects.create(
            data_version=target,
            code=item.code,
            name=item.name,
            school_type=item.school_type,
            district=item.district,
            status=item.status,
        )

    junior_school_map = {}
    for item in source.junior_schools.all():
        junior_school_map[item.id] = JuniorSchool.objects.create(
            data_version=target,
            code=item.code,
            name=item.name,
            district=item.district,
            status=item.status,
        )

    student_map = {}
    for item in source.students.all():
        student_map[item.id] = Student.objects.create(
            data_version=target,
            student_no=item.student_no,
            name=item.name,
            junior_school=junior_school_map[item.junior_school_id],
            total_score=item.total_score,
            tie_break_no=item.tie_break_no,
            is_public_eligible=item.is_public_eligible,
            status=item.status,
        )

    plan_map = {}
    for item in source.plans.all():
        plan_map[item.id] = Plan.objects.create(
            data_version=target,
            year=item.year,
            high_school=high_school_map[item.high_school_id],
            batch=item.batch,
            category=item.category,
            junior_school=(
                junior_school_map[item.junior_school_id] if item.junior_school_id else None
            ),
            initial_quota=item.initial_quota,
            control_line=item.control_line,
            status=item.status,
        )

    for item in source.qualifications.all():
        Qualification.objects.create(
            data_version=target,
            student=student_map[item.student_id],
            high_school=high_school_map[item.high_school_id],
            status=item.status,
            exam_rank=item.exam_rank,
            remark=item.remark,
        )

    for item in source.choices.all():
        Choice.objects.create(
            data_version=target,
            student=student_map[item.student_id],
            batch=item.batch,
            order_no=item.order_no,
            high_school=high_school_map[item.high_school_id],
            plan=plan_map[item.plan_id],
        )

    # 规则参数快照必须一起复制，否则派生版本跑运行会退回默认规则（阶段八 S3）。
    from simulation.models import RuleConfig

    source_rules = RuleConfig.objects.filter(
        data_version=source, has_approved=True
    ).first()
    if source_rules is not None:
        RuleConfig.objects.create(
            data_version=target,
            city_control_line=source_rules.city_control_line,
            g1_mode=source_rules.g1_mode,
            first_tier_line=source_rules.first_tier_line,
            g1_rank=source_rules.g1_rank,
            student_count=source_rules.student_count,
            tier_gap=source_rules.tier_gap,
            has_approved=True,
            approval_status=RuleConfig.APPROVAL_APPROVED,
        )


class DataVersionCloneView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, IsDataAdmin]

    def post(self, request, pk):
        source = DataVersion.objects.filter(pk=pk).first()
        if source is None:
            raise ApiError(code='NOT_FOUND', message='数据版本不存在', status_code=404)
        if source.status != DataVersion.STATUS_LOCKED:
            raise ApiError(
                code='CONFLICT', message='仅已锁定的数据版本可复制', status_code=409
            )

        today = timezone.localdate().strftime('%Y%m%d')
        prefix = f'v{today}-'
        last = (
            DataVersion.objects.filter(version_no__startswith=prefix)
            .order_by('-version_no')
            .first()
        )
        sequence = 1
        if last is not None:
            sequence = int(last.version_no.rsplit('-', 1)[-1]) + 1
        remark = request.data.get('remark') or source.remark

        with transaction.atomic():
            target = DataVersion.objects.create(
                version_no=f'{prefix}{sequence:02d}',
                year=source.year,
                seed=source.seed,
                status=DataVersion.STATUS_DRAFT,
                remark=remark,
                source_version=source,
                lineage_root=source.lineage_root or source,
            )
            _copy_basic_data(source, target)

        return Response(DataVersionSerializer(target).data, status=status.HTTP_201_CREATED)


def _unfreeze_payload(item):
    return {
        'id': item.id,
        'data_version_id': item.data_version_id,
        'data_version_no': item.data_version.version_no if item.data_version_id else None,
        'status': item.status,
        'status_label': dict(UnfreezeRequest.STATUS_CHOICES).get(item.status, item.status),
        'reason': item.reason,
        'requested_by': item.requested_by.username if item.requested_by_id else None,
        'requested_at': item.requested_at.isoformat() if item.requested_at else None,
        'reviewed_by': item.reviewed_by.username if item.reviewed_by_id else None,
        'reviewed_at': item.reviewed_at.isoformat() if item.reviewed_at else None,
        'review_note': item.review_note,
    }


class DataVersionFreezeView(IdempotencyMixin, APIView):
    """数据冻结：数据管理员确认基础数据（含成绩/计划/志愿）不再改动。"""

    permission_classes = [IsAuthenticated, IsDataAdmin]

    def post(self, request, pk):
        version = DataVersion.objects.filter(pk=pk).first()
        if version is None:
            raise ApiError(code='NOT_FOUND', message='数据版本不存在', status_code=404)
        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(code='CONFLICT', message='该数据版本已锁定，无需冻结', status_code=409)
        if version.data_frozen:
            raise ApiError(code='CONFLICT', message='该数据版本的数据已冻结', status_code=409)
        note = str(request.data.get('note') or request.data.get('freeze_note') or '').strip()
        version.data_frozen = True
        version.data_frozen_at = timezone.now()
        version.data_frozen_by = request.user
        version.freeze_note = note[:200]
        version.save(
            update_fields=['data_frozen', 'data_frozen_at', 'data_frozen_by', 'freeze_note']
        )
        return Response(DataVersionSerializer(version).data)


class UnfreezeRequestCreateView(IdempotencyMixin, APIView):
    """数据管理员发起解冻申请，等待超级管理员审批。"""

    permission_classes = [IsAuthenticated, IsDataAdmin]

    def post(self, request, pk):
        version = DataVersion.objects.filter(pk=pk).first()
        if version is None:
            raise ApiError(code='NOT_FOUND', message='数据版本不存在', status_code=404)
        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(
                code='CONFLICT', message='已锁定的数据版本不可申请解冻', status_code=409
            )
        if not version.data_frozen:
            raise ApiError(
                code='CONFLICT', message='当前数据未冻结，无需申请解冻', status_code=409
            )
        existing = UnfreezeRequest.objects.filter(
            data_version=version, status=UnfreezeRequest.STATUS_PENDING
        ).first()
        if existing is not None:
            raise ApiError(
                code='CONFLICT', message='该数据版本已有待审批的解冻申请', status_code=409
            )
        reason = str(request.data.get('reason') or '').strip()
        if not reason:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='请填写解冻原因',
                status_code=400,
                field_errors={'reason': ['该字段为必填项。']},
            )
        item = UnfreezeRequest.objects.create(
            data_version=version,
            reason=reason[:200],
            requested_by=request.user,
        )
        return Response(_unfreeze_payload(item), status=status.HTTP_201_CREATED)


class UnfreezeRequestListView(APIView):
    """解冻申请列表：admin 看全部，data_admin 只看自己提交的。"""

    permission_classes = [IsAuthenticated, IsDataAdmin]

    def get(self, request):
        queryset = UnfreezeRequest.objects.select_related(
            'data_version', 'requested_by', 'reviewed_by'
        ).order_by('-requested_at', '-id')
        role = resolve_role(request.user)
        if role != 'admin':
            queryset = queryset.filter(requested_by=request.user)
        status_value = (request.query_params.get('status') or '').strip()
        if status_value:
            queryset = queryset.filter(status=status_value)
        version_id = filters.int_param(request, 'data_version_id')
        if version_id is not None:
            queryset = queryset.filter(data_version_id=version_id)
        return Response({'count': queryset.count(), 'results': [_unfreeze_payload(i) for i in queryset]})


class UnfreezeRequestReviewView(IdempotencyMixin, APIView):
    """解冻申请审批：仅超级管理员；approve 解冻版本，reject 保持冻结。"""

    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        item = UnfreezeRequest.objects.select_related('data_version').filter(pk=pk).first()
        if item is None:
            raise ApiError(code='NOT_FOUND', message='解冻申请不存在', status_code=404)
        if item.status != UnfreezeRequest.STATUS_PENDING:
            raise ApiError(code='CONFLICT', message='该解冻申请已处理', status_code=409)
        decision = str(request.data.get('decision') or '').strip()
        if decision not in ('approve', 'reject'):
            raise ApiError(
                code='VALIDATION_ERROR',
                message='审批决定只能是 approve 或 reject',
                status_code=400,
                field_errors={'decision': ['只能是 approve 或 reject']},
            )
        version = item.data_version
        if decision == 'approve':
            if version.status == DataVersion.STATUS_LOCKED:
                raise ApiError(
                    code='CONFLICT', message='已锁定的数据版本不可解冻', status_code=409
                )
            version.data_frozen = False
            version.data_frozen_at = None
            version.data_frozen_by = None
            version.freeze_note = ''
            version.save(
                update_fields=['data_frozen', 'data_frozen_at', 'data_frozen_by', 'freeze_note']
            )
            item.status = UnfreezeRequest.STATUS_APPROVED
        else:
            item.status = UnfreezeRequest.STATUS_REJECTED
        item.reviewed_by = request.user
        item.reviewed_at = timezone.now()
        item.review_note = str(request.data.get('note') or request.data.get('review_note') or '')[:200]
        item.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])
        payload = _unfreeze_payload(item)
        payload['data_version'] = DataVersionSerializer(version).data
        return Response(payload)
