"""五角色权限隔离、数据冻结/解冻、规则审批与学生成绩审计的接口测试。"""

import uuid
from decimal import Decimal

from django.contrib import admin as django_admin
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase

from catalog.models import (
    Choice,
    DataVersion,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
    StudentChangeLog,
    UnfreezeRequest,
)
from runs.models import Run
from simulation.models import RuleChangeLog, RuleConfig

from .permissions import (
    ROLE_ADMIN,
    ROLE_DATA_ADMIN,
    ROLE_GROUP_NAMES,
    ROLE_RUN_MANAGER,
    ROLE_RULE_MANAGER,
    ROLE_VIEWER,
)

TEST_PASSWORD = 'Course@2026test'


def new_key():
    return uuid.uuid4().hex


class RbacTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.groups = {name: Group.objects.create(name=name) for name in ROLE_GROUP_NAMES}
        cls.users = {}
        cls.admin = User.objects.create_superuser('rbac-admin', password=TEST_PASSWORD)
        cls.admin.groups.add(cls.groups[ROLE_ADMIN])
        cls.users[ROLE_ADMIN] = cls.admin
        for role in (ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RULE_MANAGER, ROLE_RUN_MANAGER):
            user = User.objects.create_user(f'rbac-{role}', password=TEST_PASSWORD)
            user.groups.add(cls.groups[role])
            cls.users[role] = user

    # ------------------------------------------------------------------ helpers

    def auth(self, role):
        self.client.force_authenticate(self.users[role])

    def post(self, url, payload=None, **extra):
        headers = {'HTTP_IDEMPOTENCY_KEY': new_key()}
        if isinstance(payload, dict) and 'HTTP_IDEMPOTENCY_KEY' not in extra:
            extra = {**extra, **headers}
        return self.client.post(url, payload or {}, format='json', **extra)

    def put(self, url, payload=None):
        return self.client.put(
            url, payload or {}, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )

    def patch(self, url, payload=None):
        return self.client.patch(
            url, payload or {}, format='json', HTTP_IDEMPOTENCY_KEY=new_key()
        )

    def build_version(self, version_no='v-rbac', frozen=False):
        version = DataVersion.objects.create(
            version_no=version_no, year=2026, data_frozen=frozen
        )
        j1 = JuniorSchool.objects.create(data_version=version, code='J1', name='初中一')
        j2 = JuniorSchool.objects.create(data_version=version, code='J2', name='初中二')
        h1 = HighSchool.objects.create(
            data_version=version, code='H1', name='高中一', school_type='batch3'
        )
        h2 = HighSchool.objects.create(
            data_version=version, code='H2', name='高中二', school_type='batch3'
        )
        h3 = HighSchool.objects.create(
            data_version=version, code='H3', name='高中三', school_type='batch4'
        )
        students = []
        for index, (score, junior) in enumerate(
            ((620, j1), (610, j1), (600, j2), (590, j2)), start=1
        ):
            students.append(
                Student.objects.create(
                    data_version=version,
                    student_no=f'S00{index}',
                    name=f'考生{index}',
                    junior_school=junior,
                    total_score=Decimal(str(score)),
                    tie_break_no=1,
                )
            )
        p_b1 = Plan.objects.create(
            data_version=version, year=2026, high_school=h1, batch=1,
            category='self_recruit', initial_quota=1,
        )
        p_b3a = Plan.objects.create(
            data_version=version, year=2026, high_school=h1, batch=3,
            category='unified', initial_quota=2,
        )
        p_b3b = Plan.objects.create(
            data_version=version, year=2026, high_school=h2, batch=3,
            category='unified', initial_quota=2,
        )
        p_b4 = Plan.objects.create(
            data_version=version, year=2026, high_school=h3, batch=4,
            category='unified', initial_quota=2,
        )
        for student in students:
            Choice.objects.create(
                data_version=version, student=student, batch=3, order_no=1,
                high_school=h1, plan=p_b3a,
            )
            Choice.objects.create(
                data_version=version, student=student, batch=4, order_no=1,
                high_school=h3, plan=p_b4,
            )
        Choice.objects.create(
            data_version=version, student=students[0], batch=1, order_no=1,
            high_school=h1, plan=p_b1,
        )
        Qualification.objects.create(
            data_version=version, student=students[0], high_school=h1,
            status='valid', exam_rank=1,
        )
        return {
            'version': version,
            'juniors': (j1, j2),
            'highs': (h1, h2, h3),
            'students': students,
            'plans': {'b1': p_b1, 'b3a': p_b3a, 'b3b': p_b3b, 'b4': p_b4},
        }

    def manual_rule_payload(self, version, city=400, g1=600, gap=50):
        return {
            'data_version_id': version.id,
            'city_control_line': city,
            'g1_mode': 'manual',
            'first_tier_line': g1,
            'tier_gap': gap,
        }

    def make_run(self, version, status=Run.STATUS_SUCCEEDED):
        return Run.objects.create(
            run_no=f'RUN-{new_key()[:8]}',
            data_version=version,
            mode=Run.MODE_ALL,
            operator=self.admin,
            status=status,
            precheck_passed=True,
            rules={
                'city_control_line': 400,
                'tier_lines': [600, 550, 500, 450, 400],
            },
            total_students=4,
        )


