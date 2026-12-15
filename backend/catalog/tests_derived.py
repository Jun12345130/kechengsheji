"""派生版本（复制版本）血缘记录与写白名单测试。

对应任务书 四·2·必做功能（5）：为同一份数据建立“调整前 / 调整后”两个版本。
派生版本只允许改志愿与规则参数，其余基础数据一律只读。
"""

import uuid

from django.contrib.auth.models import Group, User
from rest_framework.test import APITestCase

from simulation.models import RuleConfig

from .models import (
    Choice,
    DataVersion,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
)

TEST_PASSWORD = 'Course@2026test'


def new_key():
    return uuid.uuid4().hex


class DerivedTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('derived-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('derived-viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)

        cls.root = DataVersion.objects.create(
            version_no='v-derive-root', year=2026, status=DataVersion.STATUS_LOCKED
        )
        cls.junior = JuniorSchool.objects.create(
            data_version=cls.root, code='DJ01', name='派生初中'
        )
        cls.high = HighSchool.objects.create(
            data_version=cls.root, code='DH01', name='派生高中', school_type='batch3'
        )
        cls.student = Student.objects.create(
            data_version=cls.root,
            student_no='D001',
            name='派生考生',
            junior_school=cls.junior,
            total_score='680.0',
            tie_break_no=1,
        )
        cls.plan = Plan.objects.create(
            data_version=cls.root,
            year=2026,
            high_school=cls.high,
            batch=3,
            category='unified',
            initial_quota=1,
        )
        cls.qualification = Qualification.objects.create(
            data_version=cls.root, student=cls.student, high_school=cls.high, exam_rank=1
        )
        cls.choice = Choice.objects.create(
            data_version=cls.root,
            student=cls.student,
            batch=3,
            order_no=1,
            high_school=cls.high,
            plan=cls.plan,
        )
        RuleConfig.objects.create(
            data_version=cls.root,
            city_control_line=600,
            g1_mode=RuleConfig.G1_MODE_MANUAL,
            first_tier_line=720,
            tier_gap=40,
            student_count=1,
        )

    def setUp(self):
        self.client.force_authenticate(self.operator)

    def post(self, url, data, key=None):
        return self.client.post(
            url, data, format='json', HTTP_IDEMPOTENCY_KEY=key or new_key()
        )

    def patch(self, url, data, key=None):
        return self.client.patch(
            url, data, format='json', HTTP_IDEMPOTENCY_KEY=key or new_key()
        )

    def put(self, url, data, key=None):
        return self.client.put(
            url, data, format='json', HTTP_IDEMPOTENCY_KEY=key or new_key()
        )

    def clone(self, version):
        response = self.post(f'/api/data-versions/{version.id}/clone/', {})
        self.assertEqual(response.status_code, 201, response.data)
        return DataVersion.objects.get(pk=response.data['id'])


class DerivedVersionCloneTests(DerivedTestBase):
    """S1/S3：复制记录血缘，并把规则参数一起复制。"""

    def test_clone_records_lineage(self):
        target = self.clone(self.root)
        self.assertEqual(target.source_version_id, self.root.id)
        self.assertEqual(target.lineage_root_id, self.root.id)
        self.assertEqual(target.lineage_id, self.root.id)
        self.assertTrue(target.is_derived)
        self.assertFalse(self.root.is_derived)
        self.assertTrue(target.same_lineage(self.root))

    def test_clone_copies_rule_config(self):
        target = self.clone(self.root)
        config = RuleConfig.objects.get(data_version=target)
        self.assertEqual(config.city_control_line, self.root.rule_config.city_control_line)
        self.assertEqual(config.first_tier_line, self.root.rule_config.first_tier_line)
        self.assertEqual(config.g1_mode, RuleConfig.G1_MODE_MANUAL)
        self.assertEqual(config.tier_gap, 40)

    def test_clone_response_exposes_lineage(self):
        response = self.post(f'/api/data-versions/{self.root.id}/clone/', {})
        body = response.json()
        self.assertEqual(body['source_version_id'], self.root.id)
        self.assertEqual(body['source_version_no'], self.root.version_no)
        self.assertEqual(body['lineage_root_id'], self.root.id)
        self.assertTrue(body['is_derived'])

    def test_second_generation_keeps_same_root(self):
        first = self.clone(self.root)
        first.status = DataVersion.STATUS_LOCKED
        first.save(update_fields=['status'])

        second = self.clone(first)
        self.assertEqual(second.source_version_id, first.id)
        self.assertEqual(second.lineage_root_id, self.root.id)
        self.assertTrue(second.same_lineage(self.root))
        self.assertTrue(second.same_lineage(first))


