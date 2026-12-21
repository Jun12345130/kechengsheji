"""阶段四服务：可复现数据生成、梯度线计算与规则参数载荷。

生成顺序固定（初中 → 高中 → 考生 → 计划 → 资格 → 志愿），
所有随机数都来自 `random.Random(seed)`，保证相同 seed + 规模 + 选项得到相同数据。
"""

import math
import random
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from catalog.models import (
    Choice,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
)
from core.exceptions import ApiError

from .models import DataGeneration

ONE_DP = Decimal('0.1')
DEFAULT_CITY_CONTROL_LINE = Decimal('492')
DEFAULT_TIER_GAP = 40
DISTRICTS = ['越秀区', '海珠区', '荔湾区', '天河区', '白云区', '黄埔区', '番禺区', '花都区']


def _q1(value):
    return Decimal(str(value)).quantize(ONE_DP, rounding=ROUND_HALF_UP)


def _num(value):
    """Decimal → JSON 数字：整数输出 int，否则保留 1 位小数输出 float。"""
    if value is None:
        return None
    value = _q1(value)
    if value == value.to_integral_value():
        return int(value)
    return float(value)


def _clear_version_data(version):
    """按外键依赖顺序清空六类基础数据。"""
    Choice.objects.filter(data_version=version).delete()
    Qualification.objects.filter(data_version=version).delete()
    Student.objects.filter(data_version=version).delete()
    Plan.objects.filter(data_version=version).delete()
    HighSchool.objects.filter(data_version=version).delete()
    JuniorSchool.objects.filter(data_version=version).delete()


def generate_data(version, seed, scale, options, operator=None):
    """清空目标版本并按 seed 生成完整四批数据，返回 DataGeneration。"""
    junior_count = scale['junior_schools']
    high_count = scale['high_schools']
    student_count = scale['students']
    batch3_count = options['batch3_school_count']
    batch4_count = options['batch4_school_count']
    quota_per_junior = options['quota_per_junior']
    year = version.year
    rng = random.Random(seed)

    with transaction.atomic():
        _clear_version_data(version)

        juniors = [
            JuniorSchool.objects.create(
                data_version=version,
                code=f'J{index:03d}',
                name=f'第{index}初中',
                district=DISTRICTS[(index - 1) % len(DISTRICTS)],
            )
            for index in range(1, junior_count + 1)
        ]

        highs = []
        for index in range(1, high_count + 1):
            school_type = 'batch3' if index <= batch3_count else 'batch4'
            highs.append(
                HighSchool.objects.create(
                    data_version=version,
                    code=f'H{index:03d}',
                    name=f'第{index}中学',
                    school_type=school_type,
                    district=DISTRICTS[(index - 1) % len(DISTRICTS)],
                )
            )
        batch3_schools = highs[:batch3_count]
        batch4_schools = highs[batch3_count:]

        students = []
        tie_counter = {}
        for index in range(1, student_count + 1):
            score = _q1(min(750, max(300, rng.gauss(600, 60))))
            tie_counter[score] = tie_counter.get(score, 0) + 1
            students.append(
                Student.objects.create(
                    data_version=version,
                    student_no=f'{year}{index:04d}',
                    name=f'考生{index:03d}',
                    junior_school=juniors[(index - 1) % junior_count],
                    total_score=score,
                    tie_break_no=tie_counter[score],
                    is_public_eligible=True,
                )
            )

        total_per_school = quota_per_junior * junior_count * 2
        self_quota = int(total_per_school * 0.10)
        unified_quota = total_per_school - self_quota - quota_per_junior * junior_count

        batch1_plans = {}
        batch2_plans = {}
        batch3_plans = {}
        for school in batch3_schools:
            if self_quota > 0:
                batch1_plans[school.id] = Plan.objects.create(
                    data_version=version,
                    year=year,
                    high_school=school,
                    batch=1,
                    category='self_recruit',
                    initial_quota=self_quota,
                )
            for junior in juniors:
                batch2_plans[(school.id, junior.id)] = Plan.objects.create(
                    data_version=version,
                    year=year,
                    high_school=school,
                    batch=2,
                    category='quota',
                    junior_school=junior,
                    initial_quota=quota_per_junior,
                )
            if unified_quota > 0:
                batch3_plans[school.id] = Plan.objects.create(
                    data_version=version,
                    year=year,
                    high_school=school,
                    batch=3,
                    category='unified',
                    initial_quota=unified_quota,
                )

        batch4_plans = {}
        for school in batch4_schools:
            batch4_plans[school.id] = Plan.objects.create(
                data_version=version,
                year=year,
                high_school=school,
                batch=4,
                category='unified',
                initial_quota=total_per_school,
            )

        qualifications = []
        qualified_by_student = {student.id: [] for student in students}
        for school in batch3_schools:
            quota = min(len(students), max(2, self_quota * 2))
            chosen = rng.sample(students, quota) if quota else []
            for rank, student in enumerate(chosen, start=1):
                qualifications.append(
                    Qualification(
                        data_version=version,
                        student=student,
                        high_school=school,
                        status='valid',
                        exam_rank=rank,
                    )
                )
                qualified_by_student[student.id].append(school)
        Qualification.objects.bulk_create(qualifications)

        choices = []
        for student in students:
            # 第一批：仅限有资格且该校有自招计划的考生，填 1 个。
            qualified_schools = [
                school
                for school in qualified_by_student.get(student.id, [])
                if school.id in batch1_plans
            ]
            if qualified_schools:
                school = rng.choice(qualified_schools)
                choices.append(
                    Choice(
                        data_version=version,
                        student=student,
                        batch=1,
                        order_no=1,
                        high_school=school,
                        plan=batch1_plans[school.id],
                    )
                )

            # 第二批：只能填本初中获得名额的计划，最多 3 个。
            batch2_candidates = [
                batch2_plans[(school.id, student.junior_school_id)]
                for school in batch3_schools
            ]
            for order_no, plan in enumerate(
                rng.sample(batch2_candidates, min(3, len(batch2_candidates))), start=1
            ):
                choices.append(
                    Choice(
                        data_version=version,
                        student=student,
                        batch=2,
                        order_no=order_no,
                        high_school=plan.high_school,
                        plan=plan,
                    )
                )

            # 第三批：三批校统招计划，最多 6 个。
            batch3_candidates = [batch3_plans[school.id] for school in batch3_schools]
            for order_no, plan in enumerate(
                rng.sample(batch3_candidates, min(6, len(batch3_candidates))), start=1
            ):
                choices.append(
                    Choice(
                        data_version=version,
                        student=student,
                        batch=3,
                        order_no=order_no,
                        high_school=plan.high_school,
                        plan=plan,
                    )
                )

            # 第四批：四批校统招计划，最多 6 个。
            batch4_candidates = [batch4_plans[school.id] for school in batch4_schools]
            for order_no, plan in enumerate(
                rng.sample(batch4_candidates, min(6, len(batch4_candidates))), start=1
            ):
                choices.append(
                    Choice(
                        data_version=version,
                        student=student,
                        batch=4,
                        order_no=order_no,
                        high_school=plan.high_school,
                        plan=plan,
                    )
                )

        Choice.objects.bulk_create(choices)

        version.seed = seed
        version.save(update_fields=['seed'])

        counts = {
            'junior_schools': len(juniors),
            'high_schools': len(highs),
            'students': len(students),
            'plans': len(batch1_plans) + len(batch2_plans) + len(batch3_plans) + len(batch4_plans),
            'qualifications': len(qualifications),
            'choices': len(choices),
        }
        generation = DataGeneration.objects.create(
            data_version=version,
            status=DataGeneration.STATUS_SUCCEEDED,
            seed=seed,
            scale=scale,
            options=options,
            counts=counts,
            operator=operator,
        )
    return generation


