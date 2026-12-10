"""结果查询服务：只读聚合 runs 结果，不修改任何业务数据。"""

from decimal import Decimal, InvalidOperation

from django.db.models import Count, F, IntegerField, Min, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from catalog.models import Choice, JuniorSchool, Plan, Student
from core.exceptions import ApiError
from runs.models import AdmissionResult, ChoiceOutcome, PlanBalance, Run

from .constants import REASON_TEXT, UNKNOWN_REASON

BATCHES = (1, 2, 3, 4)
MAX_SCORE = 750

STUDENT_ORDERING = {
    'student_no': 'student_no',
    '-student_no': '-student_no',
    'total_score': 'total_score',
    '-total_score': '-total_score',
}

PLAN_ORDERING = {
    'batch': 'batch',
    '-batch': '-batch',
    'high_school_name': 'high_school__name',
    '-high_school_name': '-high_school__name',
    'remaining_quota': 'remaining_value',
    '-remaining_quota': '-remaining_value',
}


# --------------------------------------------------------------------- 通用工具


def get_finished_run(run_id):
    """读取运行并校验终态；未结束返回 409 RUN_NOT_FINISHED。"""
    run = Run.objects.select_related('data_version').filter(pk=run_id).first()
    if run is None:
        raise ApiError(code='NOT_FOUND', message='运行不存在', status_code=404)
    if run.status not in Run.FINISHED_STATUSES:
        raise ApiError(
            code='RUN_NOT_FINISHED',
            message='运行尚未结束，结果不可查询',
            status_code=409,
            detail={'status': run.status},
        )
    return run


def _number(value):
    """分数统一成整数（存在小数时保留 float）。"""
    if value is None:
        return None
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _int_param(params, name, errors, required=False, minimum=None, maximum=None):
    raw = params.get(name)
    if raw in (None, ''):
        if required:
            errors[name] = ['该参数必填']
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        errors[name] = ['必须是整数']
        return None
    if minimum is not None and value < minimum:
        errors[name] = [f'不能小于 {minimum}']
        return None
    if maximum is not None and value > maximum:
        errors[name] = [f'不能大于 {maximum}']
        return None
    return value


def _score_param(params, name, errors):
    raw = params.get(name)
    if raw in (None, ''):
        return None
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        errors[name] = ['必须是数字']
        return None
    if value < 0 or value > MAX_SCORE:
        errors[name] = [f'必须在 0 到 {MAX_SCORE} 之间']
        return None
    return value


def _raise_validation(errors):
    if errors:
        raise ApiError(
            code='VALIDATION_ERROR',
            message='筛选参数不合法',
            status_code=400,
            field_errors=errors,
        )


def _rate(done, total):
    if not total:
        return 0.0
    return round(float(done) / float(total), 4)


# --------------------------------------------------------------------- 学生结果


def student_queryset(run, params):
    errors = {}
    keyword = (params.get('keyword') or '').strip()
    status = params.get('status') or ''
    if status and status not in ('admitted', 'not_admitted'):
        errors['status'] = ['只能是 admitted 或 not_admitted']
    junior_school_id = _int_param(params, 'junior_school_id', errors, minimum=1)
    batch = _int_param(params, 'batch', errors, minimum=1, maximum=4)
    high_school_id = _int_param(params, 'high_school_id', errors, minimum=1)
    min_score = _score_param(params, 'min_score', errors)
    max_score = _score_param(params, 'max_score', errors)
    ordering = params.get('ordering') or 'student_no'
    if ordering not in STUDENT_ORDERING:
        errors['ordering'] = ['不支持的排序字段']
    if min_score is not None and max_score is not None and min_score > max_score:
        errors['max_score'] = ['不能小于 min_score']
    _raise_validation(errors)

    qs = Student.objects.filter(
        data_version=run.data_version, status=Student.STATUS_ACTIVE
    ).select_related('junior_school')
    if keyword:
        qs = qs.filter(Q(student_no__icontains=keyword) | Q(name__icontains=keyword))
    if junior_school_id is not None:
        qs = qs.filter(junior_school_id=junior_school_id)
    if min_score is not None:
        qs = qs.filter(total_score__gte=min_score)
    if max_score is not None:
        qs = qs.filter(total_score__lte=max_score)

    admission_filter = {'run': run}
    if batch is not None:
        admission_filter['batch'] = batch
    if high_school_id is not None:
        admission_filter['high_school_id'] = high_school_id

    if status == 'admitted':
        qs = qs.filter(id__in=AdmissionResult.objects.filter(**admission_filter).values('student_id'))
    elif status == 'not_admitted':
        qs = qs.exclude(id__in=AdmissionResult.objects.filter(**admission_filter).values('student_id'))
    elif batch is not None or high_school_id is not None:
        # 未指定 status 时，批次/高中筛选按“录取到该批次/该校”理解
        qs = qs.filter(id__in=AdmissionResult.objects.filter(**admission_filter).values('student_id'))
    return qs.order_by(STUDENT_ORDERING[ordering])