class ReadIsolationTests(RbacTestBase):
    def test_read_matrix(self):
        data = self.build_version('v-read-iso', frozen=True)
        version = data['version']
        run = self.make_run(version)
        student = data['students'][0]
        all_roles = list(self.users)

        read_cases = {
            'students': (
                f'/api/students/?data_version_id={version.id}',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER},
            ),
            'rules': (
                f'/api/rule-configs/current/?data_version_id={version.id}',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_RULE_MANAGER, ROLE_RUN_MANAGER},
            ),
            'runs': (
                '/api/runs/',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_RUN_MANAGER},
            ),
            'results': (
                f'/api/runs/{run.id}/results/students/',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_RUN_MANAGER},
            ),
            'import_template': (
                '/api/imports/templates/students/',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN},
            ),
            'meta_options': (
                f'/api/meta/options/?data_version_id={version.id}',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER},
            ),
            'student_history': (
                f'/api/students/{student.id}/history/',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN},
            ),
            'data_version_detail': (
                f'/api/data-versions/{version.id}/',
                {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER},
            ),
        }
        for name, (url, allowed) in read_cases.items():
            for role in all_roles:
                with self.subTest(endpoint=name, role=role):
                    self.auth(role)
                    response = self.client.get(url)
                    if role in allowed:
                        self.assertNotEqual(
                            response.status_code, 403,
                            f'{role} should read {name}: {response.content[:200]}',
                        )
                    else:
                        self.assertEqual(
                            response.status_code, 403,
                            f'{role} should be denied {name}',
                        )

    def test_rule_manager_version_list_is_slim(self):
        self.build_version('v-read-iso', frozen=True)
        self.auth(ROLE_RULE_MANAGER)
        response = self.client.get('/api/data-versions/?page_size=100')
        self.assertEqual(response.status_code, 200)
        rows = response.json()['results']
        self.assertTrue(rows)
        self.assertEqual(
            set(rows[0].keys()), {'id', 'version_no', 'year', 'status'}
        )
        # 其他角色拿到的版本列表包含考生数等完整字段
        self.auth(ROLE_RUN_MANAGER)
        full_rows = self.client.get('/api/data-versions/?page_size=100').json()['results']
        self.assertIn('student_count', full_rows[0])

    def test_data_admin_and_rule_manager_cannot_read_other_domains(self):
        data = self.build_version('v-read-iso-2', frozen=True)
        run = self.make_run(data['version'])

        self.auth(ROLE_DATA_ADMIN)
        for url in (
            '/api/runs/',
            f'/api/runs/{run.id}/',
            f'/api/runs/{run.id}/progress/',
            f'/api/runs/{run.id}/results/students/',
            f'/api/runs/{run.id}/stats/',
            '/api/rule-configs/current/',
            '/api/rule-configs/logs/',
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403, f'data_admin GET {url}')

        self.auth(ROLE_RULE_MANAGER)
        for url in (
            f'/api/students/?data_version_id={data["version"].id}',
            f'/api/plans/?data_version_id={data["version"].id}',
            f'/api/meta/options/?data_version_id={data["version"].id}',
            '/api/imports/templates/students/',
            '/api/runs/',
            f'/api/runs/{run.id}/progress/',
            f'/api/runs/{run.id}/results/students/',
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403, f'rule_manager GET {url}')


