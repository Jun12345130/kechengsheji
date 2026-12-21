"""Django Admin：账号与五角色分组管理。"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User

from .permissions import ROLE_LABELS, resolve_role

admin.site.unregister(Group)
admin.site.unregister(User)


@admin.register(Group)
class RoleGroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'user_count')
    search_fields = ('name',)

    @admin.display(description='账号数')
    def user_count(self, obj):
        return obj.user_set.count()


@admin.register(User)
class RoleUserAdmin(BaseUserAdmin):
    list_display = ('username', 'role_display', 'is_staff', 'is_superuser', 'is_active')
    list_filter = ('groups', 'is_staff', 'is_superuser', 'is_active')
    search_fields = ('username', 'email')

    @admin.display(description='角色')
    def role_display(self, obj):
        role = resolve_role(obj)
        return ROLE_LABELS.get(role, role or '未分组')
