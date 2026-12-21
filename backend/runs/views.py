"""阶段五接口：运行生命周期、预检、执行、进度、取消、余额、流水、事件、对账。"""

from django.db import transaction
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import CanViewRuns, IsAdmin, IsRunManager
from catalog.models import Choice, DataVersion, Plan, Student
from core.exceptions import ApiError
from core.idempotency import IdempotencyMixin
from core.masking import mask_for_viewer
from core.pagination import StandardPagination
from simulation.models import RuleConfig

from .executor import start_execution
from .models import (
    EventLog,
    PlanBalance,
    Run,
    RunBatch,
    RunDeletionLog,
    TransferRecord,
)
from .precheck import build_precheck
from .reconciliation import build_reconciliation
from .rules import freeze_rules


# ---------------------------------------------------------------------- 通用工具


def _int_value(value, field, errors, required=False):
    if value in (None, ''):
        if required:
            errors[field] = ['该字段为必填项。']
        return None
    if isinstance(value, bool):
        errors[field] = ['必须是整数']
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            pass
    errors[field] = ['必须是整数']
    return None


def _raise_validation(errors):
    raise ApiError(
        code='VALIDATION_ERROR',
        message='请求参数不合法',
        status_code=400,
        field_errors=errors,
    )


def _get_run(pk):
    run = Run.objects.select_related('data_version', 'operator').filter(pk=pk).first()
    if run is None:
        raise ApiError(code='NOT_FOUND', message='运行不存在', status_code=404)
    return run


def _run_payload(run):
    operator = None
    if run.operator_id:
        operator = {'id': run.operator_id, 'username': run.operator.username}
    return {
        'id': run.id,
        'run_no': run.run_no,
        'data_version_id': run.data_version_id,
        'data_version_no': run.data_version.version_no,
        'mode': run.mode,
        'status': run.status,
        'current_batch': run.current_batch,
        'precheck_passed': run.precheck_passed,
        'total_students': run.total_students,
        'admitted_count': run.admitted_count,
        'created_at': run.created_at,
        'started_at': run.started_at,
        'finished_at': run.finished_at,
        'operator': operator,
    }


def _progress_payload(run):
    rows = {row.batch: row for row in RunBatch.objects.filter(run=run)}
    current_row = rows.get(run.current_batch)
    batches = []
    for batch in (1, 2, 3, 4):
        row = rows.get(batch)
        batches.append(
            {
                'batch': batch,
                'status': row.status if row else RunBatch.STATUS_PENDING,
                'admitted_count': row.admitted_count if row else 0,
                'remaining_quota': row.remaining_quota if row else 0,
            }
        )
    return {
        'run_id': run.id,
        'status': run.status,
        'current_batch': run.current_batch,
        'current_batch_status': current_row.status if current_row else None,
        'current_tier': float(run.current_tier) if run.current_tier is not None else None,
        'current_choice_order': run.current_choice_order,
        'processed_students': run.processed_students,
        'admitted_count': run.admitted_count,
        'total_students': run.total_students,
        'batches': batches,
        'updated_at': run.updated_at,
    }


def _next_run_no():
    prefix = f'RUN-{timezone.localdate():%Y%m%d}-'
    last = Run.objects.filter(run_no__startswith=prefix).order_by('-run_no').first()
    sequence = 1
    if last is not None:
        try:
            sequence = int(last.run_no.rsplit('-', 1)[1]) + 1
        except (IndexError, ValueError):
            sequence = Run.objects.filter(run_no__startswith=prefix).count() + 1
    candidate = f'{prefix}{sequence:03d}'
    while Run.objects.filter(run_no=candidate).exists():
        sequence += 1
        candidate = f'{prefix}{sequence:03d}'
    return candidate


# ---------------------------------------------------------------------- 运行列表/创建


