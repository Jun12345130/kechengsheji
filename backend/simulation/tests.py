"""阶段四接口测试（覆盖 V85–V103 的核心行为）。"""

import uuid
from decimal import Decimal

from django.contrib.auth.models import Group, User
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

from .models import DataGeneration, RuleConfig

TEST_PASSWORD = 'Course@2026test'


def new_key():
    return uuid.uuid4().hex


def generation_body(version, seed=20261208, juniors=3, highs=3, students=30, batch3=2, batch4=1, quota=4):
    return {
        'data_version_id': version.id,
        'seed': seed,
        'scale': {'junior_schools': juniors, 'high_schools': highs, 'students': students},
        'options': {
            'batch3_school_count': batch3,
            'batch4_school_count': batch4,
            'quota_per_junior': quota,
        },
    }


def snapshot(version):
    """用于比对两次生成结果的完整数据快照。"""
    return {
        'students': list(
            Student.objects.filter(data_version=version)
            .order_by('student_no')
            .values_list('student_no', 'name', 'total_score', 'tie_break_no', 'junior_school__code')
        ),
        'plans': list(
            Plan.objects.filter(data_version=version)
            .order_by('id')
            .values_list('high_school__code', 'batch', 'category', 'junior_school__code', 'initial_quota')
        ),
        'qualifications': list(
            Qualification.objects.filter(data_version=version)
            .order_by('high_school__code', 'exam_rank')
            .values_list('student__student_no', 'high_school__code', 'exam_rank')
        ),
        'choices': list(
            Choice.objects.filter(data_version=version)
            .order_by('student__student_no', 'batch', 'order_no')
            .values_list('student__student_no', 'batch', 'order_no', 'high_school__code', 'plan__batch')
        ),
    }


class SimulationApiTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('sim-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('sim-viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)

        cls.version = DataVersion.objects.create(version_no='v20261208-01', year=2026)
        cls.locked_version = DataVersion.objects.create(
            version_no='v20261208-02', year=2026, status=DataVersion.STATUS_LOCKED
        )
        cls.empty_version = DataVersion.objects.create(version_no='v20261208-03', year=2026)

    def auth(self, user=None):
        self.client.force_authenticate(user or self.operator)

    def create_scored_students(self, version, scores):
        junior = JuniorSchool.objects.create(
            data_version=version, code='J001', name='测试初中'
        )
        students = []
        for index, score in enumerate(scores, start=1):
            students.append(
                Student.objects.create(
                    data_version=version,
                    student_no=f'S{index:03d}',
                    name=f'考生{index:03d}',
                    junior_school=junior,
                    total_score=Decimal(str(score)),
                    tie_break_no=index,
                )
            )
        return junior, students


