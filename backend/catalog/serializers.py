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
)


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

    class Meta:
        model = DataVersion
        fields = [
            'id',
            'version_no',
            'year',
            'seed',
            'status',
            'remark',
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
        return attrs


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
        batch = attrs.get('batch', getattr(self.instance, 'batch', None))
        junior = attrs.get('junior_school', getattr(self.instance, 'junior_school', None))
        if batch == 2 and junior is None:
            raise serializers.ValidationError({'junior_school_id': ['第二批计划必须指定初中']})
        if batch != 2 and junior is not None:
            raise serializers.ValidationError({'junior_school_id': ['仅第二批计划可指定初中']})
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