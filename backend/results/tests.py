"""阶段六结果域测试：学生/计划/初中名额、统计、导出、对比与运行隔离。"""

import uuid
from decimal import Decimal

from django.contrib.auth.models import Group, User
from rest_framework.test import APITestCase

from catalog.models import Choice, DataVersion, HighSchool, JuniorSchool, Plan, Student
from runs.executor import initialize_balances
from runs.models import AdmissionResult, ChoiceOutcome, PlanBalance, Run, RunBatch, TransferRecord

TEST_PASSWORD = 'Course@2026test'
RULES = {
    'city_control_line': 400,
    'tier_lines': [600, 550, 500, 450, 400],
}


class ResultsTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='admin')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('result-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('result-viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)

        cls.version = DataVersion.objects.create(version_no='v-result-01', year=2026)
        cls.j1 = JuniorSchool.objects.create(data_version=cls.version, code='RJ01', name='结果初中一')
        cls.j2 = JuniorSchool.objects.create(data_version=cls.version, code='RJ02', name='结果初中二')
        cls.h3a = HighSchool.objects.create(
            data_version=cls.version, code='RH301', name='结果高中A', school_type='batch3'
        )
        cls.h3b = HighSchool.objects.create(
            data_version=cls.version, code='RH302', name='结果高中B', school_type='batch3'
        )
        cls.h4a = HighSchool.objects.create(
            data_version=cls.version, code='RH401', name='结果高中C', school_type='batch4'
        )

        cls.p_b1 = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=1,
            category='self_recruit', initial_quota=1,
        )
        cls.p_b2 = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=2,
            category='quota', junior_school=cls.j1, initial_quota=2,
        )
        cls.p_b3a = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=3,
            category='unified', initial_quota=2,
        )
        cls.p_b3b = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3b, batch=3,
            category='unified', initial_quota=1,
        )
        cls.p_b4 = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h4a, batch=4,
            category='unified', initial_quota=1,
        )

        cls.s1 = cls._student('RS001', 620, 1, cls.j1, '考生甲')
        cls.s2 = cls._student('RS002', 610, 1, cls.j1, '考生乙')
        cls.s3 = cls._student('RS003', 580, 1, cls.j2, '考生丙')
        cls.s4 = cls._student('RS004', 560, 1, cls.j2, '考生丁')

        cls.c_s1_b1 = cls._choice(cls.s1, 1, 1, cls.p_b1)
        cls.c_s1_b3 = cls._choice(cls.s1, 3, 1, cls.p_b3a)
        cls.c_s2_b3 = cls._choice(cls.s2, 3, 1, cls.p_b3a)
        cls.c_s3_b3b = cls._choice(cls.s3, 3, 1, cls.p_b3b)
        cls.c_s3_b3a = cls._choice(cls.s3, 3, 2, cls.p_b3a)
        cls.c_s4_b3 = cls._choice(cls.s4, 3, 1, cls.p_b3a)

        cls.base_run = cls._run('RUN-RESULT-001', Run.STATUS_SUCCEEDED)
        initialize_balances(cls.base_run)
        cls._admission(cls.base_run, cls.s1, 1, cls.p_b1, 1, 620, 1, 1)
        cls._admission(cls.base_run, cls.s2, 3, cls.p_b3a, 1, 610, 1, 1)
        cls._admission(cls.base_run, cls.s3, 3, cls.p_b3b, 1, 580, 1, 1)
        cls._outcome(cls.base_run, cls.c_s1_b1, 'admitted', '', 620)
        cls._outcome(cls.base_run, cls.c_s2_b3, 'admitted', '', 610)
        cls._outcome(cls.base_run, cls.c_s3_b3b, 'admitted', '', 580)
        cls._outcome(cls.base_run, cls.c_s4_b3, 'not_admitted', 'NOT_SELECTED', None)
        cls._set_balance(cls.base_run, cls.p_b1, admitted=1, remaining=0)
        cls._set_balance(cls.base_run, cls.p_b3a, admitted=1, remaining=1)
        cls._set_balance(cls.base_run, cls.p_b3b, admitted=1, remaining=0)
        cls._set_balance(cls.base_run, cls.p_b4, admitted=0, remaining=1)
        cls._batch(cls.base_run, 1, 'completed', 1, 0)
        cls._batch(cls.base_run, 2, 'completed', 0, 2)
        cls._batch(cls.base_run, 3, 'completed', 2, 1)
        cls._batch(cls.base_run, 4, 'completed', 0, 1)
        TransferRecord.objects.create(
            run=cls.base_run, high_school=cls.h3a, from_batch=1, to_batch=3,
            amount=1, remark='第一批结转',
        )

        cls.run2 = cls._run('RUN-RESULT-002', Run.STATUS_SUCCEEDED)
        initialize_balances(cls.run2)
        cls._admission(cls.run2, cls.s2, 3, cls.p_b3a, 1, 610, 1, 1)
        cls._admission(cls.run2, cls.s4, 3, cls.p_b3a, 1, 560, 1, 2)
        cls._set_balance(cls.run2, cls.p_b3a, admitted=2, remaining=0)
        cls._batch(cls.run2, 3, 'completed', 2, 0)
        cls._outcome(cls.run2, cls.c_s2_b3, 'admitted', '', 610)
        cls._outcome(cls.run2, cls.c_s4_b3, 'admitted', '', 560)

        cls.run_draft = cls._run('RUN-RESULT-DRAFT', Run.STATUS_DRAFT)

    @classmethod
    def _student(cls, student_no, score, tie, junior, name):
        return Student.objects.create(
            data_version=cls.version,
            student_no=student_no,
            name=name,
            junior_school=junior,
            total_score=Decimal(str(score)),
            tie_break_no=tie,
        )

    @classmethod
    def _choice(cls, student, batch, order_no, plan):
        return Choice.objects.create(
            data_version=cls.version,
            student=student,
            batch=batch,
            order_no=order_no,
            high_school=plan.high_school,
            plan=plan,
        )

    @classmethod
    def _run(cls, run_no, status):
        run = Run.objects.create(
            run_no=run_no,
            data_version=cls.version,
            status=status,
            rules=RULES,
            total_students=4,
        )
        RunBatch.objects.bulk_create([RunBatch(run=run, batch=batch) for batch in (1, 2, 3, 4)])
        return run

    @classmethod
    def _admission(cls, run, student, batch, plan, choice_order, score, tie, admitted_order):
        AdmissionResult.objects.create(
            run=run,
            student=student,
            batch=batch,
            plan=plan,
            high_school=plan.high_school,
            choice_order=choice_order,
            total_score=Decimal(str(score)),
            tie_break_no=tie,
            admitted_order=admitted_order,
        )

    @classmethod
    def _outcome(cls, run, choice, status, reason_code, score):
        ChoiceOutcome.objects.create(
            run=run,
            choice=choice,
            status=status,
            reason_code=reason_code,
            score_at_admission=Decimal(str(score)) if score is not None else None,
        )

    @classmethod
    def _set_balance(cls, run, plan, admitted, remaining):
        PlanBalance.objects.filter(run=run, plan=plan).update(
            admitted_count=admitted, remaining_quota=remaining
        )

    @classmethod
    def _batch(cls, run, batch, status, admitted, remaining):
        RunBatch.objects.filter(run=run, batch=batch).update(
            status=status, admitted_count=admitted, remaining_quota=remaining
        )

    def auth(self, user=None):
        # 默认用超级管理员（完整数据）验证结果口径；viewer 的脱敏单独测试。
        self.client.force_authenticate(user=user or self.operator)

    def url(self, suffix, run=None):
        return f'/api/runs/{(run or self.base_run).id}/{suffix}'