class DataGenerationApiTest(SimulationApiTestBase):
    def test_v85_anonymous_create_returns_401(self):
        response = self.client.post(
            '/api/data-generations/', generation_body(self.version), format='json'
        )
        self.assertEqual(response.status_code, 401)

    def test_v91_viewer_create_returns_403(self):
        self.auth(self.viewer)
        response = self.client.post(
            '/api/data-generations/',
            generation_body(self.version),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'PERMISSION_DENIED')

    def test_v92_missing_idempotency_key_returns_400(self):
        self.auth()
        response = self.client.post(
            '/api/data-generations/', generation_body(self.version), format='json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('Idempotency-Key', response.data['field_errors'])

    def test_v86_generate_returns_201_and_counts_match_rows(self):
        self.auth()
        response = self.client.post(
            '/api/data-generations/',
            generation_body(self.version),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['status'], 'succeeded')
        counts = response.data['counts']
        self.assertEqual(counts['junior_schools'], JuniorSchool.objects.filter(data_version=self.version).count())
        self.assertEqual(counts['high_schools'], HighSchool.objects.filter(data_version=self.version).count())
        self.assertEqual(counts['students'], Student.objects.filter(data_version=self.version).count())
        self.assertEqual(counts['plans'], Plan.objects.filter(data_version=self.version).count())
        self.assertEqual(
            counts['qualifications'], Qualification.objects.filter(data_version=self.version).count()
        )
        self.assertEqual(counts['choices'], Choice.objects.filter(data_version=self.version).count())
        self.assertEqual(counts['students'], 30)

    def test_generation_plan_ratios_follow_task_book(self):
        self.auth()
        self.client.post(
            '/api/data-generations/',
            generation_body(self.version, juniors=3, highs=2, students=20, batch3=2, batch4=0, quota=4),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        school = HighSchool.objects.filter(data_version=self.version, school_type='batch3').first()
        self_recruit = Plan.objects.get(data_version=self.version, high_school=school, batch=1)
        self.assertEqual(self_recruit.initial_quota, 2)  # int(24 * 10%)
        self.assertEqual(
            Plan.objects.filter(data_version=self.version, high_school=school, batch=2).count(), 3
        )
        unified = Plan.objects.get(data_version=self.version, high_school=school, batch=3)
        self.assertEqual(unified.initial_quota, 10)  # 24 - 2 - 12
        self.assertFalse(HighSchool.objects.filter(data_version=self.version, school_type='batch4').exists())

    def test_generation_choices_respect_batch_limits(self):
        self.auth()
        self.client.post(
            '/api/data-generations/',
            generation_body(self.version, juniors=2, highs=3, students=15, batch3=2, batch4=1, quota=3),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        for student in Student.objects.filter(data_version=self.version):
            self.assertLessEqual(Choice.objects.filter(student=student, batch=1).count(), 1)
            self.assertLessEqual(Choice.objects.filter(student=student, batch=2).count(), 3)
            self.assertLessEqual(Choice.objects.filter(student=student, batch=3).count(), 6)
            self.assertLessEqual(Choice.objects.filter(student=student, batch=4).count(), 6)
            for choice in Choice.objects.filter(student=student):
                self.assertEqual(choice.plan.batch, choice.batch)

    def test_generation_qualifications_have_unique_exam_rank(self):
        self.auth()
        self.client.post(
            '/api/data-generations/',
            generation_body(self.version, students=20, batch3=2, batch4=1),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        for school in HighSchool.objects.filter(data_version=self.version, school_type='batch3'):
            ranks = list(
                Qualification.objects.filter(high_school=school).values_list('exam_rank', flat=True)
            )
            self.assertEqual(len(ranks), len(set(ranks)))

    def test_v87_same_seed_same_data(self):
        self.auth()
        body = generation_body(self.version)
        self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )
        first = snapshot(self.version)
        self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )
        second = snapshot(self.version)
        self.assertEqual(first, second)

    def test_v88_different_seed_different_data(self):
        self.auth()
        self.client.post(
            '/api/data-generations/',
            generation_body(self.version, seed=1),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        first = snapshot(self.version)['students']
        self.client.post(
            '/api/data-generations/',
            generation_body(self.version, seed=2),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        second = snapshot(self.version)['students']
        self.assertNotEqual(first, second)

    def test_v89_generation_clears_existing_data(self):
        self.auth()
        self.create_scored_students(self.version, [600, 610])
        Student.objects.filter(data_version=self.version).exclude(student_no='S001').delete()
        self.client.post(
            '/api/data-generations/',
            generation_body(self.version, students=5),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(Student.objects.filter(data_version=self.version).count(), 5)
        self.assertFalse(Student.objects.filter(data_version=self.version, student_no='S001').exists())

    def test_v90_locked_version_returns_409(self):
        self.auth()
        response = self.client.post(
            '/api/data-generations/',
            generation_body(self.locked_version),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'DATA_VERSION_LOCKED')

    def test_create_for_unknown_version_returns_400(self):
        self.auth()
        body = generation_body(self.version)
        body['data_version_id'] = 999999
        response = self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('data_version_id', response.data['field_errors'])

    def test_invalid_scale_returns_400(self):
        self.auth()
        body = generation_body(self.version, students=0)
        response = self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('scale.students', response.data['field_errors'])

    def test_school_type_count_mismatch_returns_400(self):
        self.auth()
        body = generation_body(self.version, highs=3, batch3=2, batch4=0)
        response = self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('options', response.data['field_errors'])

    def test_v93_detail_returns_counts(self):
        self.auth()
        created = self.client.post(
            '/api/data-generations/',
            generation_body(self.version),
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        response = self.client.get(f"/api/data-generations/{created.data['id']}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['seed'], 20261208)
        self.assertEqual(response.data['counts'], created.data['counts'])

    def test_v93_detail_not_found(self):
        self.auth()
        response = self.client.get('/api/data-generations/999999/')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data['code'], 'NOT_FOUND')

    def test_idempotent_create_replays_without_duplicate_generation(self):
        self.auth()
        key = new_key()
        body = generation_body(self.version)
        first = self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=key
        )
        second = self.client.post(
            '/api/data-generations/', body, format='json', HTTP_IDEMPOTENCY_KEY=key
        )
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.data['id'], second.data['id'])
        self.assertEqual(DataGeneration.objects.count(), 1)


class RuleConfigApiTest(SimulationApiTestBase):
    def setUp(self):
        self.auth()

    def test_v94_unsaved_defaults(self):
        response = self.client.get(f'/api/rule-configs/current/?data_version_id={self.empty_version.id}')
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['id'])
        self.assertEqual(response.data['city_control_line'], 492)
        self.assertEqual(response.data['g1_mode'], 'top10_percent')
        self.assertEqual(response.data['tier_gap'], 40)
        self.assertEqual(response.data['student_count'], 0)
        self.assertIsNone(response.data['first_tier_line'])
        self.assertEqual(response.data['tier_lines'], [])

    def test_v94_top10_computed_from_students(self):
        version = DataVersion.objects.create(version_no='v20261208-10', year=2026)
        self.create_scored_students(version, [700, 700, 700] + [690 - i for i in range(12)])
        response = self.client.get(f'/api/rule-configs/current/?data_version_id={version.id}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['student_count'], 15)
        self.assertEqual(response.data['g1_rank'], 2)
        self.assertEqual(response.data['first_tier_line'], 700)

    def test_v95_put_top10_backfills_first_tier_line(self):
        version = DataVersion.objects.create(version_no='v20261208-11', year=2026)
        self.create_scored_students(version, [700, 700, 700] + [690 - i for i in range(12)])
        response = self.client.put(
            f'/api/rule-configs/current/',
            {
                'data_version_id': version.id,
                'city_control_line': 492,
                'g1_mode': 'top10_percent',
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['first_tier_line'], 700)
        self.assertEqual(response.data['g1_rank'], 2)
        self.assertEqual(response.data['tier_lines'], [700, 660, 620, 580, 540, 500, 492])
        self.assertTrue(RuleConfig.objects.filter(data_version=version).exists())

    def test_v96_tie_scores_enter_first_tier_together(self):
        version = DataVersion.objects.create(version_no='v20261208-12', year=2026)
        self.create_scored_students(version, [700, 700, 700, 699, 698])
        response = self.client.get(f'/api/rule-configs/current/?data_version_id={version.id}')
        self.assertEqual(response.data['g1_rank'], 1)
        self.assertEqual(response.data['first_tier_line'], 700)

    def test_v97_manual_without_first_tier_line(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {'data_version_id': self.empty_version.id, 'g1_mode': 'manual', 'city_control_line': 492, 'tier_gap': 40},
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'TIER_LINE_INVALID')
        self.assertIn('first_tier_line', response.data['field_errors'])

    def test_manual_below_control_line(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 480,
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'TIER_LINE_INVALID')

    def test_manual_success_builds_tiers(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 700,
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['tier_lines'], [700, 660, 620, 580, 540, 500, 492])

    def test_v98_tier_gap_not_positive(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 700,
                'tier_gap': 0,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'TIER_LINE_INVALID')
        self.assertIn('tier_gap', response.data['field_errors'])

    def test_v98_city_control_line_negative(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': -1,
                'first_tier_line': 700,
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'TIER_LINE_INVALID')

    def test_v98_no_students_returns_g1_no_students(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'top10_percent',
                'city_control_line': 492,
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'G1_NO_STUDENTS')

    def test_v99_locked_version_put_returns_409(self):
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.locked_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 700,
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'DATA_VERSION_LOCKED')

    def test_v100_viewer_put_returns_403(self):
        self.auth(self.viewer)
        response = self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 700,
                'tier_gap': 40,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'PERMISSION_DENIED')

    def test_v101_preview_top10(self):
        version = DataVersion.objects.create(version_no='v20261208-13', year=2026)
        self.create_scored_students(version, [700, 700, 700] + [690 - i for i in range(12)])
        response = self.client.post(
            '/api/rule-configs/preview-tiers/',
            {
                'data_version_id': version.id,
                'g1_mode': 'top10_percent',
                'city_control_line': 492,
                'tier_gap': 40,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        lines = response.data['tier_lines']
        self.assertEqual(lines, [700, 660, 620, 580, 540, 500, 492])
        self.assertEqual(lines[-1], 492)
        for left, right in zip(lines, lines[1:]):
            self.assertGreater(left, right)

    def test_v102_preview_manual_without_version(self):
        response = self.client.post(
            '/api/rule-configs/preview-tiers/',
            {
                'g1_mode': 'manual',
                'city_control_line': 500,
                'first_tier_line': 620,
                'tier_gap': 50,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['tier_lines'], [620, 570, 520, 500])
        self.assertIsNone(response.data['g1_rank'])

    def test_v102_preview_manual_ignores_saved_config(self):
        RuleConfig.objects.create(
            data_version=self.empty_version,
            city_control_line=492,
            g1_mode='manual',
            first_tier_line=700,
            tier_gap=40,
            student_count=0,
        )
        response = self.client.post(
            '/api/rule-configs/preview-tiers/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 600,
                'tier_gap': 40,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['first_tier_line'], 600)
        self.assertEqual(response.data['tier_lines'], [600, 560, 520, 492])

    def test_v103_preview_does_not_persist(self):
        self.client.post(
            '/api/rule-configs/preview-tiers/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 600,
                'tier_gap': 40,
            },
            format='json',
        )
        self.assertEqual(RuleConfig.objects.filter(data_version=self.empty_version).count(), 0)
        response = self.client.get(f'/api/rule-configs/current/?data_version_id={self.empty_version.id}')
        self.assertIsNone(response.data['id'])

    def test_viewer_can_read_rule_config(self):
        self.auth(self.viewer)
        response = self.client.get(f'/api/rule-configs/current/?data_version_id={self.version.id}')
        self.assertEqual(response.status_code, 200)

    def test_rule_config_get_after_save_returns_saved_id(self):
        self.client.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.empty_version.id,
                'g1_mode': 'manual',
                'city_control_line': 492,
                'first_tier_line': 650,
                'tier_gap': 30,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        response = self.client.get(f'/api/rule-configs/current/?data_version_id={self.empty_version.id}')
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.data['id'])
        self.assertEqual(response.data['first_tier_line'], 650)
        self.assertEqual(response.data['tier_gap'], 30)