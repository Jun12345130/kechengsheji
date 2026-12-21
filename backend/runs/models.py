"""阶段五：投档运行相关模型（契约 §2.9–§2.18）。"""

from django.conf import settings
from django.db import models

from catalog.models import DataVersion, HighSchool, JuniorSchool, Plan, Student, Choice


class Run(models.Model):
    """一次投档运行。输入数据版本在运行时冻结并锁定。"""

    MODE_ALL = 'all'
    MODE_BY_BATCH = 'by_batch'
    MODE_CHOICES = [(MODE_ALL, '一次跑完'), (MODE_BY_BATCH, '按批执行')]

    STATUS_DRAFT = 'draft'
    STATUS_VALIDATING = 'validating'
    STATUS_READY = 'ready'
    STATUS_QUEUED = 'queued'
    STATUS_RUNNING = 'running'
    STATUS_SUCCEEDED = 'succeeded'
    STATUS_FAILED = 'failed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_DRAFT, '已创建'),
        (STATUS_VALIDATING, '预检中'),
        (STATUS_READY, '预检通过'),
        (STATUS_QUEUED, '排队中'),
        (STATUS_RUNNING, '执行中'),
        (STATUS_SUCCEEDED, '已完成'),
        (STATUS_FAILED, '失败'),
        (STATUS_CANCELLED, '已取消'),
    ]
    ACTIVE_STATUSES = (
        STATUS_DRAFT,
        STATUS_VALIDATING,
        STATUS_READY,
        STATUS_QUEUED,
        STATUS_RUNNING,
    )
    FINISHED_STATUSES = (STATUS_SUCCEEDED, STATUS_FAILED, STATUS_CANCELLED)

    run_no = models.CharField(max_length=32, unique=True)
    data_version = models.ForeignKey(DataVersion, on_delete=models.PROTECT, related_name='runs')
    mode = models.CharField(max_length=16, choices=MODE_CHOICES, default=MODE_ALL)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    current_batch = models.PositiveSmallIntegerField(null=True, blank=True)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )

    # 创建运行时冻结的规则快照：city_control_line/g1_mode/first_tier_line/tier_gap/tier_lines/student_count
    rules = models.JSONField(default=dict, blank=True)

    precheck_passed = models.BooleanField(default=False)
    precheck_checked_at = models.DateTimeField(null=True, blank=True)
    precheck_report = models.JSONField(default=dict, blank=True)

    total_students = models.PositiveIntegerField(default=0)
    processed_students = models.PositiveIntegerField(default=0)
    admitted_count = models.PositiveIntegerField(default=0)
    current_tier = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    current_choice_order = models.PositiveSmallIntegerField(null=True, blank=True)

    cancel_requested = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = '投档运行'
        verbose_name_plural = '投档运行'

    def __str__(self):
        return self.run_no

    @property
    def is_active(self):
        return self.status in self.ACTIVE_STATUSES


class RunBatch(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_RUNNING = 'running'
    STATUS_COMPLETED = 'completed'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_PENDING, '未开始'),
        (STATUS_RUNNING, '进行中'),
        (STATUS_COMPLETED, '已完成'),
        (STATUS_FAILED, '失败'),
    ]

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='batches')
    batch = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    admitted_count = models.PositiveIntegerField(default=0)
    remaining_quota = models.IntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['batch']
        unique_together = [('run', 'batch')]
        verbose_name = '批次状态'
        verbose_name_plural = '批次状态'

    def __str__(self):
        return f'{self.run.run_no}-批次{self.batch}'


class PlanBalance(models.Model):
    """计划余额。第二批次按「高中 + 初中」一条，其余批次一条计划一条。"""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='plan_balances')
    batch = models.PositiveSmallIntegerField()
    high_school = models.ForeignKey(HighSchool, on_delete=models.PROTECT, related_name='+')
    junior_school = models.ForeignKey(
        JuniorSchool, null=True, blank=True, on_delete=models.PROTECT, related_name='+'
    )
    plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    initial_quota = models.PositiveIntegerField(default=0)
    transferred_in = models.PositiveIntegerField(default=0)
    transferred_out = models.PositiveIntegerField(default=0)
    admitted_count = models.PositiveIntegerField(default=0)
    remaining_quota = models.IntegerField(default=0)

    class Meta:
        ordering = ['batch', 'high_school_id', 'junior_school_id']
        unique_together = [('run', 'batch', 'high_school', 'junior_school')]
        verbose_name = '计划余额'
        verbose_name_plural = '计划余额'

    def __str__(self):
        return f'{self.run.run_no}-批次{self.batch}-{self.high_school_id}'