def _admission_summary(admission):
    if admission is None:
        return {
            'status': 'not_admitted',
            'admitted_school_name': None,
        }
    return {
        'status': 'admitted',
        'admitted_school_name': admission.high_school.name,
    }


def _serialize_student(student, admission):
    return {
        'student': {
            'id': student.id,
            'student_no': student.student_no,
            'name': student.name,
            'junior_school_id': student.junior_school_id,
            'junior_school_name': student.junior_school.name,
            'total_score': _number(student.total_score),
            'tie_break_no': student.tie_break_no,
        },
        'status': 'admitted' if admission else 'not_admitted',
        'admitted_batch': admission.batch if admission else None,
        'admitted_school_id': admission.high_school_id if admission else None,
        'admitted_school_name': admission.high_school.name if admission else None,
        'admitted_plan_id': admission.plan_id if admission else None,
    }


def build_student_list(run, students):
    ids = [student.id for student in students]
    admissions = {
        row.student_id: row
        for row in AdmissionResult.objects.filter(run=run, student_id__in=ids).select_related('high_school')
    }
    return [_serialize_student(student, admissions.get(student.id)) for student in students]


def _not_reached_reason(admission, choice):
    if admission is None:
        return ''
    if admission.batch < choice.batch:
        return 'ADMITTED_IN_PREVIOUS_BATCH'
    if admission.batch == choice.batch and admission.choice_order < choice.order_no:
        return 'ADMITTED_BY_PRIOR_CHOICE'
    return ''


def _choice_rows(run, student, admission):
    choices = list(
        Choice.objects.filter(student=student)
        .select_related('high_school', 'plan')
        .order_by('batch', 'order_no')
    )
    outcomes = {
        row.choice_id: row
        for row in ChoiceOutcome.objects.filter(run=run, choice_id__in=[item.id for item in choices])
    }
    rows = []
    for choice in choices:
        outcome = outcomes.get(choice.id)
        if outcome is None:
            status = 'not_reached'
            code = _not_reached_reason(admission, choice)
        else:
            status = outcome.status
            code = outcome.reason_code or ''
        if status == 'admitted':
            reason_code = None
            reason_text = None
        else:
            reason_code = code or UNKNOWN_REASON
            reason_text = REASON_TEXT.get(reason_code, REASON_TEXT[UNKNOWN_REASON])
        rows.append(
            {
                'choice_id': choice.id,
                'batch': choice.batch,
                'order_no': choice.order_no,
                'high_school_id': choice.high_school_id,
                'high_school_name': choice.high_school.name if choice.high_school else None,
                'status': status,
                'reason_code': reason_code,
                'reason_text': reason_text,
                'score_at_admission': _number(outcome.score_at_admission) if outcome else None,
            }
        )
    return rows


def get_student_detail(run, student_id):
    student = (
        Student.objects.filter(data_version=run.data_version, pk=student_id)
        .select_related('junior_school')
        .first()
    )
    if student is None:
        raise ApiError(code='NOT_FOUND', message='考生不存在', status_code=404)
    admission = (
        AdmissionResult.objects.filter(run=run, student=student).select_related('high_school').first()
    )
    payload = _serialize_student(student, admission)
    payload['choices'] = _choice_rows(run, student, admission)
    return payload


# --------------------------------------------------------------------- 计划结果


def _with_remaining(run, qs):
    remaining = PlanBalance.objects.filter(run=run, plan=OuterRef('pk')).values('remaining_quota')[:1]
    return qs.annotate(
        remaining_value=Coalesce(Subquery(remaining, output_field=IntegerField()), Value(0))
    )


