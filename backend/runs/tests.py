"""阶段五测试：运行生命周期、预检、四批投档算法、余额/流水/事件/进度/取消/对账。

覆盖契约 V109–V145 的核心行为。执行类测试直接同步调用 `execute_batches`，
避免后台线程在事务测试中看不到未提交数据。
"""

import uuid
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.db import IntegrityError, transaction
from rest_framework.test import APITestCase

from catalog.models import (
    Choice,
    DataVersion,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
)
from simulation.models import RuleConfig

from .admission import BatchEngine
from .executor import execute_batches, initialize_balances
from .models import (
    AdmissionResult,
    ChoiceOutcome,
    EventLog,
    PlanBalance,
    Run,
    RunBatch,
    RunDeletionLog,
    TransferRecord,
)
from .precheck import build_precheck
from .reconciliation import build_reconciliation
from .rules import freeze_rules

TEST_PASSWORD = 'Course@2026test'


def new_key():
    return uuid.uuid4().hex


class RunsTestBase(APITestCase):
    """固定场景：2 初中、3 高中、7 份计划、6 名考生；规则 G1=600 / 间隔 50 / 控制线 400。"""

    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='admin')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('run-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('run-viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)

        cls.version = DataVersion.objects.create(
            version_no='v-run-01', year=2026, data_frozen=True
        )
        RuleConfig.objects.create(
            data_version=cls.version,
            city_control_line=Decimal('400'),
            g1_mode=RuleConfig.G1_MODE_MANUAL,
            first_tier_line=Decimal('600'),
            tier_gap=50,
        )
        cls.j1 = JuniorSchool.objects.create(data_version=cls.version, code='J001', name='初中一')
        cls.j2 = JuniorSchool.objects.create(data_version=cls.version, code='J002', name='初中二')
        cls.h3a = HighSchool.objects.create(
            data_version=cls.version, code='H301', name='第三批高中A', school_type='batch3'
        )
        cls.h3b = HighSchool.objects.create(
            data_version=cls.version, code='H302', name='第三批高中B', school_type='batch3'
        )
        cls.h4a = HighSchool.objects.create(
            data_version=cls.version, code='H401', name='第四批高中A', school_type='batch4'
        )

        cls.plan_b1_a = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=1,
            category='self_recruit', initial_quota=1,
        )
        cls.plan_b1_b = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3b, batch=1,
            category='self_recruit', initial_quota=1,
        )
        cls.plan_b2_j1 = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=2,
            category='quota', junior_school=cls.j1, initial_quota=2,
        )
        cls.plan_b2_j2 = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=2,
            category='quota', junior_school=cls.j2, initial_quota=2,
        )
        cls.plan_b3_a = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3a, batch=3,
            category='unified', initial_quota=2,
        )
        cls.plan_b3_b = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h3b, batch=3,
            category='unified', initial_quota=2,
        )
        cls.plan_b4_a = Plan.objects.create(
            data_version=cls.version, year=2026, high_school=cls.h4a, batch=4,
            category='unified', initial_quota=2,
        )

        cls.s1 = cls._student('S001', 620, 1, cls.j1)
        cls.s2 = cls._student('S002', 610, 1, cls.j1)
        cls.s3 = cls._student('S003', 580, 1, cls.j2)
        cls.s4 = cls._student('S004', 560, 2, cls.j2)
        cls.s5 = cls._student('S005', 560, 1, cls.j1)
        cls.s6 = cls._student('S006', 450, 2, cls.j1)

    @classmethod
    def _student(cls, student_no, score, tie, junior):
        return Student.objects.create(
            data_version=cls.version,
            student_no=student_no,
            name=f'考生{student_no}',
            junior_school=junior,
            total_score=Decimal(str(score)),
            tie_break_no=tie,
        )

    # ------------------------------------------------------------------ 辅助

    def auth(self, user=None):
        self.client.force_authenticate(user or self.operator)

    def make_student(self, student_no, score, tie, junior):
        return Student.objects.create(
            data_version=self.version,
            student_no=student_no,
            name=f'考生{student_no}',
            junior_school=junior,
            total_score=Decimal(str(score)),
            tie_break_no=tie,
        )

    def make_choice(self, student, batch, order, plan):
        return Choice.objects.create(
            data_version=self.version,
            student=student,
            batch=batch,
            order_no=order,
            high_school=plan.high_school,
            plan=plan,
        )

    def make_qualification(self, student, high_school, rank):
        return Qualification.objects.create(
            data_version=self.version,
            student=student,
            high_school=high_school,
            exam_rank=rank,
        )

    def make_run(self, rules=None, status=Run.STATUS_DRAFT):
        run = Run.objects.create(
            run_no=f'RUN-TEST-{uuid.uuid4().hex[:10]}',
            data_version=self.version,
            status=status,
            rules=freeze_rules(self.version) if rules is None else rules,
            total_students=Student.objects.filter(
                data_version=self.version, status=Student.STATUS_ACTIVE
            ).count(),
        )
        RunBatch.objects.bulk_create([RunBatch(run=run, batch=batch) for batch in (1, 2, 3, 4)])
        return run

    def basic_choices(self):
        """可让预检通过的最小志愿集合（无 error，仅未填志愿 warning）。"""
        self.make_choice(self.s1, 3, 1, self.plan_b3_a)
        self.make_choice(self.s2, 3, 2, self.plan_b3_a)

    def create_run_api(self, key=None, version=None, mode='all'):
        return self.client.post(
            '/api/runs/',
            {'data_version_id': (version or self.version).id, 'mode': mode},
            format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    def precheck_api(self, run_id, key=None):
        return self.client.post(
            f'/api/runs/{run_id}/precheck/',
            {},
            format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    def execute_api(self, run_id, batch, key=None):
        return self.client.post(
            f'/api/runs/{run_id}/execute/',
            {'batch': batch},
            format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    def cancel_api(self, run_id, key=None):
        return self.client.post(
            f'/api/runs/{run_id}/cancel/',
            {},
            format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    def execute_full(self, run):
        execute_batches(run.id, [1, 2, 3, 4])
        run.refresh_from_db()
        return run

    def build_full_scenario(self):
        """完整四批场景，返回新增的第四批考生。"""
        self.make_qualification(self.s1, self.h3a, 2)
        self.make_qualification(self.s2, self.h3a, 1)
        self.make_choice(self.s1, 1, 1, self.plan_b1_a)
        self.make_choice(self.s2, 1, 1, self.plan_b1_a)
        self.make_choice(self.s1, 2, 1, self.plan_b2_j1)
        self.make_choice(self.s3, 2, 1, self.plan_b2_j2)
        self.make_choice(self.s4, 2, 1, self.plan_b2_j2)
        self.make_choice(self.s5, 3, 1, self.plan_b3_a)
        self.make_choice(self.s6, 3, 1, self.plan_b3_a)
        s7 = self.make_student('S007', 520, 3, self.j1)
        s8 = self.make_student('S008', 430, 3, self.j2)
        self.make_choice(s7, 4, 1, self.plan_b4_a)
        self.make_choice(s8, 4, 1, self.plan_b4_a)
        return s7, s8

    def outcomes_by_choice(self, run):
        return {
            row.choice_id: row
            for row in ChoiceOutcome.objects.filter(run=run)
        }


class RunLifecycleApiTest(RunsTestBase):
    def test_v109_create_returns_201_with_run_no_and_batches(self):
        self.auth()
        self.basic_choices()
        response = self.create_run_api()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertRegex(response.data['run_no'], r'^RUN-\d{8}-001$')
        self.assertEqual(response.data['status'], 'draft')
        self.assertEqual(response.data['mode'], 'all')
        self.assertEqual(response.data['data_version_no'], self.version.version_no)
        self.assertEqual(response.data['operator']['username'], 'run-operator')
        self.assertEqual(response.data['total_students'], 6)
        self.assertEqual(RunBatch.objects.filter(run_id=response.data['id']).count(), 4)

    def test_v109_create_freezes_rule_snapshot(self):
        self.auth()
        self.basic_choices()
        response = self.create_run_api()
        run = Run.objects.get(pk=response.data['id'])
        self.assertEqual(run.rules['city_control_line'], 400)
        self.assertEqual(run.rules['tier_lines'], [600, 550, 500, 450, 400])

    def test_v110_create_missing_version_returns_400(self):
        self.auth()
        response = self.client.post(
            '/api/runs/', {}, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('data_version_id', response.data['field_errors'])

    def test_v110_create_unknown_version_returns_409(self):
        self.auth()
        response = self.create_run_api(version=type('X', (), {'id': 999999})())
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'DATA_VERSION_NOT_READY')

    def test_v111_create_empty_version_returns_409(self):
        empty = DataVersion.objects.create(version_no=f'v-empty-{uuid.uuid4().hex[:6]}', year=2026)
        self.auth()
        response = self.create_run_api(version=empty)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'DATA_VERSION_NOT_READY')

    def test_v112_create_when_active_run_exists_returns_409(self):
        self.basic_choices()
        self.make_run()  # draft，属于 ACTIVE_STATUSES
        self.auth()
        response = self.create_run_api()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_IN_PROGRESS')

    def test_v112_create_on_locked_version_allowed(self):
        self.basic_choices()
        DataVersion.objects.filter(pk=self.version.pk).update(status=DataVersion.STATUS_LOCKED)
        self.auth()
        response = self.create_run_api()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['status'], 'draft')

    def test_v112_create_requires_idempotency_key(self):
        self.auth()
        self.basic_choices()
        response = self.client.post(
            '/api/runs/', {'data_version_id': self.version.id}, format='json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('Idempotency-Key', response.data['field_errors'])

    def test_v113_create_viewer_forbidden(self):
        self.basic_choices()
        self.auth(self.viewer)
        response = self.create_run_api()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'PERMISSION_DENIED')

    def test_v113_create_anonymous_returns_401(self):
        self.basic_choices()
        response = self.client.post(
            '/api/runs/',
            {'data_version_id': self.version.id},
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 401)

    def test_v114_create_invalid_mode_returns_400(self):
        self.auth()
        self.basic_choices()
        response = self.create_run_api(mode='weird')
        self.assertEqual(response.status_code, 400)
        self.assertIn('mode', response.data['field_errors'])

    def test_v115_list_default_order_and_pagination_shape(self):
        old_run = self.make_run(status=Run.STATUS_SUCCEEDED)
        self.basic_choices()
        self.auth()
        created = self.create_run_api()
        response = self.client.get('/api/runs/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('count', response.data)
        self.assertIn('results', response.data)
        self.assertEqual(response.data['results'][0]['id'], created.data['id'])
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(old_run.id, ids)

    def test_v115_list_filters_by_status(self):
        self.make_run(status=Run.STATUS_SUCCEEDED)
        self.make_run(status=Run.STATUS_FAILED)
        self.auth(self.viewer)
        response = self.client.get('/api/runs/?status=succeeded')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['status'], 'succeeded')

    def test_v115_list_invalid_status_returns_400(self):
        self.auth()
        response = self.client.get('/api/runs/?status=weird')
        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.data['field_errors'])

    def test_v115_list_invalid_ordering_returns_400(self):
        self.auth()
        response = self.client.get('/api/runs/?ordering=secret')
        self.assertEqual(response.status_code, 400)
        self.assertIn('ordering', response.data['field_errors'])

    def test_v116_detail_returns_run_payload(self):
        run = self.make_run()
        self.auth(self.viewer)
        response = self.client.get(f'/api/runs/{run.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], run.id)
        self.assertIn('precheck_passed', response.data)

    def test_v116_detail_missing_returns_404(self):
        self.auth()
        response = self.client.get('/api/runs/999999/')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data['code'], 'NOT_FOUND')

    def test_create_again_after_cancel_uses_next_run_no(self):
        self.auth()
        self.basic_choices()
        first = self.create_run_api()
        self.cancel_api(first.data['id'])
        second = self.create_run_api()
        self.assertEqual(second.status_code, 201, second.data)
        self.assertRegex(second.data['run_no'], r'^RUN-\d{8}-002$')


class RunPrecheckApiTest(RunsTestBase):
    def test_v117_precheck_passed_sets_ready(self):
        self.auth()
        self.basic_choices()
        created = self.create_run_api()
        response = self.precheck_api(created.data['id'])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['passed'])
        self.assertEqual(response.data['summary']['error_count'], 0)
        run = Run.objects.get(pk=created.data['id'])
        self.assertEqual(run.status, Run.STATUS_READY)
        self.assertTrue(run.precheck_passed)
        self.assertTrue(run.precheck_report['passed'])

    def test_v117_precheck_viewer_forbidden(self):
        self.basic_choices()
        run = self.make_run()
        self.auth(self.viewer)
        response = self.precheck_api(run.id)
        self.assertEqual(response.status_code, 403)

    def test_v117_precheck_finished_run_returns_409(self):
        self.basic_choices()
        run = self.make_run(status=Run.STATUS_SUCCEEDED)
        self.auth()
        response = self.precheck_api(run.id)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_ALREADY_STARTED')

    def test_v118_precheck_student_score_invalid(self):
        self.make_student('S900', 800, 1, self.j1)
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertIn('STUDENT_SCORE_INVALID', codes)
        self.assertFalse(report['passed'])

    def test_v118_precheck_tie_break_invalid(self):
        self.make_student('S901', 500, 0, self.j1)
        self.make_student('S902', 530, 5, self.j1)
        self.make_student('S903', 530, 5, self.j2)  # 同分同序号
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertEqual(codes.count('STUDENT_TIE_BREAK_INVALID'), 2)
        self.assertFalse(report['passed'])

    def test_v119_precheck_qualification_missing_is_warning(self):
        self.make_choice(self.s1, 1, 1, self.plan_b1_a)  # 无资格
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        missing = [item for item in report['issues'] if item['code'] == 'QUALIFICATION_MISSING']
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]['severity'], 'warning')
        self.assertTrue(report['passed'])

    def test_v120_precheck_choice_batch_invalid(self):
        self.make_choice(self.s1, 3, 5, self.plan_b1_a)  # 批次/学校不匹配
        run = self.make_run()
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertIn('CHOICE_BATCH_INVALID', codes)
        self.assertFalse(report['passed'])

    def test_v121_precheck_choice_plan_inactive(self):
        Plan.objects.filter(pk=self.plan_b3_a.pk).update(status=Plan.STATUS_INACTIVE)
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertIn('CHOICE_PLAN_INVALID', codes)
        self.assertFalse(report['passed'])

    def test_v122_precheck_plan_quota_invalid(self):
        Plan.objects.create(
            data_version=self.version, year=2026, high_school=self.h3b, batch=3,
            category='unified', initial_quota=0,
        )
        Plan.objects.create(
            data_version=self.version, year=2026, high_school=self.h3a, batch=2,
            category='quota', junior_school=None, initial_quota=2,
        )
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertGreaterEqual(codes.count('PLAN_QUOTA_INVALID'), 2)
        self.assertFalse(report['passed'])

    def test_v123_precheck_panel_quota_not_owned(self):
        self.make_choice(self.s3, 2, 1, self.plan_b2_j1)  # s3 属 J2，计划属 J1
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertIn('PANEL_QUOTA_NOT_OWNED', codes)
        self.assertFalse(report['passed'])

    def test_v124_precheck_student_no_choice_is_warning(self):
        self.basic_choices()
        run = self.make_run()
        report = build_precheck(run)
        warnings = [item for item in report['issues'] if item['code'] == 'STUDENT_NO_CHOICE']
        self.assertEqual(len(warnings), 4)  # s3/s4/s5/s6
        self.assertTrue(report['passed'])

    def test_v125_precheck_tier_lines_missing(self):
        self.basic_choices()
        run = self.make_run(rules={})
        report = build_precheck(run)
        codes = [item['code'] for item in report['issues']]
        self.assertIn('TIER_LINE_INVALID', codes)
        self.assertFalse(report['passed'])

    def test_v125_precheck_tier_line_snapshot_error(self):
        self.basic_choices()
        run = self.make_run(
            rules={'error': 'TIER_LINE_INVALID', 'error_message': '前 10% 不足，无法生成梯度'}
        )
        report = build_precheck(run)
        issues = [item for item in report['issues'] if item['code'] == 'TIER_LINE_INVALID']
        self.assertEqual(len(issues), 1)
        self.assertIn('前 10%', issues[0]['message'])

    def test_v126_duplicate_student_no_blocked_by_constraint(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Student.objects.create(
                    data_version=self.version,
                    student_no='S001',
                    name='重复',
                    junior_school=self.j1,
                    total_score=Decimal('500'),
                    tie_break_no=9,
                )

    def test_v126_duplicate_choice_order_blocked_by_constraint(self):
        self.make_choice(self.s1, 3, 1, self.plan_b3_a)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Choice.objects.create(
                    data_version=self.version,
                    student=self.s1,
                    batch=3,
                    order_no=1,
                    high_school=self.plan_b3_b.high_school,
                    plan=self.plan_b3_b,
                )


class RunExecutionApiTest(RunsTestBase):
    def _ready_run(self):
        self.auth()
        self.basic_choices()
        created = self.create_run_api()
        self.precheck_api(created.data['id'])
        return Run.objects.get(pk=created.data['id'])

    def test_v127_execute_without_precheck_returns_409(self):
        self.auth()
        self.basic_choices()
        created = self.create_run_api()
        response = self.execute_api(created.data['id'], 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'PRECHECK_REQUIRED')

    def test_v128_execute_out_of_order_returns_409(self):
        run = self._ready_run()
        response = self.execute_api(run.id, 2)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'BATCH_OUT_OF_ORDER')

    def test_v129_execute_completed_batch_returns_409(self):
        run = self._ready_run()
        RunBatch.objects.filter(run=run, batch=1).update(status=RunBatch.STATUS_COMPLETED)
        response = self.execute_api(run.id, 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'BATCH_ALREADY_COMPLETED')

    def test_v130_execute_returns_202_and_queues(self):
        run = self._ready_run()
        response = self.execute_api(run.id, 1)
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data['status'], 'queued')
        self.assertEqual(response.data['batches'], [1])
        run.refresh_from_db()
        self.assertEqual(run.status, Run.STATUS_QUEUED)

    def test_v130_execute_all_returns_four_targets(self):
        run = self._ready_run()
        response = self.execute_api(run.id, 'all')
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data['batches'], [1, 2, 3, 4])

    def test_v131_execute_when_running_returns_409(self):
        run = self._ready_run()
        Run.objects.filter(pk=run.pk).update(status=Run.STATUS_RUNNING)
        response = self.execute_api(run.id, 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_IN_PROGRESS')

    def test_v131_execute_finished_returns_409(self):
        run = self._ready_run()
        Run.objects.filter(pk=run.pk).update(status=Run.STATUS_SUCCEEDED)
        response = self.execute_api(run.id, 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_FINISHED')

    def test_v132_execute_invalid_batch_returns_400(self):
        run = self._ready_run()
        response = self.execute_api(run.id, 5)
        self.assertEqual(response.status_code, 400)
        self.assertIn('batch', response.data['field_errors'])

    def test_v133_execute_reraises_precheck_failure(self):
        run = self._ready_run()
        Plan.objects.filter(pk=self.plan_b3_a.pk).update(initial_quota=0)
        response = self.execute_api(run.id, 1)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'PRECHECK_REQUIRED')
        run.refresh_from_db()
        self.assertFalse(run.precheck_passed)
        self.assertEqual(run.status, Run.STATUS_DRAFT)

    def test_v134_cancel_draft_returns_202_cancelled(self):
        self.basic_choices()
        run = self.make_run()
        self.auth()
        response = self.cancel_api(run.id)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data['status'], 'cancelled')
        run.refresh_from_db()
        self.assertEqual(run.status, Run.STATUS_CANCELLED)
        self.assertIsNotNone(run.finished_at)

    def test_v134_cancel_running_only_sets_flag(self):
        self.basic_choices()
        run = self.make_run(status=Run.STATUS_RUNNING)
        self.auth()
        response = self.cancel_api(run.id)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data['status'], 'running')
        run.refresh_from_db()
        self.assertEqual(run.status, Run.STATUS_RUNNING)
        self.assertTrue(run.cancel_requested)

    def test_v134_cancel_finished_returns_409(self):
        self.basic_choices()
        run = self.make_run(status=Run.STATUS_SUCCEEDED)
        self.auth()
        response = self.cancel_api(run.id)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_FINISHED')

    def test_v135_progress_payload_shape(self):
        self.basic_choices()
        run = self.make_run(status=Run.STATUS_RUNNING)
        Run.objects.filter(pk=run.pk).update(
            current_batch=2,
            current_tier=Decimal('550'),
            current_choice_order=2,
            processed_students=5,
            admitted_count=3,
        )
        RunBatch.objects.filter(run=run, batch=1).update(
            status=RunBatch.STATUS_COMPLETED, admitted_count=2
        )
        RunBatch.objects.filter(run=run, batch=2).update(status=RunBatch.STATUS_RUNNING)
        self.auth(self.viewer)
        response = self.client.get(f'/api/runs/{run.id}/progress/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'running')
        self.assertEqual(response.data['current_batch'], 2)
        self.assertEqual(response.data['current_batch_status'], 'running')
        self.assertEqual(response.data['current_tier'], 550.0)
        self.assertEqual(response.data['current_choice_order'], 2)
        self.assertEqual(response.data['processed_students'], 5)
        self.assertEqual(response.data['admitted_count'], 3)
        self.assertEqual(response.data['total_students'], 6)
        self.assertEqual(len(response.data['batches']), 4)
        self.assertEqual(response.data['batches'][0]['status'], 'completed')
        self.assertEqual(response.data['batches'][0]['admitted_count'], 2)
        self.assertEqual(response.data['batches'][3]['status'], 'pending')

    def test_engine_cancel_check_discards_batch(self):
        self.make_choice(self.s1, 3, 1, self.plan_b3_a)
        run = self.make_run()
        initialize_balances(run)
        engine = BatchEngine(run, cancel_check=lambda: True)
        self.assertFalse(engine.run_batch(3))
        self.assertEqual(AdmissionResult.objects.filter(run=run).count(), 0)
        self.assertEqual(ChoiceOutcome.objects.filter(run=run).count(), 0)


class AdmissionAlgorithmTest(RunsTestBase):
    def test_v136_batch1_admits_by_exam_rank(self):
        self.make_qualification(self.s1, self.h3a, 2)
        self.make_qualification(self.s2, self.h3a, 1)
        self.make_choice(self.s1, 1, 1, self.plan_b1_a)
        self.make_choice(self.s2, 1, 1, self.plan_b1_a)
        run = self.make_run()
        execute_batches(run.id, [1])

        admitted = AdmissionResult.objects.filter(run=run, batch=1)
        self.assertEqual([row.student_id for row in admitted], [self.s2.id])
        s1_outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s1)
        self.assertEqual(s1_outcome.status, ChoiceOutcome.STATUS_NOT_ADMITTED)
        self.assertEqual(s1_outcome.reason_code, 'PLAN_FULL')

    def test_v136_batch1_transfers_remaining_to_batch3(self):
        self.make_qualification(self.s2, self.h3a, 1)
        self.make_choice(self.s2, 1, 1, self.plan_b1_a)
        run = self.make_run()
        execute_batches(run.id, [1])

        transfer = TransferRecord.objects.get(run=run, from_batch=1)
        self.assertEqual(transfer.high_school_id, self.h3b.id)
        self.assertEqual(transfer.amount, 1)
        self.assertEqual(transfer.to_batch, 3)
        balance = PlanBalance.objects.get(run=run, plan=self.plan_b3_b)
        self.assertEqual(balance.transferred_in, 1)

    def test_v137_batch2_requires_quota_ownership(self):
        self.make_choice(self.s3, 2, 1, self.plan_b2_j1)  # s3 属 J2
        run = self.make_run()
        execute_batches(run.id, [2])

        outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s3)
        self.assertEqual(outcome.reason_code, 'QUOTA_NOT_OWNED')
        self.assertFalse(AdmissionResult.objects.filter(run=run, student=self.s3).exists())

    def test_v137_batch2_admits_by_score_up_to_quota(self):
        self.make_choice(self.s1, 2, 1, self.plan_b2_j1)
        self.make_choice(self.s2, 2, 1, self.plan_b2_j1)
        self.make_choice(self.s5, 2, 1, self.plan_b2_j1)
        run = self.make_run()
        execute_batches(run.id, [2])

        admitted = set(
            AdmissionResult.objects.filter(run=run, batch=2).values_list('student_id', flat=True)
        )
        self.assertEqual(admitted, {self.s1.id, self.s2.id})
        s5_outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s5)
        self.assertEqual(s5_outcome.reason_code, 'PLAN_FULL')

    def test_v138_batch3_tier_priority_beats_score(self):
        Plan.objects.filter(pk=self.plan_b3_a.pk).update(initial_quota=1)
        self.make_choice(self.s3, 3, 1, self.plan_b3_a)  # 580，第二梯度
        self.make_choice(self.s1, 3, 2, self.plan_b3_a)  # 620，第一梯度
        run = self.make_run()
        execute_batches(run.id, [3])

        admitted = AdmissionResult.objects.filter(run=run, batch=3)
        self.assertEqual([row.student_id for row in admitted], [self.s1.id])
        s3_outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s3)
        self.assertEqual(s3_outcome.reason_code, 'PLAN_FULL')

    def test_v138_batch3_choice_order_priority_beats_score(self):
        Plan.objects.filter(pk=self.plan_b3_a.pk).update(initial_quota=1)
        self.make_choice(self.s2, 3, 1, self.plan_b3_a)  # 610，志愿 1
        self.make_choice(self.s1, 3, 2, self.plan_b3_a)  # 620，志愿 2
        run = self.make_run()
        execute_batches(run.id, [3])

        admitted = AdmissionResult.objects.filter(run=run, batch=3)
        self.assertEqual([row.student_id for row in admitted], [self.s2.id])
        s1_outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s1)
        self.assertEqual(s1_outcome.reason_code, 'PLAN_FULL')

    def test_v139_same_tier_tie_break_ascending(self):
        Plan.objects.filter(pk=self.plan_b3_a.pk).update(initial_quota=1)
        self.make_choice(self.s4, 3, 1, self.plan_b3_a)  # 560，同分序号 2
        self.make_choice(self.s5, 3, 1, self.plan_b3_a)  # 560，同分序号 1
        run = self.make_run()
        execute_batches(run.id, [3])

        admitted = AdmissionResult.objects.filter(run=run, batch=3)
        self.assertEqual([row.student_id for row in admitted], [self.s5.id])
        s4_outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s4)
        self.assertEqual(s4_outcome.reason_code, 'PLAN_FULL')

    def test_v140_below_city_control_line_rejected(self):
        low = self.make_student('S910', 390, 4, self.j1)
        self.make_choice(low, 3, 1, self.plan_b3_a)
        run = self.make_run()
        execute_batches(run.id, [3])

        outcome = ChoiceOutcome.objects.get(run=run, choice__student=low)
        self.assertEqual(outcome.reason_code, 'BELOW_CITY_CONTROL_LINE')

    def test_v140_below_plan_control_line_rejected(self):
        Plan.objects.filter(pk=self.plan_b3_b.pk).update(control_line=Decimal('650'))
        self.make_choice(self.s1, 3, 1, self.plan_b3_b)
        run = self.make_run()
        execute_batches(run.id, [3])

        outcome = ChoiceOutcome.objects.get(run=run, choice__student=self.s1)
        self.assertEqual(outcome.reason_code, 'BELOW_PLAN_CONTROL_LINE')

    def test_v141_student_admitted_only_once_across_batches(self):
        self.make_qualification(self.s1, self.h3a, 1)
        self.make_choice(self.s1, 1, 1, self.plan_b1_a)
        self.make_choice(self.s1, 3, 1, self.plan_b3_a)
        run = self.make_run()
        execute_batches(run.id, [1, 3])

        rows = AdmissionResult.objects.filter(run=run, student=self.s1)
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.first().batch, 1)
        batch3_outcome = ChoiceOutcome.objects.get(
            run=run, choice__student=self.s1, choice__batch=3
        )
        self.assertEqual(batch3_outcome.status, ChoiceOutcome.STATUS_NOT_REACHED)
        self.assertEqual(batch3_outcome.reason_code, 'ADMITTED_IN_PREVIOUS_BATCH')

    def test_v142_full_run_succeeds_with_expected_counts(self):
        self.build_full_scenario()
        run = self.make_run()
        self.execute_full(run)

        self.assertEqual(run.status, Run.STATUS_SUCCEEDED)
        # s2 第一批录取；s1 第一批未录，第二批被名额计划录取；其余 s3–s8 各录一次
        self.assertEqual(AdmissionResult.objects.filter(run=run).count(), 8)
        self.assertEqual(run.admitted_count, 8)
        self.assertEqual(run.processed_students, run.total_students)
        self.assertEqual(
            RunBatch.objects.filter(run=run, status=RunBatch.STATUS_COMPLETED).count(), 4
        )

    def test_v143_batch4_receives_no_transfer(self):
        self.build_full_scenario()
        run = self.make_run()
        self.execute_full(run)

        self.assertFalse(TransferRecord.objects.filter(run=run, to_batch=4).exists())
        balance = PlanBalance.objects.get(run=run, plan=self.plan_b4_a)
        self.assertEqual(balance.transferred_in, 0)
        self.assertEqual(balance.admitted_count, 2)
        self.assertEqual(balance.remaining_quota, 0)

    def test_v144_balance_equation_holds_after_full_run(self):
        self.build_full_scenario()
        run = self.make_run()
        self.execute_full(run)

        for balance in PlanBalance.objects.filter(run=run):
            left = balance.initial_quota + balance.transferred_in - balance.transferred_out
            right = balance.admitted_count + balance.remaining_quota
            self.assertEqual(left, right, f'余额等式失败：{balance}')

    def test_v145_full_run_is_reproducible(self):
        self.build_full_scenario()
        first = self.make_run()
        self.execute_full(first)
        second = self.make_run()
        self.execute_full(second)

        def snapshot(run):
            return list(
                AdmissionResult.objects.filter(run=run)
                .order_by('student__student_no')
                .values_list('student__student_no', 'batch', 'high_school__code', 'choice_order')
            )

        self.assertEqual(snapshot(first), snapshot(second))

    def test_v145_full_run_events_and_outcomes_complete(self):
        self.build_full_scenario()
        run = self.make_run()
        self.execute_full(run)

        self.assertEqual(
            EventLog.objects.filter(run=run, event_type=EventLog.EVENT_BATCH_START).count(), 4
        )
        self.assertEqual(
            EventLog.objects.filter(run=run, event_type=EventLog.EVENT_BATCH_END).count(), 4
        )
        self.assertEqual(
            EventLog.objects.filter(run=run, event_type=EventLog.EVENT_TRANSFER).count(), 2
        )
        choice_total = Choice.objects.filter(data_version=self.version).count()
        self.assertEqual(ChoiceOutcome.objects.filter(run=run).count(), choice_total)