class WriteIsolationTests(RbacTestBase):
    def test_write_matrix(self):
        data = self.build_version('v-write-iso', frozen=False)
        version = data['version']
        all_roles = list(self.users)

        student_payload = {
            'data_version_id': version.id,
            'student_no': 'NEW001',
            'name': '新考生',
            'junior_school_id': data['juniors'][0].id,
            'total_score': '580.0',
            'tie_break_no': 1,
            'is_public_eligible': True,
        }
        for role in all_roles:
            with self.subTest(action='create_student', role=role):
                self.auth(role)
                response = self.post('/api/students/', student_payload)
                if role in (ROLE_ADMIN, ROLE_DATA_ADMIN):
                    self.assertEqual(response.status_code, 201, response.content[:200])
                else:
                    self.assertEqual(response.status_code, 403)
                if response.status_code == 201:
                    Student.objects.filter(pk=response.json()['id']).delete()

        rule_payload = self.manual_rule_payload(version)
        for role in all_roles:
            with self.subTest(action='save_rules', role=role):
                self.auth(role)
                response = self.put('/api/rule-configs/current/', rule_payload)
                if role in (ROLE_ADMIN, ROLE_RULE_MANAGER):
                    self.assertEqual(response.status_code, 200, response.content[:200])
                    RuleConfig.objects.filter(data_version=version).delete()
                else:
                    self.assertEqual(response.status_code, 403)

        for role in all_roles:
            with self.subTest(action='create_run', role=role):
                self.auth(role)
                response = self.post(
                    '/api/runs/', {'data_version_id': version.id, 'mode': 'all'}
                )
                if role in (ROLE_ADMIN, ROLE_RUN_MANAGER):
                    self.assertIn(response.status_code, (201, 409), response.content[:200])
                    if response.status_code == 409:
                        self.assertEqual(response.json()['code'], 'DATA_NOT_FROZEN')
                else:
                    self.assertEqual(response.status_code, 403)
                Run.objects.filter(data_version=version).delete()

        for role in all_roles:
            with self.subTest(action='create_version', role=role):
                self.auth(role)
                response = self.post('/api/data-versions/', {'year': 2026})
                if role in (ROLE_ADMIN, ROLE_DATA_ADMIN):
                    self.assertEqual(response.status_code, 201, response.content[:200])
                    DataVersion.objects.filter(pk=response.json()['id']).delete()
                else:
                    self.assertEqual(response.status_code, 403)

        generation_version = DataVersion.objects.create(
            version_no='v-write-iso-gen', year=2026, data_frozen=True
        )
        generation_payload = {
            'data_version_id': generation_version.id,
            'seed': 20261201,
            'scale': {'junior_schools': 2, 'high_schools': 4, 'students': 20},
            'options': {
                'batch3_school_count': 2,
                'batch4_school_count': 2,
                'quota_per_junior': 10,
            },
        }
        for role in all_roles:
            with self.subTest(action='generation', role=role):
                self.auth(role)
                response = self.post('/api/data-generations/', generation_payload)
                if role in (ROLE_ADMIN, ROLE_DATA_ADMIN):
                    self.assertEqual(response.status_code, 409, response.content[:200])
                    self.assertEqual(response.json()['code'], 'DATA_FROZEN')
                else:
                    self.assertEqual(response.status_code, 403)

    def test_viewer_all_writes_forbidden(self):
        data = self.build_version('v-viewer', frozen=True)
        version = data['version']
        student = data['students'][0]
        self.auth(ROLE_VIEWER)
        self.assertEqual(
            self.post(
                '/api/students/',
                {
                    'data_version_id': version.id,
                    'student_no': 'V001',
                    'name': '只读新增',
                    'junior_school_id': data['juniors'][0].id,
                    'total_score': '500.0',
                    'tie_break_no': 1,
                },
            ).status_code,
            403,
        )
        self.assertEqual(
            self.patch(f'/api/students/{student.id}/', {'total_score': '500.0'}).status_code,
            403,
        )
        self.assertEqual(
            self.put('/api/rule-configs/current/', self.manual_rule_payload(version)).status_code,
            403,
        )
        self.assertEqual(
            self.post('/api/runs/', {'data_version_id': version.id, 'mode': 'all'}).status_code,
            403,
        )
        self.assertEqual(self.post('/api/data-versions/', {'year': 2026}).status_code, 403)
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/freeze/', {}).status_code, 403
        )
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/lock/', {}).status_code, 403
        )
        self.assertEqual(
            self.post('/api/data-generations/', {'data_version_id': version.id}).status_code,
            403,
        )


