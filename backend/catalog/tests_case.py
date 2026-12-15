"""seed_case_data 管理命令测试：滑档案例数据集的规模、血缘与幂等。"""

from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from catalog.management.commands.seed_case_data import CHOICES, PLANS, STUDENTS
from catalog.models import Choice, DataVersion, Student
from simulation.models import RuleConfig

BEFORE = 'vcase-before'
AFTER = 'vcase-after'


def run_seed(*args):
    return call_command('seed_case_data', *args, stdout=StringIO())


class SeedCaseDataTests(TestCase):
    def test_creates_same_lineage_version_pair(self):
        run_seed()

        before = DataVersion.objects.get(version_no=BEFORE)
        after = DataVersion.objects.get(version_no=AFTER)
        self.assertEqual(before.status, DataVersion.STATUS_LOCKED)
        self.assertEqual(after.status, DataVersion.STATUS_LOCKED)
        self.assertFalse(before.is_derived)
        self.assertTrue(after.is_derived)
        self.assertEqual(after.source_version_id, before.id)
        self.assertEqual(after.lineage_root_id, before.id)
        self.assertTrue(before.same_lineage(after))

    def test_scale_is_small_enough_for_demo(self):
        run_seed()
        before = DataVersion.objects.get(version_no=BEFORE)

        self.assertEqual(before.students.count(), len(STUDENTS))
        self.assertTrue(12 <= len(STUDENTS) <= 20)
        self.assertEqual(before.junior_schools.count(), 2)
        self.assertEqual(before.high_schools.count(), 4)
        self.assertEqual(before.plans.count(), len(PLANS))
        self.assertEqual(before.choices.count(), len(CHOICES))
        self.assertEqual(before.qualifications.count(), 1)
        quotas = list(before.plans.values_list('initial_quota', flat=True))
        self.assertTrue(all(1 <= quota <= 3 for quota in quotas))

    def test_rules_are_copied_to_derived_version(self):
        run_seed()
        before = DataVersion.objects.get(version_no=BEFORE)
        after = DataVersion.objects.get(version_no=AFTER)

        config = RuleConfig.objects.get(data_version=before)
        self.assertEqual(config.city_control_line, 600)
        self.assertEqual(config.first_tier_line, 720)
        self.assertEqual(config.tier_gap, 40)
        self.assertEqual(config.student_count, len(STUDENTS))
        copied = RuleConfig.objects.get(data_version=after)
        self.assertEqual(copied.city_control_line, config.city_control_line)
        self.assertEqual(copied.first_tier_line, config.first_tier_line)
        self.assertEqual(copied.tier_gap, config.tier_gap)
        self.assertEqual(copied.g1_mode, config.g1_mode)

    def test_only_adjusted_student_choice_changes(self):
        run_seed()
        before = DataVersion.objects.get(version_no=BEFORE)
        after = DataVersion.objects.get(version_no=AFTER)

        def snapshot(version):
            rows = {}
            for choice in Choice.objects.filter(data_version=version).select_related(
                'student', 'high_school', 'plan'
            ):
                rows.setdefault(choice.student.student_no, []).append(
                    (choice.batch, choice.order_no, choice.high_school.code)
                )
            return {key: sorted(value) for key, value in rows.items()}

        before_rows = snapshot(before)
        after_rows = snapshot(after)
        self.assertEqual(set(before_rows), set(after_rows))
        changed = [key for key in before_rows if before_rows[key] != after_rows[key]]
        self.assertEqual(changed, ['A002'])
        self.assertEqual(before_rows['A002'], [(3, 2, 'CH02')])
        self.assertEqual(after_rows['A002'], [(3, 1, 'CH02')])

    def test_second_run_without_reset_is_rejected(self):
        run_seed()
        with self.assertRaises(CommandError):
            run_seed()
        self.assertEqual(DataVersion.objects.filter(version_no__in=[BEFORE, AFTER]).count(), 2)

    def test_reset_rebuilds_same_scale(self):
        run_seed()
        first = DataVersion.objects.get(version_no=BEFORE)
        students = list(first.students.order_by('student_no').values_list('student_no', 'total_score'))

        run_seed('--reset')
        self.assertEqual(DataVersion.objects.filter(version_no=BEFORE).count(), 1)
        self.assertEqual(DataVersion.objects.filter(version_no=AFTER).count(), 1)
        rebuilt = DataVersion.objects.get(version_no=BEFORE)
        self.assertEqual(
            list(rebuilt.students.order_by('student_no').values_list('student_no', 'total_score')),
            students,
        )
        self.assertEqual(Student.objects.filter(data_version__version_no=BEFORE).count(), len(STUDENTS))