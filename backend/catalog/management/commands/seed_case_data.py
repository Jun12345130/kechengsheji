"""生成“高分滑档案例”数据集，以及“调整前 / 调整后”一对同源版本。

对应任务书 四·2·必做功能（5）与 第六章“演示材料”要求，覆盖：

- 案例一：某批次未录取但后续批次被录取（第三批落空、第四批录取），说明“某批次未录取 ≠ 滑档”。
- 案例二：同一梯度内，低分考生因志愿靠前被录取，高分考生因志愿靠后落选，且全部批次结束后仍未录取。
- 边界 A：恰好等于第一梯度线（720）与恰好等于全市最低控制线（600），以及低于控制线 1 分（599）。
- 边界 B：第一批自主招生未录满，余额只结转一次进入第三批；重复投档不会重复累加。

调整后版本只改动一名考生（A002 乙）的第三批志愿顺序，其余数据完全不动，
因此两版本互为“同源”，可以直接在“运行对比”里比较调整前后的录取结果。
"""

from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import (
    Choice,
    DataVersion,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
)
from imports.models import ImportJob
from runs.models import Run
from simulation.models import DataGeneration, RuleConfig

# —— 案例数据（规模刻意做小，便于现场逐条讲解）——————————————
YEAR = 2026
SEED = 20261215

JUNIOR_SCHOOLS = [
    ('CJ01', '案例初中一'),
    ('CJ02', '案例初中二'),
]

HIGH_SCHOOLS = [
    ('CH01', '案例一中', 'batch3'),
    ('CH02', '案例二中', 'batch3'),
    ('CH03', '案例四中', 'batch4'),
    ('CH04', '案例五中', 'batch4'),
]

# (键, 高中编号, 批次, 类别, 名额分配初中, 计划数, 计划控制线)
PLANS = [
    ('P1', 'CH01', 1, 'self_recruit', None, 1, Decimal('700')),
    ('P2', 'CH01', 2, 'quota', 'CJ01', 1, None),
    ('P3', 'CH01', 3, 'unified', None, 2, None),
    ('P4', 'CH02', 3, 'unified', None, 1, None),
    ('P5', 'CH03', 4, 'unified', None, 2, None),
    ('P6', 'CH04', 4, 'unified', None, 2, None),
]

# (考生号, 姓名, 总分, 毕业初中)
STUDENTS = [
    ('A001', '甲', Decimal('690'), 'CJ01'),
    ('A002', '乙', Decimal('698'), 'CJ02'),
    ('A003', '丙', Decimal('665'), 'CJ01'),
    ('A004', '丁', Decimal('705'), 'CJ01'),
    ('A005', '戊', Decimal('700'), 'CJ02'),
    ('A006', '己', Decimal('720'), 'CJ01'),
    ('A007', '庚', Decimal('719'), 'CJ02'),
    ('A008', '辛', Decimal('640'), 'CJ01'),
    ('A009', '壬', Decimal('600'), 'CJ01'),
    ('A010', '癸', Decimal('599'), 'CJ02'),
    ('A011', '子', Decimal('650'), 'CJ01'),
    ('A012', '丑', Decimal('660'), 'CJ02'),
]

# (考生号, 批次, 志愿序号, 计划键)
CHOICES = [
    ('A001', 3, 1, 'P4'),
    ('A002', 3, 2, 'P4'),
    ('A003', 3, 1, 'P4'),
    ('A003', 3, 2, 'P3'),
    ('A003', 4, 1, 'P6'),
    ('A004', 3, 1, 'P3'),
    ('A005', 3, 1, 'P3'),
    ('A006', 4, 1, 'P5'),
    ('A007', 4, 1, 'P5'),
    ('A008', 2, 1, 'P2'),
    ('A009', 4, 1, 'P6'),
    ('A010', 4, 1, 'P6'),
    ('A011', 1, 1, 'P1'),
    ('A012', 3, 1, 'P3'),
]

# (考生号, 高中编号, 考核排名)
QUALIFICATIONS = [('A011', 'CH01', 1)]

RULES = {
    'city_control_line': Decimal('600'),
    'g1_mode': RuleConfig.G1_MODE_MANUAL,
    'first_tier_line': Decimal('720'),
    'g1_rank': None,
    'student_count': len(STUDENTS),
    'tier_gap': 40,
}

