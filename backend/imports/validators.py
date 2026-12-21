"""六类基础数据的行级校验与业务键解析。"""

from decimal import Decimal, InvalidOperation

from catalog.models import (
    Choice,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
)

from .specs import FIELD_LABELS

BATCH_CATEGORY = {1: 'self_recruit', 2: 'quota', 3: 'unified', 4: 'unified'}
CHOICE_LIMITS = {1: 1, 2: 3, 3: 6, 4: 6}


class RowError(Exception):
    def __init__(self, field, code, message):
        self.field = field
        self.code = code
        self.message = message
        super().__init__(message)


def _error(row_no, raw, exc):
    return {
        'row': row_no,
        'field': exc.field,
        'code': exc.code,
        'message': exc.message,
        'raw': raw,
    }


def _text(raw, field, required=True, max_length=None):
    label = FIELD_LABELS.get(field, field)
    value = (raw.get(field) or '').strip()
    if not value:
        if required:
            raise RowError(field, 'REQUIRED', f'{label}不能为空')
        return ''
    if max_length is not None and len(value) > max_length:
        raise RowError(field, 'INVALID_LENGTH', f'{label}不能超过 {max_length} 个字符')
    return value


def _int(raw, field, minimum=None, maximum=None, required=True):
    label = FIELD_LABELS.get(field, field)
    value = _text(raw, field, required=required)
    if value == '':
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise RowError(field, 'INVALID_INT', f'{label}必须是整数')
    if minimum is not None and number < minimum:
        raise RowError(field, 'OUT_OF_RANGE', f'{label}不能小于 {minimum}')
    if maximum is not None and number > maximum:
        raise RowError(field, 'OUT_OF_RANGE', f'{label}不能大于 {maximum}')
    return number


def _decimal(raw, field, minimum=None, maximum=None, required=True, code='INVALID_DECIMAL'):
    label = FIELD_LABELS.get(field, field)
    value = _text(raw, field, required=required)
    if value == '':
        return None
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError):
        raise RowError(field, code, f'{label}必须是数字')
    if not number.is_finite() or number != number.quantize(Decimal('0.1')):
        raise RowError(field, code, f'{label}最多保留 1 位小数')
    if minimum is not None and number < Decimal(str(minimum)):
        raise RowError(field, code, f'{label}不能小于 {minimum}')
    if maximum is not None and number > Decimal(str(maximum)):
        raise RowError(field, code, f'{label}不能大于 {maximum}')
    return number


def _bool(raw, field, default=True):
    label = FIELD_LABELS.get(field, field)
    value = _text(raw, field, required=False).lower()
    if value == '':
        return default
    truthy = {'true', '1', 'yes', 'y', '是'}
    falsy = {'false', '0', 'no', 'n', '否'}
    if value in truthy:
        return True
    if value in falsy:
        return False
    raise RowError(field, 'INVALID_BOOL', f'{label}只能是 true/false、1/0 或 是/否')


def _enum(raw, field, allowed, default=None, required=True):
    label = FIELD_LABELS.get(field, field)
    value = _text(raw, field, required=required)
    if value == '':
        return default
    if value not in allowed:
        raise RowError(field, 'INVALID_ENUM', f'{label}只能是：' + '、'.join(allowed))
    return value


def _active_status(raw):
    return _enum(raw, 'status', ('active', 'inactive'), default='active', required=False)


def _plan_index(version):
    """返回 (业务键->计划, 存在重复的业务键集合)。"""
    index = {}
    ambiguous = set()
    plans = Plan.objects.filter(data_version=version).select_related('high_school', 'junior_school')
    for plan in plans:
        key = (
            plan.high_school.code,
            plan.batch,
            plan.category,
            plan.junior_school.code if plan.junior_school else '',
        )
        if key in index:
            ambiguous.add(key)
        else:
            index[key] = plan
    return index, ambiguous