class TransferRecord(models.Model):
    """计划结转流水：第一批/第二批剩余计划一次性转入第三批。"""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='transfers')
    high_school = models.ForeignKey(HighSchool, on_delete=models.PROTECT, related_name='+')
    from_batch = models.PositiveSmallIntegerField()
    to_batch = models.PositiveSmallIntegerField(default=3)
    amount = models.PositiveIntegerField()
    remark = models.CharField(max_length=200, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = '计划结转'
        verbose_name_plural = '计划结转'

    def __str__(self):
        return f'{self.run.run_no}-{self.from_batch}->{self.to_batch}-{self.amount}'


class EventLog(models.Model):
    """投档过程事件：admit / reject / skip + 批次起止 + 结转。"""

    EVENT_ADMIT = 'admit'
    EVENT_REJECT = 'reject'
    EVENT_SKIP = 'skip'
    EVENT_BATCH_START = 'batch_start'
    EVENT_BATCH_END = 'batch_end'
    EVENT_TRANSFER = 'transfer'
    EVENT_CHOICES = [
        (EVENT_ADMIT, '录取'),
        (EVENT_REJECT, '未录取'),
        (EVENT_SKIP, '跳过'),
        (EVENT_BATCH_START, '批次开始'),
        (EVENT_BATCH_END, '批次结束'),
        (EVENT_TRANSFER, '计划结转'),
    ]

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='events')
    batch = models.PositiveSmallIntegerField(null=True, blank=True)
    tier = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    choice_order = models.PositiveSmallIntegerField(null=True, blank=True)
    event_type = models.CharField(max_length=16, choices=EVENT_CHOICES)
    student = models.ForeignKey(Student, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    student_no = models.CharField(max_length=32, blank=True, default='')
    high_school = models.ForeignKey(HighSchool, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    result = models.CharField(max_length=16, blank=True, default='')
    reason_code = models.CharField(max_length=48, blank=True, default='')
    balance_before = models.IntegerField(null=True, blank=True)
    balance_after = models.IntegerField(null=True, blank=True)
    message = models.CharField(max_length=300, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = '投档事件'
        verbose_name_plural = '投档事件'

    def __str__(self):
        return f'{self.run.run_no}-{self.event_type}-{self.student_no}'


class AdmissionResult(models.Model):
    """每位考生在一次运行中最多录取一次。"""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='admissions')
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name='+')
    batch = models.PositiveSmallIntegerField()
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='+')
    high_school = models.ForeignKey(HighSchool, on_delete=models.PROTECT, related_name='+')
    choice_order = models.PositiveSmallIntegerField()
    total_score = models.DecimalField(max_digits=6, decimal_places=1)
    tie_break_no = models.PositiveIntegerField()
    admitted_order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['batch', 'admitted_order', 'id']
        unique_together = [('run', 'student')]
        verbose_name = '录取结果'
        verbose_name_plural = '录取结果'

    def __str__(self):
        return f'{self.run.run_no}-{self.student_id}-批次{self.batch}'


class ChoiceOutcome(models.Model):
    STATUS_ADMITTED = 'admitted'
    STATUS_NOT_ADMITTED = 'not_admitted'
    STATUS_NOT_REACHED = 'not_reached'
    STATUS_INVALID = 'invalid'
    STATUS_CHOICES = [
        (STATUS_ADMITTED, '录取'),
        (STATUS_NOT_ADMITTED, '未录取'),
        (STATUS_NOT_REACHED, '未轮到'),
        (STATUS_INVALID, '无效'),
    ]

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='choice_outcomes')
    choice = models.ForeignKey(Choice, on_delete=models.CASCADE, related_name='+')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES)
    reason_code = models.CharField(max_length=48, blank=True, default='')
    score_at_admission = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)

    class Meta:
        ordering = ['id']
        unique_together = [('run', 'choice')]
        verbose_name = '志愿处理结果'
        verbose_name_plural = '志愿处理结果'

    def __str__(self):
        return f'{self.run.run_no}-{self.choice_id}-{self.status}'


class RunDeletionLog(models.Model):
    """超级管理员删除历史运行的审计记录。

    不随 Run 级联删除：Run 被删除后，这条记录仍用于追溯“谁在什么时候删了
    哪次运行、为什么删”。只记录终态运行，运行中的运行禁止删除。
    """

    run_id = models.IntegerField(db_index=True, verbose_name='运行 ID')
    run_no = models.CharField(max_length=32)
    data_version_no = models.CharField(max_length=64, blank=True, default='')
    mode = models.CharField(max_length=16, blank=True, default='')
    status = models.CharField(max_length=16, blank=True, default='')
    total_students = models.PositiveIntegerField(default=0)
    admitted_count = models.PositiveIntegerField(default=0)
    operator_name = models.CharField(max_length=150, blank=True, default='')
    reason = models.CharField(max_length=200, blank=True, default='')
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )
    deleted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-deleted_at', '-id']
        verbose_name = '运行删除记录'
        verbose_name_plural = '运行删除记录'

    def __str__(self):
        return f'{self.run_no}（删除于 {self.deleted_at}）'
