"""基础数据审计辅助：记录学生关键字段（总分/同分序号/公办资格）的变更。"""

from decimal import Decimal

from .models import StudentChangeLog

STUDENT_AUDIT_FIELDS = ('total_score', 'tie_break_no', 'is_public_eligible')
STUDENT_FIELD_LABELS = {
    'total_score': '总分',
    'tie_break_no': '同分序号',
    'is_public_eligible': '公办报考资格',
}
STUDENT_ACTION_LABELS = dict(StudentChangeLog.ACTION_CHOICES)
STUDENT_SOURCE_LABELS = dict(StudentChangeLog.SOURCE_CHOICES)


def format_student_value(field, value):
    if value is None:
        return ''
    if field == 'is_public_eligible':
        return '是' if bool(value) else '否'
    if field == 'total_score':
        if isinstance(value, Decimal):
            return str(value.quantize(Decimal('0.1')))
        return f'{Decimal(str(value)):.1f}'
    return str(value)


def snapshot_student(student):
    return {field: format_student_value(field, getattr(student, field)) for field in STUDENT_AUDIT_FIELDS}


def diff_student_snapshots(before, after):
    """返回 [(field, old_value, new_value)]，仅包含值发生变化的字段。"""
    changes = []
    for field in STUDENT_AUDIT_FIELDS:
        old = before.get(field, '')
        new = after.get(field, '')
        if old != new:
            changes.append((field, old, new))
    return changes


def log_student_changes(
    version,
    student,
    action,
    source,
    operator,
    reason='',
    changes=None,
    student_no=None,
    student_name=None,
):
    """批量写入一条或多条变更日志；changes 为 [(field, old, new)]。"""
    if changes is None:
        changes = []
    student_no = student_no if student_no is not None else (student.student_no if student else '')
    student_name = (
        student_name if student_name is not None else (student.name if student else '')
    )
    rows = []
    for field, old_value, new_value in changes:
        rows.append(
            StudentChangeLog(
                data_version=version,
                student=student,
                student_no=student_no,
                student_name=student_name,
                action=action,
                source=source,
                field_name=field,
                old_value=old_value or '',
                new_value=new_value or '',
                reason=(reason or '')[:200],
                changed_by=operator,
            )
        )
    if rows:
        StudentChangeLog.objects.bulk_create(rows)
    return rows


def log_student_create(version, student, source, operator, reason=''):
    snap = snapshot_student(student)
    changes = [(field, '', snap[field]) for field in STUDENT_AUDIT_FIELDS]
    return log_student_changes(
        version,
        student,
        StudentChangeLog.ACTION_CREATE,
        source,
        operator,
        reason=reason,
        changes=changes,
    )


def log_student_update(version, student, before, source, operator, reason=''):
    after = snapshot_student(student)
    changes = diff_student_snapshots(before, after)
    return log_student_changes(
        version,
        student,
        StudentChangeLog.ACTION_UPDATE,
        source,
        operator,
        reason=reason,
        changes=changes,
    )


def log_student_delete(version, student, source, operator, reason='', before=None):
    before = before or snapshot_student(student)
    changes = [(field, before[field], '') for field in STUDENT_AUDIT_FIELDS]
    return log_student_changes(
        version,
        None,
        StudentChangeLog.ACTION_DELETE,
        source,
        operator,
        reason=reason,
        changes=changes,
        student_no=student.student_no,
        student_name=student.name,
    )