class RunListCreateView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), IsRunManager()]
        return [IsAuthenticated(), CanViewRuns()]

    def get(self, request):
        errors = {}
        queryset = Run.objects.select_related('data_version', 'operator')

        status_raw = request.query_params.get('status')
        if status_raw:
            if status_raw not in dict(Run.STATUS_CHOICES):
                errors['status'] = ['不是合法的运行状态']
            else:
                queryset = queryset.filter(status=status_raw)

        version_raw = request.query_params.get('data_version_id')
        if version_raw not in (None, ''):
            version_id = _int_value(version_raw, 'data_version_id', errors)
            if version_id is not None:
                queryset = queryset.filter(data_version_id=version_id)

        ordering = request.query_params.get('ordering') or '-created_at'
        ordering_whitelist = {'created_at', '-created_at', 'id', '-id', 'run_no', '-run_no'}
        if ordering not in ordering_whitelist:
            errors['ordering'] = ['不支持的排序字段']
        if errors:
            _raise_validation(errors)

        queryset = queryset.order_by(ordering)
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response([_run_payload(run) for run in page])

    def post(self, request, *args, **kwargs):
        return self._idempotent(self._handle_post, request, *args, **kwargs)

    def _handle_post(self, request):
        data = request.data or {}
        errors = {}
        version_id = _int_value(
            data.get('data_version_id'), 'data_version_id', errors, required=True
        )
        mode = data.get('mode') or Run.MODE_ALL
        if mode not in dict(Run.MODE_CHOICES):
            errors['mode'] = ['只能是 all 或 by_batch']
        if errors:
            _raise_validation(errors)

        version = DataVersion.objects.filter(pk=version_id).first()
        if version is None:
            raise ApiError(
                code='DATA_VERSION_NOT_READY',
                message='数据版本不存在或数据不完整，无法创建运行',
                status_code=409,
            )

        has_data = (
            Student.objects.filter(data_version=version).exists()
            and Plan.objects.filter(data_version=version).exists()
            and Choice.objects.filter(data_version=version).exists()
        )
        if not has_data:
            raise ApiError(
                code='DATA_VERSION_NOT_READY',
                message='数据版本缺少考生、计划或志愿，无法创建运行',
                status_code=409,
            )

        if not version.data_frozen:
            raise ApiError(
                code='DATA_NOT_FROZEN',
                message='数据尚未冻结：请先由数据管理员确认并冻结数据版本，再创建运行',
                status_code=409,
            )
        rule_config = RuleConfig.objects.filter(data_version=version).first()
        if rule_config is None or not rule_config.has_approved:
            raise ApiError(
                code='RULE_NOT_APPROVED',
                message='规则参数尚未审批通过：请先由规则管理员提交、超级管理员审批规则后，再创建运行',
                status_code=409,
            )
        if rule_config.approval_status == RuleConfig.APPROVAL_PENDING:
            raise ApiError(
                code='RULE_PENDING_APPROVAL',
                message='规则参数有待审批的修改：请等待超级管理员审批通过或驳回后再创建运行',
                status_code=409,
            )

        if Run.objects.filter(data_version=version, status__in=Run.ACTIVE_STATUSES).exists():
            raise ApiError(
                code='RUN_IN_PROGRESS',
                message='该数据版本已有未结束的运行',
                status_code=409,
            )

        run = Run.objects.create(
            run_no=_next_run_no(),
            data_version=version,
            mode=mode,
            operator=request.user,
            rules=freeze_rules(version),
            total_students=Student.objects.filter(
                data_version=version, status=Student.STATUS_ACTIVE
            ).count(),
        )
        RunBatch.objects.bulk_create(
            [RunBatch(run=run, batch=batch, status=RunBatch.STATUS_PENDING) for batch in (1, 2, 3, 4)]
        )
        return Response(_run_payload(run), status=201)


