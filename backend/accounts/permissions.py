"""角色判定与权限类。

角色由 Django Group 承载：只认组名 operator / viewer。
同时在两组时 operator 优先；无任何组返回空字符串。
"""

from rest_framework.permissions import BasePermission

ROLE_OPERATOR = 'operator'
ROLE_VIEWER = 'viewer'
ROLE_GROUP_NAMES = (ROLE_OPERATOR, ROLE_VIEWER)


def resolve_role(user):
    if user is None or not getattr(user, 'is_authenticated', False):
        return ''
    group_names = set(user.groups.values_list('name', flat=True))
    if ROLE_OPERATOR in group_names:
        return ROLE_OPERATOR
    if ROLE_VIEWER in group_names:
        return ROLE_VIEWER
    return ''


class IsOperator(BasePermission):
    """仅 operator 角色可写。"""

    message = '无权限执行该操作'

    def has_permission(self, request, view):
        return resolve_role(request.user) == ROLE_OPERATOR