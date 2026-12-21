"""阶段三导入接口测试（覆盖 V64–V84 的核心行为）。"""

import uuid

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
)

from .models import ImportJob
from .specs import columns_of

TEST_PASSWORD = 'Course@2026test'


def new_key():
    return uuid.uuid4().hex


def csv_text(*lines):
    return '\r\n'.join(lines) + '\r\n'


class ImportApiTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        operator_group = Group.objects.create(name='operator')
        viewer_group = Group.objects.create(name='viewer')
        cls.operator = User.objects.create_user('import-operator', password=TEST_PASSWORD)
        cls.operator.groups.add(operator_group)
        cls.viewer = User.objects.create_user('import-viewer', password=TEST_PASSWORD)
        cls.viewer.groups.add(viewer_group)

        cls.version = DataVersion.objects.create(version_no='v20260301-01', year=2026)
        cls.locked_version = DataVersion.objects.create(
            version_no='v20260301-02', year=2026, status='locked'
        )
        cls.other_version = DataVersion.objects.create(version_no='v20260301-03', year=2026)

        cls.hs3 = HighSchool.objects.create(
            data_version=cls.version, code='H001', name='第三批高中', school_type='batch3'
        )
        cls.hs4 = HighSchool.objects.create(
            data_version=cls.version, code='H004', name='第四批高中', school_type='batch4'
        )
        cls.junior = JuniorSchool.objects.create(
            data_version=cls.version, code='J001', name='测试初中'
        )
        cls.student = Student.objects.create(
            data_version=cls.version,
            student_no='S001',
            name='张三',
            junior_school=cls.junior,
            total_score='600.0',
            tie_break_no=1,
        )
        cls.plan = Plan.objects.create(
            data_version=cls.version,
            year=2026,
            high_school=cls.hs3,
            batch=3,
            category='unified',
            initial_quota=10,
        )

    def setUp(self):
        self.as_operator()

    def as_operator(self):
        self.client.force_authenticate(self.operator)

    def as_viewer(self):
        self.client.force_authenticate(self.viewer)

    def as_anonymous(self):
        self.client.force_authenticate(None)

    def upload(self, entity, content, dry_run=False, version=None, key=None,
               filename='data.csv', encoding='utf-8-sig'):
        if isinstance(content, str):
            raw = content.encode(encoding)
        else:
            raw = content
        upload_file = SimpleUploadedFile(filename, raw, content_type='text/csv')
        data = {
            'entity': entity,
            'data_version_id': str((version or self.version).id),
            'dry_run': 'true' if dry_run else 'false',
            'file': upload_file,
        }
        return self.client.post(
            '/api/imports/', data, format='multipart',
            HTTP_IDEMPOTENCY_KEY=key or new_key(),
        )


class TemplateTest(ImportApiTestBase):
    def test_template_requires_auth(self):
        self.as_anonymous()
        response = self.client.get('/api/imports/templates/students/')
        self.assertEqual(response.status_code, 401)

    def test_template_viewer_allowed(self):
        self.as_viewer()
        response = self.client.get('/api/imports/templates/students/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/csv', response['Content-Type'])
        self.assertIn('template_students.csv', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))

    def test_all_six_templates(self):
        self.as_viewer()
        for entity in [
            'high_schools', 'junior_schools', 'students', 'plans', 'qualifications', 'choices',
        ]:
            response = self.client.get(f'/api/imports/templates/{entity}/')
            self.assertEqual(response.status_code, 200, entity)
            self.assertIn(f'template_{entity}.csv', response['Content-Disposition'])
            text = response.content.decode('utf-8-sig')
            self.assertEqual(text.strip().splitlines()[0].split(','), columns_of(entity))

    def test_template_invalid_entity(self):
        response = self.client.get('/api/imports/templates/unknown/')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')
        self.assertIn('entity', response.data['field_errors'])


