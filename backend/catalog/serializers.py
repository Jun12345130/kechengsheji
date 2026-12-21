"""基础数据序列化与业务校验。"""

from rest_framework import serializers

from .models import (
    Choice,
    DataVersion,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
    StudentChangeLog,
)

STUDENT_AUDITED_FIELDS = ('total_score', 'tie_break_no', 'is_public_eligible')


class VersionScopedSerializer(serializers.ModelSerializer):
    """带版本归属的序列化基类，提供当前版本与唯一性辅助校验。"""

    data_version_id = serializers.IntegerField(read_only=True)

    def current_version(self):
        if self.instance is not None:
            return self.instance.data_version
        return self.context.get('data_version')

    def version_unique(self, model, field, value, message):
        version = self.current_version()
        if not version or value in (None, ''):
            return
        queryset = model.objects.filter(data_version=version, **{field: value})
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError({field: [message]})


class DataVersionSerializer(serializers.ModelSerializer):
    student_count = serializers.IntegerField(read_only=True)
    high_school_count = serializers.IntegerField(read_only=True)
    junior_school_count = serializers.IntegerField(read_only=True)
    plan_count = serializers.IntegerField(read_only=True)
    source_version_id = serializers.IntegerField(read_only=True)
    lineage_root_id = serializers.IntegerField(read_only=True)
    is_derived = serializers.BooleanField(read_only=True)
    source_version_no = serializers.SerializerMethodField()
    lineage_root_no = serializers.SerializerMethodField()
    data_frozen_by_name = serializers.SerializerMethodField()
    pending_unfreeze = serializers.SerializerMethodField()

    class Meta:
        model = DataVersion
        fields = [
            'id',
            'version_no',
            'year',
            'seed',
            'status',
            'remark',
            'data_frozen',
            'data_frozen_at',
            'data_frozen_by',
            'data_frozen_by_name',
            'freeze_note',
            'pending_unfreeze',
            'source_version_id',
            'source_version_no',
            'lineage_root_id',
            'lineage_root_no',
            'is_derived',
            'created_at',
            'student_count',
            'high_school_count',
            'junior_school_count',
            'plan_count',
        ]
        read_only_fields = ['version_no', 'status', 'created_at']

    def get_source_version_no(self, obj):
        return obj.source_version.version_no if obj.source_version_id else None

    def get_lineage_root_no(self, obj):
        return obj.lineage_root.version_no if obj.lineage_root_id else None

    def get_data_frozen_by_name(self, obj):
        return obj.data_frozen_by.username if obj.data_frozen_by_id else None

    def get_pending_unfreeze(self, obj):
        item = obj.unfreeze_requests.filter(status='pending').order_by('-requested_at').first()
        if item is None:
            return None
        return {
            'id': item.id,
            'reason': item.reason,
            'requested_by': item.requested_by.username if item.requested_by_id else None,
            'requested_at': item.requested_at.isoformat() if item.requested_at else None,
        }


class DataVersionBriefSerializer(serializers.ModelSerializer):
    """规则管理员版本列表：只给选择版本所需的最小字段，不暴露任何计数。"""

    class Meta:
        model = DataVersion
        fields = ['id', 'version_no', 'year', 'status']


class HighSchoolSerializer(VersionScopedSerializer):
    class Meta:
        model = HighSchool
        fields = ['id', 'data_version_id', 'code', 'name', 'school_type', 'district', 'status']
        validators = []

    def validate(self, attrs):
        code = attrs.get('code', getattr(self.instance, 'code', None))
        self.version_unique(HighSchool, 'code', code, '该数据版本内学校编号已存在')
        return attrs


class JuniorSchoolSerializer(VersionScopedSerializer):
    class Meta:
        model = JuniorSchool
        fields = ['id', 'data_version_id', 'code', 'name', 'district', 'status']
        validators = []

    def validate(self, attrs):
        code = attrs.get('code', getattr(self.instance, 'code', None))
        self.version_unique(JuniorSchool, 'code', code, '该数据版本内学校编号已存在')
        return attrs


