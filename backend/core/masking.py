"""viewer 角色只读脱敏工具。

只读管理员（viewer）可以查看考生结果、统计、运行流水与导出，但不应看到
完整的考生姓名与考生编号：
    - 姓名：保留首字，其余用 ** 代替（如 考生079 -> 考**）；
    - 考生编号：保留前 4 位与后 2 位，中间用 **** 代替（如 20260079 -> 2026****79）。

脱敏只在响应的展示层做，不改变数据库与业务结果；admin / data_admin /
rule_manager / run_manager 看到的数据不受影响。事件日志的 message 中
嵌有考生编号，也一并脱敏。
"""

import re

from accounts.permissions import ROLE_VIEWER, resolve_role

# 8 位考生编号：前 4 位 + 中间 2 位及以上 + 后 2 位。
_STUDENT_NO_RE = re.compile(r'(?<!\d)(\d{4})\d{2,}(\d{2})(?!\d)')


def is_viewer_request(request):
    """当前请求是否来自只读管理员（viewer）角色。"""
    user = getattr(request, 'user', None)
    return resolve_role(user) == ROLE_VIEWER


def mask_student_no(value):
    """考生编号脱敏：前 4 后 2，中间 ****。"""
    text = str(value or '').strip()
    if not text:
        return text
    if len(text) <= 6:
        return f'{text[:2]}****'
    return f'{text[:4]}****{text[-2:]}'


def mask_name(value):
    """考生姓名脱敏：保留首字，其余用 **。"""
    text = str(value or '').strip()
    if not text:
        return text
    return f'{text[0]}**'


def mask_message(value, student_no=None):
    """把一段文本中的考生编号（如事件日志 message）替换为脱敏形式。"""
    text = str(value or '')
    if student_no:
        original = str(student_no)
        masked = mask_student_no(original)
        if original and original in text:
            text = text.replace(original, masked)
    return _STUDENT_NO_RE.sub(lambda match: f'{match.group(1)}****{match.group(2)}', text)


def _mask_value(value):
    if isinstance(value, dict):
        has_student_no = 'student_no' in value
        result = {}
        for key, item in value.items():
            if key == 'student_no' and isinstance(item, str):
                result[key] = mask_student_no(item)
            elif key == 'student_name' and isinstance(item, str):
                result[key] = mask_name(item)
            elif key == 'name' and has_student_no and isinstance(item, str):
                # 只有带 student_no 的对象里的 name 才是考生姓名；
                # 避免误伤高中/初中等普通 name 字段。
                result[key] = mask_name(item)
            elif key == 'message' and isinstance(item, str):
                result[key] = mask_message(item, value.get('student_no'))
            else:
                result[key] = _mask_value(item)
        return result
    if isinstance(value, (list, tuple)):
        return [_mask_value(item) for item in value]
    return value


def mask_for_viewer(data, request):
    """viewer 请求对响应数据中的考生姓名/编号脱敏；其他角色原样返回。"""
    if not is_viewer_request(request):
        return data
    return _mask_value(data)


def mask_export_row(values, request):
    """导出场景的行级脱敏：values 是 CSV 行列表，按已知列位置处理。

    这里只是一个通用兜底：调用方应显式传入哪些列是姓名/考生编号。
    保留函数是为了未来扩展；当前仅在 results.exports 中对固定列直接调用
    mask_student_no / mask_name。
    """
    if not is_viewer_request(request):
        return values
    return [mask_message(item) if isinstance(item, str) else item for item in values]