class FreezeWorkflowTests(RbacTestBase):
    def test_freeze_blocks_writes_until_admin_approves_unfreeze(self):
        data = self.build_version('v-freeze', frozen=False)
        version = data['version']
        student = data['students'][0]

        self.auth(ROLE_DATA_ADMIN)
        response = self.post(
            f'/api/data-versions/{version.id}/freeze/', {'note': '数据已核对无误'}
        )
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertTrue(response.json()['data_frozen'])

        # 冻结后基础数据、导入、生成、规则均不可写
        self.assertEqual(
            self.patch(
                f'/api/students/{student.id}/',
                {'total_score': '590.0', 'change_reason': '尝试修改'},
            ).status_code,
            409,
        )
        csv_text = 'student_no,name,junior_school_code,total_score,tie_break_no\nS900,导入考生,J1,500.0,1\n'
        upload = SimpleUploadedFile('students.csv', csv_text.encode('utf-8'), content_type='text/csv')
        response = self.client.post(
            '/api/imports/',
            {
                'entity': 'students',
                'data_version_id': str(version.id),
                'dry_run': 'false',
                'file': upload,
            },
            format='multipart',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 409, response.content[:200])
        self.assertEqual(response.json()['code'], 'DATA_FROZEN')

        # 解冻申请：必须填写原因；重复待审批申请 409
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/unfreeze-requests/', {}).status_code,
            400,
        )
        response = self.post(
            f'/api/data-versions/{version.id}/unfreeze-requests/',
            {'reason': '成绩需要更正'},
        )
        self.assertEqual(response.status_code, 201, response.content[:200])
        request_id = response.json()['id']
        self.assertEqual(
            self.post(
                f'/api/data-versions/{version.id}/unfreeze-requests/',
                {'reason': '重复申请'},
            ).status_code,
            409,
        )
        # 数据管理员不能审批自己的申请
        self.assertEqual(
            self.post(
                f'/api/unfreeze-requests/{request_id}/review/',
                {'decision': 'approve'},
            ).status_code,
            403,
        )
        # 管理员列表能看到申请，并批准
        self.auth(ROLE_ADMIN)
        listed = self.client.get('/api/unfreeze-requests/')
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()['count'], 1)
        response = self.post(
            f'/api/unfreeze-requests/{request_id}/review/',
            {'decision': 'approve', 'note': '同意更正'},
        )
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertFalse(response.json()['data_version']['data_frozen'])

        # 解冻后可修改
        self.auth(ROLE_DATA_ADMIN)
        response = self.patch(
            f'/api/students/{student.id}/',
            {'total_score': '590.0', 'change_reason': '成绩更正'},
        )
        self.assertEqual(response.status_code, 200, response.content[:200])

    def test_reject_unfreeze_keeps_data_frozen(self):
        data = self.build_version('v-freeze-reject', frozen=False)
        version = data['version']
        self.auth(ROLE_DATA_ADMIN)
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/freeze/', {'note': '冻结'}).status_code,
            200,
        )
        request_id = self.post(
            f'/api/data-versions/{version.id}/unfreeze-requests/',
            {'reason': '想改分数'},
        ).json()['id']
        self.auth(ROLE_ADMIN)
        response = self.post(
            f'/api/unfreeze-requests/{request_id}/review/',
            {'decision': 'reject', 'note': '理由不充分'},
        )
        self.assertEqual(response.status_code, 200)
        version.refresh_from_db()
        self.assertTrue(version.data_frozen)
        self.assertEqual(UnfreezeRequest.objects.get(pk=request_id).status, 'rejected')

    def test_locked_version_cannot_freeze_or_request_unfreeze(self):
        data = self.build_version('v-locked-freeze', frozen=False)
        version = data['version']
        self.auth(ROLE_ADMIN)
        response = self.post(f'/api/data-versions/{version.id}/lock/', {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'locked')
        self.assertTrue(response.json()['data_frozen'])

        self.auth(ROLE_DATA_ADMIN)
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/freeze/', {}).status_code, 409
        )
        self.assertEqual(
            self.post(
                f'/api/data-versions/{version.id}/unfreeze-requests/',
                {'reason': '尝试解冻'},
            ).status_code,
            409,
        )