class RunDetailView(APIView):
    permission_classes = [IsAuthenticated, CanViewRuns]

    def get_permissions(self):
        if self.request.method == 'DELETE':
            return [IsAuthenticated(), IsAdmin()]
        return [IsAuthenticated(), CanViewRuns()]

    def get(self, request, pk):
        return Response(_run_payload(_get_run(pk)))

    def delete(self, request, pk):
        """超级管理员清理终态运行；只记录审计日志，不级联删除日志。"""
        reason = str(request.data.get('reason') or request.query_params.get('reason') or '').strip()[:200]
        with transaction.atomic():
            run = (
                Run.objects.select_for_update()
                .select_related('data_version', 'operator')
                .filter(pk=pk)
                .first()
            )
            if run is None:
                raise ApiError(code='NOT_FOUND', message='运行不存在', status_code=404)
            if run.status not in Run.FINISHED_STATUSES:
                raise ApiError(
                    code='RUN_NOT_DELETABLE',
                    message='仅已结束（已完成/失败/已取消）的运行可以删除；运行中的任务请先取消',
                    status_code=409,
                    detail={'run_id': run.id, 'status': run.status},
                )
            log = RunDeletionLog.objects.create(
                run_id=run.id,
                run_no=run.run_no,
                data_version_no=run.data_version.version_no,
                mode=run.mode,
                status=run.status,
                total_students=run.total_students,
                admitted_count=run.admitted_count,
                operator_name=run.operator.username if run.operator_id else '',
                reason=reason,
                deleted_by=request.user,
            )
            run_no = run.run_no
            run.delete()
        return Response(
            {'deleted': True, 'run_id': pk, 'run_no': run_no, 'log_id': log.id},
            status=200,
        )


class RunDeletionLogListView(APIView):
    """仅超级管理员可见：运行删除审计记录。"""

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        rows = RunDeletionLog.objects.select_related('deleted_by').order_by('-deleted_at', '-id')[:200]
        data = [
            {
                'id': row.id,
                'run_id': row.run_id,
                'run_no': row.run_no,
                'data_version_no': row.data_version_no,
                'mode': row.mode,
                'status': row.status,
                'total_students': row.total_students,
                'admitted_count': row.admitted_count,
                'operator_name': row.operator_name,
                'reason': row.reason,
                'deleted_by': row.deleted_by.username if row.deleted_by_id else None,
                'deleted_at': row.deleted_at,
            }
            for row in rows
        ]
        return Response({'count': len(data), 'results': data})


# ---------------------------------------------------------------------- 预检/执行/进度/取消


class RunPrecheckView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, IsRunManager]

    def post(self, request, pk, *args, **kwargs):
        return self._idempotent(self._handle_post, request, pk, *args, **kwargs)

    def _handle_post(self, request, pk):
        run = _get_run(pk)
        if run.status not in (Run.STATUS_DRAFT, Run.STATUS_VALIDATING, Run.STATUS_READY):
            raise ApiError(
                code='RUN_ALREADY_STARTED',
                message='运行已开始或已结束，不能重新预检',
                status_code=409,
            )
        Run.objects.filter(pk=run.pk).update(status=Run.STATUS_VALIDATING)
        report = build_precheck(run)
        passed = bool(report['passed'])
        Run.objects.filter(pk=run.pk).update(
            status=Run.STATUS_READY if passed else Run.STATUS_DRAFT,
            precheck_passed=passed,
            precheck_checked_at=timezone.now(),
            precheck_report=report,
        )
        return Response(report)