def validate_high_schools(version, rows):
    existing = set(
        HighSchool.objects.filter(data_version=version).values_list('code', flat=True)
    )
    seen = set()
    valid, errors = [], []

    for row_no, raw in rows:
        try:
            code = _text(raw, 'code', max_length=32)
            name = _text(raw, 'name', max_length=64)
            school_type = _enum(raw, 'school_type', ('batch3', 'batch4'))
            district = _text(raw, 'district', required=False, max_length=32)
            status = _active_status(raw)

            if code in seen:
                raise RowError('code', 'DUPLICATE_IN_FILE', '文件内高中编号重复')
            if code in existing:
                raise RowError('code', 'DUPLICATE_IN_VERSION', '该版本已存在相同高中编号')

            seen.add(code)
            valid.append(
                {
                    'data_version_id': version.id,
                    'code': code,
                    'name': name,
                    'school_type': school_type,
                    'district': district,
                    'status': status,
                }
            )
        except RowError as exc:
            errors.append(_error(row_no, raw, exc))

    return valid, errors


def validate_junior_schools(version, rows):
    existing = set(
        JuniorSchool.objects.filter(data_version=version).values_list('code', flat=True)
    )
    seen = set()
    valid, errors = [], []

    for row_no, raw in rows:
        try:
            code = _text(raw, 'code', max_length=32)
            name = _text(raw, 'name', max_length=64)
            district = _text(raw, 'district', required=False, max_length=32)
            status = _active_status(raw)

            if code in seen:
                raise RowError('code', 'DUPLICATE_IN_FILE', '文件内初中编号重复')
            if code in existing:
                raise RowError('code', 'DUPLICATE_IN_VERSION', '该版本已存在相同初中编号')

            seen.add(code)
            valid.append(
                {
                    'data_version_id': version.id,
                    'code': code,
                    'name': name,
                    'district': district,
                    'status': status,
                }
            )
        except RowError as exc:
            errors.append(_error(row_no, raw, exc))

    return valid, errors


def validate_students(version, rows):
    existing = set(
        Student.objects.filter(data_version=version).values_list('student_no', flat=True)
    )
    junior_map = {
        item.code: item
        for item in JuniorSchool.objects.filter(data_version=version).only('id', 'code')
    }
    seen = set()
    valid, errors = [], []

    for row_no, raw in rows:
        try:
            student_no = _text(raw, 'student_no', max_length=32)
            name = _text(raw, 'name', max_length=64)
            junior_code = _text(raw, 'junior_school_code', max_length=32)
            total_score = _decimal(
                raw, 'total_score', minimum=0, maximum=750, code='INVALID_SCORE'
            )
            tie_break_no = _int(raw, 'tie_break_no', minimum=1)
            is_public_eligible = _bool(raw, 'is_public_eligible', default=True)
            status = _active_status(raw)

            if junior_code not in junior_map:
                raise RowError('junior_school_code', 'REF_NOT_FOUND', '该初中编号在当前版本不存在')
            if student_no in seen:
                raise RowError('student_no', 'DUPLICATE_IN_FILE', '文件内考生号重复')
            if student_no in existing:
                raise RowError('student_no', 'DUPLICATE_IN_VERSION', '该版本已存在相同考生号')

            seen.add(student_no)
            valid.append(
                {
                    'data_version_id': version.id,
                    'student_no': student_no,
                    'name': name,
                    'junior_school_id': junior_map[junior_code].id,
                    'total_score': total_score,
                    'tie_break_no': tie_break_no,
                    'is_public_eligible': is_public_eligible,
                    'status': status,
                }
            )
        except RowError as exc:
            errors.append(_error(row_no, raw, exc))

    return valid, errors


