"""Django Admin：导入记录只读查看（导入必须走业务 API 并留痕）。"""

from django.contrib import admin

from .models import ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'data_version', 'entity', 'status', 'dry_run',
        'total', 'valid', 'invalid', 'imported', 'skipped',
        'operator', 'created_at',
    )
    list_filter = ('entity', 'status', 'dry_run')
    search_fields = ('data_version__version_no', 'filename')
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]
