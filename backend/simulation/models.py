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

    APPROVAL_APPROVED = 'approved'
    APPROVAL_PENDING = 'pending'
    APPROVAL_REJECTED = 'rejected'
    APPROVAL_CHOICES = [
        (APPROVAL_APPROVED, '已审批'),
        (APPROVAL_PENDING, '待审批'),
        (APPROVAL_REJECTED, '已驳回'),
    ]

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
    # 规则审批：生效值 = city_control_line + first_tier_line + tier_lines 等；
    # rule_manager 保存时只写入 pending_* 并置 pending，run_manager/admin 审批后才生效。
    approval_status = models.CharField(
        '审批状态', max_length=16, choices=APPROVAL_CHOICES, default=APPROVAL_APPROVED
    )
    has_approved = models.BooleanField('存在已审批生效规则', default=True)
    pending_city_control_line = models.DecimalField(
        '待审批全市最低控制线', max_digits=6, decimal_places=1, null=True, blank=True
    )
    pending_g1_mode = models.CharField(
        '待审批 G₁ 生成方式', max_length=16, choices=G1_MODE_CHOICES, null=True, blank=True
    )
    pending_first_tier_line = models.DecimalField(
        '待审批第一梯度线', max_digits=6, decimal_places=1, null=True, blank=True
    )
    pending_g1_rank = models.PositiveIntegerField('待审批截取名次', null=True, blank=True)
    pending_student_count = models.PositiveIntegerField('待审批参与计算考生数', null=True, blank=True)
    pending_tier_gap = models.PositiveIntegerField('待审批梯度间隔', null=True, blank=True)
    pending_tier_lines = models.JSONField('待审批完整梯度线', null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_rule_configs',
        verbose_name='提交人',
    )
    submitted_at = models.DateTimeField('提交时间', null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_rule_configs',
        verbose_name='审批人',
    )
    reviewed_at = models.DateTimeField('审批时间', null=True, blank=True)
    review_note = models.CharField('审批意见', max_length=200, blank=True, default='')
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_rule_configs',
        verbose_name='最后修改人',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '规则参数'
        verbose_name_plural = verbose_name
        ordering = ['-id']

    def __str__(self):
        return f'rule v{self.data_version_id} {self.g1_mode}'


class RuleChangeLog(models.Model):
    """规则参数变更审计：提交审批、审批通过、驳回、管理员直接保存。"""

    ACTION_SUBMIT = 'submit'
    ACTION_APPROVE = 'approve'
    ACTION_REJECT = 'reject'
    ACTION_SAVE = 'save'
    ACTION_CHOICES = [
        (ACTION_SUBMIT, '提交审批'),
        (ACTION_APPROVE, '审批通过'),
        (ACTION_REJECT, '驳回'),
        (ACTION_SAVE, '管理员直接保存'),
    ]

    data_version = models.ForeignKey(
        'catalog.DataVersion',
        on_delete=models.CASCADE,
        related_name='rule_change_logs',
        verbose_name='数据版本',
    )
    action = models.CharField('操作', max_length=16, choices=ACTION_CHOICES)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rule_change_logs',
        verbose_name='操作人',
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_rule_change_logs',
        verbose_name='审批人',
    )
    note = models.CharField('说明', max_length=200, blank=True, default='')
    before = models.JSONField('变更前生效值', default=dict)
    after = models.JSONField('变更后取值', default=dict)
    created_at = models.DateTimeField('操作时间', auto_now_add=True)

    class Meta:
        verbose_name = '规则参数变更记录'
        verbose_name_plural = verbose_name
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'rule-log#{self.id} v{self.data_version_id} {self.action}'
