"""基础数据域模型：数据版本 + 六类基础数据。

契约 2.1–2.7：六类数据均归属一个数据版本（方案 A：版本之间数据隔离）。
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class DataVersion(models.Model):
    """数据版本：一次录入与投档的数据快照。"""

    STATUS_DRAFT = 'draft'
    STATUS_LOCKED = 'locked'
    STATUS_CHOICES = [
        (STATUS_DRAFT, '草稿'),
        (STATUS_LOCKED, '已锁定'),
    ]

    version_no = models.CharField('版本号', max_length=32, unique=True)
    year = models.PositiveIntegerField('年份')
    seed = models.BigIntegerField('随机种子', null=True, blank=True)
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    remark = models.CharField('备注', max_length=200, null=True, blank=True)
    # 数据冻结：冻结后六类基础数据只读，规则仍可调整；只有冻结后才能创建运行。
    data_frozen = models.BooleanField('数据已冻结', default=False)
    data_frozen_at = models.DateTimeField('冻结时间', null=True, blank=True)
    data_frozen_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='frozen_versions',
        verbose_name='冻结人',
    )
    freeze_note = models.CharField('冻结说明', max_length=200, blank=True, default='')
    # 血缘：原始版本的 lineage_root 为空；复制出的派生版本指向血缘根版本。
    lineage_root = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='lineage_members',
        verbose_name='血缘根版本',
        db_index=True,
    )
    source_version = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='derived_versions',
        verbose_name='来源版本',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '数据版本'
        verbose_name_plural = verbose_name
        ordering = ['-id']

    def __str__(self):
        return self.version_no

    @property
    def lineage_id(self):
        """同源链标识：血缘根版本的 id；原始版本取自身 id。"""
        return self.lineage_root_id or self.id

    @property
    def is_derived(self):
        """是否由其他版本复制而来（派生版本只允许改志愿与规则参数）。"""
        return self.source_version_id is not None

    def same_lineage(self, other):
        if other is None:
            return False
        return self.lineage_id == other.lineage_id

    @property
    def student_count(self):
        return self.students.count()

    @property
    def high_school_count(self):
        return self.high_schools.count()

    @property
    def junior_school_count(self):
        return self.junior_schools.count()

    @property
    def plan_count(self):
        return self.plans.count()


class VersionedModel(models.Model):
    """所有基础数据共有的抽象基类（data_version 由各模型显式声明）。"""

    class Meta:
        abstract = True


class ActiveStatusMixin(models.Model):
    STATUS_ACTIVE = 'active'
    STATUS_INACTIVE = 'inactive'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, '启用'),
        (STATUS_INACTIVE, '停用'),
    ]

    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)

    class Meta:
        abstract = True


class HighSchool(VersionedModel, ActiveStatusMixin):
    """高中。"""

    SCHOOL_TYPE_CHOICES = [
        ('batch3', '第三批次'),
        ('batch4', '第四批次'),
    ]

    data_version = models.ForeignKey(
        DataVersion, on_delete=models.CASCADE, related_name='high_schools', verbose_name='数据版本'
    )
    code = models.CharField('学校编号', max_length=32)
    name = models.CharField('学校名称', max_length=64)
    school_type = models.CharField('学校类型', max_length=16, choices=SCHOOL_TYPE_CHOICES)
    district = models.CharField('所属区', max_length=32, blank=True, default='')

    class Meta:
        verbose_name = '高中'
        verbose_name_plural = verbose_name
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['data_version', 'code'], name='uniq_high_school_code'),
        ]

    def __str__(self):
        return f'{self.code} {self.name}'


class JuniorSchool(VersionedModel, ActiveStatusMixin):
    """初中。"""

    data_version = models.ForeignKey(
        DataVersion,
        on_delete=models.CASCADE,
        related_name='junior_schools',
        verbose_name='数据版本',
    )
    code = models.CharField('学校编号', max_length=32)
    name = models.CharField('学校名称', max_length=64)
    district = models.CharField('所属区', max_length=32, blank=True, default='')

    class Meta:
        verbose_name = '初中'
        verbose_name_plural = verbose_name
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['data_version', 'code'], name='uniq_junior_school_code'),
        ]

    def __str__(self):
        return f'{self.code} {self.name}'


class Student(VersionedModel, ActiveStatusMixin):
    """考生。"""

    data_version = models.ForeignKey(
        DataVersion, on_delete=models.CASCADE, related_name='students', verbose_name='数据版本'
    )
    student_no = models.CharField('考生号', max_length=32)
    name = models.CharField('姓名', max_length=64)
    junior_school = models.ForeignKey(
        JuniorSchool,
        on_delete=models.PROTECT,
        related_name='students',
        verbose_name='毕业初中',
    )
    total_score = models.DecimalField(
        '总分',
        max_digits=6,
        decimal_places=1,
        validators=[MinValueValidator(0), MaxValueValidator(750)],
    )
    tie_break_no = models.PositiveIntegerField('同分序号', validators=[MinValueValidator(1)])
    is_public_eligible = models.BooleanField('公办报考资格', default=True)

    class Meta:
        verbose_name = '考生'
        verbose_name_plural = verbose_name
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['data_version', 'student_no'], name='uniq_student_no'),
        ]

    def __str__(self):
        return f'{self.student_no} {self.name}'


class Plan(VersionedModel, ActiveStatusMixin):
    """招生计划。"""

    CATEGORY_CHOICES = [
        ('self_recruit', '自主招生'),
        ('quota', '名额分配'),
        ('unified', '统一招生'),
    ]

    data_version = models.ForeignKey(
        DataVersion, on_delete=models.CASCADE, related_name='plans', verbose_name='数据版本'
    )
    year = models.PositiveIntegerField('年份')
    high_school = models.ForeignKey(
        HighSchool, on_delete=models.PROTECT, related_name='plans', verbose_name='高中'
    )
    batch = models.PositiveSmallIntegerField(
        '批次', validators=[MinValueValidator(1), MaxValueValidator(4)]
    )
    category = models.CharField('计划类别', max_length=16, choices=CATEGORY_CHOICES)
    junior_school = models.ForeignKey(
        JuniorSchool,
        on_delete=models.PROTECT,
        related_name='plans',
        verbose_name='初中',
        null=True,
        blank=True,
    )
    initial_quota = models.PositiveIntegerField('计划数', default=0)
    control_line = models.DecimalField(
        '控制线', max_digits=6, decimal_places=1, null=True, blank=True
    )

    class Meta:
        verbose_name = '招生计划'
        verbose_name_plural = verbose_name
        ordering = ['id']

    def __str__(self):
        return f'{self.year} 第{self.batch}批 {self.high_school_id}'


class Qualification(VersionedModel):
    """自主招生资格。"""

    STATUS_CHOICES = [
        ('valid', '有效'),
        ('invalid', '无效'),
    ]

    data_version = models.ForeignKey(
        DataVersion,
        on_delete=models.CASCADE,
        related_name='qualifications',
        verbose_name='数据版本',
    )
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name='qualifications', verbose_name='考生'
    )
    high_school = models.ForeignKey(
        HighSchool, on_delete=models.CASCADE, related_name='qualifications', verbose_name='高中'
    )
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default='valid')
    exam_rank = models.PositiveIntegerField('考核排名', validators=[MinValueValidator(1)])
    remark = models.CharField('备注', max_length=200, blank=True, default='')

    class Meta:
        verbose_name = '自主招生资格'
        verbose_name_plural = verbose_name
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'high_school'], name='uniq_qualification_student_school'
            ),
        ]

    def __str__(self):
        return f'{self.student_id} -> {self.high_school_id}'


class Choice(VersionedModel):
    """志愿。"""

    data_version = models.ForeignKey(
        DataVersion, on_delete=models.CASCADE, related_name='choices', verbose_name='数据版本'
    )
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name='choices', verbose_name='考生'
    )
    batch = models.PositiveSmallIntegerField(
        '批次', validators=[MinValueValidator(1), MaxValueValidator(4)]
    )
    order_no = models.PositiveIntegerField('志愿序号', validators=[MinValueValidator(1)])
    high_school = models.ForeignKey(
        HighSchool, on_delete=models.PROTECT, related_name='choices', verbose_name='高中'
    )
    plan = models.ForeignKey(
        Plan, on_delete=models.PROTECT, related_name='choices', verbose_name='招生计划'
    )

    class Meta:
        verbose_name = '志愿'
        verbose_name_plural = verbose_name
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'batch', 'order_no'], name='uniq_choice_student_batch_order'
            ),
        ]

    def __str__(self):
        return f'{self.student_id} 第{self.batch}批 #{self.order_no}'


class UnfreezeRequest(models.Model):
    """数据解冻申请：数据管理员提交，超级管理员审批。"""

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, '待审批'),
        (STATUS_APPROVED, '已批准'),
        (STATUS_REJECTED, '已驳回'),
    ]

    data_version = models.ForeignKey(
        DataVersion,
        on_delete=models.CASCADE,
        related_name='unfreeze_requests',
        verbose_name='数据版本',
    )
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    reason = models.CharField('申请原因', max_length=200)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='unfreeze_requests',
        verbose_name='申请人',
    )
    requested_at = models.DateTimeField('申请时间', auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_unfreeze_requests',
        verbose_name='审批人',
    )
    reviewed_at = models.DateTimeField('审批时间', null=True, blank=True)
    review_note = models.CharField('审批意见', max_length=200, blank=True, default='')

    class Meta:
        verbose_name = '解冻申请'
        verbose_name_plural = verbose_name
        ordering = ['-requested_at', '-id']

    def __str__(self):
        return f'unfreeze#{self.id} v{self.data_version_id} {self.status}'


class StudentChangeLog(models.Model):
    """学生成绩/同分序号/公办资格等关键字段的修改历史。"""

    ACTION_CREATE = 'create'
    ACTION_UPDATE = 'update'
    ACTION_DELETE = 'delete'
    ACTION_CHOICES = [
        (ACTION_CREATE, '新增'),
        (ACTION_UPDATE, '修改'),
        (ACTION_DELETE, '删除'),
    ]
    SOURCE_API = 'api'
    SOURCE_IMPORT = 'import'
    SOURCE_CHOICES = [
        (SOURCE_API, '页面手工'),
        (SOURCE_IMPORT, 'CSV 导入'),
    ]

    data_version = models.ForeignKey(
        DataVersion,
        on_delete=models.CASCADE,
        related_name='student_change_logs',
        verbose_name='数据版本',
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='change_logs',
        verbose_name='考生',
    )
    student_no = models.CharField('考生编号', max_length=32)
    student_name = models.CharField('考生姓名', max_length=64, blank=True, default='')
    action = models.CharField('操作', max_length=16, choices=ACTION_CHOICES)
    source = models.CharField('来源', max_length=16, choices=SOURCE_CHOICES, default=SOURCE_API)
    field_name = models.CharField('字段', max_length=32)
    old_value = models.CharField('旧值', max_length=32, blank=True, default='')
    new_value = models.CharField('新值', max_length=32, blank=True, default='')
    reason = models.CharField('修改原因', max_length=200, blank=True, default='')
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='student_change_logs',
        verbose_name='操作人',
    )
    changed_at = models.DateTimeField('操作时间', auto_now_add=True)

    class Meta:
        verbose_name = '学生修改记录'
        verbose_name_plural = verbose_name
        ordering = ['-changed_at', '-id']
        indexes = [
            models.Index(fields=['data_version', 'student_no']),
            models.Index(fields=['changed_at']),
        ]

    def __str__(self):
        return f'{self.student_no} {self.action} {self.field_name}'
