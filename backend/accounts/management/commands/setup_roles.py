"""一键初始化五角色账号与分组（可重复执行）。"""

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.permissions import ROLE_ADMIN, ROLE_GROUP_NAMES, ROLE_LABELS

DEFAULT_PASSWORD = '123456'
ROLE_ACCOUNTS = (
    ('admin', ROLE_ADMIN, True),
    ('viewer', 'viewer', False),
    ('data_admin', 'data_admin', False),
    ('rule_manager', 'rule_manager', False),
    ('run_manager', 'run_manager', False),
)


class Command(BaseCommand):
    help = (
        '创建/修复五角色账号与分组：admin、viewer、data_admin、rule_manager、run_manager。'
        '旧的 operator 账号会被改名为 run_manager 并保留密码。'
    )

    def add_arguments(self, parser):
        parser.add_argument('--password', default=DEFAULT_PASSWORD, help='新建账号的初始密码（默认 123456）')
        parser.add_argument(
            '--reset-passwords',
            action='store_true',
            help='把五个演示账号的密码统一重置为 --password（含 viewer/run_manager）；答辩前可按需使用',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options['password']
        reset = options['reset_passwords']

        groups = {
            name: Group.objects.get_or_create(name=name)[0] for name in ROLE_GROUP_NAMES
        }

        # 旧 operator 账号平滑改名为 run_manager，避免丢失原密码与历史 Token。
        if not User.objects.filter(username='run_manager').exists():
            legacy = User.objects.filter(username='operator').first()
            if legacy is not None:
                legacy.username = 'run_manager'
                legacy.save(update_fields=['username'])
                self.stdout.write('旧账号 operator 已改名为 run_manager（保留原密码）。')

        for username, role, is_superuser in ROLE_ACCOUNTS:
            user = User.objects.filter(username=username).first()
            created = user is None
            if created:
                user = User(username=username, email='', is_active=True)
                user.set_password(password)
            if is_superuser:
                user.is_staff = True
                user.is_superuser = True
            else:
                user.is_staff = False
                user.is_superuser = False
            if reset or created:
                user.set_password(password)
            user.save()
            user.groups.set([groups[role]])
            label = ROLE_LABELS.get(role, role)
            state = '已创建' if created else '已同步'
            self.stdout.write(f'{username:<12} {label:<12} {state}')

        # 清理历史 operator 组（账号已迁走）。
        legacy_group = Group.objects.filter(name='operator').first()
        if legacy_group is not None and not legacy_group.user_set.exists():
            legacy_group.delete()
            self.stdout.write('历史分组 operator 已清理。')

        self.stdout.write(self.style.SUCCESS('五角色账号与分组初始化完成。'))
        self.stdout.write('提示：新建账号初始密码为 --password 的值（默认 123456）；已有账号密码不会被改动，'
                          '忘记密码请加 --reset-passwords 统一重置。')
        self.stdout.write('提示：请从前端 http://localhost:5173/ 登录；Django Admin（/admin/）仅 admin 可登录。')