# 调整后版本：乙（A002）把 CH02（P4）从第二志愿提到第一志愿，其他一律不动。
ADJUSTED_STUDENT_NO = 'A002'
ADJUSTED_CHOICE = (3, 1, 'P4')

# (考生号, 是否录取, 计划键, 批次, 说明)
EXPECTED_BEFORE = [
    ('A001', True, 'P4', 3, '第三批第一志愿 CH02 录取（同梯度内志愿靠前）'),
    ('A002', False, None, None, '调整前：第三批第二志愿 CH02 计划已满，后续批次未填 → 全批滑档'),
    ('A003', True, 'P6', 4, '第三批 CH02/CH01 均落空，第四批 CH04 录取（某批次未录取）'),
    ('A004', True, 'P3', 3, '第三批第一志愿 CH01 录取'),
    ('A005', True, 'P3', 3, '第三批第一志愿 CH01 录取'),
    ('A006', True, 'P5', 4, '总分 720 恰好等于第一梯度线，第四批 CH03 录取'),
    ('A007', True, 'P5', 4, '总分 719 落入第二梯度，第四批 CH03 录取'),
    ('A008', True, 'P2', 2, '名额分配仅面向 CJ01，第二批 CH01 录取'),
    ('A009', True, 'P6', 4, '总分 600 恰好等于全市最低控制线，可参与并录取'),
    ('A010', False, None, None, '总分 599 低于全市最低控制线，不参与投档'),
    ('A011', False, None, None, '自主招生计划控制线 700，650 分未达线，余额结转第三批'),
    ('A012', True, 'P3', 3, '第三批第一志愿 CH01 录取（结转后的第 3 个名额）'),
]

EXPECTED_AFTER_OVERRIDE = {
    'A001': (False, None, None, '调整后：乙的 CH02 提到第一志愿，甲被挤出 CH02 → 甲滑档'),
    'A002': (True, 'P4', 3, '调整后：乙第一志愿 CH02，同梯度内按总分降序录取'),
}


def _expected_rows():
    return EXPECTED_BEFORE