def generation_payload(generation):
    return {
        'id': generation.id,
        'status': generation.status,
        'seed': generation.seed,
        'counts': generation.counts,
    }


def active_students(version):
    return Student.objects.filter(data_version=version, status=Student.STATUS_ACTIVE)


def compute_top10_g1(version):
    """返回 (G₁, k, N)；考生数为 0 抛 422 G1_NO_STUDENTS。"""
    queryset = active_students(version)
    total = queryset.count()
    if total == 0:
        raise ApiError(
            code='G1_NO_STUDENTS',
            message='考生数为 0，无法生成第一梯度线 G₁',
            status_code=422,
            field_errors={'students': ['当前数据版本没有有效考生']},
        )
    rank = max(1, math.ceil(total * 0.1))
    student = queryset.order_by('-total_score', 'tie_break_no', 'id')[rank - 1]
    return student.total_score, rank, total


def build_tier_lines(g1, tier_gap, city_control_line):
    """从 G₁ 按 Δ 递减，最后一档补 L。"""
    g1 = _q1(g1)
    line = _q1(city_control_line)
    gap = Decimal(str(tier_gap))
    lines = []
    current = g1
    while current > line:
        lines.append(current)
        current -= gap
    if not lines or lines[-1] != line:
        lines.append(line)
    return [_num(item) for item in lines]


