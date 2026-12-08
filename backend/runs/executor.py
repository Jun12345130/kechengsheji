"""运行生命周期执行器：202 排队后由后台线程执行，协作式取消在批次/梯度/志愿轮次边界生效。"""

import logging
import threading

from django.db import close_old_connections, transaction
from django.utils import timezone

from catalog.models import DataVersion, Plan

from .admission import BatchEngine
from .models import AdmissionResult, ChoiceOutcome, EventLog, PlanBalance, Run, RunBatch

logger = logging.getLogger('runs')


def initialize_balances(run):
    """按版本内启用的计划初始化四个批次的余额（幂等）。"""
    if PlanBalance.objects.filter(run=run).exists():
        return
    rows = []
    for plan in Plan.objects.filter(
        data_version=run.data_version, status=Plan.STATUS_ACTIVE
    ).order_by('id'):
        rows.append(
            PlanBalance(
                run=run,
                batch=plan.batch,
                high_school=plan.high_school,
                junior_school=plan.junior_school,
                plan=plan,
                initial_quota=plan.initial_quota,
                remaining_quota=plan.initial_quota,
            )
        )
    PlanBalance.objects.bulk_create(rows)


def start_execution(run_id, batches):
    """启动后台线程执行；调用方须在事务提交后触发。"""
    thread = threading.Thread(
        target=_worker,
        args=(run_id, list(batches)),
        daemon=True,
        name=f'run-executor-{run_id}',
    )
    thread.start()


def _worker(run_id, batches):
    close_old_connections()
    try:
        execute_batches(run_id, batches)
    except Exception:  # noqa: BLE001 - 后台线程必须兜底，避免运行永久停在 running
        logger.exception('运行 %s 执行失败', run_id)
        Run.objects.filter(pk=run_id).update(
            status=Run.STATUS_FAILED,
            finished_at=timezone.now(),
            current_tier=None,
            current_choice_order=None,
        )
    finally:
        close_old_connections()


def execute_batches(run_id, batches):
    run = Run.objects.select_related('data_version').get(pk=run_id)
    if run.status == Run.STATUS_CANCELLED:
        return

    now = timezone.now()
    updated = (
        Run.objects.filter(pk=run_id)
        .exclude(status__in=Run.FINISHED_STATUSES)
        .update(
            status=Run.STATUS_RUNNING,
            started_at=run.started_at or now,
            current_batch=batches[0] if batches else run.current_batch,
        )
    )
    if not updated:
        return

    # 运行开始即锁定输入数据版本（只读，不允许再修改）
    DataVersion.objects.filter(pk=run.data_version_id).update(status=DataVersion.STATUS_LOCKED)
    initialize_balances(run)

    def cancel_check():
        row = Run.objects.filter(pk=run_id).values('cancel_requested', 'status').first()
        if row is None:
            return True
        return bool(row['cancel_requested']) or row['status'] == Run.STATUS_CANCELLED

    engine = BatchEngine(run, cancel_check=cancel_check)

    for batch in batches:
        if cancel_check():
            _finish_cancelled(run_id)
            return

        batch_row, _ = RunBatch.objects.get_or_create(run=run, batch=batch)
        batch_row.status = RunBatch.STATUS_RUNNING
        batch_row.started_at = batch_row.started_at or timezone.now()
        batch_row.save(update_fields=['status', 'started_at'])
        Run.objects.filter(pk=run_id).update(current_batch=batch)
        EventLog.objects.create(
            run=run,
            batch=batch,
            event_type=EventLog.EVENT_BATCH_START,
            result='running',
            message=f'第 {batch} 批开始执行',
        )

        completed = engine.run_batch(batch)
        if not completed:
            batch_row.status = RunBatch.STATUS_PENDING
            batch_row.save(update_fields=['status'])
            _finish_cancelled(run_id)
            return

        with transaction.atomic():
            summary = engine.commit()
            batch_row.status = RunBatch.STATUS_COMPLETED
            batch_row.admitted_count = summary['admitted_count']
            batch_row.remaining_quota = summary['remaining_quota']
            batch_row.finished_at = timezone.now()
            batch_row.save(
                update_fields=['status', 'admitted_count', 'remaining_quota', 'finished_at']
            )
            EventLog.objects.create(
                run=run,
                batch=batch,
                event_type=EventLog.EVENT_BATCH_END,
                result='completed',
                message=(
                    f'第 {batch} 批执行完成，录取 {summary["admitted_count"]} 人，'
                    f'剩余计划 {summary["remaining_quota"]}'
                ),
            )

    run.refresh_from_db()
    if run.cancel_requested or run.status == Run.STATUS_CANCELLED:
        _finish_cancelled(run_id)
        return

    last_batch = batches[-1]
    completed_batches = RunBatch.objects.filter(
        run=run, status=RunBatch.STATUS_COMPLETED
    ).count()
    admitted_total = AdmissionResult.objects.filter(run=run).count()
    processed_total = len(
        set(ChoiceOutcome.objects.filter(run=run).values_list('choice__student_id', flat=True))
    )
    now = timezone.now()
    if completed_batches >= 4:
        Run.objects.filter(pk=run_id).update(
            status=Run.STATUS_SUCCEEDED,
            finished_at=now,
            current_tier=None,
            current_choice_order=None,
            current_batch=last_batch,
            processed_students=run.total_students,
            admitted_count=admitted_total,
        )
    else:
        Run.objects.filter(pk=run_id).update(
            status=Run.STATUS_READY,
            current_tier=None,
            current_choice_order=None,
            current_batch=last_batch,
            processed_students=processed_total,
            admitted_count=admitted_total,
        )


def _finish_cancelled(run_id):
    Run.objects.filter(pk=run_id).update(
        status=Run.STATUS_CANCELLED,
        finished_at=timezone.now(),
        current_tier=None,
        current_choice_order=None,
        admitted_count=AdmissionResult.objects.filter(run_id=run_id).count(),
    )