class StudentSerializer(VersionScopedSerializer):
    junior_school_id = serializers.PrimaryKeyRelatedField(
        source='junior_school', queryset=JuniorSchool.objects.all(), label='毕业初中'
    )
    junior_school_name = serializers.CharField(source='junior_school.name', read_only=True)
    total_score = serializers.DecimalField(
        max_digits=6, decimal_places=1, coerce_to_string=False
    )

    class Meta:
        model = Student
        fields = [
            'id',
            'data_version_id',
            'student_no',
            'name',
            'junior_school_id',
            'junior_school_name',
            'total_score',
            'tie_break_no',
            'is_public_eligible',
            'status',
        ]
        validators = []

    def validate(self, attrs):
        student_no = attrs.get('student_no', getattr(self.instance, 'student_no', None))
        self.version_unique(Student, 'student_no', student_no, '该数据版本内考生号已存在')
        if self.instance is not None:
            changed = [
                field
                for field in STUDENT_AUDITED_FIELDS
                if field in attrs and attrs[field] != getattr(self.instance, field)
            ]
            reason = str(self.initial_data.get('change_reason') or '').strip()
            if changed and not reason:
                raise serializers.ValidationError(
                    {'change_reason': ['修改总分、同分序号或公办资格时必须填写修改原因']}
                )
        return attrs


class StudentChangeLogSerializer(serializers.ModelSerializer):
    action_label = serializers.SerializerMethodField()
    source_label = serializers.SerializerMethodField()
    field_label = serializers.SerializerMethodField()
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = StudentChangeLog
        fields = [
            'id',
            'data_version_id',
            'student_id',
            'student_no',
            'student_name',
            'action',
            'action_label',
            'source',
            'source_label',
            'field_name',
            'field_label',
            'old_value',
            'new_value',
            'reason',
            'changed_by',
            'changed_by_name',
            'changed_at',
        ]

    def get_action_label(self, obj):
        return dict(StudentChangeLog.ACTION_CHOICES).get(obj.action, obj.action)

    def get_source_label(self, obj):
        return dict(StudentChangeLog.SOURCE_CHOICES).get(obj.source, obj.source)

    def get_field_label(self, obj):
        return {
            'total_score': '总分',
            'tie_break_no': '同分序号',
            'is_public_eligible': '公办报考资格',
        }.get(obj.field_name, obj.field_name)

    def get_changed_by_name(self, obj):
        return obj.changed_by.username if obj.changed_by_id else None


class PlanSerializer(VersionScopedSerializer):
    high_school_id = serializers.PrimaryKeyRelatedField(
        source='high_school', queryset=HighSchool.objects.all(), label='高中'
    )
    high_school_name = serializers.CharField(source='high_school.name', read_only=True)
    junior_school_id = serializers.PrimaryKeyRelatedField(
        source='junior_school',
        queryset=JuniorSchool.objects.all(),
        allow_null=True,
        required=False,
        label='初中',
    )
    junior_school_name = serializers.CharField(source='junior_school.name', read_only=True)
    control_line = serializers.DecimalField(
        max_digits=6, decimal_places=1, coerce_to_string=False, allow_null=True, required=False
    )

    class Meta:
        model = Plan
        fields = [
            'id',
            'data_version_id',
            'year',
            'high_school_id',
            'high_school_name',
            'batch',
            'category',
            'junior_school_id',
            'junior_school_name',
            'initial_quota',
            'control_line',
            'status',
        ]
        validators = []

    def validate(self, attrs):
        # 招生计划年份由数据版本派生：只允许等于所属版本的 year，避免与版本不一致（契约 §2.5）
        if 'year' in attrs:
            version = self.current_version()
            if version is not None and attrs['year'] != version.year:
                raise serializers.ValidationError(
                    {'year': [f'招生年份必须等于所属数据版本的年份（{version.year}）']}
                )
        batch = attrs.get('batch', getattr(self.instance, 'batch', None))
        junior = attrs.get('junior_school', getattr(self.instance, 'junior_school', None))
        if batch == 2 and junior is None:
            raise serializers.ValidationError({'junior_school_id': ['第二批计划必须指定初中']})
        if batch != 2 and junior is not None:
            raise serializers.ValidationError({'junior_school_id': ['仅第二批计划可指定初中']})
        # 同一版本内“计划业务键”（高中 + 批次 + 类别 + 第二批初中）必须唯一：
        # 志愿“计划”列按该业务键定位招生计划行，重复会让定位不唯一（契约 §2.5）。
        version = self.current_version()
        high_school = attrs.get('high_school', getattr(self.instance, 'high_school', None))
        category = attrs.get('category', getattr(self.instance, 'category', None))
        if version is not None and high_school is not None and batch is not None and category:
            queryset = Plan.objects.filter(
                data_version=version,
                high_school=high_school,
                batch=batch,
                category=category,
                junior_school=junior if batch == 2 else None,
            )
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError(
                    {'high_school_id': ['该数据版本内已存在相同的招生计划（高中+批次+类别+第二批初中）']}
                )
        return attrs