class ResultPermissionTest(ResultsTestBase):
    def test_v146_anonymous_gets_401(self):
        response = self.client.get(self.url('results/students/'))
        self.assertEqual(response.status_code, 401)

    def test_v146_viewer_can_read_results(self):
        self.auth(self.viewer)
        response = self.client.get(self.url('results/students/'))
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data['results'][0]
        self.assertEqual(row['student']['student_no'], 'RS****')
        self.assertEqual(row['student']['name'], '考**')

    def test_viewer_export_masks_student_identity(self):
        self.auth(self.viewer)
        response = self.client.get(self.url('export/?type=students'))
        self.assertEqual(response.status_code, 200)
        lines = response.content.decode('utf-8-sig').splitlines()
        self.assertNotIn('RS002', response.content.decode('utf-8-sig'))
        self.assertIn('RS****,考**,结果初中一,610.0,1,已录取,3,结果高中A,', lines[2])

    def test_results_blocked_when_reconciliation_fails(self):
        PlanBalance.objects.filter(run=self.base_run, plan=self.p_b3a).update(remaining_quota=99)
        self.auth()
        for suffix in ('results/students/', 'results/plans/', 'stats/', 'export/?type=students'):
            response = self.client.get(self.url(suffix))
            self.assertEqual(response.status_code, 409, suffix)
            self.assertEqual(response.data['code'], 'RECONCILIATION_NOT_PASSED', suffix)
        response = self.client.get(self.url(f'results/students/{self.s1.id}/'))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RECONCILIATION_NOT_PASSED')

    def test_diff_blocked_when_reconciliation_fails(self):
        PlanBalance.objects.filter(run=self.base_run, plan=self.p_b3a).update(remaining_quota=99)
        self.auth()
        response = self.client.get(self.url(f'diff/{self.run2.id}/?student_id={self.s1.id}'))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RECONCILIATION_NOT_PASSED')

    def test_v146_unfinished_run_returns_409(self):
        self.auth()
        for suffix in ('results/students/', 'results/plans/', 'stats/', 'export/?type=students'):
            response = self.client.get(self.url(suffix, run=self.run_draft))
            self.assertEqual(response.status_code, 409, suffix)
            self.assertEqual(response.data['code'], 'RUN_NOT_FINISHED', suffix)

    def test_v146_meta_enums_contains_reason_code(self):
        self.auth()
        response = self.client.get('/api/meta/enums/')
        self.assertEqual(response.status_code, 200)
        values = {item['value'] for item in response.data['reason_code']}
        self.assertIn('UNKNOWN', values)
        self.assertIn('NOT_SELECTED', values)


