"""统一的 API 错误响应结构与 trace_id 生成。

契约 0.5：所有非 2xx 响应统一返回
{code, message, detail, field_errors, trace_id}。
"""

import logging
import uuid

from django.utils import timezone
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger('api')

# 标准 HTTP 状态对应的稳定错误码
STATUS_CODES = {
    400: 'VALIDATION_ERROR',
    401: 'UNAUTHENTICATED',
    403: 'PERMISSION_DENIED',
    404: 'NOT_FOUND',
    405: 'METHOD_NOT_ALLOWED',
    409: 'CONFLICT',
    422: 'BUSINESS_ERROR',
    500: 'INTERNAL_ERROR',
    503: 'SERVICE_UNAVAILABLE',
}

STATUS_MESSAGES = {
    400: '请求参数有误',
    401: '未登录或登录已过期',
    403: '无权限执行该操作',
    404: '资源不存在',
    405: '请求方法不被允许',
    409: '状态冲突，请刷新后重试',
    422: '业务校验失败',
    500: '服务异常，请稍后重试',
    503: '服务暂不可用，请稍后重试',
}


class ApiError(drf_exceptions.APIException):
    """业务异常：显式携带稳定 code 与中文 message。"""

    def __init__(
        self,
        code='BUSINESS_ERROR',
        message='请求失败',
        status_code=400,
        detail=None,
        field_errors=None,
    ):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.detail_payload = detail if detail is not None else {}
        self.field_errors = field_errors if field_errors is not None else {}
        super().__init__(detail=message)


def generate_trace_id():
    """生成 req_<8位日期>_<6位时间>_<8位十六进制> 格式的请求标识。"""
    now = timezone.localtime()
    return f'req_{now:%Y%m%d}_{now:%H%M%S}_{uuid.uuid4().hex[:8]}'


def get_trace_id(request):
    trace_id = getattr(request, 'trace_id', None) if request is not None else None
    return trace_id or generate_trace_id()


def _normalize_field_errors(data):
    """把 DRF 字段级错误归一成 {字段: [错误文案]}。"""
    result = {}
    for key, value in data.items():
        if isinstance(value, drf_exceptions.ErrorDetail):
            result[key] = [str(value)]
        elif isinstance(value, (list, tuple)):
            result[key] = [str(item) for item in value]
        elif isinstance(value, dict):
            for sub_key, sub_value in _normalize_field_errors(value).items():
                result[f'{key}.{sub_key}'] = sub_value
        else:
            result[key] = [str(value)]
    return result


def _build_payload(trace_id, code, message, detail=None, field_errors=None):
    return {
        'code': code,
        'message': message,
        'detail': detail if detail is not None else {},
        'field_errors': field_errors if field_errors is not None else {},
        'trace_id': trace_id,
    }


def api_exception_handler(exc, context):
    """DRF 全局异常处理器：所有错误统一成契约结构。"""
    request = context.get('request') if context else None
    trace_id = get_trace_id(request)

    if isinstance(exc, ApiError):
        return Response(
            _build_payload(trace_id, exc.code, exc.message, exc.detail_payload, exc.field_errors),
            status=exc.status_code,
        )

    response = drf_exception_handler(exc, context)

    if response is None:
        # 未被 DRF 识别的异常（含 DEBUG 下的程序异常）
        logger.exception(
            '未处理异常 trace_id=%s path=%s',
            trace_id,
            getattr(request, 'path', ''),
        )
        return Response(
            _build_payload(trace_id, 'INTERNAL_ERROR', STATUS_MESSAGES[500]),
            status=500,
        )

    status_code = response.status_code
    data = response.data
    code = STATUS_CODES.get(status_code, 'ERROR')
    field_errors = {}
    detail = {}

    if isinstance(data, dict) and 'detail' not in data:
        # 字段级校验错误：{"field": ["错误"]}
        code = 'VALIDATION_ERROR'
        message = '请求校验失败'
        field_errors = _normalize_field_errors(data)
    elif isinstance(data, dict):
        detail_value = data.get('detail')
        if status_code == 401:
            message = STATUS_MESSAGES[401]
        else:
            message = str(detail_value) if detail_value else STATUS_MESSAGES.get(status_code, '请求失败')
    elif isinstance(data, list):
        message = STATUS_MESSAGES.get(status_code, '请求失败')
        detail = {'errors': data}
    else:
        message = str(data) if data else STATUS_MESSAGES.get(status_code, '请求失败')

    # 保留原响应头（例如 401 的 WWW-Authenticate）
    response.data = _build_payload(trace_id, code, message, detail, field_errors)
    return response