def plan_queryset(run, params):
    errors = {}
    batch = _int_param(params, 'batch', errors, minimum=1, maximum=4)
    high_school_id = _int_param(params, 'high_school_id', errors, minimum=1)
    category = params.get('category') or ''
    if category and category not in ('self_recruit', 'quota', 'unified'):
        errors['category'] = ['只能是 self_recruit/quota/unified']
    has_remaining = params.get('has_remaining')
    if has_remaining not in (None, ''):
        has_remaining = str(has_remaining).lower()
        if has_remaining not in ('true', 'false', '1', '0'):
            errors['has_remaining'] = ['只能是 true 或 false']
    ordering = params.get('ordering') or 'batch'
    if ordering not in PLAN_ORDERING:
        errors['ordering'] = ['不支持的排序字段']
    _raise_validation(errors)

    qs = Plan.objects.filter(
        data_version=run.data_version, status=Plan.STATUS_ACTIVE
    ).select_related('high_school', 'junior_school')
    qs = _with_remaining(run, qs)
    if batch is not None:
        qs = qs.filter(batch=batch)
    if high_school_id is not None:
        qs = qs.filter(high_school_id=high_school_id)
    if category:
        qs = qs.filter(category=category)
    if has_remaining in ('true', '1'):
        qs = qs.filter(remaining_value__gt=0)
    elif has_remaining in ('false', '0'):
        qs = qs.filter(remaining_value__lte=0)
    return qs.order_by(PLAN_ORDERING[ordering], 'id')


def _plan_last_admission(run, plan, admission_qs=None):
    qs = admission_qs if admission_qs is not None else AdmissionResult.objects.filter(run=run, plan=plan)
    return qs.select_related('student').order_by('total_score', '-tie_break_no', '-id').first()


def _serialize_last_student(row):
    if row is None:
        return None
    return {
        'student_id': row.student_id,
        'student_no': row.student.student_no,
        'name': row.student.name,
        'total_score': _number(row.total_score),
        'tie_break_no': row.student.tie_break_no,
        'choice_order': row.choice_order,
    }


def _serialize_plan(plan, balance, min_score, last_row):
    return {
        'plan_id': plan.id,
        'batch': plan.batch,
        'high_school_id': plan.high_school_id,
        'high_school_name': plan.high_school.name,
        'category': plan.category,
        'initial_quota': balance.initial_quota if balance else plan.initial_quota,
        'transferred_in': balance.transferred_in if balance else 0,
        'admitted_count': balance.admitted_count if balance else 0,
        'remaining_quota': balance.remaining_quota if balance else plan.initial_quota,
        'min_admitted_score': _number(min_score),
        'last_admitted_student': _serialize_last_student(last_row),
    }


def build_plan_list(run, plans):
    ids = [plan.id for plan in plans]
    balances = {row.plan_id: row for row in PlanBalance.objects.filter(run=run, plan_id__in=ids)}
    mins = {
        row['plan_id']: row['min_score']
        for row in AdmissionResult.objects.filter(run=run, plan_id__in=ids)
        .values('plan_id')
        .annotate(min_score=Min('total_score'))
    }
    last_rows = {}
    for row in (
        AdmissionResult.objects.filter(run=run, plan_id__in=ids)
        .select_related('student')
        .order_by('plan_id', 'total_score', '-tie_break_no', '-id')
    ):
        last_rows[row.plan_id] = row
    return [
        _serialize_plan(plan, balances.get(plan.id), mins.get(plan.id), last_rows.get(plan.id))
        for plan in plans
    ]


def get_plan_or_404(run, plan_id):
    plan = (
        Plan.objects.filter(data_version=run.data_version, pk=plan_id)
        .select_related('high_school', 'junior_school')
        .first()
    )
    if plan is None:
        raise ApiError(code='NOT_FOUND', message='计划不存在', status_code=404)
    return plan


def plan_admissions_queryset(run, plan):
    return (
        AdmissionResult.objects.filter(run=run, plan=plan)
        .select_related('student')
        .order_by('admitted_order', 'id')
    )


def serialize_admitted_students(rows):
    return [
        {
            'student_id': row.student_id,
            'student_no': row.student.student_no,
            'name': row.student.name,
            'total_score': _number(row.total_score),
            'tie_break_no': row.student.tie_break_no,
            'choice_order': row.choice_order,
        }
        for row in rows
    ]


def build_plan_detail(run, plan, admitted_rows, admitted_count):
    balance = PlanBalance.objects.filter(run=run, plan=plan).first()
    admission_qs = AdmissionResult.objects.filter(run=run, plan=plan)
    min_score = admission_qs.aggregate(value=Min('total_score'))['value']
    payload = _serialize_plan(plan, balance, min_score, _plan_last_admission(run, plan, admission_qs))
    payload['admitted_students'] = {
        'count': admitted_count,
        'results': serialize_admitted_students(admitted_rows),
    }
    return payload