class ImportGuardTest(ImportApiTestBase):
    def test_requires_idempotency_key(self):
        content = csv_text('code,name,school_type', 'H901,新高中,batch3')
        upload_file = SimpleUploadedFile('data.csv', content.encode('utf-8-sig'))
        response = self.client.post(
            '/api/imports/',
            {'entity': 'high_schools', 'data_version_id': str(self.version.id),
             'dry_run': 'true', 'file': upload_file},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('Idempotency-Key', response.data['field_errors'])

    def test_requires_file(self):
        response = self.client.post(
            '/api/imports/',
            {'entity': 'high_schools', 'data_version_id': str(self.version.id)},
            format='multipart', HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('file', response.data['field_errors'])

    def test_rejects_non_csv(self):
        response = self.upload(
            'high_schools', b'not a csv', filename='data.xlsx'
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'UNSUPPORTED_FORMAT')

    def test_requires_data_version(self):
        content = csv_text('code,name,school_type', 'H901,新高中,batch3')
        upload_file = SimpleUploadedFile('data.csv', content.encode('utf-8-sig'))
        response = self.client.post(
            '/api/imports/',
            {'entity': 'high_schools', 'dry_run': 'true', 'file': upload_file},
            format='multipart', HTTP_IDEMPOTENCY_KEY=new_key(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('data_version_id', response.data['field_errors'])

    def test_unknown_version(self):
        response = self.upload(
            'high_schools', csv_text('code,name,school_type', 'H901,新高中,batch3'),
            version=type('V', (), {'id': 999999})(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('data_version_id', response.data['field_errors'])

    def test_invalid_entity(self):
        response = self.upload('unknown', csv_text('code', 'H901'))
        self.assertEqual(response.status_code, 400)
        self.assertIn('entity', response.data['field_errors'])

    def test_viewer_forbidden(self):
        self.as_viewer()
        response = self.upload(
            'high_schools', csv_text('code,name,school_type', 'H901,新高中,batch3')
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'PERMISSION_DENIED')

    def test_anonymous_forbidden(self):
        self.as_anonymous()
        response = self.upload(
            'high_schools', csv_text('code,name,school_type', 'H901,新高中,batch3')
        )
        self.assertEqual(response.status_code, 401)

    def test_locked_version_rejected(self):
        response = self.upload(
            'high_schools', csv_text('code,name,school_type', 'H901,新高中,batch3'),
            version=self.locked_version,
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'DATA_VERSION_LOCKED')


class HighSchoolImportTest(ImportApiTestBase):
    def test_dry_run_valid(self):
        content = csv_text(
            'code,name,school_type', 'H901,新高中一,batch3', 'H902,新高中二,batch4',
        )
        response = self.upload('high_schools', content, dry_run=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'validated')
        self.assertEqual(response.data['total'], 2)
        self.assertEqual(response.data['imported'], 0)
        self.assertEqual(response.data['valid'], 2)
        self.assertEqual(HighSchool.objects.filter(code__startswith='H9').count(), 0)

    def test_dry_run_reports_row_errors(self):
        content = csv_text(
            'code,name,school_type', 'H901,新高中,batch3', 'H902,,bad_type',
        )
        response = self.upload('high_schools', content, dry_run=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'validated')
        self.assertEqual(response.data['valid'], 1)
        self.assertEqual(response.data['invalid'], 1)
        error = response.data['errors'][0]
        self.assertEqual(error['row'], 3)
        self.assertEqual(error['field'], 'name')
        self.assertEqual(error['code'], 'REQUIRED')
        self.assertIn('raw', error)

    def test_commit_partial_success(self):
        content = csv_text(
            'code,name,school_type', 'H001,重复高中,batch3', 'H901,新高中,batch4',
        )
        response = self.upload('high_schools', content, dry_run=False)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['status'], 'partial_success')
        self.assertEqual(response.data['imported'], 1)
        self.assertEqual(response.data['skipped'], 1)
        self.assertEqual(response.data['imported'] + response.data['skipped'],
                         response.data['total'])
        self.assertTrue(HighSchool.objects.filter(code='H901').exists())

    def test_all_invalid_returns_422(self):
        content = csv_text('code,name,school_type', 'H901,,batch3')
        response = self.upload('high_schools', content)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'IMPORT_NO_VALID_ROWS')
        self.assertEqual(response.data['detail']['invalid'], 1)
        self.assertFalse(HighSchool.objects.filter(code='H901').exists())
        self.assertEqual(ImportJob.objects.count(), 1)

    def test_missing_required_column(self):
        response = self.upload('high_schools', csv_text('code,name', 'H901,新高中'))
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'IMPORT_BAD_HEADER')
        self.assertIn('school_type', response.data['field_errors'])

    def test_duplicate_header(self):
        response = self.upload(
            'high_schools', csv_text('code,name,name', 'H901,新高中,重复')
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'IMPORT_BAD_HEADER')

    def test_gbk_encoding(self):
        content = csv_text('code,name,school_type', 'H901,中文高中,batch3')
        response = self.upload('high_schools', content, dry_run=True, encoding='gbk')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['valid'], 1)

    def test_bad_encoding(self):
        response = self.upload('high_schools', b'\xff\xff\xff\xff')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'IMPORT_BAD_ENCODING')

    def test_blank_lines_ignored(self):
        content = 'code,name,school_type\r\n\r\nH901,新高中,batch3\r\n\r\n'
        response = self.upload('high_schools', content, dry_run=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)


class IdempotencyTest(ImportApiTestBase):
    def test_replay_same_file(self):
        key = new_key()
        content = csv_text('code,name,school_type', 'H901,新高中,batch3')
        first = self.upload('high_schools', content, key=key)
        second = self.upload('high_schools', content, key=key)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.data['import_id'], second.data['import_id'])
        self.assertEqual(HighSchool.objects.filter(code='H901').count(), 1)
        self.assertEqual(ImportJob.objects.count(), 1)

    def test_conflict_different_file(self):
        key = new_key()
        self.upload('high_schools', csv_text('code,name,school_type', 'H901,新高中,batch3'), key=key)
        response = self.upload(
            'high_schools', csv_text('code,name,school_type', 'H902,另一高中,batch3'), key=key
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'CONFLICT')