class DerivedVersionWriteGuardTests(DerivedTestBase):
    """S2：派生版本只允许改志愿与规则参数，其余五类基础数据只读。"""

    def setUp(self):
        super().setUp()
        self.derived = self.clone(self.root)
        self.d_student = Student.objects.get(data_version=self.derived, student_no='D001')
        self.d_high = HighSchool.objects.get(data_version=self.derived, code='DH01')
        self.d_junior = JuniorSchool.objects.get(data_version=self.derived, code='DJ01')
        self.d_plan = Plan.objects.get(data_version=self.derived, batch=3, category='unified')
        self.d_qualification = Qualification.objects.get(data_version=self.derived)
        self.d_choice = Choice.objects.get(data_version=self.derived, student=self.d_student)

    def _assert_read_only(self, response):
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data['code'], 'DERIVED_VERSION_READ_ONLY')
        self.assertEqual(response.data['detail']['data_version_id'], self.derived.id)
        self.assertEqual(response.data['detail']['source_version_id'], self.root.id)

    def test_derived_version_is_draft_and_derived(self):
        self.assertEqual(self.derived.status, DataVersion.STATUS_DRAFT)
        self.assertTrue(self.derived.is_derived)

    def test_high_school_create_and_update_rejected(self):
        self._assert_read_only(
            self.post(
                '/api/high-schools/',
                {
                    'data_version_id': self.derived.id,
                    'code': 'DH99',
                    'name': '新增高中',
                    'school_type': 'batch3',
                },
            )
        )
        self._assert_read_only(
            self.patch(f'/api/high-schools/{self.d_high.id}/', {'name': '改名高中'})
        )

    def test_junior_school_create_rejected(self):
        self._assert_read_only(
            self.post(
                '/api/junior-schools/',
                {'data_version_id': self.derived.id, 'code': 'DJ99', 'name': '新增初中'},
            )
        )

    def test_student_create_and_delete_rejected(self):
        self._assert_read_only(
            self.post(
                '/api/students/',
                {
                    'data_version_id': self.derived.id,
                    'student_no': 'D999',
                    'name': '新增考生',
                    'junior_school_id': self.d_junior.id,
                    'total_score': '600.0',
                    'tie_break_no': 1,
                },
            )
        )
        self._assert_read_only(
            self.client.delete(f'/api/students/{self.d_student.id}/')
        )

    def test_plan_create_and_update_rejected(self):
        self._assert_read_only(
            self.post(
                '/api/plans/',
                {
                    'data_version_id': self.derived.id,
                    'year': 2026,
                    'high_school_id': self.d_high.id,
                    'batch': 3,
                    'category': 'unified',
                    'initial_quota': 5,
                },
            )
        )
        self._assert_read_only(
            self.patch(f'/api/plans/{self.d_plan.id}/', {'initial_quota': 9})
        )

    def test_qualification_create_rejected(self):
        self._assert_read_only(
            self.post(
                '/api/qualifications/',
                {
                    'data_version_id': self.derived.id,
                    'student_id': self.d_student.id,
                    'high_school_id': self.d_high.id,
                    'exam_rank': 2,
                },
            )
        )

    def test_choice_is_writable(self):
        response = self.post(
            '/api/choices/',
            {
                'data_version_id': self.derived.id,
                'student_id': self.d_student.id,
                'batch': 3,
                'order_no': 2,
                'high_school_id': self.d_high.id,
                'plan_id': self.d_plan.id,
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        response = self.patch(f'/api/choices/{self.d_choice.id}/', {'order_no': 3})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(Choice.objects.get(pk=self.d_choice.id).order_no, 3)
        response = self.client.delete(f'/api/choices/{self.d_choice.id}/')
        self.assertEqual(response.status_code, 204)

    def test_rule_config_is_writable(self):
        response = self.put(
            '/api/rule-configs/current/',
            {
                'data_version_id': self.derived.id,
                'city_control_line': 610,
                'g1_mode': 'top10_percent',
                'tier_gap': 40,
            },
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['city_control_line'], 610)
        self.assertEqual(
            RuleConfig.objects.get(data_version=self.derived).city_control_line, 610
        )