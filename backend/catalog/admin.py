"""Django Admin：数据版本、冻结申请与学生成绩审计记录（全部只读）。

业务写操作必须走前端/业务 API（带角色校验、冻结校验与审计）；
Django Admin 只用于查看，避免绕过业务约束。账号与角色组管理在
accounts/admin.py 中保持可编辑。
"""

from django.contrib import admin

from .models import DataVersion, StudentChangeLog, UnfreezeRequest


class ReadOnlyAdminMixin:
    """后台业务表统一只读：禁止新增、修改、删除与批量动作。"""

    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]


@admin.register(DataVersion)
class DataVersionAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'version_no', 'year', 'status', 'data_frozen', 'data_frozen_by',
        'seed', 'created_at',
    )
    list_filter = ('status', 'data_frozen', 'year')
    search_fields = ('version_no', 'remark')


@admin.register(UnfreezeRequest)
class UnfreezeRequestAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'id', 'data_version', 'status', 'requested_by', 'requested_at',
        'reviewed_by', 'reviewed_at',
    )
    list_filter = ('status',)


@admin.register(StudentChangeLog)
class StudentChangeLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'id', 'data_version', 'student_no', 'student_name', 'action',
        'field_name', 'old_value', 'new_value', 'changed_by', 'changed_at',
    )
    list_filter = ('action', 'source', 'field_name')
    search_fields = ('student_no', 'student_name', 'data_version__version_no')
    readonly_fields = (
        'data_version', 'student', 'student_no', 'student_name', 'action',
        'source', 'field_name', 'old_value', 'new_value', 'reason',
        'changed_by', 'changed_at',
    )
