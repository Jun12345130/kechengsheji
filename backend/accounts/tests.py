"""认证接口、五角色权限类与角色矩阵测试。"""

from django.contrib.auth.models import Group, User
from django.test import override_settings
from django.urls import path
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework.views import APIView

from .permissions import (
    ROLE_ADMIN,
    ROLE_DATA_ADMIN,
    ROLE_GROUP_NAMES,
    ROLE_RUN_MANAGER,
    ROLE_RULE_MANAGER,
    ROLE_VIEWER,
    IsOperator,
    IsRuleApprover,
    IsRunManager,
    permissions_for_role,
    resolve_role,
)

TEST_PASSWORD = 'Course@2026test'


class OperatorOnlyView(APIView):
    """兼容别名 IsOperator（等价投档管理员写权限），不进入生产 URLConf。"""

    permission_classes = [IsOperator]

    def get(self, request):
        return Response({'ok': True})


class ApproverOnlyView(APIView):
    permission_classes = [IsRuleApprover]

    def get(self, request):
        return Response({'ok': True})


class RunManagerOnlyView(APIView):
    permission_classes = [IsRunManager]

    def get(self, request):
        return Response({'ok': True})


urlpatterns = [
    path('protected/', OperatorOnlyView.as_view()),
    path('approve-only/', ApproverOnlyView.as_view()),
    path('run-only/', RunManagerOnlyView.as_view()),
]


class AuthApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.groups = {
            name: Group.objects.create(name=name) for name in ROLE_GROUP_NAMES
        }
        cls.admin = User.objects.create_superuser(
            'admin', password=TEST_PASSWORD, email='admin@example.com'
        )
        cls.admin.groups.add(cls.groups[ROLE_ADMIN])
        cls.viewer = User.objects.create_user('viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(cls.groups[ROLE_VIEWER])
        cls.data_admin = User.objects.create_user('data_admin', password=TEST_PASSWORD)
        cls.data_admin.groups.add(cls.groups[ROLE_DATA_ADMIN])
        cls.rule_manager = User.objects.create_user('rule_manager', password=TEST_PASSWORD)
        cls.rule_manager.groups.add(cls.groups[ROLE_RULE_MANAGER])
        cls.run_manager = User.objects.create_user('run_manager', password=TEST_PASSWORD)
        cls.run_manager.groups.add(cls.groups[ROLE_RUN_MANAGER])

    def login(self, username='admin', password=TEST_PASSWORD):
        return self.client.post(
            '/api/auth/login/',
            {'username': username, 'password': password},
            format='json',
        )

    def test_login_success_returns_user_role_and_permissions(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        user = body['user']
        self.assertEqual(user['id'], self.admin.id)
        self.assertEqual(user['username'], 'admin')
        self.assertEqual(user['role'], ROLE_ADMIN)
        self.assertEqual(user['role_label'], '超级管理员')
        self.assertTrue(user['is_staff'])
        self.assertTrue(user['is_superuser'])
        self.assertTrue(user['permissions']['can_approve_rules'])
        self.assertTrue(user['permissions']['can_manage_runs'])
        self.assertTrue(user['permissions']['can_delete_version'])
        self.assertTrue(body['token'])

    def test_each_role_logs_in_with_its_role(self):
        expected = {
            'viewer': ROLE_VIEWER,
            'data_admin': ROLE_DATA_ADMIN,
            'rule_manager': ROLE_RULE_MANAGER,
            'run_manager': ROLE_RUN_MANAGER,
        }
        for username, role in expected.items():
            with self.subTest(username=username):
                response = self.login(username)
                self.assertEqual(response.status_code, 200)
                body = response.json()['user']
                self.assertEqual(body['role'], role)
                self.assertEqual(
                    body['permissions'],
                    permissions_for_role(role),
                )

    def test_login_wrong_password(self):
        response = self.login(password='wrong-password-1')
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body['code'], 'INVALID_CREDENTIALS')
        self.assertTrue(body['message'])
        self.assertTrue(body['trace_id'])

    def test_login_unknown_user_matches_wrong_password(self):
        wrong_password = self.login(password='wrong-password-1').json()
        unknown_user = self.login('nobody').json()
        self.assertEqual(wrong_password['code'], unknown_user['code'])
        self.assertEqual(wrong_password['message'], unknown_user['message'])

    def test_login_missing_password(self):
        response = self.client.post('/api/auth/login/', {'username': 'operator'}, format='json')
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body['code'], 'VALIDATION_ERROR')
        self.assertIn('password', body['field_errors'])

    def test_login_empty_payload(self):
        response = self.client.post('/api/auth/login/', {}, format='json')
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertIn('username', body['field_errors'])
        self.assertIn('password', body['field_errors'])

    def test_login_get_method_not_allowed(self):
        response = self.client.get('/api/auth/login/')
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()['code'], 'METHOD_NOT_ALLOWED')

    def test_me_without_token(self):
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['code'], 'UNAUTHENTICATED')

    def test_me_with_invalid_token(self):
        self.client.credentials(HTTP_AUTHORIZATION='Token not-a-real-token')
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['code'], 'UNAUTHENTICATED')

    def test_me_with_token_returns_role_and_permissions(self):
        token = self.login('data_admin').json()['token']
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['id'], self.data_admin.id)
        self.assertEqual(body['username'], 'data_admin')
        self.assertEqual(body['role'], ROLE_DATA_ADMIN)
        self.assertEqual(body['permissions'], permissions_for_role(ROLE_DATA_ADMIN))
        self.assertTrue(body['permissions']['can_freeze_data'])
        self.assertFalse(body['permissions']['can_save_rules'])

    def test_logout_invalidates_token(self):
        token = self.login().json()['token']
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        response = self.client.post('/api/auth/logout/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['detail'])
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, 401)

    def test_trace_id_is_unique_per_request(self):
        trace_ids = {
            self.login(password='wrong-password-1').json()['trace_id']
            for _ in range(5)
        }
        self.assertEqual(len(trace_ids), 5)


class RolePermissionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.groups = {
            name: Group.objects.create(name=name) for name in ROLE_GROUP_NAMES
        }
        cls.users = {}
        for role in ROLE_GROUP_NAMES:
            username = f'user-{role}'
            user = User.objects.create_user(username, password=TEST_PASSWORD)
            user.groups.add(cls.groups[role])
            cls.users[role] = user
        cls.no_group = User.objects.create_user('no-group-user', password=TEST_PASSWORD)

    def test_role_priority_and_superuser(self):
        multi = User.objects.create_user('multi-role', password=TEST_PASSWORD)
        multi.groups.add(self.groups[ROLE_VIEWER], self.groups[ROLE_RUN_MANAGER])
        self.assertEqual(resolve_role(multi), ROLE_RUN_MANAGER)

        admin = User.objects.create_superuser('super-user', password=TEST_PASSWORD)
        self.assertEqual(resolve_role(admin), ROLE_ADMIN)
        self.assertEqual(resolve_role(self.no_group), '')
        self.assertEqual(resolve_role(None), '')

    def test_permissions_for_role_matrix(self):
        admin = permissions_for_role(ROLE_ADMIN)
        viewer = permissions_for_role(ROLE_VIEWER)
        data_admin = permissions_for_role(ROLE_DATA_ADMIN)
        rule_manager = permissions_for_role(ROLE_RULE_MANAGER)
        run_manager = permissions_for_role(ROLE_RUN_MANAGER)

        # 五角色读权限隔离
        self.assertTrue(all(viewer[k] for k in (
            'can_view_basic_data', 'can_view_rules', 'can_view_runs',
            'can_view_results', 'can_view_versions', 'can_view_imports',
        )))
        self.assertFalse(viewer['can_write_basic_data'])
        self.assertFalse(viewer['can_manage_runs'])
        self.assertFalse(viewer['can_save_rules'])
        self.assertFalse(viewer['can_freeze_data'])
        self.assertFalse(viewer['can_delete_version'])

        self.assertTrue(data_admin['can_write_basic_data'])
        self.assertTrue(data_admin['can_write_imports'])
        self.assertTrue(data_admin['can_freeze_data'])
        self.assertTrue(data_admin['can_manage_versions'])
        self.assertFalse(data_admin['can_view_rules'])
        self.assertFalse(data_admin['can_view_runs'])
        self.assertFalse(data_admin['can_view_results'])
        self.assertFalse(data_admin['can_delete_version'])
        self.assertFalse(data_admin['can_approve_rules'])

        self.assertTrue(rule_manager['can_view_rules'])
        self.assertTrue(rule_manager['can_save_rules'])
        self.assertTrue(rule_manager['can_view_versions'])
        self.assertFalse(rule_manager['can_view_basic_data'])
        self.assertFalse(rule_manager['can_view_imports'])
        self.assertFalse(rule_manager['can_view_runs'])
        self.assertFalse(rule_manager['can_approve_rules'])

        self.assertTrue(run_manager['can_view_basic_data'])
        self.assertTrue(run_manager['can_view_rules'])
        self.assertTrue(run_manager['can_view_runs'])
        self.assertTrue(run_manager['can_manage_runs'])
        self.assertTrue(run_manager['can_view_results'])
        self.assertFalse(run_manager['can_write_basic_data'])
        self.assertFalse(run_manager['can_save_rules'])
        self.assertFalse(run_manager['can_view_imports'])
        self.assertFalse(run_manager['can_approve_rules'])

        self.assertTrue(all(admin[k] for k in admin if k.startswith('can_')))

    @override_settings(ROOT_URLCONF=__name__)
    def test_is_operator_alias_is_run_manager_write(self):
        allowed = [ROLE_ADMIN, ROLE_RUN_MANAGER]
        for role, user in self.users.items():
            self.client.force_authenticate(user)
            response = self.client.get('/protected/')
            self.assertEqual(
                response.status_code,
                200 if role in allowed else 403,
                f'role={role}',
            )
        self.client.force_authenticate(self.no_group)
        response = self.client.get('/protected/')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'PERMISSION_DENIED')

    @override_settings(ROOT_URLCONF=__name__)
    def test_rule_approver_only_admin(self):
        for role, user in self.users.items():
            self.client.force_authenticate(user)
            response = self.client.get('/approve-only/')
            self.assertEqual(response.status_code, 200 if role == ROLE_ADMIN else 403)

    @override_settings(ROOT_URLCONF=__name__)
    def test_run_manager_only_admin_or_run_manager(self):
        for role, user in self.users.items():
            self.client.force_authenticate(user)
            response = self.client.get('/run-only/')
            self.assertEqual(
                response.status_code,
                200 if role in (ROLE_ADMIN, ROLE_RUN_MANAGER) else 403,
            )