class RunExecuteView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, IsRunManager]

    def post(self, request, pk, *args, **kwargs):
        return self._idempotent(self._handle_post, request, pk, *args, **kwargs)

    def _handle_post(self, request, pk):
        data = request.data or {}
        errors = {}
        raw_batch = data.get('batch')
        if raw_batch in (None, ''):
            errors['batch'] = ['该字段为必填项。']
            batch = None
        elif raw_batch == 'all':
            batch = 'all'
        else:
            batch = _int_value(raw_batch, 'batch', errors)
            if batch is not None and batch not in (1, 2, 3, 4):
                errors['batch'] = ['必须是 1、2、3、4 或 all']
        if errors:
            _raise_validation(errors)

        run = _get_run(pk)
        if run.status in Run.FINISHED_STATUSES:
            raise ApiError(code='RUN_FINISHED', message='运行已结束，不能再次执行', status_code=409)
        if run.status in (Run.STATUS_QUEUED, Run.STATUS_RUNNING, Run.STATUS_VALIDATING):
            raise ApiError(code='RUN_IN_PROGRESS', message='运行正在执行中', status_code=409)
        if not run.precheck_passed:
            raise ApiError(
                code='PRECHECK_REQUIRED',
                message='请先完成预检且预检通过后再执行',
                status_code=409,
            )
        if not run.data_version.data_frozen:
            raise ApiError(
                code='DATA_NOT_FROZEN',
                message='数据版本当前未冻结，无法执行投档；请先由数据管理员冻结数据版本',
                status_code=409,
            )

        # 执行前内部复跑预检；数据在提交前仍可能变化
        report = build_precheck(run)
        if not report['passed']:
            Run.objects.filter(pk=run.pk).update(
                precheck_passed=False,
                precheck_checked_at=timezone.now(),
                precheck_report=report,
                status=Run.STATUS_DRAFT,
            )
            raise ApiError(
                code='PRECHECK_REQUIRED',
                message='预检未通过，无法执行',
                status_code=409,
                detail={'summary': report['summary']},
            )

        accepted_at = timezone.now()
        with transaction.atomic():
            locked_run = Run.objects.select_for_update().filter(pk=pk).first()
            if locked_run is None:
                raise ApiError(code='NOT_FOUND', message='运行不存在', status_code=404)
            if locked_run.status in Run.FINISHED_STATUSES:
                raise ApiError(code='RUN_FINISHED', message='运行已结束，不能再次执行', status_code=409)
            if locked_run.status in (Run.STATUS_QUEUED, Run.STATUS_RUNNING):
                raise ApiError(code='RUN_IN_PROGRESS', message='运行正在执行中', status_code=409)

            rows = {row.batch: row for row in RunBatch.objects.filter(run=locked_run)}
            for batch_no in (1, 2, 3, 4):
                if batch_no not in rows:
                    rows[batch_no] = RunBatch.objects.create(
                        run=locked_run, batch=batch_no, status=RunBatch.STATUS_PENDING
                    )

            if batch == 'all':
                targets = [
                    batch_no
                    for batch_no in (1, 2, 3, 4)
                    if rows[batch_no].status != RunBatch.STATUS_COMPLETED
                ]
                if not targets:
                    raise ApiError(
                        code='BATCH_ALREADY_COMPLETED',
                        message='四个批次均已完成',
                        status_code=409,
                    )
            else:
                if rows[batch].status == RunBatch.STATUS_COMPLETED:
                    raise ApiError(
                        code='BATCH_ALREADY_COMPLETED',
                        message=f'第 {batch} 批已完成，不能重复执行',
                        status_code=409,
                    )
                next_pending = next(
                    (
                        batch_no
                        for batch_no in (1, 2, 3, 4)
                        if rows[batch_no].status != RunBatch.STATUS_COMPLETED
                    ),
                    None,
                )
                if next_pending != batch:
                    raise ApiError(
                        code='BATCH_OUT_OF_ORDER',
                        message='必须按 1→2→3→4 的顺序执行批次',
                        status_code=409,
                    )
                targets = [batch]

            Run.objects.filter(pk=locked_run.pk).update(
                status=Run.STATUS_QUEUED, cancel_requested=False
            )
            run_id = locked_run.pk
            transaction.on_commit(lambda: start_execution(run_id, targets))

        return Response(
            {
                'run_id': run_id,
                'status': Run.STATUS_QUEUED,
                'batch': batch,
                'batches': targets,
                'accepted_at': accepted_at,
            },
            status=202,
        )


class RunProgressView(APIView):
    permission_classes = [IsAuthenticated, CanViewRuns]

    def get(self, request, pk):
        return Response(_progress_payload(_get_run(pk)))