class QualificationSerializer(VersionScopedSerializer):
    student_id = serializers.PrimaryKeyRelatedField(
        source='student', queryset=Student.objects.all(), label='考生'
    )
    student_no = serializers.CharField(source='student.student_no', read_only=True)
    student_name = serializers.CharField(source='student.name', read_only=True)
    high_school_id = serializers.PrimaryKeyRelatedField(
        source='high_school', queryset=HighSchool.objects.all(), label='高中'
    )
    high_school_name = serializers.CharField(source='high_school.name', read_only=True)

    class Meta:
        model = Qualification
        fields = [
            'id',
            'data_version_id',
            'student_id',
            'student_no',
            'student_name',
            'high_school_id',
            'high_school_name',
            'status',
            'exam_rank',
            'remark',
        ]
        validators = []

    def validate(self, attrs):
        student = attrs.get('student', getattr(self.instance, 'student', None))
        high_school = attrs.get('high_school', getattr(self.instance, 'high_school', None))
        if student and high_school:
            queryset = Qualification.objects.filter(student=student, high_school=high_school)
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError(
                    {'high_school_id': ['该考生的自主招生资格已存在']}
                )
        return attrs


class ChoiceSerializer(VersionScopedSerializer):
    student_id = serializers.PrimaryKeyRelatedField(
        source='student', queryset=Student.objects.all(), label='考生'
    )
    student_no = serializers.CharField(source='student.student_no', read_only=True)
    student_name = serializers.CharField(source='student.name', read_only=True)
    high_school_id = serializers.PrimaryKeyRelatedField(
        source='high_school', queryset=HighSchool.objects.all(), label='高中'
    )
    high_school_name = serializers.CharField(source='high_school.name', read_only=True)
    plan_id = serializers.PrimaryKeyRelatedField(
        source='plan', queryset=Plan.objects.all(), label='招生计划'
    )
    # 计划业务键展示字段（只读，写入忽略）：前端据此显示“计划”并以同词定位招生计划行
    plan_category = serializers.CharField(source='plan.category', read_only=True)
    plan_junior_school_id = serializers.IntegerField(source='plan.junior_school_id', read_only=True)
    plan_junior_school_name = serializers.CharField(
        source='plan.junior_school.name', read_only=True, allow_null=True
    )

    class Meta:
        model = Choice
        fields = [
            'id',
            'data_version_id',
            'student_id',
            'student_no',
            'student_name',
            'batch',
            'order_no',
            'high_school_id',
            'high_school_name',
            'plan_id',
            'plan_category',
            'plan_junior_school_id',
            'plan_junior_school_name',
        ]
        validators = []

    def validate(self, attrs):
        batch = attrs.get('batch', getattr(self.instance, 'batch', None))
        order_no = attrs.get('order_no', getattr(self.instance, 'order_no', None))
        student = attrs.get('student', getattr(self.instance, 'student', None))
        high_school = attrs.get('high_school', getattr(self.instance, 'high_school', None))
        plan = attrs.get('plan', getattr(self.instance, 'plan', None))

        if plan is not None and batch is not None and plan.batch != batch:
            raise serializers.ValidationError({'plan_id': ['招生计划与志愿批次不一致']})
        if plan is not None and high_school is not None and plan.high_school_id != high_school.id:
            raise serializers.ValidationError({'high_school_id': ['志愿高中与招生计划不一致']})
        if student and batch and order_no:
            queryset = Choice.objects.filter(student=student, batch=batch, order_no=order_no)
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError({'order_no': ['该考生此批次志愿序号已存在']})
        return attrs