class VersionGovernanceTests(RbacTestBase):
    def test_lock_delete_clone_permissions(self):
        data = self.build_version('v-gov', frozen=False)
        version = data['version']

        self.auth(ROLE_DATA_ADMIN)
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/lock/', {}).status_code, 403
        )
        self.assertEqual(
            self.client.delete(f'/api/data-versions/{version.id}/').status_code, 403
        )
        clone_response = self.post(
            f'/api/data-versions/{version.id}/clone/', {'remark': '复制'}
        )
        self.assertEqual(clone_response.status_code, 409)  # 草稿版本不可复制

        self.auth(ROLE_ADMIN)
        response = self.post(f'/api/data-versions/{version.id}/lock/', {})
        self.assertEqual(response.status_code, 200)
        # 已锁定版本不可删除
        self.assertEqual(
            self.client.delete(f'/api/data-versions/{version.id}/').status_code, 409
        )
        # 已锁定版本可以被数据管理员复制为草稿
        self.auth(ROLE_DATA_ADMIN)
        clone = self.post(f'/api/data-versions/{version.id}/clone/', {'remark': '调整前/后对比'})
        self.assertEqual(clone.status_code, 201, clone.content[:200])
        cloned = clone.json()
        self.assertEqual(cloned['status'], 'draft')
        self.assertFalse(cloned['data_frozen'])
        self.assertEqual(cloned['source_version_id'], version.id)

        # 删除一个空草稿：仅 admin 可删
        empty = DataVersion.objects.create(version_no='v-empty-draft', year=2026)
        self.auth(ROLE_DATA_ADMIN)
        self.assertEqual(
            self.client.delete(f'/api/data-versions/{empty.id}/').status_code, 403
        )
        self.auth(ROLE_RULE_MANAGER)
        self.assertEqual(
            self.post(f'/api/data-versions/{empty.id}/freeze/', {}).status_code, 403
        )
        self.auth(ROLE_ADMIN)
        response = self.client.delete(f'/api/data-versions/{empty.id}/')
        self.assertEqual(response.status_code, 204)

    def test_rule_manager_cannot_clone_or_manage_versions(self):
        data = self.build_version('v-gov-rm', frozen=True)
        version = data['version']
        self.auth(ROLE_RULE_MANAGER)
        self.assertEqual(self.post('/api/data-versions/', {'year': 2026}).status_code, 403)
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/clone/', {}).status_code, 403
        )
        self.assertEqual(
            self.post(f'/api/data-versions/{version.id}/lock/', {}).status_code, 403
        )
        self.assertEqual(
            self.client.delete(f'/api/data-versions/{version.id}/').status_code, 403
        )