class RunCancelView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, IsRunManager]

    def post(self, request, pk, *args, **kwargs):
        return self._idempotent(self._handle_post, request, pk, *args, **kwargs)

    def _handle_post(self, request, pk):
        with transaction.atomic():
            run = Run.objects.select_for_update().filter(pk=pk).first()
            if run is None:
                raise ApiError(code='NOT_FOUND', message='运行不存在', status_code=404)
            if run.status in Run.FINISHED_STATUSES:
                raise ApiError(
                    code='RUN_FINISHED', message='运行已结束，无法取消', status_code=409
                )
            if run.status in (
                Run.STATUS_DRAFT,
                Run.STATUS_VALIDATING,
                Run.STATUS_READY,
                Run.STATUS_QUEUED,
            ):
                status = Run.STATUS_CANCELLED
                Run.objects.filter(pk=run.pk).update(
                    cancel_requested=True,
                    status=status,
                    finished_at=timezone.now(),
                )
            else:
                # 执行中：只置协作式取消标记，线程在批次/梯度/志愿轮次边界停止
                status = run.status
                Run.objects.filter(pk=run.pk).update(cancel_requested=True)
        return Response(
            {'run_id': run.id, 'status': status, 'cancel_requested': True},
            status=202,
        )


# ---------------------------------------------------------------------- 余额/流水/事件/对账


class RunBalancesView(APIView):
    permission_classes = [IsAuthenticated, CanViewRuns]
    pagination_class = StandardPagination

    def get(self, request, pk):
        run = _get_run(pk)
        errors = {}
        batch = _int_value(request.query_params.get('batch'), 'batch', errors, required=True)
        if batch is not None and batch not in (1, 2, 3, 4):
            errors['batch'] = ['必须是 1、2、3 或 4']
        high_school_id = _int_value(
            request.query_params.get('high_school_id'), 'high_school_id', errors
        )
        junior_school_id = _int_value(
            request.query_params.get('junior_school_id'), 'junior_school_id', errors
        )
        only_remaining = str(request.query_params.get('only_remaining', '')).lower() in (
            '1',
            'true',
            'yes',
        )
        if errors:
            _raise_validation(errors)

        queryset = PlanBalance.objects.filter(run=run, batch=batch).select_related(
            'high_school', 'junior_school'
        )
        if high_school_id is not None:
            queryset = queryset.filter(high_school_id=high_school_id)
        if batch == 2 and junior_school_id is not None:
            queryset = queryset.filter(junior_school_id=junior_school_id)

        if batch == 2:
            items = [
                {
                    'batch': row.batch,
                    'high_school_id': row.high_school_id,
                    'high_school_name': row.high_school.name if row.high_school_id else None,
                    'junior_school_id': row.junior_school_id,
                    'junior_school_name': row.junior_school.name if row.junior_school_id else None,
                    'initial_quota': row.initial_quota,
                    'transferred_in': row.transferred_in,
                    'transferred_out': row.transferred_out,
                    'admitted_count': row.admitted_count,
                    'remaining_quota': row.remaining_quota,
                }
                for row in queryset
            ]
        else:
            aggregated = {}
            for row in queryset:
                item = aggregated.setdefault(
                    row.high_school_id,
                    {
                        'batch': batch,
                        'high_school_id': row.high_school_id,
                        'high_school_name': row.high_school.name if row.high_school_id else None,
                        'junior_school_id': None,
                        'junior_school_name': None,
                        'initial_quota': 0,
                        'transferred_in': 0,
                        'transferred_out': 0,
                        'admitted_count': 0,
                        'remaining_quota': 0,
                    },
                )
                item['initial_quota'] += row.initial_quota
                item['transferred_in'] += row.transferred_in
                item['transferred_out'] += row.transferred_out
                item['admitted_count'] += row.admitted_count
                item['remaining_quota'] += row.remaining_quota
            items = [aggregated[key] for key in sorted(aggregated)]

        if only_remaining:
            items = [item for item in items if item['remaining_quota'] > 0]

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(items, request, view=self)
        return paginator.get_paginated_response(page)


