"""为每个请求生成 trace_id，并统一错误响应结构。"""

import json

from .exceptions import STATUS_CODES, STATUS_MESSAGES, generate_trace_id

JSON_CONTENT_TYPE = 'application/json'


class TraceIdMiddleware:
    """成功响应不改 body，仅通过 X-Trace-Id 头携带请求标识。

    DRF 的 http_method_not_allowed 会直接返回 Response 而不经过异常处理器，
    这里对这类未包装的 JSON 错误体做统一兜底。
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.trace_id = generate_trace_id()
        response = self.get_response(request)
        self._normalize_error_body(response, request.trace_id)
        response['X-Trace-Id'] = request.trace_id
        return response

    def _normalize_error_body(self, response, trace_id):
        if response.status_code < 400:
            return
        if not response.get('Content-Type', '').startswith(JSON_CONTENT_TYPE):
            return
        if getattr(response, 'streaming', False):
            return
        try:
            payload = json.loads(response.content.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return
        if not isinstance(payload, dict) or 'code' in payload:
            return

        message = payload.get('detail') or STATUS_MESSAGES.get(response.status_code, '请求失败')
        body = {
            'code': STATUS_CODES.get(response.status_code, 'ERROR'),
            'message': str(message),
            'detail': {},
            'field_errors': {},
            'trace_id': trace_id,
        }
        response.content = json.dumps(body, ensure_ascii=False).encode('utf-8')
        response['Content-Length'] = str(len(response.content))