def resolve_rule_values(city_control_line, g1_mode, first_tier_line, tier_gap, version):
    """校验规则参数并计算完整梯度，返回契约 §2.8 的派生字段。"""
    city_line = _q1(city_control_line)
    if city_line < 0:
        raise ApiError(
            code='TIER_LINE_INVALID',
            message='全市最低控制线不能小于 0',
            status_code=422,
            field_errors={'city_control_line': ['必须大于等于 0']},
        )
    if tier_gap <= 0:
        raise ApiError(
            code='TIER_LINE_INVALID',
            message='梯度间隔必须大于 0',
            status_code=422,
            field_errors={'tier_gap': ['必须大于 0']},
        )

    if g1_mode == 'manual':
        if first_tier_line is None:
            raise ApiError(
                code='TIER_LINE_INVALID',
                message='manual 模式必须提供第一梯度线',
                status_code=422,
                field_errors={'first_tier_line': ['该字段为必填项']},
            )
        g1 = _q1(first_tier_line)
        if g1 < city_line:
            raise ApiError(
                code='TIER_LINE_INVALID',
                message='第一梯度线不得低于全市最低控制线',
                status_code=422,
                field_errors={'first_tier_line': ['必须大于等于 city_control_line']},
            )
        rank = None
        total = active_students(version).count() if version is not None else 0
    else:
        if version is None:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='top10_percent 模式必须提供数据版本',
                status_code=400,
                field_errors={'data_version_id': ['该字段为必填项']},
            )
        g1, rank, total = compute_top10_g1(version)
        if g1 < city_line:
            raise ApiError(
                code='TIER_LINE_INVALID',
                message='前 10% 计算出的 G₁ 低于全市最低控制线，无法生成梯度',
                status_code=422,
                field_errors={'first_tier_line': ['G₁ 必须大于等于 city_control_line']},
            )

    return {
        'g1_mode': g1_mode,
        'city_control_line': _num(city_line),
        'tier_gap': tier_gap,
        'student_count': total,
        'g1_rank': rank,
        'first_tier_line': _num(g1),
        'tier_lines': build_tier_lines(g1, tier_gap, city_line),
        '_g1_decimal': g1,
    }


def rule_config_payload(version, config=None):
    """返回规则参数（生效值 + 待审批值 + 审批审计信息）。

    - 没有 RuleConfig 时返回默认参数的实时计算结果（不落库、不报错）；
    - rule_manager 保存后：生效值仍为旧的已审批规则，pending_* 保存待审批值；
    - admin 审批通过：pending_* 覆盖生效值，pending_* 清空；
    - admin 直接保存：立即生效并记为已审批。
    """
    if config is None:
        city_line = DEFAULT_CITY_CONTROL_LINE
        g1_mode = 'top10_percent'
        tier_gap = DEFAULT_TIER_GAP
        saved_g1 = None
        config_id = None
    else:
        city_line = config.city_control_line
        g1_mode = config.g1_mode
        tier_gap = config.tier_gap
        saved_g1 = config.first_tier_line
        config_id = config.id

    total = active_students(version).count()
    rank = None
    if g1_mode == 'manual':
        g1 = saved_g1
    elif total == 0:
        g1 = None
    else:
        g1, rank, total = compute_top10_g1(version)

    lines = []
    if g1 is not None and _q1(g1) >= _q1(city_line):
        lines = build_tier_lines(g1, tier_gap, city_line)

    return {
        'id': config_id,
        'data_version_id': version.id,
        'city_control_line': _num(city_line),
        'g1_mode': g1_mode,
        'first_tier_line': _num(g1),
        'g1_rank': rank,
        'student_count': total,
        'tier_gap': tier_gap,
        'tier_lines': lines,
        'approval_status': config.approval_status if config else 'missing',
        'has_approved': bool(config.has_approved) if config else False,
        'pending': _pending_rule_payload(config),
        'submitted_by': config.submitted_by.username if config and config.submitted_by_id else None,
        'submitted_at': config.submitted_at if config else None,
        'reviewed_by': config.reviewed_by.username if config and config.reviewed_by_id else None,
        'reviewed_at': config.reviewed_at if config else None,
        'review_note': config.review_note if config else '',
        'updated_by': config.updated_by.username if config and config.updated_by_id else None,
        'updated_at': config.updated_at if config else None,
    }


def _pending_rule_payload(config):
    """待审批（或已被驳回的最近一次提交）参数；没有则为 None。"""
    if config is None or config.pending_city_control_line is None:
        return None
    lines = config.pending_tier_lines
    if lines is None:
        g1 = config.pending_first_tier_line
        lines = (
            build_tier_lines(g1, config.pending_tier_gap, config.pending_city_control_line)
            if g1 is not None
            else []
        )
    return {
        'city_control_line': _num(config.pending_city_control_line),
        'g1_mode': config.pending_g1_mode,
        'first_tier_line': _num(config.pending_first_tier_line),
        'g1_rank': config.pending_g1_rank,
        'student_count': config.pending_student_count,
        'tier_gap': config.pending_tier_gap,
        'tier_lines': lines,
    }