class RunTransfersView(APIView):
    permission_classes = [IsAuthenticated, CanViewRuns]
    pagination_class = StandardPagination

    def get(self, request, pk):
        run = _get_run(pk)
        errors = {}
        from_batch = _int_value(request.query_params.get('from_batch'), 'from_batch', errors)
        to_batch = _int_value(request.query_params.get('to_batch'), 'to_batch', errors)
        high_school_id = _int_value(
            request.query_params.get('high_school_id'), 'high_school_id', errors
        )
        if errors:
            _raise_validation(errors)

        queryset = TransferRecord.objects.filter(run=run).select_related('high_school')
        if from_batch is not None:
            queryset = queryset.filter(from_batch=from_batch)
        if to_batch is not None:
            queryset = queryset.filter(to_batch=to_batch)
        if high_school_id is not None:
            queryset = queryset.filter(high_school_id=high_school_id)
        queryset = queryset.order_by('created_at', 'id')

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        data = [
            {
                'id': row.id,
                'high_school_id': row.high_school_id,
                'high_school_name': row.high_school.name if row.high_school_id else None,
                'from_batch': row.from_batch,
                'to_batch': row.to_batch,
                'amount': row.amount,
                'remark': row.remark,
                'created_at': row.created_at,
            }
            for row in page
        ]
        return paginator.get_paginated_response(data)


class EventPagination(StandardPagination):
    page_size = 50
    max_page_size = 200


class RunEventsView(APIView):
    permission_classes = [IsAuthenticated, CanViewRuns]
    pagination_class = EventPagination

    def get(self, request, pk):
        run = _get_run(pk)
        errors = {}
        batch = _int_value(request.query_params.get('batch'), 'batch', errors)
        choice_order = _int_value(
            request.query_params.get('choice_order'), 'choice_order', errors
        )
        high_school_id = _int_value(
            request.query_params.get('high_school_id'), 'high_school_id', errors
        )
        tier_raw = request.query_params.get('tier')
        tier = None
        if tier_raw not in (None, ''):
            try:
                tier = float(tier_raw)
            except (TypeError, ValueError):
                errors['tier'] = ['必须是数字']
        event_type = request.query_params.get('event_type')
        if event_type and event_type not in dict(EventLog.EVENT_CHOICES):
            errors['event_type'] = ['不是合法的事件类型']
        if errors:
            _raise_validation(errors)

        queryset = EventLog.objects.filter(run=run).select_related('high_school')
        if batch is not None:
            queryset = queryset.filter(batch=batch)
        if tier is not None:
            queryset = queryset.filter(tier=tier)
        if choice_order is not None:
            queryset = queryset.filter(choice_order=choice_order)
        if high_school_id is not None:
            queryset = queryset.filter(high_school_id=high_school_id)
        if event_type:
            queryset = queryset.filter(event_type=event_type)
        result = request.query_params.get('result')
        if result:
            queryset = queryset.filter(result=result)
        student_no = request.query_params.get('student_no')
        if student_no:
            queryset = queryset.filter(student_no=student_no)
        keyword = request.query_params.get('keyword')
        if keyword:
            queryset = queryset.filter(message__icontains=keyword)
        queryset = queryset.order_by('created_at', 'id')

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        data = [
            {
                'id': row.id,
                'batch': row.batch,
                'tier': float(row.tier) if row.tier is not None else None,
                'choice_order': row.choice_order,
                'event_type': row.event_type,
                'result': row.result,
                'student_id': row.student_id,
                'student_no': row.student_no,
                'high_school_id': row.high_school_id,
                'high_school_name': row.high_school.name if row.high_school_id else None,
                'reason_code': row.reason_code,
                'balance_before': row.balance_before,
                'balance_after': row.balance_after,
                'message': row.message,
                'created_at': row.created_at,
            }
            for row in page
        ]
        data = mask_for_viewer(data, request)
        return paginator.get_paginated_response(data)


class RunReconciliationView(APIView):
    permission_classes = [IsAuthenticated, CanViewRuns]

    def get(self, request, pk):
        run = _get_run(pk)
        return Response(build_reconciliation(run))