class RuleApprovalWorkflowTests(RbacTestBase):
    def test_submit_approve_and_reject_flow(self):
        data = self.build_version('v-rules', frozen=True)
        version = data['version']

        # rule_manager 提交第一版规则：只进入待审批，不生效
        self.auth(ROLE_RULE_MANAGER)
        response = self.put(
            '/api/rule-configs/current/',
            self.manual_rule_payload(version, city=400, g1=600, gap=50),
        )
        self.assertEqual(response.status_code, 200, response.content[:200])
        body = response.json()
        self.assertTrue(body['submitted'])
        self.assertEqual(body['approval_status'], 'pending')
        self.assertFalse(body['has_approved'])
        self.assertEqual(body['pending']['first_tier_line'], 600)
        self.assertEqual(body['city_control_line'], 492)  # 尚未生效，仍是默认

        # 待审批期间禁止创建运行
        self.auth(ROLE_RUN_MANAGER)
        response = self.post('/api/runs/', {'data_version_id': version.id, 'mode': 'all'})
        self.assertEqual(response.status_code, 409)
        self.assertIn(
            response.json()['code'], ('RULE_NOT_APPROVED', 'RULE_PENDING_APPROVAL')
        )

        # rule_manager / data_admin 都不能审批
        self.auth(ROLE_RULE_MANAGER)
        self.assertEqual(
            self.post(
                '/api/rule-configs/review/',
                {'data_version_id': version.id, 'decision': 'approve'},
            ).status_code,
            403,
        )
        self.auth(ROLE_DATA_ADMIN)
        self.assertEqual(
            self.post(
                '/api/rule-configs/review/',
                {'data_version_id': version.id, 'decision': 'approve'},
            ).status_code,
            403,
        )

        # 管理员审批通过：规则生效
        self.auth(ROLE_ADMIN)
        response = self.post(
            '/api/rule-configs/review/',
            {'data_version_id': version.id, 'decision': 'approve', 'note': '同意'},
        )
        self.assertEqual(response.status_code, 200, response.content[:200])
        body = response.json()
        self.assertEqual(body['approval_status'], 'approved')
        self.assertTrue(body['has_approved'])
        self.assertEqual(body['city_control_line'], 400)
        self.assertEqual(body['first_tier_line'], 600)
        self.assertIsNone(body['pending'])
        config = RuleConfig.objects.get(data_version=version)
        self.assertTrue(config.has_approved)
        self.assertEqual(config.city_control_line, Decimal('400.0'))

        # 已生效规则可创建运行
        self.auth(ROLE_RUN_MANAGER)
        response = self.post('/api/runs/', {'data_version_id': version.id, 'mode': 'all'})
        self.assertEqual(response.status_code, 201, response.content[:200])
        first_run = response.json()

        # 再次提交：待审批存在时禁止创建运行（即使旧规则已生效）
        self.auth(ROLE_RULE_MANAGER)
        response = self.put(
            '/api/rule-configs/current/',
            self.manual_rule_payload(version, city=400, g1=620, gap=50),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['approval_status'], 'pending')
        self.assertTrue(response.json()['has_approved'])
        self.assertEqual(response.json()['city_control_line'], 400)  # 旧规则仍生效

        self.auth(ROLE_RUN_MANAGER)
        Run.objects.filter(pk=first_run['id']).delete()
        response = self.post('/api/runs/', {'data_version_id': version.id, 'mode': 'all'})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'RULE_PENDING_APPROVAL')

        # 管理员驳回：原生效规则保持，可继续创建运行
        self.auth(ROLE_ADMIN)
        response = self.post(
            '/api/rule-configs/review/',
            {'data_version_id': version.id, 'decision': 'reject', 'note': '不同意'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['approval_status'], 'rejected')
        self.assertEqual(response.json()['city_control_line'], 400)
        self.assertEqual(response.json()['first_tier_line'], 600)

        self.auth(ROLE_RUN_MANAGER)
        response = self.post('/api/runs/', {'data_version_id': version.id, 'mode': 'all'})
        self.assertEqual(response.status_code, 201, response.content[:200])

        # 管理员直接保存：立即生效并记 save 日志
        self.auth(ROLE_ADMIN)
        response = self.put(
            '/api/rule-configs/current/',
            self.manual_rule_payload(version, city=410, g1=610, gap=40),
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body.get('direct_saved'))
        self.assertEqual(body['approval_status'], 'approved')
        self.assertEqual(body['city_control_line'], 410)

        actions = list(
            RuleChangeLog.objects.filter(data_version=version)
            .order_by('id')
            .values_list('action', flat=True)
        )
        self.assertEqual(actions, ['submit', 'approve', 'submit', 'reject', 'save'])

    def test_rule_logs_visible_to_rule_readers_and_hidden_from_data_admin(self):
        data = self.build_version('v-rules-log', frozen=True)
        version = data['version']
        self.auth(ROLE_ADMIN)
        self.put(
            '/api/rule-configs/current/',
            self.manual_rule_payload(version),
        )
        for role in (ROLE_ADMIN, ROLE_VIEWER, ROLE_RULE_MANAGER, ROLE_RUN_MANAGER):
            with self.subTest(role=role):
                self.auth(role)
                response = self.client.get(
                    f'/api/rule-configs/logs/?data_version_id={version.id}'
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['count'], 1)
        self.auth(ROLE_DATA_ADMIN)
        response = self.client.get(
            f'/api/rule-configs/logs/?data_version_id={version.id}'
        )
        self.assertEqual(response.status_code, 403)


class StudentAuditTests(RbacTestBase):
    def test_score_update_requires_reason_and_is_logged(self):
        data = self.build_version('v-audit', frozen=False)
        version = data['version']
        student = data['students'][0]

        self.auth(ROLE_DATA_ADMIN)
        # 修改成绩但不填原因 → 400
        response = self.patch(
            f'/api/students/{student.id}/', {'total_score': '615.5'}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')
        self.assertIn('change_reason', response.json()['field_errors'])
        student.refresh_from_db()
        self.assertEqual(student.total_score, Decimal('620.0'))

        # 只改姓名不填原因：允许（不属于关键字段）
        response = self.patch(f'/api/students/{student.id}/', {'name': '改名考生'})
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertEqual(StudentChangeLog.objects.filter(student_no='S001').count(), 0)

        # 填原因修改成绩 → 200 并写日志
        response = self.patch(
            f'/api/students/{student.id}/',
            {'total_score': '615.5', 'change_reason': '复核后更正'},
        )
        self.assertEqual(response.status_code, 200, response.content[:200])
        log = StudentChangeLog.objects.get(student_no='S001')
        self.assertEqual(log.action, 'update')
        self.assertEqual(log.field_name, 'total_score')
        self.assertEqual(log.old_value, '620.0')
        self.assertEqual(log.new_value, '615.5')
        self.assertEqual(log.reason, '复核后更正')
        self.assertEqual(log.changed_by, self.users[ROLE_DATA_ADMIN])
        self.assertEqual(log.source, 'api')

        # 新增考生也会留痕（create）
        response = self.post(
            '/api/students/',
            {
                'data_version_id': version.id,
                'student_no': 'S900',
                'name': '新增考生',
                'junior_school_id': data['juniors'][0].id,
                'total_score': '560.0',
                'tie_break_no': 1,
                'change_reason': '补录',
            },
        )
        self.assertEqual(response.status_code, 201, response.content[:200])
        created_logs = StudentChangeLog.objects.filter(
            student_no='S900', action='create'
        )
        self.assertEqual(created_logs.count(), 3)
        self.assertTrue(all(log.reason == '补录' for log in created_logs))

    def test_student_history_read_roles(self):
        data = self.build_version('v-audit-read', frozen=False)
        version = data['version']
        student = data['students'][0]
        self.auth(ROLE_DATA_ADMIN)
        self.patch(
            f'/api/students/{student.id}/',
            {'total_score': '615.5', 'change_reason': '更正'},
        )
        for role in (ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN):
            with self.subTest(role=role):
                self.auth(role)
                response = self.client.get(f'/api/students/{student.id}/history/')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['count'], 1)
                row = response.json()['results'][0]
                self.assertEqual(row['field_label'], '总分')
                self.assertEqual(row['changed_by_name'], 'rbac-data_admin')
        for role in (ROLE_RULE_MANAGER, ROLE_RUN_MANAGER):
            with self.subTest(role=role):
                self.auth(role)
                response = self.client.get(f'/api/students/{student.id}/history/')
                self.assertEqual(response.status_code, 403)

    def test_delete_student_requires_reason_and_logs(self):
        data = self.build_version('v-audit-delete', frozen=False)
        student = data['students'][1]
        self.auth(ROLE_DATA_ADMIN)
        response = self.client.delete(f'/api/students/{student.id}/')
        self.assertEqual(response.status_code, 400)
        self.assertIn('change_reason', response.json()['field_errors'])

        response = self.client.delete(
            f'/api/students/{student.id}/?change_reason=重复考生删除'
        )
        self.assertEqual(response.status_code, 204, response.content[:200])
        logs = StudentChangeLog.objects.filter(student_no='S002', action='delete')
        self.assertEqual(logs.count(), 3)
        self.assertTrue(all(log.reason == '重复考生删除' for log in logs))
        self.assertTrue(all(log.student_id is None for log in logs))

    def test_viewer_and_run_manager_cannot_modify_students(self):
        data = self.build_version('v-audit-deny', frozen=False)
        student = data['students'][0]
        for role in (ROLE_VIEWER, ROLE_RULE_MANAGER, ROLE_RUN_MANAGER):
            with self.subTest(role=role):
                self.auth(role)
                response = self.patch(
                    f'/api/students/{student.id}/',
                    {'total_score': '500.0', 'change_reason': '越权'},
                )
                self.assertEqual(response.status_code, 403)

    def test_import_students_writes_audit_logs(self):
        data = self.build_version('v-audit-import', frozen=False)
        version = data['version']
        csv_text = (
            'student_no,name,junior_school_code,total_score,tie_break_no\n'
            'S910,导入考生,J1,520.5,1\n'
        )
        upload = SimpleUploadedFile(
            'students.csv', csv_text.encode('utf-8'), content_type='text/csv'
        )
        self.auth(ROLE_DATA_ADMIN)
        response = self.client.post(
            '/api/imports/',
            {
                'entity': 'students',
                'data_version_id': str(version.id),
                'dry_run': 'false',
                'file': upload,
            },
            format='multipart',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 201, response.content[:300])
        logs = StudentChangeLog.objects.filter(student_no='S910')
        self.assertEqual(logs.count(), 3)
        self.assertTrue(all(log.source == 'import' for log in logs))
        self.assertTrue(all('CSV 批量导入' in log.reason for log in logs))
        self.assertTrue(all(log.action == 'create' for log in logs))


class ViewerMaskingTests(RbacTestBase):
    """遗漏点 8：viewer 在基础数据、结果、事件与导出中看到脱敏后的姓名/考号。"""

    def test_viewer_student_reads_are_masked(self):
        data = self.build_version('v-mask-read', frozen=True)
        version = data['version']
        self.auth(ROLE_VIEWER)
        response = self.client.get(f'/api/students/?data_version_id={version.id}')
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data['results'][0]
        self.assertEqual(row['student_no'], 'S0****')
        self.assertEqual(row['name'], '考**')

        # 资格、志愿里的 student_no / student_name 同样脱敏
        quals = self.client.get(f'/api/qualifications/?data_version_id={version.id}').data
        self.assertEqual(quals['results'][0]['student_no'], 'S0****')
        self.assertEqual(quals['results'][0]['student_name'], '考**')
        choices = self.client.get(f'/api/choices/?data_version_id={version.id}').data
        self.assertEqual(choices['results'][0]['student_no'], 'S0****')
        self.assertEqual(choices['results'][0]['student_name'], '考**')

    def test_non_viewer_roles_see_full_student_identity(self):
        data = self.build_version('v-mask-full', frozen=True)
        version = data['version']
        for role in (ROLE_ADMIN, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER):
            with self.subTest(role=role):
                self.auth(role)
                response = self.client.get(f'/api/students/?data_version_id={version.id}')
                self.assertEqual(response.status_code, 200, response.data)
                row = response.data['results'][0]
                self.assertEqual(row['student_no'], 'S001')
                self.assertEqual(row['name'], '考生1')

    def test_viewer_cannot_see_full_identity_in_student_history(self):
        data = self.build_version('v-mask-history', frozen=False)
        version = data['version']
        student = data['students'][0]
        self.auth(ROLE_DATA_ADMIN)
        self.patch(
            f'/api/students/{student.id}/',
            {'total_score': '621.0', 'change_reason': '更正成绩'},
        )
        self.auth(ROLE_VIEWER)
        response = self.client.get(f'/api/students/{student.id}/history/')
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data['results'][0]
        self.assertEqual(row['student_no'], 'S0****')
        self.assertEqual(row['student_name'], '考**')


class AdminReadOnlyTests(RbacTestBase):
    """遗漏点 9：Django Admin 业务表只读，但账号/角色组仍可管理。"""

    def test_business_models_are_read_only_in_django_admin(self):
        from catalog.models import DataVersion, StudentChangeLog, UnfreezeRequest
        from imports.models import ImportJob
        from runs.models import Run, RunDeletionLog
        from simulation.models import DataGeneration, RuleChangeLog, RuleConfig

        from django.test import RequestFactory

        django_admin.autodiscover()
        request = RequestFactory().get('/admin/')
        request.user = self.admin
        models = [
            DataVersion, UnfreezeRequest, StudentChangeLog, ImportJob,
            RuleConfig, RuleChangeLog, DataGeneration,
            Run, RunDeletionLog,
        ]
        for model in models:
            with self.subTest(model=model.__name__):
                model_admin = django_admin.site._registry[model]
                self.assertFalse(model_admin.has_add_permission(request))
                self.assertFalse(model_admin.has_change_permission(request))
                self.assertFalse(model_admin.has_delete_permission(request))

    def test_account_and_group_admin_remain_editable(self):
        from django.test import RequestFactory

        django_admin.autodiscover()
        request = RequestFactory().get('/admin/')
        request.user = self.admin
        user_admin = django_admin.site._registry[User]
        group_admin = django_admin.site._registry[Group]
        self.assertTrue(user_admin.has_change_permission(request, self.admin))
        self.assertTrue(group_admin.has_change_permission(request, self.groups[ROLE_VIEWER]))
