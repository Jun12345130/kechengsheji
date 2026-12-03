"""导入任务记录：dry_run 与正式导入都会留痕。"""

from django.conf import settings
from django.db import models


class ImportJob(models.Model):
    ENTITY_CHOICES = [
        ('high_schools', '高中'),
        ('junior_schools', '初中'),
        ('students', '考生'),
        ('plans', '招生计划'),
        ('qualifications', '自主招生资格'),
        ('choices', '志愿'),
    ]

    STATUS_VALIDATED = 'validated'
    STATUS_SUCCESS = 'success'
    STATUS_PARTIAL = 'partial_success'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_VALIDATED, '已校验'),
        (STATUS_SUCCESS, '成功'),
        (STATUS_PARTIAL, '部分成功'),
        (STATUS_FAILED, '失败'),
    ]

    data_version = models.ForeignKey(
        'catalog.DataVersion',
        on_delete=models.CASCADE,
        related_name='import_jobs',
        verbose_name='数据版本',
    )
    entity = models.CharField('导入类型', max_length=32, choices=ENTITY_CHOICES)
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES)
    dry_run = models.BooleanField('仅校验', default=True)
    total = models.PositiveIntegerField('数据行数', default=0)
    valid = models.PositiveIntegerField('合法行数', default=0)
    invalid = models.PositiveIntegerField('非法行数', default=0)
    imported = models.PositiveIntegerField('入库行数', default=0)
    skipped = models.PositiveIntegerField('跳过行数', default=0)
    errors = models.JSONField('逐行错误', default=list, blank=True)
    filename = models.CharField('文件名', max_length=255, blank=True, default='')
    file_size = models.PositiveIntegerField('文件字节数', default=0)
    content_sha256 = models.CharField('文件摘要', max_length=64, blank=True, default='')
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='import_jobs',
        verbose_name='操作人',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '导入记录'
        verbose_name_plural = verbose_name
        ordering = ['-id']

    def __str__(self):
        return f'{self.get_entity_display()} #{self.id} {self.status}'