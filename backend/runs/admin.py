"""Django Admin：投档运行与过程表只读查看。

运行只能通过业务 API 创建/预检/执行/取消；超级管理员清理历史运行也只
通过 API（DELETE /api/runs/<id>/）并留下 RunDeletionLog 审计记录。
"""

from django.contrib import admin

from .models import (
    AdmissionResult,
    ChoiceOutcome,
    EventLog,
    PlanBalance,
    Run,
    RunBatch,
    RunDeletionLog,
    TransferRecord,
)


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


@admin.register(Run)
class RunAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'id', 'run_no', 'data_version', 'mode', 'status',
        'admitted_count', 'operator', 'created_at', 'finished_at',
    )
    list_filter = ('status', 'mode')
    search_fields = ('run_no', 'data_version__version_no')


@admin.register(RunBatch)
class RunBatchAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'run', 'batch', 'status', 'admitted_count', 'remaining_quota')
    list_filter = ('status', 'batch')


@admin.register(PlanBalance)
class PlanBalanceAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'id', 'run', 'batch', 'high_school', 'junior_school', 'plan',
        'initial_quota', 'transferred_in', 'transferred_out',
        'admitted_count', 'remaining_quota',
    )
    list_filter = ('batch',)


@admin.register(TransferRecord)
class TransferRecordAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'run', 'high_school', 'from_batch', 'to_batch', 'amount', 'created_at')
    list_filter = ('from_batch', 'to_batch')


@admin.register(EventLog)
class EventLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'run', 'batch', 'event_type', 'student_no', 'high_school', 'message', 'created_at')
    list_filter = ('event_type', 'batch')
    search_fields = ('student_no', 'message')


@admin.register(AdmissionResult)
class AdmissionResultAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'id', 'run', 'student', 'batch', 'plan', 'high_school',
        'choice_order', 'total_score', 'tie_break_no', 'admitted_order',
    )
    list_filter = ('batch',)


@admin.register(ChoiceOutcome)
class ChoiceOutcomeAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'run', 'choice', 'status', 'reason_code', 'score_at_admission')
    list_filter = ('status', 'reason_code')


@admin.register(RunDeletionLog)
class RunDeletionLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'id', 'run_id', 'run_no', 'data_version_no', 'mode', 'status',
        'admitted_count', 'reason', 'deleted_by', 'deleted_at',
    )
    list_filter = ('status',)
    search_fields = ('run_no', 'data_version_no', 'reason')
