"""结果导出：CSV（UTF-8 with BOM），列头按阶段六确认口径。"""

import csv
import io
from decimal import Decimal

from django.http import HttpResponse

from core.exceptions import ApiError
from core.masking import mask_name, mask_student_no
from runs.models import AdmissionResult, PlanBalance, TransferRecord

from . import services

STUDENT_HEADER = [
    '考生编号',
    '姓名',
    '初中',
    '总分',
    '同分序号',
    '状态',
    '录取批次',
    '录取高中',
    '录取计划ID',
]

PLAN_HEADER = [
    '批次',
    '高中',
    '类别',
    '计划ID',
    '初始计划',
    '转入',
    '录取数',
    '剩余',
    '最低录取分',
]

TRANSFER_HEADER = ['原批次', '转入批次', '高中', '金额', '备注', '创建时间']

STATS_HEADER = ['类别', '项目', '批次或区间', '值']


def _score_text(value):
    """CSV 分数统一保留一位小数，与库中 decimal(6,1) 口径一致。"""
    if value in (None, ''):
        return ''
    return f'{Decimal(str(value)):.1f}'


def _csv_response(filename, header, rows):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, lineterminator='\r\n')
    writer.writerow(header)
    writer.writerows(rows)
    content = '\ufeff' + buffer.getvalue()
    response = HttpResponse(content.encode('utf-8'), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def export_students(run, params, mask_viewer=False):
    qs = services.student_queryset(run, params)
    admissions = {
        row.student_id: row
        for row in AdmissionResult.objects.filter(run=run).select_related('high_school')
    }
    rows = []
    for student in qs.select_related('junior_school').iterator():
        admission = admissions.get(student.id)
        rows.append(
            [
                mask_student_no(student.student_no) if mask_viewer else student.student_no,
                mask_name(student.name) if mask_viewer else student.name,
                student.junior_school.name,
                _score_text(student.total_score),
                student.tie_break_no,
                '已录取' if admission else '未录取',
                admission.batch if admission else '',
                admission.high_school.name if admission else '',
                admission.plan_id if admission else '',
            ]
        )
    return _csv_response(f'students_run{run.id}.csv', STUDENT_HEADER, rows)


def export_plans(run, params, mask_viewer=False):
    qs = services.plan_queryset(run, params)
    plans = list(qs)
    balances = {
        row.plan_id: row
        for row in PlanBalance.objects.filter(run=run, plan_id__in=[plan.id for plan in plans])
    }
    rows = []
    for plan in plans:
        balance = balances.get(plan.id)
        rows.append(
            [
                plan.batch,
                plan.high_school.name,
                plan.category,
                plan.id,
                balance.initial_quota if balance else plan.initial_quota,
                balance.transferred_in if balance else 0,
                balance.admitted_count if balance else 0,
                balance.remaining_quota if balance else plan.initial_quota,
                _score_text(
                    AdmissionResult.objects.filter(run=run, plan=plan)
                    .order_by('total_score')
                    .values_list('total_score', flat=True)
                    .first()
                ),
            ]
        )
    return _csv_response(f'plans_run{run.id}.csv', PLAN_HEADER, rows)


def export_transfers(run, params, mask_viewer=False):
    errors = {}
    batch = services._int_param(params, 'batch', errors, minimum=1, maximum=4)
    services._raise_validation(errors)
    qs = TransferRecord.objects.filter(run=run).select_related('high_school')
    if batch is not None:
        qs = qs.filter(from_batch=batch)
    rows = [
        [
            row.from_batch,
            row.to_batch,
            row.high_school.name,
            row.amount,
            row.remark,
            row.created_at.isoformat(),
        ]
        for row in qs.order_by('created_at', 'id')
    ]
    return _csv_response(f'transfers_run{run.id}.csv', TRANSFER_HEADER, rows)


def export_stats(run, params, mask_viewer=False):
    stats = services.build_stats(run)
    rows = []
    for key, value in stats['overview'].items():
        rows.append(['overview', key, '', value])
    for item in stats['by_batch']:
        for key in ('plan_count', 'admitted_count', 'completion_rate'):
            rows.append(['by_batch', key, item['batch'], item[key]])
    for item in stats['score_distribution']:
        rows.append(['score_distribution', 'count', item['range'], item['count']])
    for item in stats['min_score_by_plan']:
        label = f'{item["high_school_name"]}(计划{item["plan_id"]})'
        rows.append(
            ['min_score_by_plan', 'min_admitted_score', label, _score_text(item['min_admitted_score'])]
        )
    return _csv_response(f'stats_run{run.id}.csv', STATS_HEADER, rows)


EXPORTERS = {
    'students': export_students,
    'plans': export_plans,
    'transfers': export_transfers,
    'stats': export_stats,
}


def export_csv(run, export_type, params, mask_viewer=False):
    if export_type not in EXPORTERS:
        raise ApiError(
            code='VALIDATION_ERROR',
            message='导出类型不合法',
            status_code=400,
            field_errors={'type': ['必须是 students/plans/transfers/stats 之一']},
        )
    fmt = params.get('format') or 'csv'
    if fmt != 'csv':
        raise ApiError(
            code='UNSUPPORTED_FORMAT',
            message='仅支持 csv 导出',
            status_code=400,
            field_errors={'format': ['仅支持 csv']},
        )
    return EXPORTERS[export_type](run, params, mask_viewer=mask_viewer)
