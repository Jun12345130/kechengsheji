"""跨版本运行对比测试：同源准入 + 业务键对齐（任务书四·2·必做(5)）。

基准版本 = 原始版本，对比版本 = 由基准版本复制而来的派生版本，
两者主键全部重建，因此对比必须按业务键（考生号 / 计划业务键 / 志愿序号）对齐。
"""

from decimal import Decimal

from django.contrib.auth.models import Group, User
from rest_framework.test import APITestCase

from catalog.models import Choice, DataVersion, HighSchool, JuniorSchool, Plan, Student
from runs.executor import initialize_balances
from runs.models import AdmissionResult, ChoiceOutcome, PlanBalance, Run, RunBatch

TEST_PASSWORD = 'Course@2026test'
RULES = {'city_control_line': 600, 'tier_lines': [720, 680, 640, 600]}


class CrossVersionDiffBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='admin')
        cls.operator = User.objects.create_user('cross-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)

        cls.base = DataVersion.objects.create(
            version_no='v-cross-base', year=2026, status=DataVersion.STATUS_LOCKED
        )
        cls.other = DataVersion.objects.create(
            version_no='v-cross-after',
            year=2026,
            status=DataVersion.STATUS_LOCKED,
            source_version=cls.base,
            lineage_root=cls.base,
        )
        cls.unrelated = DataVersion.objects.create(
            version_no='v-cross-unrelated', year=2026, status=DataVersion.STATUS_LOCKED
        )

        cls.b = cls._build(cls.base)
        cls.o = cls._build(cls.other)

        cls.base_run = cls._make_run('RUN-CROSS-BASE', cls.base)
        initialize_balances(cls.base_run)
        cls.other_run = cls._make_run('RUN-CROSS-AFTER', cls.other)
        initialize_balances(cls.other_run)

        # 基准运行：C001 第三批第一志愿 高中A 录取；C002 未录取
        cls.b_s1_b3 = cls._choice(cls.b['s1'], 3, 1, cls.b['plan_a'])
        cls._admission(cls.base_run, cls.b['s1'], 3, cls.b['plan_a'], 1, 700, 1, 1)
        cls._outcome(cls.base_run, cls.b_s1_b3, 'admitted', '', 700)
        cls._balance(cls.base_run, cls.b['plan_a'], admitted=1, remaining=1)
        cls._balance(cls.base_run, cls.b['plan_b'], admitted=0, remaining=1)
        cls._batch(cls.base_run, 3, 1)

        # 对比运行：C001 改投 高中B 但计划已满 → 未录取；C002 被 高中B 录取
        cls.o_s1_b3_1 = cls._choice(cls.o['s1'], 3, 1, cls.o['plan_b'])
        cls.o_s1_b3_2 = cls._choice(cls.o['s1'], 3, 2, cls.o['plan_b'])
        cls._outcome(cls.other_run, cls.o_s1_b3_1, 'not_admitted', 'PLAN_FULL', None)
        cls._outcome(cls.other_run, cls.o_s1_b3_2, 'not_admitted', 'PLAN_FULL', None)
        cls._admission(cls.other_run, cls.o['s2'], 3, cls.o['plan_b'], 1, 600, 1, 1)
        cls._balance(cls.other_run, cls.o['plan_a'], admitted=0, remaining=2)
        cls._balance(cls.other_run, cls.o['plan_b'], admitted=1, remaining=0)
        cls._batch(cls.other_run, 3, 1)

    # ---- 夹具 ----
    @classmethod
    def _build(cls, version):
        junior = JuniorSchool.objects.create(
            data_version=version, code='XJ01', name='交叉初中'
        )
        hs_a = HighSchool.objects.create(
            data_version=version, code='XA01', name='交叉高中A', school_type='batch3'
        )
        hs_b = HighSchool.objects.create(
            data_version=version, code='XB01', name='交叉高中B', school_type='batch3'
        )
        plan_a = Plan.objects.create(
            data_version=version, year=2026, high_school=hs_a, batch=3,
            category='unified', initial_quota=2,
        )
        plan_b = Plan.objects.create(
            data_version=version, year=2026, high_school=hs_b, batch=3,
            category='unified', initial_quota=1,
        )
        s1 = Student.objects.create(
            data_version=version, student_no='C001', name='交叉考生一',
            junior_school=junior, total_score=Decimal('700'), tie_break_no=1,
        )
        s2 = Student.objects.create(
            data_version=version, student_no='C002', name='交叉考生二',
            junior_school=junior, total_score=Decimal('600'), tie_break_no=1,
        )
        return {
            'junior': junior, 'hs_a': hs_a, 'hs_b': hs_b,
            'plan_a': plan_a, 'plan_b': plan_b, 's1': s1, 's2': s2,
        }

    @classmethod
    def _make_run(cls, run_no, version):
        run = Run.objects.create(
            run_no=run_no, data_version=version, status=Run.STATUS_SUCCEEDED,
            rules=RULES, total_students=2,
        )
        RunBatch.objects.bulk_create([RunBatch(run=run, batch=batch) for batch in (1, 2, 3, 4)])
        return run

    @classmethod
    def _choice(cls, student, batch, order_no, plan):
        return Choice.objects.create(
            data_version=plan.data_version, student=student, batch=batch,
            order_no=order_no, high_school=plan.high_school, plan=plan,
        )

    @classmethod
    def _admission(cls, run, student, batch, plan, choice_order, score, tie, admitted_order):
        AdmissionResult.objects.create(
            run=run, student=student, batch=batch, plan=plan, high_school=plan.high_school,
            choice_order=choice_order, total_score=Decimal(str(score)),
            tie_break_no=tie, admitted_order=admitted_order,
        )

    @classmethod
    def _outcome(cls, run, choice, status, reason_code, score):
        ChoiceOutcome.objects.create(
            run=run, choice=choice, status=status, reason_code=reason_code,
            score_at_admission=Decimal(str(score)) if score is not None else None,
        )

    @classmethod
    def _balance(cls, run, plan, admitted, remaining):
        PlanBalance.objects.filter(run=run, plan=plan).update(
            admitted_count=admitted, remaining_quota=remaining
        )

    @classmethod
    def _batch(cls, run, batch, admitted):
        RunBatch.objects.filter(run=run, batch=batch).update(
            status='completed', admitted_count=admitted, remaining_quota=0
        )

    def setUp(self):
        self.client.force_authenticate(self.operator)

    def url(self, suffix, base_run=None, other_run=None):
        base_run = base_run or self.base_run
        other_run = other_run or self.other_run
        return f'/api/runs/{base_run.id}/diff/{other_run.id}/?{suffix}'


class SameLineageTests(CrossVersionDiffBase):
    def test_derived_version_shares_lineage(self):
        self.assertTrue(self.base.same_lineage(self.other))
        self.assertEqual(self.other.lineage_id, self.base.id)
        self.assertTrue(self.other.is_derived)
        self.assertFalse(self.base.is_derived)

    def test_cross_version_student_diff_aligned_by_student_no(self):
        response = self.client.get(self.url(f'student_id={self.b["s1"].id}'))
        self.assertEqual(response.status_code, 200, response.data)
        body = response.data
        self.assertEqual(body['student_no'], 'C001')
        self.assertNotEqual(body['other_student_id'], body['student_id'])
        self.assertEqual(body['base_data_version_id'], self.base.id)
        self.assertEqual(body['other_data_version_id'], self.other.id)
        self.assertEqual(body['base']['status'], 'admitted')
        self.assertEqual(body['other']['status'], 'not_admitted')
        self.assertTrue(body['changed'])

    def test_cross_version_choice_diff_aligned_by_order(self):
        response = self.client.get(self.url(f'student_id={self.b["s1"].id}'))
        self.assertEqual(response.status_code, 200, response.data)
        rows = {(row['batch'], row['order_no']): row for row in response.data['choice_diff']}
        first = rows[(3, 1)]
        self.assertEqual(first['base_status'], 'admitted')
        self.assertEqual(first['other_status'], 'not_admitted')
        self.assertEqual(first['other_reason_code'], 'PLAN_FULL')
        self.assertEqual(first['base_high_school_name'], '交叉高中A')
        self.assertEqual(first['other_high_school_name'], '交叉高中B')
        self.assertTrue(first['base_choice_present'])
        self.assertTrue(first['other_choice_present'])
        # 对比版本多出的志愿：基准侧标记为“不存在”
        second = rows[(3, 2)]
        self.assertFalse(second['base_choice_present'])
        self.assertTrue(second['other_choice_present'])
        self.assertEqual(second['base_status'], 'not_reached')
        self.assertEqual(second['other_status'], 'not_admitted')

    def test_cross_version_plan_diff_aligned_by_business_key(self):
        response = self.client.get(self.url(f'plan_id={self.b["plan_a"].id}'))
        self.assertEqual(response.status_code, 200, response.data)
        body = response.data
        self.assertNotEqual(body['other_plan_id'], self.b['plan_a'].id)
        self.assertEqual(body['other_plan_id'], self.o['plan_a'].id)
        self.assertEqual(body['plan_business_key']['high_school_code'], 'XA01')
        self.assertEqual(body['plan_business_key']['batch'], 3)
        self.assertEqual(body['base']['admitted_count'], 1)
        self.assertEqual(body['other']['admitted_count'], 0)
        self.assertEqual(body['other']['remaining_quota'], 2)
        self.assertTrue(body['changed'])
        self.assertEqual(body['warnings'], [])

    def test_plan_diff_duplicate_business_key_warns_and_takes_smallest_id(self):
        duplicate = Plan.objects.create(
            data_version=self.other, year=2026, high_school=self.o['hs_a'], batch=3,
            category='unified', initial_quota=5,
        )
        response = self.client.get(self.url(f'plan_id={self.b["plan_a"].id}'))
        self.assertEqual(response.status_code, 200, response.data)
        body = response.data
        self.assertEqual(body['other_plan_id'], min(self.o['plan_a'].id, duplicate.id))
        self.assertEqual(len(body['warnings']), 1)
        self.assertIn('业务键相同', body['warnings'][0])

    def test_same_version_diff_still_works(self):
        twin = self._make_run('RUN-CROSS-BASE-TWIN', self.base)
        initialize_balances(twin)
        response = self.client.get(
            self.url(f'student_id={self.b["s1"].id}', other_run=twin)
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['base_data_version_id'], self.base.id)
        self.assertEqual(response.data['other_data_version_id'], self.base.id)


class NonSameLineageTests(CrossVersionDiffBase):
    def test_unrelated_version_rejected_with_new_message(self):
        other_version = DataVersion.objects.create(version_no='v-cross-other', year=2026)
        other_run = self._make_run('RUN-CROSS-OTHER', other_version)

        response = self.client.get(
            self.url(f'student_id={self.b["s1"].id}', other_run=other_run)
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_NOT_COMPARABLE')
        self.assertEqual(response.data['message'], '两次运行的数据版本无血缘关系，无法对比')

    def test_unrelated_plan_diff_rejected(self):
        other_version = DataVersion.objects.create(version_no='v-cross-other2', year=2026)
        other_run = self._make_run('RUN-CROSS-OTHER2', other_version)

        response = self.client.get(
            self.url(f'plan_id={self.b["plan_a"].id}', other_run=other_run)
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_NOT_COMPARABLE')

    def test_root_versions_of_different_lineages_rejected(self):
        """两个原始版本即使数据相同也不算同源。"""
        third = DataVersion.objects.create(version_no='v-cross-third', year=2026)
        run = self._make_run('RUN-CROSS-THIRD', third)
        response = self.client.get(
            self.url(f'student_id={self.b["s1"].id}', base_run=run, other_run=self.base_run)
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_NOT_COMPARABLE')