# --------------------------------------------------------------------- 初中名额


def build_junior_school_result(run, junior_school_id):
    junior_school = JuniorSchool.objects.filter(
        data_version=run.data_version, pk=junior_school_id
    ).first()
    if junior_school is None:
        raise ApiError(code='NOT_FOUND', message='初中不存在', status_code=404)
    balances = (
        PlanBalance.objects.filter(run=run, junior_school=junior_school)
        .select_related('high_school')
        .order_by('batch', 'high_school_id', 'id')
    )
    return {
        'junior_school': {'id': junior_school.id, 'name': junior_school.name},
        'plans': [
            {
                'plan_id': row.plan_id,
                'high_school_id': row.high_school_id,
                'high_school_name': row.high_school.name,
                'initial_quota': row.initial_quota,
                'admitted_count': row.admitted_count,
                'remaining_quota': row.remaining_quota,
            }
            for row in balances
        ],
    }


# --------------------------------------------------------------------- 统计


def _score_distribution(rules, students_qs):
    city_line = (rules or {}).get('city_control_line')
    tier_lines = (rules or {}).get('tier_lines') or []
    raw_lines = []
    if city_line is not None:
        raw_lines.append(city_line)
    raw_lines.extend(tier_lines)
    boundaries = {0}
    for item in raw_lines:
        try:
            value = int(float(item))
        except (TypeError, ValueError):
            continue
        if 0 <= value <= MAX_SCORE:
            boundaries.add(value)
    starts = sorted(boundaries)
    segments = []
    for index, low in enumerate(starts):
        high = starts[index + 1] - 1 if index + 1 < len(starts) else MAX_SCORE
        if high >= low:
            segments.append((low, high))
    counts = [0] * len(segments)
    for score in students_qs.values_list('total_score', flat=True).iterator():
        value = float(score)
        for index, (low, high) in enumerate(segments):
            if low <= value <= high:
                counts[index] += 1
                break
        else:
            counts[-1] += 1
    return [
        {'range': f'{low}-{high}', 'count': counts[index]}
        for index, (low, high) in enumerate(segments)
    ]


def build_stats(run):
    students_qs = Student.objects.filter(
        data_version=run.data_version, status=Student.STATUS_ACTIVE
    )
    total_students = students_qs.count()
    admissions = AdmissionResult.objects.filter(run=run)
    admitted_count = admissions.count()
    admitted_students = admissions.values('student_id').distinct().count()

    plans_qs = Plan.objects.filter(data_version=run.data_version, status=Plan.STATUS_ACTIVE)
    total_plans = plans_qs.count()
    total_quota = (
        PlanBalance.objects.filter(run=run).aggregate(
            total=Coalesce(Sum(F('initial_quota') + F('transferred_in')), Value(0))
        )['total']
        or 0
    )

    admitted_by_batch = {
        row['batch']: row['total']
        for row in admissions.values('batch').annotate(total=Count('id'))
    }
    plans_by_batch = {
        row['batch']: row['total']
        for row in plans_qs.values('batch').annotate(total=Count('id'))
    }
    quota_by_batch = {
        row['batch']: row['total']
        for row in PlanBalance.objects.filter(run=run)
        .values('batch')
        .annotate(total=Sum(F('initial_quota') + F('transferred_in')))
    }

    min_score_by_plan = []
    min_scores = {
        row['plan_id']: row['min_score']
        for row in admissions.values('plan_id').annotate(min_score=Min('total_score'))
    }
    for plan in plans_qs.select_related('high_school').order_by('batch', 'high_school_id', 'id'):
        min_score_by_plan.append(
            {
                'plan_id': plan.id,
                'high_school_name': plan.high_school.name,
                'batch': plan.batch,
                'min_admitted_score': _number(min_scores.get(plan.id)),
            }
        )

    return {
        'overview': {
            'total_students': total_students,
            'admitted_students': admitted_students,
            'not_admitted_students': total_students - admitted_students,
            'total_plans': total_plans,
            'admitted_count': admitted_count,
            'completion_rate': _rate(admitted_count, total_quota),
        },
        'by_batch': [
            {
                'batch': batch,
                'plan_count': plans_by_batch.get(batch, 0),
                'admitted_count': admitted_by_batch.get(batch, 0),
                'completion_rate': _rate(
                    admitted_by_batch.get(batch, 0), quota_by_batch.get(batch, 0)
                ),
            }
            for batch in BATCHES
        ],
        'score_distribution': _score_distribution(run.rules, students_qs),
        'min_score_by_plan': min_score_by_plan,
    }