def validate_plans(version, rows):
    high_map = {
        item.code: item
        for item in HighSchool.objects.filter(data_version=version).only(
            'id', 'code', 'school_type'
        )
    }
    junior_map = {
        item.code: item
        for item in JuniorSchool.objects.filter(data_version=version).only('id', 'code')
    }
    plan_index, _ = _plan_index(version)
    seen = set()
    valid, errors = [], []

    for row_no, raw in rows:
        try:
            year = _int(raw, 'year', minimum=2000, maximum=2100)
            if year != version.year:
                raise RowError(
                    'year', 'YEAR_MISMATCH', f'招生年份必须等于当前数据版本的年份（{version.year}）'
                )
            high_code = _text(raw, 'high_school_code', max_length=32)
            batch = _int(raw, 'batch', minimum=1, maximum=4)
            category = _enum(raw, 'category', ('self_recruit', 'quota', 'unified'))
            initial_quota = _int(raw, 'initial_quota', minimum=0, maximum=100000)
            junior_code = _text(raw, 'junior_school_code', required=False, max_length=32)
            control_line = _decimal(
                raw, 'control_line', minimum=0, maximum=750, required=False
            )
            status = _active_status(raw)

            high_school = high_map.get(high_code)
            if high_school is None:
                raise RowError('high_school_code', 'REF_NOT_FOUND', '该高中编号在当前版本不存在')

            if batch == 2:
                if not junior_code:
                    raise RowError('junior_school_code', 'BATCH_RULE', '第二批计划必须填写初中编号')
                if junior_code not in junior_map:
                    raise RowError('junior_school_code', 'REF_NOT_FOUND', '该初中编号在当前版本不存在')
            elif junior_code:
                raise RowError('junior_school_code', 'BATCH_RULE', '只有第二批计划可以填写初中编号')

            if batch == 4 and high_school.school_type != 'batch4':
                raise RowError('batch', 'BATCH_RULE', '第四批计划只能由第四批高中设置')
            if batch in (1, 2, 3) and high_school.school_type != 'batch3':
                raise RowError('batch', 'BATCH_RULE', '第一、二、三批计划只能由第三批高中设置')
            if category != BATCH_CATEGORY[batch]:
                raise RowError('category', 'BATCH_RULE', f'第{batch}批计划类别必须是 {BATCH_CATEGORY[batch]}')

            key = (high_code, batch, category, junior_code)
            if key in seen:
                raise RowError('high_school_code', 'DUPLICATE_IN_FILE', '文件内计划业务键重复')
            if key in plan_index:
                raise RowError('high_school_code', 'DUPLICATE_IN_VERSION', '该版本已存在相同计划')

            seen.add(key)
            valid.append(
                {
                    'data_version_id': version.id,
                    'year': year,
                    'high_school_id': high_school.id,
                    'batch': batch,
                    'category': category,
                    'junior_school_id': junior_map[junior_code].id if junior_code else None,
                    'initial_quota': initial_quota,
                    'control_line': control_line,
                    'status': status,
                }
            )
        except RowError as exc:
            errors.append(_error(row_no, raw, exc))

    return valid, errors


def validate_qualifications(version, rows):
    student_map = {
        item.student_no: item
        for item in Student.objects.filter(data_version=version).only('id', 'student_no')
    }
    high_map = {
        item.code: item
        for item in HighSchool.objects.filter(data_version=version).only('id', 'code')
    }
    existing = set(
        Qualification.objects.filter(data_version=version).values_list(
            'student__student_no', 'high_school__code'
        )
    )
    seen = set()
    valid, errors = [], []

    for row_no, raw in rows:
        try:
            student_no = _text(raw, 'student_no', max_length=32)
            high_code = _text(raw, 'high_school_code', max_length=32)
            exam_rank = _int(raw, 'exam_rank', minimum=1, maximum=100000)
            status = _enum(raw, 'status', ('valid', 'invalid'), default='valid', required=False)
            remark = _text(raw, 'remark', required=False, max_length=200)

            student = student_map.get(student_no)
            if student is None:
                raise RowError('student_no', 'REF_NOT_FOUND', '该考生号在当前版本不存在')
            high_school = high_map.get(high_code)
            if high_school is None:
                raise RowError('high_school_code', 'REF_NOT_FOUND', '该高中编号在当前版本不存在')

            key = (student_no, high_code)
            if key in seen:
                raise RowError('student_no', 'DUPLICATE_IN_FILE', '文件内考生与高中组合重复')
            if key in existing:
                raise RowError('student_no', 'DUPLICATE_IN_VERSION', '该版本已存在相同资格记录')

            seen.add(key)
            valid.append(
                {
                    'data_version_id': version.id,
                    'student_id': student.id,
                    'high_school_id': high_school.id,
                    'status': status,
                    'exam_rank': exam_rank,
                    'remark': remark,
                }
            )
        except RowError as exc:
            errors.append(_error(row_no, raw, exc))

    return valid, errors