class ImportDetailTest(ImportApiTestBase):
    def test_detail(self):
        response = self.upload(
            'high_schools', csv_text('code,name,school_type', 'H901,新高中,batch3')
        )
        import_id = response.data['import_id']
        detail = self.client.get(f'/api/imports/{import_id}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['import_id'], import_id)
        self.assertEqual(detail.data['entity'], 'high_schools')
        self.assertEqual(detail.data['filename'], 'data.csv')
        self.assertIn('created_at', detail.data)

    def test_detail_not_found(self):
        response = self.client.get('/api/imports/999999/')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data['code'], 'NOT_FOUND')


class RelatedEntityImportTest(ImportApiTestBase):
    def test_student_missing_junior(self):
        content = csv_text(
            'student_no,name,junior_school_code,total_score,tie_break_no',
            'S901,李四,J999,600,1',
        )
        response = self.upload('students', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'IMPORT_NO_VALID_ROWS')
        self.assertEqual(response.data['detail']['errors'][0]['code'], 'REF_NOT_FOUND')

    def test_student_duplicate_in_version(self):
        content = csv_text(
            'student_no,name,junior_school_code,total_score,tie_break_no',
            'S001,张三,J001,600,2',
        )
        response = self.upload('students', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['detail']['errors'][0]['code'], 'DUPLICATE_IN_VERSION')

    def test_student_invalid_score(self):
        content = csv_text(
            'student_no,name,junior_school_code,total_score,tie_break_no',
            'S902,王五,J001,800,1',
        )
        response = self.upload('students', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['detail']['errors'][0]['code'], 'INVALID_SCORE')

    def test_plan_batch_rules(self):
        content = csv_text(
            'year,high_school_code,batch,category,initial_quota,junior_school_code',
            '2026,H001,2,quota,10,',
            '2026,H001,3,unified,10,J001',
            '2026,H001,4,unified,10,',
        )
        response = self.upload('plans', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        detail = response.data['detail']
        self.assertEqual(detail['valid'], 0)
        self.assertEqual(detail['invalid'], 3)
        self.assertTrue(all(item['code'] == 'BATCH_RULE' for item in detail['errors']))

    def test_plan_commit_valid(self):
        content = csv_text(
            'year,high_school_code,batch,category,initial_quota',
            '2026,H004,4,unified,20',
        )
        response = self.upload('plans', content)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Plan.objects.filter(high_school=self.hs4, batch=4).exists())

    def test_plan_year_must_match_version_year(self):
        content = csv_text(
            'year,high_school_code,batch,category,initial_quota',
            '2027,H004,4,unified,20',
        )
        response = self.upload('plans', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        error = response.data['detail']['errors'][0]
        self.assertEqual(error['code'], 'YEAR_MISMATCH')
        self.assertEqual(error['field'], 'year')

    def test_qualification_duplicate_pair(self):
        content = csv_text(
            'student_no,high_school_code,exam_rank',
            'S001,H001,3',
            'S001,H001,5',
        )
        response = self.upload('qualifications', content, dry_run=True)
        self.assertEqual(response.data['valid'], 1)
        self.assertEqual(response.data['errors'][0]['code'], 'DUPLICATE_IN_FILE')

    def test_choice_plan_not_found(self):
        content = csv_text(
            'student_no,batch,order_no,high_school_code,plan_category',
            'S001,3,1,H004,unified',
        )
        response = self.upload('choices', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['detail']['errors'][0]['code'], 'PLAN_NOT_FOUND')

    def test_choice_limit(self):
        content = csv_text(
            'student_no,batch,order_no,high_school_code,plan_category',
            'S001,1,2,H001,self_recruit',
        )
        response = self.upload('choices', content, dry_run=True)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['detail']['errors'][0]['code'], 'CHOICE_LIMIT_EXCEEDED')

    def test_choice_commit_success(self):
        content = csv_text(
            'student_no,batch,order_no,high_school_code,plan_category',
            'S001,3,1,H001,unified',
        )
        response = self.upload('choices', content)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['imported'], 1)
        self.assertTrue(Choice.objects.filter(student=self.student, plan=self.plan).exists())

    def test_other_version_isolated(self):
        content = csv_text('code,name,school_type', 'H901,新高中,batch3')
        response = self.upload('high_schools', content, version=self.other_version)
        self.assertEqual(response.status_code, 201)
        self.assertFalse(HighSchool.objects.filter(data_version=self.version, code='H901').exists())
        self.assertTrue(HighSchool.objects.filter(data_version=self.other_version, code='H901').exists())