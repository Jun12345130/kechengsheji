"""阶段四模型：数据生成任务与规则参数快照。

契约 §3.6 / §3.7 / §2.8。
"""

from django.conf import settings
from django.db import models


class DataGeneration(models.Model):
    """一次按 seed 生成模拟数据的任务记录。"""

    STATUS_SUCCEEDED = 'succeeded'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_SUCCEEDED, '成功'),
        (STATUS_FAILED, '失败'),
    ]

    data_version = models.ForeignKey(
        'catalog.DataVersion',
        on_delete=models.CASCADE,
        related_name='generations',
        verbose_name='数据版本',
    )
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES)
    seed = models.BigIntegerField('随机种子')
    scale = models.JSONField('规模参数', default=dict)
    options = models.JSONField('生成选项', default=dict)
    counts = models.JSONField('生成结果计数', default=dict)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='data_generations',
        verbose_name='操作人',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '数据生成任务'
        verbose_name_plural = verbose_name
        ordering = ['-id']

    def __str__(self):
        return f'gen#{self.id} v{self.data_version_id} seed={self.seed}'


class RuleConfig(models.Model):
    """每个数据版本一条规则参数快照（未保存时由接口实时计算默认值）。"""

    G1_MODE_MANUAL = 'manual'
    G1_MODE_TOP10 = 'top10_percent'
    G1_MODE_CHOICES = [
        (G1_MODE_MANUAL, '手动指定'),
        (G1_MODE_TOP10, '前 10% 自动生成'),
    ]

    data_version = models.OneToOneField(
        'catalog.DataVersion',
        on_delete=models.CASCADE,
        related_name='rule_config',
        verbose_name='数据版本',
    )
    city_control_line = models.DecimalField(
        '全市最低控制线', max_digits=6, decimal_places=1, default=492
    )
    g1_mode = models.CharField(
        'G₁ 生成方式', max_length=16, choices=G1_MODE_CHOICES, default=G1_MODE_TOP10
    )
    first_tier_line = models.DecimalField(
        '第一梯度线', max_digits=6, decimal_places=1, null=True, blank=True
    )
    g1_rank = models.PositiveIntegerField('截取名次', null=True, blank=True)
    student_count = models.PositiveIntegerField('参与计算考生数', default=0)
    tier_gap = models.PositiveIntegerField('梯度间隔', default=40)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '规则参数'
        verbose_name_plural = verbose_name
        ordering = ['-id']

    def __str__(self):
        return f'rule v{self.data_version_id} {self.g1_mode}'