"""阶段二基础数据域接口测试（覆盖 V29–V58 的核心行为）。"""

import uuid

from django.contrib.auth.models import Group, User
from rest_framework.test import APITestCase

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


class CatalogApiTestBase(APITestCase):
    """公共夹具：operator / viewer 账号与一个 draft 数据版本。"""

    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('catalog-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('catalog-viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)
        cls.version = DataVersion.objects.create(version_no='v20260101-01', year=2026)

    def setUp(self):
        self.as_operator()

    def as_operator(self):
        self.client.force_authenticate(self.operator)

    def as_viewer(self):
        self.client.force_authenticate(self.viewer)

    def as_anonymous(self):
        self.client.force_authenticate(None)

    def post(self, url, data=None, key=None):
        return self.client.post(
            url, data if data is not None else {}, format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    def put(self, url, data=None, key=None):
        return self.client.put(
            url, data if data is not None else {}, format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    def patch(self, url, data=None, key=None):
        return self.client.patch(
            url, data if data is not None else {}, format='json',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )

    # ---- ORM 夹具 ----
    def make_high_school(self, code='H001', name='测试高中', school_type='batch3', **kwargs):
        return HighSchool.objects.create(
            data_version=self.version, code=code, name=name,
            school_type=school_type, **kwargs,
        )

    def make_junior_school(self, code='J001', name='测试初中', **kwargs):
        return JuniorSchool.objects.create(
            data_version=self.version, code=code, name=name, **kwargs,
        )

    def make_student(self, student_no='S001', name='张三', junior_school=None,
                     total_score='650.0', tie_break_no=1, **kwargs):
        return Student.objects.create(
            data_version=self.version, student_no=student_no, name=name,
            junior_school=junior_school or self.make_junior_school(),
            total_score=total_score, tie_break_no=tie_break_no, **kwargs,
        )

    def make_plan(self, high_school=None, batch=3, category='unified', **kwargs):
        return Plan.objects.create(
            data_version=self.version, year=2026,
            high_school=high_school or self.make_high_school(),
            batch=batch, category=category, **kwargs,
        )


class MetaApiTests(CatalogApiTestBase):
    def test_enums_requires_authentication(self):
        self.as_anonymous()
        response = self.client.get('/api/meta/enums/')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['code'], 'UNAUTHENTICATED')

    def test_enums_payload(self):
        response = self.client.get('/api/meta/enums/')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            set(body),
            {'batch', 'category', 'school_type', 'status',
             'qualification_status', 'data_version_status', 'reason_code'},
        )
        self.assertEqual([item['value'] for item in body['batch']], [1, 2, 3, 4])
        self.assertEqual(
            {item['value'] for item in body['category']},
            {'self_recruit', 'quota', 'unified'},
        )
        for group in body.values():
            self.assertTrue(all({'value', 'label'} <= set(item) for item in group))

    def test_options_scoped_to_version(self):
        high_school = self.make_high_school()
        junior_school = self.make_junior_school()
        plan = self.make_plan(high_school=high_school)
        response = self.client.get(
            '/api/meta/options/', {'data_version_id': self.version.id}
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([item['id'] for item in body['high_schools']], [high_school.id])
        self.assertEqual([item['id'] for item in body['junior_schools']], [junior_school.id])
        self.assertEqual([item['id'] for item in body['plans']], [plan.id])
        self.assertEqual(body['plans'][0]['batch'], 3)
        self.assertEqual(body['plans'][0]['high_school_id'], high_school.id)
        self.assertEqual(body['plans'][0]['label'], '第3批 · 统一招生 · 测试高中')
        self.assertEqual(body['plans'][0]['category'], 'unified')
        self.assertIsNone(body['plans'][0]['junior_school_id'])
        self.assertIsNone(body['plans'][0]['junior_school_name'])
        for item in body['plans']:
            self.assertTrue(
                {'id', 'code', 'name', 'label', 'batch', 'category', 'high_school_id',
                 'junior_school_id', 'junior_school_name'} <= set(item)
            )

    def test_options_without_version_returns_empty_arrays(self):
        DataVersion.objects.all().delete()
        response = self.client.get('/api/meta/options/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {'high_schools': [], 'junior_schools': [], 'plans': []}
        )


class DataVersionApiTests(CatalogApiTestBase):
    def test_create_version(self):
        response = self.post('/api/data-versions/', {'year': 2026})
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertRegex(body['version_no'], r'^v\d{8}-\d{2}$')
        self.assertEqual(body['status'], 'draft')
        self.assertEqual(body['year'], 2026)
        for field in ('student_count', 'high_school_count', 'junior_school_count', 'plan_count'):
            self.assertEqual(body[field], 0)

    def test_list_versions_ordered_by_id_desc(self):
        created = self.post('/api/data-versions/', {'year': 2027}).json()
        response = self.client.get('/api/data-versions/')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {'count', 'results'})
        ids = [item['id'] for item in body['results']]
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertIn(created['id'], ids)

    def test_detail_matches_list_item(self):
        listed = self.client.get('/api/data-versions/').json()['results'][0]
        detail = self.client.get(f'/api/data-versions/{listed["id"]}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json(), listed)

    def test_clone_draft_conflicts(self):
        response = self.post(f'/api/data-versions/{self.version.id}/clone/')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'CONFLICT')

    def test_lock_draft(self):
        response = self.post(f'/api/data-versions/{self.version.id}/lock/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'locked')
        response = self.post(f'/api/data-versions/{self.version.id}/lock/')
        self.assertEqual(response.status_code, 409)

    def test_clone_locked_copies_basic_data(self):
        high_school = self.make_high_school()
        junior_school = self.make_junior_school()
        student = self.make_student(junior_school=junior_school)
        plan = self.make_plan(high_school=high_school)
        Qualification.objects.create(
            data_version=self.version, student=student, high_school=high_school, exam_rank=1
        )
        Choice.objects.create(
            data_version=self.version, student=student, batch=3, order_no=1,
            high_school=high_school, plan=plan,
        )
        self.post(f'/api/data-versions/{self.version.id}/lock/')

        response = self.post(f'/api/data-versions/{self.version.id}/clone/', {'remark': '副本'})
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertNotEqual(body['id'], self.version.id)
        self.assertNotEqual(body['version_no'], self.version.version_no)
        self.assertEqual(body['status'], 'draft')
        self.assertEqual(body['high_school_count'], 1)
        self.assertEqual(body['junior_school_count'], 1)
        self.assertEqual(body['student_count'], 1)
        self.assertEqual(body['plan_count'], 1)

        target = DataVersion.objects.get(pk=body['id'])
        self.assertEqual(
            list(target.high_schools.values_list('code', flat=True)), [high_school.code]
        )
        self.assertEqual(target.students.get().student_no, student.student_no)
        self.assertEqual(target.choices.get().plan.high_school_id, target.high_schools.get().id)

    def test_viewer_cannot_create_version(self):
        self.as_viewer()
        response = self.post('/api/data-versions/', {'year': 2026})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'PERMISSION_DENIED')

    def test_unknown_version_reads_empty_list(self):
        response = self.client.get('/api/students/', {'data_version_id': 999999})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'count': 0, 'results': []})

    def test_invalid_version_param(self):
        response = self.client.get('/api/students/', {'data_version_id': 'abc'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('data_version_id', response.json()['field_errors'])

    def test_delete_draft_version(self):
        draft = DataVersion.objects.create(version_no='v20260101-02', year=2026)
        response = self.client.delete(f'/api/data-versions/{draft.id}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(DataVersion.objects.filter(pk=draft.id).exists())

    def test_delete_draft_version_cascades_data(self):
        draft = DataVersion.objects.create(version_no='v20260101-03', year=2026)
        high = HighSchool.objects.create(data_version=draft, code='H900', name='测试高中')
        junior = JuniorSchool.objects.create(data_version=draft, code='J900', name='测试初中')
        student = Student.objects.create(
            data_version=draft,
            student_no='S900',
            name='测试考生',
            junior_school=junior,
            total_score='600.0',
            tie_break_no=1,
        )
        plan = Plan.objects.create(
            data_version=draft,
            year=2026,
            high_school=high,
            batch=3,
            category='unified',
            initial_quota=10,
        )
        Choice.objects.create(
            data_version=draft,
            student=student,
            batch=3,
            order_no=1,
            high_school=high,
            plan=plan,
        )
        response = self.client.delete(f'/api/data-versions/{draft.id}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(DataVersion.objects.filter(pk=draft.id).exists())
        self.assertEqual(Student.objects.filter(data_version=draft).count(), 0)

    def test_delete_locked_version_conflicts(self):
        self.version.status = DataVersion.STATUS_LOCKED
        self.version.save(update_fields=['status'])
        response = self.client.delete(f'/api/data-versions/{self.version.id}/')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'CONFLICT')


class WriteWithoutVersionTests(APITestCase):
    """S3：无任何数据版本时读为空、写 409。"""

    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        cls.operator = User.objects.create_user('no-version-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)

    def setUp(self):
        self.client.force_authenticate(self.operator)

    def test_read_returns_empty(self):
        response = self.client.get('/api/high-schools/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'count': 0, 'results': []})

    def test_write_conflicts(self):
        response = self.client.post(
            '/api/high-schools/',
            {'code': 'H1', 'name': '无版本', 'school_type': 'batch3'},
            format='json',
            HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'CONFLICT')


class PermissionTests(CatalogApiTestBase):
    LIST_URLS = [
        '/api/high-schools/',
        '/api/junior-schools/',
        '/api/students/',
        '/api/plans/',
        '/api/qualifications/',
        '/api/choices/',
    ]

    def test_viewer_can_read_all_lists(self):
        self.as_viewer()
        for url in self.LIST_URLS:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertEqual(set(response.json()), {'count', 'results'}, url)

    def test_viewer_cannot_write(self):
        high_school = self.make_high_school()
        junior_school = self.make_junior_school()
        student = self.make_student(junior_school=junior_school)
        plan = self.make_plan(high_school=high_school)
        self.as_viewer()
        payloads = [
            ('/api/high-schools/', {'code': 'H9', 'name': '新高中', 'school_type': 'batch3'}),
            ('/api/junior-schools/', {'code': 'J9', 'name': '新初中'}),
            ('/api/students/', {
                'student_no': 'S9', 'name': '李四', 'junior_school_id': junior_school.id,
                'total_score': '600.0', 'tie_break_no': 1,
            }),
            ('/api/plans/', {
                'year': 2026, 'high_school_id': high_school.id, 'batch': 3,
                'category': 'unified', 'initial_quota': 10,
            }),
            ('/api/qualifications/', {
                'student_id': student.id, 'high_school_id': high_school.id, 'exam_rank': 1,
            }),
            ('/api/choices/', {
                'student_id': student.id, 'batch': 3, 'order_no': 1,
                'high_school_id': high_school.id, 'plan_id': plan.id,
            }),
        ]
        for url, payload in payloads:
            response = self.post(url, payload)
            self.assertEqual(response.status_code, 403, url)
            self.assertEqual(response.json()['code'], 'PERMISSION_DENIED', url)
        response = self.post(
            '/api/choices/bulk/',
            {'student_id': student.id, 'batch': 3, 'choices': []},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'PERMISSION_DENIED')

    def test_anonymous_read_denied(self):
        self.as_anonymous()
        response = self.client.get('/api/high-schools/')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['code'], 'UNAUTHENTICATED')

    def test_locked_version_rejects_update(self):
        high_school = self.make_high_school()
        self.version.status = DataVersion.STATUS_LOCKED
        self.version.save(update_fields=['status'])
        response = self.patch(f'/api/high-schools/{high_school.id}/', {'district': '天河区'})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'CONFLICT')
        response = self.client.delete(f'/api/high-schools/{high_school.id}/')
        self.assertEqual(response.status_code, 409)

    def test_missing_idempotency_key(self):
        payload = {'code': 'H2', 'name': '幂等高中', 'school_type': 'batch3'}
        response = self.client.post('/api/high-schools/', payload, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')
        self.assertIn('Idempotency-Key', response.json()['field_errors'])

        response = self.post('/api/high-schools/', payload)
        self.assertEqual(response.status_code, 201)


class HighSchoolApiTests(CatalogApiTestBase):
    def test_create_high_school(self):
        response = self.post(
            '/api/high-schools/',
            {'code': 'GZ01', 'name': '广州一中', 'school_type': 'batch3', 'district': '越秀区'},
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['code'], 'GZ01')
        self.assertEqual(body['name'], '广州一中')
        self.assertEqual(body['school_type'], 'batch3')
        self.assertEqual(body['district'], '越秀区')
        self.assertEqual(body['status'], 'active')
        self.assertEqual(body['data_version_id'], self.version.id)

    def test_duplicate_code_in_same_version(self):
        payload = {'code': 'GZ01', 'name': '广州一中', 'school_type': 'batch3'}
        self.assertEqual(self.post('/api/high-schools/', payload).status_code, 201)
        response = self.post(
            '/api/high-schools/', {'code': 'GZ01', 'name': '广州二中', 'school_type': 'batch3'}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')
        self.assertIn('code', response.json()['field_errors'])

    def test_keyword_filter(self):
        self.make_high_school(code='GZ01', name='广州一中')
        self.make_high_school(code='SZ01', name='深圳中学')
        response = self.client.get('/api/high-schools/', {'keyword': '广州'})
        body = response.json()
        self.assertEqual(body['count'], 1)
        self.assertEqual(len(body['results']), 1)
        self.assertEqual(body['results'][0]['code'], 'GZ01')

    def test_ordering_allowed_and_rejected(self):
        self.make_high_school(code='B02', name='B中学')
        self.make_high_school(code='A01', name='A中学')
        response = self.client.get('/api/high-schools/', {'ordering': 'name'})
        self.assertEqual(response.status_code, 200)
        names = [item['name'] for item in response.json()['results']]
        self.assertEqual(names, ['A中学', 'B中学'])

        response = self.client.get('/api/high-schools/', {'ordering': '-name'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')
        self.assertIn('ordering', response.json()['field_errors'])


class StudentApiTests(CatalogApiTestBase):
    def test_create_and_filter_students(self):
        junior = self.make_junior_school(code='J100', name='广雅初中')
        other = self.make_junior_school(code='J200', name='执信初中')
        payload = {
            'student_no': 'S100', 'name': '李雷', 'junior_school_id': junior.id,
            'total_score': '721.5', 'tie_break_no': 2, 'is_public_eligible': True,
        }
        response = self.post('/api/students/', payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['junior_school_name'], '广雅初中')
        self.make_student(student_no='S101', name='韩梅梅', junior_school=other, total_score='600.0')

        response = self.client.get('/api/students/', {'junior_school_id': junior.id})
        body = response.json()
        self.assertEqual(body['count'], 1)
        self.assertEqual(body['results'][0]['junior_school_name'], '广雅初中')

        response = self.client.get('/api/students/', {'min_score': 700})
        self.assertEqual(response.json()['count'], 1)
        response = self.client.get('/api/students/', {'max_score': 650})
        self.assertEqual(response.json()['count'], 1)

        response = self.client.get('/api/students/', {'keyword': '韩梅梅'})
        self.assertEqual(response.json()['count'], 1)
        self.assertEqual(response.json()['results'][0]['student_no'], 'S101')

    def test_pagination(self):
        junior = self.make_junior_school()
        for index in range(3):
            self.make_student(
                student_no=f'S20{index}', name=f'考生{index}',
                junior_school=junior, total_score=f'{600 + index}.0',
            )
        response = self.client.get('/api/students/', {'page_size': 2})
        body = response.json()
        self.assertEqual(body['count'], 3)
        self.assertEqual(len(body['results']), 2)
        self.assertEqual(body['results'][0]['total_score'], 602)


class PlanApiTests(CatalogApiTestBase):
    def test_batch_two_requires_junior_school(self):
        high_school = self.make_high_school()
        response = self.post(
            '/api/plans/',
            {'year': 2026, 'high_school_id': high_school.id, 'batch': 2,
             'category': 'quota', 'initial_quota': 10},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('junior_school_id', response.json()['field_errors'])

    def test_non_second_batch_rejects_junior_school(self):
        high_school = self.make_high_school()
        junior = self.make_junior_school()
        response = self.post(
            '/api/plans/',
            {'year': 2026, 'high_school_id': high_school.id, 'batch': 3,
             'category': 'unified', 'junior_school_id': junior.id, 'initial_quota': 10},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('junior_school_id', response.json()['field_errors'])

    def test_create_third_batch_plan(self):
        high_school = self.make_high_school(name='广雅中学')
        response = self.post(
            '/api/plans/',
            {'year': 2026, 'high_school_id': high_school.id, 'batch': 3,
             'category': 'unified', 'initial_quota': 200, 'control_line': '650.0'},
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['high_school_name'], '广雅中学')
        self.assertEqual(body['batch'], 3)
        self.assertEqual(body['control_line'], 650.0)

        listed = self.client.get('/api/plans/').json()['results'][0]
        self.assertEqual(listed['high_school_name'], '广雅中学')

    def test_duplicate_plan_business_key_rejected(self):
        high_school = self.make_high_school()
        payload = {'year': 2026, 'high_school_id': high_school.id, 'batch': 3,
                   'category': 'unified', 'initial_quota': 10}
        self.assertEqual(self.post('/api/plans/', payload).status_code, 201)
        response = self.post('/api/plans/', dict(payload, initial_quota=20))
        self.assertEqual(response.status_code, 400)
        self.assertIn('high_school_id', response.json()['field_errors'])

    def test_patch_plan_to_duplicate_business_key_rejected(self):
        high_school = self.make_high_school()
        self.make_plan(high_school=high_school, batch=3, category='unified')
        other = self.make_plan(high_school=high_school, batch=4, category='unified')
        response = self.patch(f'/api/plans/{other.id}/', {'batch': 3})
        self.assertEqual(response.status_code, 400)
        self.assertIn('high_school_id', response.json()['field_errors'])
        # 改到不冲突的批次仍可保存
        response = self.patch(f'/api/plans/{other.id}/', {'batch': 4, 'initial_quota': 5})
        self.assertEqual(response.status_code, 200)

    def test_create_plan_year_must_equal_version_year(self):
        high_school = self.make_high_school()
        response = self.post(
            '/api/plans/',
            {'year': 2027, 'high_school_id': high_school.id, 'batch': 3,
             'category': 'unified', 'initial_quota': 10},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('year', response.json()['field_errors'])

    def test_patch_plan_year_must_equal_version_year(self):
        plan = self.make_plan()
        url = f'/api/plans/{plan.id}/'
        response = self.patch(url, {'year': 2027})
        self.assertEqual(response.status_code, 400)
        self.assertIn('year', response.json()['field_errors'])
        plan.refresh_from_db()
        self.assertEqual(plan.year, 2026)
        # 等于版本年份时正常保存
        response = self.patch(url, {'year': 2026, 'initial_quota': plan.initial_quota})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['year'], 2026)


class QualificationApiTests(CatalogApiTestBase):
    def test_invalid_status(self):
        student = self.make_student()
        high_school = self.make_high_school()
        response = self.post(
            '/api/qualifications/',
            {'student_id': student.id, 'high_school_id': high_school.id,
             'status': 'bad', 'exam_rank': 1},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.json()['field_errors'])

    def test_duplicate_qualification(self):
        student = self.make_student()
        high_school = self.make_high_school()
        payload = {'student_id': student.id, 'high_school_id': high_school.id, 'exam_rank': 1}
        self.assertEqual(self.post('/api/qualifications/', payload).status_code, 201)
        response = self.post('/api/qualifications/', dict(payload, exam_rank=2))
        self.assertEqual(response.status_code, 400)
        self.assertIn('high_school_id', response.json()['field_errors'])

    def test_list_includes_display_names(self):
        student = self.make_student(student_no='S400')
        high_school = self.make_high_school(name='高中B')
        Qualification.objects.create(
            data_version=self.version, student=student, high_school=high_school, exam_rank=1,
        )
        response = self.client.get(
            '/api/qualifications/', {'data_version_id': self.version.id}
        )
        self.assertEqual(response.status_code, 200)
        row = response.json()['results'][0]
        self.assertEqual(row['student_no'], 'S400')
        self.assertEqual(row['student_name'], '张三')
        self.assertEqual(row['high_school_name'], '高中B')


class ChoiceApiTests(CatalogApiTestBase):
    def setUp(self):
        super().setUp()
        self.student = self.make_student(student_no='S300')
        self.high_a = self.make_high_school(code='HA', name='高中A')
        self.high_b = self.make_high_school(code='HB', name='高中B')
        self.plan_a = self.make_plan(high_school=self.high_a, batch=3)
        self.plan_b = self.make_plan(high_school=self.high_b, batch=3)

    def test_create_choice(self):
        response = self.post(
            '/api/choices/',
            {'student_id': self.student.id, 'batch': 3, 'order_no': 1,
             'high_school_id': self.high_a.id, 'plan_id': self.plan_a.id},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['high_school_id'], self.high_a.id)
        self.assertEqual(response.json()['plan_id'], self.plan_a.id)

    def test_list_includes_display_names(self):
        Choice.objects.create(
            data_version=self.version, student=self.student, batch=3, order_no=1,
            high_school=self.high_a, plan=self.plan_a,
        )
        response = self.client.get('/api/choices/', {'data_version_id': self.version.id})
        self.assertEqual(response.status_code, 200)
        row = response.json()['results'][0]
        self.assertEqual(row['student_no'], 'S300')
        self.assertEqual(row['student_name'], '张三')
        self.assertEqual(row['high_school_name'], '高中A')
        self.assertEqual(row['plan_category'], 'unified')
        self.assertIsNone(row['plan_junior_school_id'])
        self.assertIsNone(row['plan_junior_school_name'])

    def test_list_includes_plan_junior_school_for_quota(self):
        junior = self.make_junior_school(code='JQ1', name='名额初中')
        plan_q = self.make_plan(
            high_school=self.high_a, batch=2, category='quota', junior_school=junior
        )
        Choice.objects.create(
            data_version=self.version, student=self.student, batch=2, order_no=1,
            high_school=self.high_a, plan=plan_q,
        )
        response = self.client.get('/api/choices/', {'data_version_id': self.version.id})
        row = response.json()['results'][0]
        self.assertEqual(row['plan_category'], 'quota')
        self.assertEqual(row['plan_junior_school_id'], junior.id)
        self.assertEqual(row['plan_junior_school_name'], '名额初中')

    def test_duplicate_order_no(self):
        payload = {'student_id': self.student.id, 'batch': 3, 'order_no': 1,
                   'high_school_id': self.high_a.id, 'plan_id': self.plan_a.id}
        self.assertEqual(self.post('/api/choices/', payload).status_code, 201)
        payload = dict(payload, high_school_id=self.high_b.id, plan_id=self.plan_b.id)
        response = self.post('/api/choices/', payload)
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.json()['field_errors'])

    def test_plan_batch_mismatch(self):
        plan_or = self.make_plan(high_school=self.high_a, batch=4)
        response = self.post(
            '/api/choices/',
            {'student_id': self.student.id, 'batch': 3, 'order_no': 1,
             'high_school_id': self.high_a.id, 'plan_id': plan_or.id},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('plan_id', response.json()['field_errors'])

    def test_bulk_overwrites_batch(self):
        Choice.objects.create(
            data_version=self.version, student=self.student, batch=3, order_no=9,
            high_school=self.high_a, plan=self.plan_a,
        )
        response = self.post(
            '/api/choices/bulk/',
            {
                'student_id': self.student.id,
                'batch': 3,
                'choices': [
                    {'order_no': 1, 'high_school_id': self.high_a.id, 'plan_id': self.plan_a.id},
                    {'order_no': 2, 'high_school_id': self.high_b.id, 'plan_id': self.plan_b.id},
                    {'order_no': 3, 'high_school_id': self.high_a.id, 'plan_id': self.plan_a.id},
                ],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'written': 3})
        choices = Choice.objects.filter(student=self.student, batch=3).order_by('order_no')
        self.assertEqual(choices.count(), 3)
        self.assertEqual([item.order_no for item in choices], [1, 2, 3])

    def test_bulk_rejects_inconsistent_plan(self):
        response = self.post(
            '/api/choices/bulk/',
            {
                'student_id': self.student.id,
                'batch': 3,
                'choices': [
                    {'order_no': 1, 'high_school_id': self.high_b.id, 'plan_id': self.plan_a.id},
                ],
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('choices.0.high_school_id', response.json()['field_errors'])


class DetailUpdateDeleteTests(CatalogApiTestBase):
    def test_patch_single_field(self):
        high_school = self.make_high_school(district='越秀区')
        response = self.patch(f'/api/high-schools/{high_school.id}/', {'district': '天河区'})
        self.assertEqual(response.status_code, 200)
        detail = self.client.get(f'/api/high-schools/{high_school.id}/').json()
        self.assertEqual(detail['district'], '天河区')
        self.assertEqual(detail['code'], high_school.code)
        self.assertEqual(detail['name'], high_school.name)

    def test_put_full_update(self):
        high_school = self.make_high_school()
        response = self.put(
            f'/api/high-schools/{high_school.id}/',
            {'code': high_school.code, 'name': '新名称', 'school_type': 'batch4',
             'district': '海珠区', 'status': 'inactive'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['name'], '新名称')
        self.assertEqual(response.json()['status'], 'inactive')

    def test_delete_then_not_found(self):
        high_school = self.make_high_school(code='DEL1')
        response = self.client.delete(f'/api/high-schools/{high_school.id}/')
        self.assertEqual(response.status_code, 204)
        response = self.client.delete(f'/api/high-schools/{high_school.id}/')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()['code'], 'NOT_FOUND')


class IdempotencyTests(CatalogApiTestBase):
    def test_replay_returns_first_response(self):
        key = new_key()
        payload = {'code': 'IDEM1', 'name': '幂等高中', 'school_type': 'batch3'}
        first = self.post('/api/high-schools/', payload, key=key)
        second = self.post('/api/high-schools/', payload, key=key)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.json(), second.json())
        self.assertEqual(HighSchool.objects.filter(code='IDEM1').count(), 1)

    def test_same_key_different_body_conflicts(self):
        key = new_key()
        first = self.post(
            '/api/high-schools/', {'code': 'IDEM2', 'name': '甲', 'school_type': 'batch3'}, key=key
        )
        self.assertEqual(first.status_code, 201)
        second = self.post(
            '/api/high-schools/', {'code': 'IDEM3', 'name': '乙', 'school_type': 'batch3'}, key=key
        )
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json()['code'], 'CONFLICT')


class PaginationValidationTests(CatalogApiTestBase):
    def test_invalid_page(self):
        response = self.client.get('/api/high-schools/', {'page': 'abc'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('page', response.json()['field_errors'])

    def test_page_size_over_limit(self):
        response = self.client.get('/api/high-schools/', {'page_size': 201})
        self.assertEqual(response.status_code, 400)
        self.assertIn('page_size', response.json()['field_errors'])

    def test_page_size_zero(self):
        response = self.client.get('/api/high-schools/', {'page_size': 0})
        self.assertEqual(response.status_code, 400)
        self.assertIn('page_size', response.json()['field_errors'])

    def test_default_page_size_is_20(self):
        junior = self.make_junior_school()
        for index in range(25):
            self.make_student(
                student_no=f'P{index:03d}', name=f'分页{index}',
                junior_school=junior, total_score='500.0',
            )
        body = self.client.get('/api/students/').json()
        self.assertEqual(body['count'], 25)
        self.assertEqual(len(body['results']), 20)