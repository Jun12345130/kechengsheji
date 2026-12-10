"""seed_demo_data 管理命令测试（V183：演示数据可由脚本重建）。"""

from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from catalog.models import DataVersion
from simulation.models import RuleConfig

SEED_ARGS = [
    '--version-no', 'v-test-seed',
    '--students', '30',
    '--junior-schools', '2',
    '--high-schools', '3',
    '--batch3-schools', '2',
    '--quota-per-junior', '5',
]


class SeedDemoDataTests(TestCase):
    def test_creates_version_with_data_and_rule(self):
        call_command('seed_demo_data', *SEED_ARGS, stdout=StringIO())

        version = DataVersion.objects.get(version_no='v-test-seed')
        self.assertEqual(version.status, DataVersion.STATUS_DRAFT)
        self.assertEqual(version.students.count(), 30)
        self.assertEqual(version.junior_schools.count(), 2)
        self.assertEqual(version.high_schools.count(), 3)
        self.assertGreater(version.plans.count(), 0)
        self.assertGreater(version.qualifications.count(), 0)
        self.assertGreater(version.choices.count(), 0)

        config = RuleConfig.objects.get(data_version=version)
        self.assertEqual(config.g1_mode, 'top10_percent')
        self.assertIsNotNone(config.first_tier_line)

    def test_rebuild_is_idempotent(self):
        def snapshot():
            version = DataVersion.objects.get(version_no='v-test-seed')
            students = list(version.students.order_by('student_no').values_list('student_no', 'total_score'))
            return students

        call_command('seed_demo_data', *SEED_ARGS, stdout=StringIO())
        first = snapshot()
        call_command('seed_demo_data', *SEED_ARGS, stdout=StringIO())

        self.assertEqual(DataVersion.objects.filter(version_no='v-test-seed').count(), 1)
        self.assertEqual(snapshot(), first)

    def test_refuses_locked_version(self):
        DataVersion.objects.create(
            version_no='v-test-seed', year=2026, status=DataVersion.STATUS_LOCKED
        )
        with self.assertRaises(CommandError):
            call_command('seed_demo_data', *SEED_ARGS, stdout=StringIO())