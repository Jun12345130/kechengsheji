"""五角色判定与权限类。

角色由 Django Group 承载，组名即角色名：
    admin          超级管理员
    viewer         只读管理员
    data_admin     数据管理员
    rule_manager   梯度/规则管理员
    run_manager    投档管理员

一个账号只应属于一个角色组；若同时属于多个组，按下面的优先级取最高角色。
超级用户（is_superuser）在未分组时也按 admin 处理，避免后台创建的超级用户
无法操作业务接口。
"""

from rest_framework.permissions import BasePermission

ROLE_ADMIN = 'admin'
ROLE_VIEWER = 'viewer'
ROLE_DATA_ADMIN = 'data_admin'
ROLE_RULE_MANAGER = 'rule_manager'
ROLE_RUN_MANAGER = 'run_manager'
ROLE_GROUP_NAMES = (
    ROLE_ADMIN,
    ROLE_VIEWER,
    ROLE_DATA_ADMIN,
    ROLE_RULE_MANAGER,
    ROLE_RUN_MANAGER,
)
ROLE_LABELS = {
    ROLE_ADMIN: '超级管理员',
    ROLE_VIEWER: '只读管理员',
    ROLE_DATA_ADMIN: '数据管理员',
    ROLE_RULE_MANAGER: '梯度/规则管理员',
    ROLE_RUN_MANAGER: '投档管理员',
}
ROLE_PRIORITY = (
    ROLE_ADMIN,
    ROLE_RUN_MANAGER,
    ROLE_RULE_MANAGER,
    ROLE_DATA_ADMIN,
    ROLE_VIEWER,
)


def resolve_role(user):
    if user is None or not getattr(user, 'is_authenticated', False):
        return ''
    group_names = set(user.groups.values_list('name', flat=True))
    if getattr(user, 'is_superuser', False):
        return ROLE_ADMIN
    for role in ROLE_PRIORITY:
        if role in group_names:
            return role
    return ''


class RolePermission(BasePermission):
    """按角色白名单放行的权限基类。"""

    message = '无权限执行该操作'
    allowed_roles = frozenset()

    def has_permission(self, request, view):
        return resolve_role(request.user) in self.allowed_roles


class IsAdmin(RolePermission):
    """仅超级管理员：账号管理、版本删除/手动锁定/解冻审批、后台。"""

    allowed_roles = frozenset({ROLE_ADMIN})


class IsDataAdmin(RolePermission):
    """数据管理员（含 admin）：基础数据、导入、生成、冻结/申请解冻。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_DATA_ADMIN})


class IsBasicDataWriter(RolePermission):
    """六类基础数据写权限：admin、data_admin。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_DATA_ADMIN})


class CanViewBasicData(RolePermission):
    """基础数据只读：admin、viewer、data_admin、run_manager。"""

    allowed_roles = frozenset(
        {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER}
    )


class CanViewStudentHistory(RolePermission):
    """学生成绩修改记录：admin、viewer、data_admin。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN})


class IsRuleManager(RolePermission):
    """规则维护：admin、rule_manager（保存规则参数）。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_RULE_MANAGER})


class IsRuleApprover(RolePermission):
    """规则审批：仅超级管理员。"""

    allowed_roles = frozenset({ROLE_ADMIN})


class CanViewRules(RolePermission):
    """规则参数与梯度线只读：admin、viewer、rule_manager、run_manager。"""

    allowed_roles = frozenset(
        {ROLE_ADMIN, ROLE_VIEWER, ROLE_RULE_MANAGER, ROLE_RUN_MANAGER}
    )


class CanViewDataVersions(RolePermission):
    """数据版本详情/元数据：规则管理员只拿裁剪后的版本列表，不看详情与计数。"""

    allowed_roles = frozenset(
        {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER}
    )


class IsRunManager(RolePermission):
    """投档运行写操作：admin、run_manager。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_RUN_MANAGER})


class CanViewRuns(RolePermission):
    """运行域只读：admin、viewer、run_manager。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_VIEWER, ROLE_RUN_MANAGER})


class CanViewImports(RolePermission):
    """导入/生成记录只读：admin、viewer、data_admin。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN})


class IsImportWriter(RolePermission):
    """导入与数据生成写操作：admin、data_admin。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_DATA_ADMIN})


class CanViewMetaOptions(RolePermission):
    """学校/计划下拉选项：admin、viewer、data_admin、run_manager。"""

    allowed_roles = frozenset(
        {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER}
    )


class CanViewResults(RolePermission):
    """结果/统计/对比/导出：admin、viewer、run_manager。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_VIEWER, ROLE_RUN_MANAGER})


class CanViewVersionList(RolePermission):
    """数据版本列表：五个角色都能看；rule_manager 只能看到裁剪字段。"""

    allowed_roles = frozenset(
        {
            ROLE_ADMIN,
            ROLE_VIEWER,
            ROLE_DATA_ADMIN,
            ROLE_RULE_MANAGER,
            ROLE_RUN_MANAGER,
        }
    )


# 向后兼容旧代码/旧测试中的 `IsOperator`：
# 旧的 operator 账号已拆分，写投档运行现在归 run_manager（admin 同样可做）。
class IsOperator(RolePermission):
    """兼容别名：投档运行写权限（等价 IsRunManager）。"""

    allowed_roles = frozenset({ROLE_ADMIN, ROLE_RUN_MANAGER})


def permissions_for_role(role):
    """返回前端使用的权限布尔集合（唯一事实来源仍是服务端角色判断）。"""
    return {
        'role': role,
        'role_label': ROLE_LABELS.get(role, ''),
        'can_view_dashboard': role in {ROLE_ADMIN, ROLE_VIEWER, ROLE_DATA_ADMIN, ROLE_RUN_MANAGER},
        'can_view_basic_data': role in CanViewBasicData.allowed_roles,
        'can_write_basic_data': role in IsBasicDataWriter.allowed_roles,
        'can_view_student_history': role in CanViewStudentHistory.allowed_roles,
        'can_view_imports': role in CanViewImports.allowed_roles,
        'can_write_imports': role in IsImportWriter.allowed_roles,
        'can_view_rules': role in CanViewRules.allowed_roles,
        'can_save_rules': role in IsRuleManager.allowed_roles,
        'can_approve_rules': role in IsRuleApprover.allowed_roles,
        'can_view_versions': role in CanViewVersionList.allowed_roles,
        'can_manage_versions': role in IsDataAdmin.allowed_roles,
        'can_delete_version': role in IsAdmin.allowed_roles,
        'can_freeze_data': role in IsDataAdmin.allowed_roles,
        'can_request_unfreeze': role in IsDataAdmin.allowed_roles,
        'can_review_unfreeze': role in IsAdmin.allowed_roles,
        'can_view_runs': role in CanViewRuns.allowed_roles,
        'can_manage_runs': role in IsRunManager.allowed_roles,
        'can_view_results': role in CanViewResults.allowed_roles,
        'can_export_results': role in CanViewResults.allowed_roles,
        'can_view_meta_options': role in CanViewMetaOptions.allowed_roles,
    }