# --------------------------------------------------------------------- 运行对比


def _admission_key(admission):
    if admission is None:
        return ('not_admitted',)
    return ('admitted', admission.batch, admission.high_school_id, admission.plan_id)


def _student_diff(base_run, other_run, student_id):
    student = (
        Student.objects.filter(data_version=base_run.data_version, pk=student_id)
        .select_related('junior_school')
        .first()
    )
    if student is None:
        raise ApiError(code='NOT_FOUND', message='考生不存在', status_code=404)
    base_admission = (
        AdmissionResult.objects.filter(run=base_run, student=student)
        .select_related('high_school')
        .first()
    )
    other_admission = (
        AdmissionResult.objects.filter(run=other_run, student=student)
        .select_related('high_school')
        .first()
    )
    choices = list(Choice.objects.filter(student=student).order_by('batch', 'order_no'))
    choice_ids = [choice.id for choice in choices]
    base_outcomes = {
        row.choice_id: row
        for row in ChoiceOutcome.objects.filter(run=base_run, choice_id__in=choice_ids)
    }
    other_outcomes = {
        row.choice_id: row
        for row in ChoiceOutcome.objects.filter(run=other_run, choice_id__in=choice_ids)
    }
    choice_diff = []
    for choice in choices:
        base_outcome = base_outcomes.get(choice.id)
        other_outcome = other_outcomes.get(choice.id)
        choice_diff.append(
            {
                'batch': choice.batch,
                'order_no': choice.order_no,
                'base_status': base_outcome.status if base_outcome else 'not_reached',
                'other_status': other_outcome.status if other_outcome else 'not_reached',
                'base_reason_code': (base_outcome.reason_code or None) if base_outcome else None,
                'other_reason_code': (other_outcome.reason_code or None) if other_outcome else None,
            }
        )
    return {
        'base_run_id': base_run.id,
        'other_run_id': other_run.id,
        'student_id': student.id,
        'base': _admission_summary(base_admission),
        'other': _admission_summary(other_admission),
        'changed': _admission_key(base_admission) != _admission_key(other_admission),
        'choice_diff': choice_diff,
    }


def _plan_metrics(run, plan):
    balance = PlanBalance.objects.filter(run=run, plan=plan).first()
    min_score = AdmissionResult.objects.filter(run=run, plan=plan).aggregate(
        value=Min('total_score')
    )['value']
    return {
        'admitted_count': balance.admitted_count if balance else 0,
        'remaining_quota': balance.remaining_quota if balance else 0,
        'min_admitted_score': _number(min_score),
    }


def _plan_diff(base_run, other_run, plan_id):
    plan = (
        Plan.objects.filter(data_version=base_run.data_version, pk=plan_id)
        .select_related('high_school')
        .first()
    )
    if plan is None:
        raise ApiError(code='NOT_FOUND', message='计划不存在', status_code=404)
    base_metrics = _plan_metrics(base_run, plan)
    other_metrics = _plan_metrics(other_run, plan)
    return {
        'base_run_id': base_run.id,
        'other_run_id': other_run.id,
        'plan_id': plan.id,
        'base': base_metrics,
        'other': other_metrics,
        'changed': base_metrics != other_metrics,
    }


def build_diff(base_run, other_run, params):
    if base_run.data_version_id != other_run.data_version_id:
        raise ApiError(
            code='RUN_NOT_COMPARABLE',
            message='两次运行的数据版本不同，无法对比',
            status_code=409,
            detail={
                'base_data_version_id': base_run.data_version_id,
                'other_data_version_id': other_run.data_version_id,
            },
        )
    errors = {}
    student_id = _int_param(params, 'student_id', errors, minimum=1)
    plan_id = _int_param(params, 'plan_id', errors, minimum=1)
    _int_param(params, 'batch', errors, minimum=1, maximum=4)
    if (student_id is None) == (plan_id is None):
        errors.setdefault('student_id', ['student_id 与 plan_id 必须二选一'])
        errors.setdefault('plan_id', ['student_id 与 plan_id 必须二选一'])
    _raise_validation(errors)
    if student_id is not None:
        return _student_diff(base_run, other_run, student_id)
    return _plan_diff(base_run, other_run, plan_id)