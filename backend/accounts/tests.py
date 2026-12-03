"""认证接口与判定规则测试。"""

from django.contrib.auth.models import Group, User
from django.test import override_settings
from django.urls import path
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework.views import APIView

from .permissions import IsOperator

TEST_PASSWORD = 'Course@2026test'


class OperatorOnlyView(APIView):
    """仅用于测试权限类的临时视图，不进入生产 URLConf。"""

    permission_classes = [IsOperator]

    def get(self, request):
        return Response({'ok': True})


urlpatterns = [
    path('protected/', OperatorOnlyView.as_view()),
]


class AuthApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)

    def login(self, username='operator', password=TEST_PASSWORD):
        return self.client.post(
            '/api/auth/login/',
            {'username': username, 'password': password},
            format='json',
        )

    def test_login_success_returns_user_and_token(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            body['user'],
            {'id': self.operator.id, 'username': 'operator', 'role': 'operator'},
        )
        self.assertTrue(body['token'])

    def test_login_viewer_gets_viewer_role(self):
        response = self.login('viewer')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['role'], 'viewer')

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

    def test_me_with_token(self):
        token = self.login().json()['token']
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {'id': self.operator.id, 'username': 'operator', 'role': 'operator'},
        )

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


@override_settings(ROOT_URLCONF=__name__)
class IsOperatorTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('op-user', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('viewer-user', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)
        cls.no_group = User.objects.create_user('no-group-user', password=TEST_PASSWORD)

    def test_operator_allowed(self):
        self.client.force_authenticate(self.operator)
        self.assertEqual(self.client.get('/protected/').status_code, 200)

    def test_viewer_denied(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get('/protected/')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'PERMISSION_DENIED')

    def test_user_without_group_denied(self):
        self.client.force_authenticate(self.no_group)
        response = self.client.get('/protected/')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'PERMISSION_DENIED')