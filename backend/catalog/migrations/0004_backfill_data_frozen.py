from django.db import migrations
from django.utils import timezone


def backfill_data_frozen(apps, schema_editor):
    """历史已锁定版本视为已冻结，保证旧运行与预检行为不变。"""
    DataVersion = apps.get_model('catalog', 'DataVersion')
    DataVersion.objects.filter(status='locked').update(
        data_frozen=True,
        data_frozen_at=timezone.now(),
        freeze_note='历史锁定版本自动冻结',
    )


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('catalog', '0003_dataversion_data_frozen_dataversion_data_frozen_at_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_data_frozen, reverse_noop),
    ]
