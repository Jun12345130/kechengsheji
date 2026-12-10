"""按固定 seed 重建可复现的演示数据版本（六类基础数据 + 规则快照）。

用法：
    python manage.py seed_demo_data
    python manage.py seed_demo_data --version-no v-demo-seed --students 120

命令幂等：同一 version_no 重复执行会清空并按相同 seed 重建，结果一致。
已锁定的数据版本不允许重建。
"""

from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError

from catalog.models import DataVersion
from simulation.models import RuleConfig
from simulation.services import (
    DEFAULT_CITY_CONTROL_LINE,
    DEFAULT_TIER_GAP,
    generate_data,
    resolve_rule_values,
)


class Command(BaseCommand):
    help = '按固定 seed 重建演示数据版本（幂等，可重复执行）'

    def add_arguments(self, parser):
        parser.add_argument('--version-no', default='v-demo-seed', help='数据版本号')
        parser.add_argument('--year', type=int, default=2026, help='招生年份')
        parser.add_argument('--seed', type=int, default=20261201, help='随机种子')
        parser.add_argument('--junior-schools', type=int, default=4, help='初中数量')
        parser.add_argument('--high-schools', type=int, default=6, help='高中数量')
        parser.add_argument('--batch3-schools', type=int, default=4, help='第三批高中数量')
        parser.add_argument('--students', type=int, default=120, help='考生数量')
        parser.add_argument('--quota-per-junior', type=int, default=10, help='每初中名额基数')

    def handle(self, *args, **options):
        batch3_count = options['batch3_schools']
        high_count = options['high_schools']
        if batch3_count < 0 or batch3_count > high_count:
            raise CommandError('batch3-schools 必须在 0 到 high-schools 之间')

        version, created = DataVersion.objects.get_or_create(
            version_no=options['version_no'],
            defaults={'year': options['year'], 'status': DataVersion.STATUS_DRAFT},
        )
        if not created:
            if version.status == DataVersion.STATUS_LOCKED:
                raise CommandError(f'数据版本 {version.version_no} 已锁定，不能重建')
            if version.year != options['year']:
                raise CommandError(
                    f'数据版本 {version.version_no} 已存在且年份为 {version.year}，'
                    f'与 --year {options["year"]} 不一致'
                )

        scale = {
            'junior_schools': options['junior_schools'],
            'high_schools': high_count,
            'students': options['students'],
        }
        gen_options = {
            'batch3_school_count': batch3_count,
            'batch4_school_count': high_count - batch3_count,
            'quota_per_junior': options['quota_per_junior'],
        }
        generation = generate_data(version, options['seed'], scale, gen_options)

        result = resolve_rule_values(
            DEFAULT_CITY_CONTROL_LINE, 'top10_percent', None, DEFAULT_TIER_GAP, version
        )
        RuleConfig.objects.update_or_create(
            data_version=version,
            defaults={
                'city_control_line': DEFAULT_CITY_CONTROL_LINE,
                'g1_mode': 'top10_percent',
                'first_tier_line': Decimal(str(result['first_tier_line']))
                if result['first_tier_line'] is not None
                else None,
                'g1_rank': result['g1_rank'],
                'student_count': result['student_count'],
                'tier_gap': DEFAULT_TIER_GAP,
            },
        )

        counts = generation.counts
        self.stdout.write(
            self.style.SUCCESS(
                f'演示数据已重建：{version.version_no}（{"新建" if created else "复用"}）'
            )
        )
        self.stdout.write(
            '  数据量：'
            f'初中 {counts["junior_schools"]}，高中 {counts["high_schools"]}，'
            f'考生 {counts["students"]}，计划 {counts["plans"]}，'
            f'资格 {counts["qualifications"]}，志愿 {counts["choices"]}'
        )
        self.stdout.write(
            f'  规则：控制线 {result["city_control_line"]}，G₁ {result["first_tier_line"]}，'
            f'梯度线 {result["tier_lines"]}'
        )