class StudentResultTest(ResultsTestBase):
    def test_v147_list_shape_and_pagination(self):
        self.auth()
        response = self.client.get(self.url('results/students/?page_size=2'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 4)
        self.assertEqual(len(response.data['results']), 2)
        row = response.data['results'][0]
        self.assertEqual(set(row.keys()), {
            'student', 'status', 'admitted_batch', 'admitted_school_id',
            'admitted_school_name', 'admitted_plan_id',
        })
        self.assertNotIn('choices', row)
        self.assertEqual(row['student']['student_no'], 'RS001')

    def test_v147_filter_admitted(self):
        self.auth()
        response = self.client.get(self.url('results/students/?status=admitted'))
        self.assertEqual(response.data['count'], 3)

    def test_v147_filter_not_admitted(self):
        self.auth()
        response = self.client.get(self.url('results/students/?status=not_admitted'))
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['student']['student_no'], 'RS004')

    def test_v147_filter_batch(self):
        self.auth()
        response = self.client.get(self.url('results/students/?batch=3'))
        self.assertEqual(response.data['count'], 2)

    def test_v147_filter_high_school(self):
        self.auth()
        response = self.client.get(
            self.url(f'results/students/?high_school_id={self.h3b.id}')
        )
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['student']['student_no'], 'RS003')

    def test_v147_filter_junior_school(self):
        self.auth()
        response = self.client.get(
            self.url(f'results/students/?junior_school_id={self.j1.id}')
        )
        self.assertEqual(response.data['count'], 2)

    def test_v147_filter_keyword(self):
        self.auth()
        response = self.client.get(self.url('results/students/?keyword=RS003'))
        self.assertEqual(response.data['count'], 1)

    def test_v147_filter_score_range(self):
        self.auth()
        response = self.client.get(self.url('results/students/?min_score=570&max_score=615'))
        self.assertEqual(response.data['count'], 2)

    def test_v147_invalid_status_400(self):
        self.auth()
        response = self.client.get(self.url('results/students/?status=unknown'))
        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.data['field_errors'])

    def test_v147_invalid_ordering_400(self):
        self.auth()
        response = self.client.get(self.url('results/students/?ordering=name'))
        self.assertEqual(response.status_code, 400)

    def test_v148_detail_choices_and_reason(self):
        self.auth()
        response = self.client.get(self.url(f'results/students/{self.s1.id}/'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'admitted')
        self.assertEqual(len(response.data['choices']), 2)
        first, second = response.data['choices']
        self.assertEqual(first['status'], 'admitted')
        self.assertIsNone(first['reason_code'])
        self.assertEqual(second['status'], 'not_reached')
        self.assertEqual(second['reason_code'], 'ADMITTED_IN_PREVIOUS_BATCH')
        self.assertIsNotNone(second['reason_text'])

    def test_v148_detail_not_admitted_nulls(self):
        self.auth()
        response = self.client.get(self.url(f'results/students/{self.s4.id}/'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'not_admitted')
        self.assertIsNone(response.data['admitted_batch'])
        self.assertIsNone(response.data['admitted_school_id'])
        self.assertIsNone(response.data['admitted_plan_id'])
        choice = response.data['choices'][0]
        self.assertEqual(choice['reason_code'], 'NOT_SELECTED')
        self.assertEqual(choice['reason_text'], '同轮次排序未入围')

    def test_v148_detail_404(self):
        self.auth()
        response = self.client.get(self.url('results/students/999999/'))
        self.assertEqual(response.status_code, 404)


class PlanResultTest(ResultsTestBase):
    def test_v149_plan_list_shape(self):
        self.auth()
        response = self.client.get(self.url('results/plans/'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 5)
        row = response.data['results'][0]
        self.assertNotIn('admitted_students', row)
        self.assertIn('last_admitted_student', row)
        self.assertIn('remaining_quota', row)

    def test_v149_filter_has_remaining_true(self):
        self.auth()
        response = self.client.get(self.url('results/plans/?has_remaining=true'))
        self.assertEqual(response.data['count'], 3)

    def test_v149_filter_has_remaining_false(self):
        self.auth()
        response = self.client.get(self.url('results/plans/?has_remaining=false'))
        self.assertEqual(response.data['count'], 2)

    def test_v149_filter_batch_and_category(self):
        self.auth()
        response = self.client.get(self.url('results/plans/?batch=3'))
        self.assertEqual(response.data['count'], 2)
        response = self.client.get(self.url('results/plans/?category=quota'))
        self.assertEqual(response.data['count'], 1)

    def test_v149_invalid_has_remaining_400(self):
        self.auth()
        response = self.client.get(self.url('results/plans/?has_remaining=maybe'))
        self.assertEqual(response.status_code, 400)

    def test_v150_plan_detail_admitted_students(self):
        self.auth()
        response = self.client.get(self.url(f'results/plans/{self.p_b3a.id}/?page_size=1'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['min_admitted_score'], 610)
        self.assertEqual(response.data['last_admitted_student']['student_no'], 'RS002')
        self.assertEqual(response.data['admitted_students']['count'], 1)
        self.assertEqual(len(response.data['admitted_students']['results']), 1)

    def test_v150_plan_detail_no_admission_nulls(self):
        self.auth()
        response = self.client.get(self.url(f'results/plans/{self.p_b4.id}/'))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['min_admitted_score'])
        self.assertIsNone(response.data['last_admitted_student'])
        self.assertEqual(response.data['admitted_students']['count'], 0)

    def test_v150_plan_detail_404(self):
        self.auth()
        response = self.client.get(self.url('results/plans/999999/'))
        self.assertEqual(response.status_code, 404)


class JuniorSchoolResultTest(ResultsTestBase):
    def test_v151_junior_school_plans(self):
        self.auth()
        response = self.client.get(self.url(f'results/junior-schools/{self.j1.id}/'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['junior_school']['name'], '结果初中一')
        self.assertEqual(len(response.data['plans']), 1)
        self.assertEqual(response.data['plans'][0]['plan_id'], self.p_b2.id)
        self.assertEqual(response.data['plans'][0]['remaining_quota'], 2)

    def test_v151_junior_school_404(self):
        self.auth()
        response = self.client.get(self.url('results/junior-schools/999999/'))
        self.assertEqual(response.status_code, 404)


class StatsTest(ResultsTestBase):
    def test_v152_overview_matches_details(self):
        self.auth()
        response = self.client.get(self.url('stats/'))
        self.assertEqual(response.status_code, 200)
        overview = response.data['overview']
        self.assertEqual(overview['total_students'], 4)
        self.assertEqual(overview['admitted_students'], 3)
        self.assertEqual(overview['not_admitted_students'], 1)
        self.assertEqual(overview['total_plans'], 5)
        self.assertEqual(overview['admitted_count'], 3)
        self.assertAlmostEqual(overview['completion_rate'], 0.4286, places=4)

    def test_v153_by_batch_four_rows(self):
        self.auth()
        response = self.client.get(self.url('stats/'))
        batches = {row['batch']: row for row in response.data['by_batch']}
        self.assertEqual(set(batches.keys()), {1, 2, 3, 4})
        self.assertEqual(batches[3]['plan_count'], 2)
        self.assertEqual(batches[3]['admitted_count'], 2)
        self.assertAlmostEqual(batches[3]['completion_rate'], 0.6667, places=4)

    def test_v154_score_distribution_sums_to_students(self):
        self.auth()
        response = self.client.get(self.url('stats/'))
        distribution = response.data['score_distribution']
        self.assertEqual(sum(item['count'] for item in distribution), 4)
        self.assertEqual(distribution[0]['range'], '0-399')
        self.assertEqual(distribution[-1]['range'], '600-750')

    def test_v155_min_score_by_plan(self):
        self.auth()
        response = self.client.get(self.url('stats/'))
        rows = {item['plan_id']: item for item in response.data['min_score_by_plan']}
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[self.p_b3a.id]['min_admitted_score'], 610)
        self.assertIsNone(rows[self.p_b4.id]['min_admitted_score'])
        self.assertEqual(rows[self.p_b2.id]['category'], 'quota')
        self.assertEqual(rows[self.p_b2.id]['junior_school_name'], '结果初中一')
        self.assertIsNone(rows[self.p_b3a.id]['junior_school_name'])

    def test_v156_run_isolation_between_runs(self):
        self.auth()
        first = self.client.get(self.url('stats/'))
        second = self.client.get(self.url('stats/', run=self.run2))
        self.assertEqual(first.data['overview']['admitted_count'], 3)
        self.assertEqual(second.data['overview']['admitted_count'], 2)


class ExportTest(ResultsTestBase):
    def _csv(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        return response.content.decode('utf-8-sig').splitlines()

    def test_v157_export_students(self):
        self.auth()
        lines = self._csv(self.client.get(self.url('export/?type=students')))
        self.assertEqual(lines[0], '考生编号,姓名,初中,总分,同分序号,状态,录取批次,录取高中,录取计划ID')
        self.assertEqual(len(lines), 5)
        self.assertIn('RS002,考生乙,结果初中一,610.0,1,已录取,3,结果高中A,', lines[2])

    def test_v158_export_plans(self):
        self.auth()
        lines = self._csv(self.client.get(self.url('export/?type=plans')))
        self.assertEqual(lines[0], '批次,高中,类别,计划ID,初始计划,转入,录取数,剩余,最低录取分')
        self.assertEqual(len(lines), 6)

    def test_v159_export_transfers(self):
        self.auth()
        lines = self._csv(self.client.get(self.url('export/?type=transfers')))
        self.assertEqual(lines[0], '原批次,转入批次,高中,金额,备注,创建时间')
        self.assertEqual(len(lines), 2)

    def test_v160_export_stats(self):
        self.auth()
        lines = self._csv(self.client.get(self.url('export/?type=stats')))
        self.assertEqual(lines[0], '类别,项目,批次或区间,值')
        self.assertTrue(any(line.startswith('overview,total_students') for line in lines))

    def test_v161_export_missing_type_400(self):
        self.auth()
        response = self.client.get(self.url('export/'))
        self.assertEqual(response.status_code, 400)
        self.assertIn('type', response.data['field_errors'])

    def test_v162_export_xlsx_400(self):
        self.auth()
        response = self.client.get(self.url('export/?type=students&format=xlsx'))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'UNSUPPORTED_FORMAT')

    def test_v163_export_applies_filters(self):
        self.auth()
        lines = self._csv(self.client.get(self.url('export/?type=students&status=admitted')))
        self.assertEqual(len(lines), 4)


class DiffTest(ResultsTestBase):
    def test_v164_student_diff_changed(self):
        self.auth()
        response = self.client.get(
            self.url(f'diff/{self.run2.id}/?student_id={self.s1.id}')
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['changed'])
        self.assertEqual(response.data['base']['status'], 'admitted')
        self.assertEqual(response.data['other']['status'], 'not_admitted')
        batch1 = [item for item in response.data['choice_diff'] if item['batch'] == 1][0]
        self.assertEqual(batch1['base_status'], 'admitted')
        self.assertEqual(batch1['other_status'], 'not_reached')

    def test_viewer_diff_masks_identity(self):
        self.auth(self.viewer)
        response = self.client.get(
            self.url(f'diff/{self.run2.id}/?student_id={self.s1.id}')
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['student_no'].endswith('****' if len(self.s1.student_no) <= 6 else self.s1.student_no[-2:]))
        self.assertNotIn(self.s1.student_no, response.data['student_no'])

    def test_v165_plan_diff_metrics(self):
        self.auth()
        response = self.client.get(
            self.url(f'diff/{self.run2.id}/?plan_id={self.p_b3a.id}')
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['changed'])
        self.assertEqual(response.data['base']['admitted_count'], 1)
        self.assertEqual(response.data['other']['admitted_count'], 2)
        self.assertEqual(response.data['other']['min_admitted_score'], 560)

    def test_v166_diff_cross_version_409(self):
        other_version = DataVersion.objects.create(version_no='v-result-02', year=2026)
        other_run = Run.objects.create(
            run_no='RUN-RESULT-OTHER', data_version=other_version,
            status=Run.STATUS_SUCCEEDED, rules=RULES,
        )
        self.auth()
        response = self.client.get(self.url(f'diff/{other_run.id}/?student_id={self.s1.id}'))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_NOT_COMPARABLE')

    def test_v167_diff_requires_one_target_param(self):
        self.auth()
        response = self.client.get(self.url(f'diff/{self.run2.id}/'))
        self.assertEqual(response.status_code, 400)
        response = self.client.get(
            self.url(f'diff/{self.run2.id}/?student_id={self.s1.id}&plan_id={self.p_b3a.id}')
        )
        self.assertEqual(response.status_code, 400)

    def test_v168_diff_student_404(self):
        self.auth()
        response = self.client.get(self.url(f'diff/{self.run2.id}/?student_id=999999'))
        self.assertEqual(response.status_code, 404)

    def test_v169_diff_other_run_unfinished_409(self):
        self.auth()
        response = self.client.get(
            self.url(f'diff/{self.run_draft.id}/?student_id={self.s1.id}')
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_NOT_FINISHED')
