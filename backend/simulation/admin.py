"""Django Admin：规则参数审批与审计记录只读查看。"""

from django.contrib import admin

from .models import DataGeneration, RuleChangeLog, RuleConfig


class ReadOnlyAdminMixin:
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]


@admin.register(RuleConfig)
class RuleConfigAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'data_version', 'city_control_line', 'g1_mode', 'first_tier_line',
        'tier_gap', 'approval_status', 'has_approved', 'updated_by', 'updated_at',
    )
    list_filter = ('approval_status', 'has_approved', 'g1_mode')
    search_fields = ('data_version__version_no',)


@admin.register(RuleChangeLog)
class RuleChangeLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'data_version', 'action', 'operator', 'reviewer', 'created_at')
    list_filter = ('action',)
    search_fields = ('data_version__version_no', 'operator__username')


@admin.register(DataGeneration)
class DataGenerationAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'data_version', 'status', 'seed', 'operator', 'created_at')
