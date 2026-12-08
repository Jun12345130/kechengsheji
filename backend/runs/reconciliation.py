"""运行对账：按需计算 5 项一致性检查，不落库。"""

from django.db.models import Count, Sum
from django.utils import timezone

from .models import AdmissionResult, PlanBalance, RunBatch, TransferRecord


def build_reconciliation(run):
    checks = []

    # 1. 每位考生最多录取一次
    duplicate_students = (
        AdmissionResult.objects.filter(run=run)
        .values('student_id')
        .annotate(total=Count('id'))
        .filter(total__gt=1)
        .count()
    )
    checks.append(
        _check(
            'STUDENT_ADMITTED_ONCE',
            '每位考生最多录取一次',
            duplicate_students == 0,
            f'重复录取考生 {duplicate_students} 人',
        )
    )

    # 2. 任何计划录取人数不超过「初始 + 转入」
    over_plans = 0
    balances = list(PlanBalance.objects.filter(run=run))
    for balance in balances:
        if balance.admitted_count > balance.initial_quota + balance.transferred_in:
            over_plans += 1
    checks.append(
        _check(
            'PLAN_NOT_OVER_ADMITTED',
            '计划录取人数不超过可用计划',
            over_plans == 0,
            f'超计划录取 {over_plans} 条计划',
        )
    )

    # 3. 余额等式：初始 + 转入 - 转出 = 录取 + 剩余
    equation_failures = 0
    for balance in balances:
        left = balance.initial_quota + balance.transferred_in - balance.transferred_out
        right = balance.admitted_count + balance.remaining_quota
        if left != right:
            equation_failures += 1
    checks.append(
        _check(
            'BALANCE_EQUATION',
            '余额等式成立',
            equation_failures == 0,
            f'等式不成立 {equation_failures} 条余额',
        )
    )

    # 4. 结转只做一次：同一高中同一来源批次最多一条
    duplicate_transfers = 0
    for row in (
        TransferRecord.objects.filter(run=run)
        .values('high_school_id', 'from_batch')
        .annotate(total=Count('id'))
        .filter(total__gt=1)
    ):
        duplicate_transfers += 1
    checks.append(
        _check(
            'TRANSFER_ONCE',
            '结转只执行一次',
            duplicate_transfers == 0,
            f'重复结转 {duplicate_transfers} 组',
        )
    )

    # 5. 统计与明细一致：批次录取数与录取明细逐批一致
    detail_counts = dict(
        AdmissionResult.objects.filter(run=run)
        .values_list('batch')
        .annotate(total=Count('id'))
    )
    mismatch_batches = 0
    for batch_row in RunBatch.objects.filter(run=run):
        if detail_counts.get(batch_row.batch, 0) != batch_row.admitted_count:
            mismatch_batches += 1
    detail_total = sum(detail_counts.values())
    batch_total = (
        RunBatch.objects.filter(run=run).aggregate(total=Sum('admitted_count'))['total'] or 0
    )
    if detail_total != batch_total:
        mismatch_batches += 1
    checks.append(
        _check(
            'STATS_MATCH_DETAILS',
            '统计数与录取明细一致',
            mismatch_batches == 0,
            f'不一致 {mismatch_batches} 处',
        )
    )

    passed = all(check['passed'] for check in checks)
    return {
        'run_id': run.id,
        'passed': passed,
        'checked_at': timezone.now().isoformat(),
        'checks': checks,
    }


def _check(code, name, passed, message):
    return {
        'code': code,
        'name': name,
        'passed': bool(passed),
        'message': '通过' if passed else message,
    }