class RunReportingApiTest(RunsTestBase):
    def _executed_run(self):
        self.build_full_scenario()
        run = self.make_run()
        return self.execute_full(run)

    def test_v138_balances_requires_batch(self):
        run = self.make_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/balances/')
        self.assertEqual(response.status_code, 400)
        self.assertIn('batch', response.data['field_errors'])

    def test_v138_balances_batch3_aggregated_by_high_school(self):
        run = self._executed_run()
        self.auth(self.viewer)
        response = self.client.get(f'/api/runs/{run.id}/balances/?batch=3')
        self.assertEqual(response.status_code, 200)
        items = {item['high_school_name']: item for item in response.data['results']}
        a = items['第三批高中A']
        self.assertEqual(a['initial_quota'], 2)
        self.assertEqual(a['transferred_in'], 1)
        self.assertEqual(a['admitted_count'], 2)
        self.assertEqual(a['remaining_quota'], 1)
        b = items['第三批高中B']
        self.assertEqual(b['transferred_in'], 1)
        self.assertEqual(b['remaining_quota'], 3)

    def test_v138_balances_batch2_lists_junior_rows(self):
        run = self._executed_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/balances/?batch=2')
        self.assertEqual(response.status_code, 200)
        items = {item['junior_school_name']: item for item in response.data['results']}
        self.assertEqual(set(items), {'初中一', '初中二'})
        self.assertEqual(items['初中一']['transferred_out'], 1)
        self.assertEqual(items['初中二']['admitted_count'], 2)

    def test_v138_balances_only_remaining_filter(self):
        run = self._executed_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/balances/?batch=1&only_remaining=1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 0)

    def test_v139_transfers_list_and_filters(self):
        run = self._executed_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/transfers/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)

        from_batch1 = self.client.get(f'/api/runs/{run.id}/transfers/?from_batch=1')
        self.assertEqual(from_batch1.data['count'], 1)
        self.assertEqual(from_batch1.data['results'][0]['high_school_name'], '第三批高中B')

        to_batch3 = self.client.get(f'/api/runs/{run.id}/transfers/?to_batch=3')
        self.assertEqual(to_batch3.data['count'], 2)

    def test_v140_events_default_page_size_50(self):
        run = self._executed_run()
        EventLog.objects.bulk_create(
            [
                EventLog(
                    run=run,
                    batch=4,
                    event_type=EventLog.EVENT_SKIP,
                    result='skip',
                    message=f'补充事件 {index}',
                )
                for index in range(60)
            ]
        )
        total = EventLog.objects.filter(run=run).count()
        self.assertGreater(total, 50)
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/events/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], total)
        self.assertEqual(len(response.data['results']), 50)
        first = response.data['results'][0]
        self.assertIn('event_type', first)
        self.assertIn('message', first)

    def test_v140_events_filter_by_type(self):
        run = self._executed_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/events/?event_type=transfer')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)

    def test_viewer_events_are_masked(self):
        run = self._executed_run()
        self.auth(self.viewer)
        response = self.client.get(f'/api/runs/{run.id}/events/?event_type=admit')
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data['results'][0]
        self.assertIn('****', row['student_no'])
        self.assertNotIn('S001', row['message'])
        # admin 仍然看到完整考生编号
        self.auth(self.operator)
        admin_response = self.client.get(f'/api/runs/{run.id}/events/?event_type=admit')
        self.assertEqual(admin_response.status_code, 200)
        self.assertIn('S00', admin_response.data['results'][0]['student_no'])

    def test_v140_events_invalid_type_returns_400(self):
        run = self.make_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/events/?event_type=weird')
        self.assertEqual(response.status_code, 400)
        self.assertIn('event_type', response.data['field_errors'])

    def test_v141_reconciliation_all_checks_pass(self):
        run = self._executed_run()
        self.auth()
        response = self.client.get(f'/api/runs/{run.id}/reconciliation/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['passed'])
        codes = {check['code'] for check in response.data['checks']}
        self.assertEqual(
            codes,
            {
                'STUDENT_ADMITTED_ONCE',
                'PLAN_NOT_OVER_ADMITTED',
                'BALANCE_EQUATION',
                'TRANSFER_ONCE',
                'STATS_MATCH_DETAILS',
            },
        )
        for check in response.data['checks']:
            self.assertTrue(check['passed'], check['code'])
            self.assertEqual(check['message'], '通过')

    def test_v141_reconciliation_detects_balance_tampering(self):
        run = self._executed_run()
        balance = PlanBalance.objects.filter(run=run).first()
        PlanBalance.objects.filter(pk=balance.pk).update(admitted_count=balance.admitted_count + 1)
        report = build_reconciliation(run)
        failed = {check['code'] for check in report['checks'] if not check['passed']}
        self.assertIn('BALANCE_EQUATION', failed)
        self.assertFalse(report['passed'])


class RunDeletionApiTest(RunsTestBase):
    """遗漏点 7：仅超级管理员可删除终态运行，并留下 RunDeletionLog 操作记录。"""

    def test_admin_deletes_finished_run_and_writes_log(self):
        run = self.make_run(status=Run.STATUS_SUCCEEDED)
        run_id = run.id
        self.auth()
        response = self.client.delete(
            f'/api/runs/{run_id}/', {'reason': '清理测试运行'}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['deleted'])
        self.assertFalse(Run.objects.filter(pk=run_id).exists())
        log = RunDeletionLog.objects.get(run_id=run_id)
        self.assertEqual(log.run_no, run.run_no)
        self.assertEqual(log.reason, '清理测试运行')
        self.assertEqual(log.deleted_by_id, self.operator.id)
        self.assertEqual(log.status, Run.STATUS_SUCCEEDED)

    def test_delete_running_run_rejected(self):
        run = self.make_run(status=Run.STATUS_RUNNING)
        self.auth()
        response = self.client.delete(f'/api/runs/{run.id}/', {'reason': '尝试删除'}, format='json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'RUN_NOT_DELETABLE')
        self.assertTrue(Run.objects.filter(pk=run.id).exists())
        self.assertFalse(RunDeletionLog.objects.filter(run_id=run.id).exists())

    def test_viewer_cannot_delete_run(self):
        run = self.make_run(status=Run.STATUS_SUCCEEDED)
        self.auth(self.viewer)
        response = self.client.delete(f'/api/runs/{run.id}/', {'reason': '只读'}, format='json')
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Run.objects.filter(pk=run.id).exists())

    def test_deletion_logs_admin_only(self):
        run = self.make_run(status=Run.STATUS_FAILED)
        self.auth(self.operator)
        self.client.delete(f'/api/runs/{run.id}/', {'reason': '失败清理'}, format='json')
        response = self.client.get('/api/runs/deletion-logs/')
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data['count'], 1)
        row = response.data['results'][0]
        self.assertEqual(row['run_no'], run.run_no)
        self.assertEqual(row['deleted_by'], self.operator.username)
        self.auth(self.viewer)
        denied = self.client.get('/api/runs/deletion-logs/')
        self.assertEqual(denied.status_code, 403)
