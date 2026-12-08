"""投档预检：11 个问题码，error 阻断执行，warning 仅提示。"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Count
from django.utils import timezone

from catalog.models import Choice, Plan, Qualification, Student

SEVERITY_ERROR = 'error'
SEVERITY_WARNING = 'warning'

# 警告类问题：不阻断执行
WARNING_CODES = {'QUALIFICATION_MISSING', 'STUDENT_NO_CHOICE'}

MAX_ISSUES = 500


def _issue(code, severity, message, entity='', entity_id=None, student_id=None, batch=None, field=''):
    return {
        'code': code,
        'severity': severity,
        'entity': entity,
        'entity_id': entity_id,
        'student_id': student_id,
        'batch': batch,
        'field': field,
        'message': message,
    }


def _control_line(plan, city_line):
    if plan is not None and plan.control_line is not None:
        return plan.control_line
    return city_line


def build_precheck(run):
    """计算预检报告，不落库；调用方负责保存到 Run。"""
    version = run.data_version
    issues = []
    students = list(Student.objects.filter(data_version=version).select_related('junior_school'))
    student_map = {student.id: student for student in students}

    student_ids = [student.id for student in students]

    # 1. 考生业务编号重复
    for row in (
        Student.objects.filter(data_version=version)
        .values('student_no')
        .annotate(total=Count('id'))
        .filter(total__gt=1)
    ):
        issues.append(
            _issue(
                'STUDENT_DUPLICATE_NO',
                SEVERITY_ERROR,
                f'考生编号 {row["student_no"]} 在版本内重复 {row["total"]} 次',
                entity='student',
                field='student_no',
            )
        )

    # 2. 总分越界
    for student in students:
        score = student.total_score
        if score is None or score < Decimal('0') or score > Decimal('750'):
            issues.append(
                _issue(
                    'STUDENT_SCORE_INVALID',
                    SEVERITY_ERROR,
                    f'考生 {student.student_no} 总分 {score} 不在 0–750 之间',
                    entity='student',
                    entity_id=student.id,
                    student_id=student.id,
                    field='total_score',
                )
            )

    # 3. 同分序号非法或同分内重复
    for student in students:
        if not student.tie_break_no or student.tie_break_no < 1:
            issues.append(
                _issue(
                    'STUDENT_TIE_BREAK_INVALID',
                    SEVERITY_ERROR,
                    f'考生 {student.student_no} 同分序号必须大于等于 1',
                    entity='student',
                    entity_id=student.id,
                    student_id=student.id,
                    field='tie_break_no',
                )
            )
    for row in (
        Student.objects.filter(data_version=version)
        .values('total_score', 'tie_break_no')
        .annotate(total=Count('id'))
        .filter(total__gt=1)
    ):
        issues.append(
            _issue(
                'STUDENT_TIE_BREAK_INVALID',
                SEVERITY_ERROR,
                f'总分 {row["total_score"]} 内同分序号 {row["tie_break_no"]} 重复 {row["total"]} 次',
                entity='student',
                field='tie_break_no',
            )
        )

    # 4. 计划与余额
    plans = list(Plan.objects.filter(data_version=version).select_related('junior_school', 'high_school'))
    plan_map = {plan.id: plan for plan in plans}
    for plan in plans:
        if plan.status != Plan.STATUS_ACTIVE:
            continue
        if plan.initial_quota is None or plan.initial_quota <= 0:
            issues.append(
                _issue(
                    'PLAN_QUOTA_INVALID',
                    SEVERITY_ERROR,
                    f'计划 {plan.high_school.name if plan.high_school_id else plan.id} 第 {plan.batch} 批计划数必须大于 0',
                    entity='plan',
                    entity_id=plan.id,
                    batch=plan.batch,
                    field='initial_quota',
                )
            )
        if plan.batch == 2 and plan.junior_school_id is None:
            issues.append(
                _issue(
                    'PLAN_QUOTA_INVALID',
                    SEVERITY_ERROR,
                    f'第二批计划 {plan.id} 缺少所属初中',
                    entity='plan',
                    entity_id=plan.id,
                    batch=2,
                    field='junior_school',
                )
            )

    # 5. 志愿
    choices = list(
        Choice.objects.filter(data_version=version).select_related(
            'student', 'student__junior_school', 'plan', 'plan__junior_school', 'high_school'
        )
    )
    seen_choice_keys = set()
    choice_student_ids = set()
    qualification_keys = set(
        Qualification.objects.filter(data_version=version, status='valid').values_list(
            'student_id', 'high_school_id'
        )
    )
    for choice in choices:
        choice_student_ids.add(choice.student_id)
        key = (choice.student_id, choice.batch, choice.order_no)
        if key in seen_choice_keys:
            issues.append(
                _issue(
                    'CHOICE_DUPLICATE',
                    SEVERITY_ERROR,
                    f'考生 {choice.student.student_no} 第 {choice.batch} 批志愿序号 {choice.order_no} 重复',
                    entity='choice',
                    entity_id=choice.id,
                    student_id=choice.student_id,
                    batch=choice.batch,
                    field='order_no',
                )
            )
        seen_choice_keys.add(key)

        plan = plan_map.get(choice.plan_id) or choice.plan
        if plan is None or plan.data_version_id != version.id or plan.status != Plan.STATUS_ACTIVE:
            issues.append(
                _issue(
                    'CHOICE_PLAN_INVALID',
                    SEVERITY_ERROR,
                    f'志愿 {choice.id} 关联的计划不存在、已停用或不属于当前版本',
                    entity='choice',
                    entity_id=choice.id,
                    student_id=choice.student_id,
                    batch=choice.batch,
                    field='plan',
                )
            )
            continue

        invalid_batch = False
        if choice.batch != plan.batch:
            invalid_batch = True
        if choice.high_school_id != plan.high_school_id:
            invalid_batch = True
        if plan.batch == 1 and plan.category != 'self_recruit':
            invalid_batch = True
        if plan.batch == 2 and plan.category != 'quota':
            invalid_batch = True
        if plan.batch in (3, 4) and plan.category != 'unified':
            invalid_batch = True
        if invalid_batch:
            issues.append(
                _issue(
                    'CHOICE_BATCH_INVALID',
                    SEVERITY_ERROR,
                    f'志愿 {choice.id} 与计划 {plan.id} 的批次/学校/类别不匹配',
                    entity='choice',
                    entity_id=choice.id,
                    student_id=choice.student_id,
                    batch=choice.batch,
                    field='batch',
                )
            )
            continue

        if plan.batch == 2:
            if plan.junior_school_id is None:
                issues.append(
                    _issue(
                        'PLAN_QUOTA_INVALID',
                        SEVERITY_ERROR,
                        f'第二批计划 {plan.id} 缺少所属初中，无法判断名额归属',
                        entity='plan',
                        entity_id=plan.id,
                        student_id=choice.student_id,
                        batch=2,
                        field='junior_school',
                    )
                )
            elif plan.junior_school_id != choice.student.junior_school_id:
                issues.append(
                    _issue(
                        'PANEL_QUOTA_NOT_OWNED',
                        SEVERITY_ERROR,
                        f'考生 {choice.student.student_no} 不属于计划 {plan.id} 所对应的初中名额',
                        entity='choice',
                        entity_id=choice.id,
                        student_id=choice.student_id,
                        batch=2,
                        field='junior_school',
                    )
                )

        if plan.batch == 1 and (choice.student_id, plan.high_school_id) not in qualification_keys:
            issues.append(
                _issue(
                    'QUALIFICATION_MISSING',
                    SEVERITY_WARNING,
                    f'考生 {choice.student.student_no} 填报第 1 批志愿但缺少 {plan.high_school.name} 的自主招生资格',
                    entity='choice',
                    entity_id=choice.id,
                    student_id=choice.student_id,
                    batch=1,
                    field='qualification',
                )
            )

    # 6. 考生未填报任何志愿
    for student in students:
        if student.id not in choice_student_ids:
            issues.append(
                _issue(
                    'STUDENT_NO_CHOICE',
                    SEVERITY_WARNING,
                    f'考生 {student.student_no} 未填报任何志愿',
                    entity='student',
                    entity_id=student.id,
                    student_id=student.id,
                    field='choices',
                )
            )

    # 7. 规则/梯度线（创建运行时冻结的快照）
    issues.extend(_tier_issues(run))

    # 去重：同码同实体同学生只保留一条
    unique_issues = []
    seen = set()
    for item in issues:
        key = (item['code'], item['entity_id'], item['student_id'], item['batch'], item['message'])
        if key in seen:
            continue
        seen.add(key)
        unique_issues.append(item)
    issues = unique_issues[:MAX_ISSUES]

    error_count = sum(1 for item in issues if item['severity'] == SEVERITY_ERROR)
    warning_count = sum(1 for item in issues if item['severity'] == SEVERITY_WARNING)
    return {
        'run_id': run.id,
        'passed': error_count == 0,
        'checked_at': timezone.now().isoformat(),
        'summary': {'error_count': error_count, 'warning_count': warning_count},
        'issues': issues,
    }


def _tier_issues(run):
    rules = run.rules or {}
    issues = []
    if rules.get('error'):
        return [
            _issue(
                'TIER_LINE_INVALID',
                SEVERITY_ERROR,
                rules.get('error_message') or f'规则参数非法（{rules.get("error")}）',
                entity='rule_config',
                field='tier_lines',
            )
        ]
    lines = rules.get('tier_lines') or []
    city_line = _decimal(rules.get('city_control_line'))
    if not lines:
        return [
            _issue(
                'TIER_LINE_INVALID',
                SEVERITY_ERROR,
                '规则快照缺少梯度线，无法执行投档',
                entity='rule_config',
                field='tier_lines',
            )
        ]
    previous = None
    for line in lines:
        value = _decimal(line)
        if value is None or (city_line is not None and value < city_line):
            issues.append(
                _issue(
                    'TIER_LINE_INVALID',
                    SEVERITY_ERROR,
                    f'梯度线 {line} 低于全市最低控制线',
                    entity='rule_config',
                    field='tier_lines',
                )
            )
        if previous is not None and value is not None and value >= previous:
            issues.append(
                _issue(
                    'TIER_LINE_INVALID',
                    SEVERITY_ERROR,
                    '梯度线必须严格递减',
                    entity='rule_config',
                    field='tier_lines',
                )
            )
        previous = value
    return issues


def _decimal(value):
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def summarize_by_code(issues):
    counter = defaultdict(int)
    for item in issues:
        counter[item['code']] += 1
    return dict(counter)