class Command(BaseCommand):
    help = '生成高分滑档案例数据集，并创建“调整前/调整后”一对同源数据版本'

    VERSION_BEFORE = 'vcase-before'
    VERSION_AFTER = 'vcase-after'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='清空并重建已存在的案例版本（会一并删除这两个版本上的运行记录）',
        )

    def handle(self, *args, **options):
        existing = DataVersion.objects.filter(
            version_no__in=[self.VERSION_BEFORE, self.VERSION_AFTER]
        )
        if existing.exists():
            if not options['reset']:
                raise CommandError('案例版本已存在，如需重建请追加 --reset')
            with transaction.atomic():
                for version in existing:
                    self._purge(version)

        with transaction.atomic():
            before = self._build_before()
            after = self._build_after(before)

        self._report(before, after)

    # —— 构建 ——————————————————————————————
    def _build_before(self):
        version = DataVersion.objects.create(
            version_no=self.VERSION_BEFORE,
            year=YEAR,
            seed=SEED,
            status=DataVersion.STATUS_LOCKED,
            remark='滑档案例：调整前（原始志愿）',
        )
        juniors = {
            code: JuniorSchool.objects.create(
                data_version=version, code=code, name=name, district='案例区'
            )
            for code, name in JUNIOR_SCHOOLS
        }
        schools = {
            code: HighSchool.objects.create(
                data_version=version, code=code, name=name, school_type=school_type, district='案例区'
            )
            for code, name, school_type in HIGH_SCHOOLS
        }
        plans = {}
        for key, school_code, batch, category, junior_code, quota, control_line in PLANS:
            plans[key] = Plan.objects.create(
                data_version=version,
                year=YEAR,
                high_school=schools[school_code],
                batch=batch,
                category=category,
                junior_school=juniors[junior_code] if junior_code else None,
                initial_quota=quota,
                control_line=control_line,
            )
        students = {}
        for student_no, name, total_score, junior_code in STUDENTS:
            students[student_no] = Student.objects.create(
                data_version=version,
                student_no=student_no,
                name=name,
                junior_school=juniors[junior_code],
                total_score=total_score,
                tie_break_no=1,
                is_public_eligible=True,
            )
        for student_no, school_code, exam_rank in QUALIFICATIONS:
            Qualification.objects.create(
                data_version=version,
                student=students[student_no],
                high_school=schools[school_code],
                status='valid',
                exam_rank=exam_rank,
                remark='案例：自主招生资格',
            )
        for student_no, batch, order_no, plan_key in CHOICES:
            Choice.objects.create(
                data_version=version,
                student=students[student_no],
                batch=batch,
                order_no=order_no,
                high_school=plans[plan_key].high_school,
                plan=plans[plan_key],
            )
        RuleConfig.objects.create(data_version=version, **RULES)
        return version

    def _build_after(self, before):
        from catalog.views import _copy_basic_data

        version = DataVersion.objects.create(
            version_no=self.VERSION_AFTER,
            year=before.year,
            seed=before.seed,
            status=DataVersion.STATUS_DRAFT,
            remark='滑档案例：调整后（仅把乙的 CH02 提到第一志愿）',
            source_version=before,
            lineage_root=before.lineage_root or before,
        )
        _copy_basic_data(before, version)

        student = Student.objects.get(data_version=version, student_no=ADJUSTED_STUDENT_NO)
        Choice.objects.filter(student=student).delete()
        batch, order_no, plan_key = ADJUSTED_CHOICE
        _, school_code, plan_batch, category, junior_code, _, _ = next(
            item for item in PLANS if item[0] == plan_key
        )
        plan = Plan.objects.get(
            data_version=version,
            batch=plan_batch,
            category=category,
            high_school__code=school_code,
            junior_school__isnull=junior_code is None,
        )
        Choice.objects.create(
            data_version=version,
            student=student,
            batch=batch,
            order_no=order_no,
            high_school=plan.high_school,
            plan=plan,
        )
        version.status = DataVersion.STATUS_LOCKED
        version.save(update_fields=['status'])
        return version

    def _purge(self, version):
        Run.objects.filter(data_version=version).delete()
        Choice.objects.filter(data_version=version).delete()
        Qualification.objects.filter(data_version=version).delete()
        Student.objects.filter(data_version=version).delete()
        Plan.objects.filter(data_version=version).delete()
        HighSchool.objects.filter(data_version=version).delete()
        JuniorSchool.objects.filter(data_version=version).delete()
        RuleConfig.objects.filter(data_version=version).delete()
        DataGeneration.objects.filter(data_version=version).delete()
        ImportJob.objects.filter(data_version=version).delete()
        version.delete()

    # —— 输出 ——————————————————————————————
    def _report(self, before, after):
        city_line = RULES['city_control_line']
        g1_line = RULES['first_tier_line']
        gap = RULES['tier_gap']
        tier_lines = [g1_line - gap * index for index in range(4)]

        self.stdout.write(self.style.SUCCESS('滑档案例数据已生成'))
        self.stdout.write(
            f'版本：{before.version_no}（调整前，已锁定） / {after.version_no}（调整后，已锁定，派生自 {before.version_no}）'
        )
        self.stdout.write(
            f'规则：全市最低控制线 {city_line}，第一梯度线 {g1_line}，梯度间隔 {gap}'
            f'（梯度线：{" / ".join(str(line) for line in tier_lines)}）'
        )
        self.stdout.write(
            f'规模：{len(STUDENTS)} 名考生 / {len(HIGH_SCHOOLS)} 所高中 / '
            f'{len(JUNIOR_SCHOOLS)} 所初中 / {len(PLANS)} 条计划 / {len(CHOICES)} 条志愿'
        )
        self.stdout.write('')
        self.stdout.write('调整前预期结果：')
        for student_no, admitted, plan_key, batch, note in _expected_rows():
            flag = '录取' if admitted else '未录取'
            where = f'（第 {batch} 批 {plan_key}）' if admitted else ''
            self.stdout.write(f'  {student_no} {flag}{where} —— {note}')
        self.stdout.write('')
        self.stdout.write('调整后仅一处变化：A002 乙 的第三批志愿由“第二志愿 CH02”改为“第一志愿 CH02”')
        for student_no, (admitted, plan_key, batch, note) in EXPECTED_AFTER_OVERRIDE.items():
            flag = '录取' if admitted else '未录取'
            where = f'（第 {batch} 批 {plan_key}）' if admitted else ''
            self.stdout.write(f'  {student_no} {flag}{where} —— {note}')
        self.stdout.write('')
        self.stdout.write('下一步：分别为两个版本创建投档运行（完整运行），再到“结果与导出 → 运行对比”比较。')