def validate_choices(version, rows):
    student_map = {
        item.student_no: item
        for item in Student.objects.filter(data_version=version).only('id', 'student_no')
    }
    high_map = {
        item.code: item
        for item in HighSchool.objects.filter(data_version=version).only('id', 'code')
    }
    plan_index, ambiguous = _plan_index(version)
    existing = set(
        Choice.objects.filter(data_version=version).values_list('student_id', 'batch', 'order_no')
    )
    seen = set()
    valid, errors = [], []

    for row_no, raw in rows:
        try:
            student_no = _text(raw, 'student_no', max_length=32)
            batch = _int(raw, 'batch', minimum=1, maximum=4)
            order_no = _int(raw, 'order_no', minimum=1, maximum=6)
            high_code = _text(raw, 'high_school_code', max_length=32)
            category = _enum(raw, 'plan_category', ('self_recruit', 'quota', 'unified'))
            junior_code = _text(raw, 'plan_junior_school_code', required=False, max_length=32)

            student = student_map.get(student_no)
            if student is None:
                raise RowError('student_no', 'REF_NOT_FOUND', '该考生号在当前版本不存在')
            if high_code not in high_map:
                raise RowError('high_school_code', 'REF_NOT_FOUND', '该高中编号在当前版本不存在')

            if batch == 2:
                if not junior_code:
                    raise RowError(
                        'plan_junior_school_code', 'BATCH_RULE', '第二批志愿必须填写计划所属初中编号'
                    )
            elif junior_code:
                raise RowError(
                    'plan_junior_school_code', 'BATCH_RULE', '只有第二批志愿可以填写计划所属初中编号'
                )
            if category != BATCH_CATEGORY[batch]:
                raise RowError('plan_category', 'BATCH_RULE', f'第{batch}批计划类别必须是 {BATCH_CATEGORY[batch]}')
            if order_no > CHOICE_LIMITS[batch]:
                raise RowError(
                    'order_no', 'CHOICE_LIMIT_EXCEEDED', f'第{batch}批最多 {CHOICE_LIMITS[batch]} 个志愿'
                )

            key = (high_code, batch, category, junior_code)
            if key in ambiguous:
                raise RowError('high_school_code', 'PLAN_AMBIGUOUS', '匹配到多条相同业务键的计划')
            plan = plan_index.get(key)
            if plan is None:
                raise RowError('high_school_code', 'PLAN_NOT_FOUND', '未找到对应的招生计划')

            dedup_key = (student_no, batch, order_no)
            if dedup_key in seen:
                raise RowError('order_no', 'DUPLICATE_IN_FILE', '文件内同一考生同一批次志愿序号重复')
            if (student.id, batch, order_no) in existing:
                raise RowError('order_no', 'DUPLICATE_IN_VERSION', '该版本已存在相同志愿')

            seen.add(dedup_key)
            valid.append(
                {
                    'data_version_id': version.id,
                    'student_id': student.id,
                    'batch': batch,
                    'order_no': order_no,
                    'high_school_id': high_map[high_code].id,
                    'plan_id': plan.id,
                }
            )
        except RowError as exc:
            errors.append(_error(row_no, raw, exc))

    return valid, errors


VALIDATORS = {
    'high_schools': validate_high_schools,
    'junior_schools': validate_junior_schools,
    'students': validate_students,
    'plans': validate_plans,
    'qualifications': validate_qualifications,
    'choices': validate_choices,
}