"""写操作幂等：相同 Idempotency-Key 在 10 分钟内返回首次结果。"""

import hashlib
import json

from django.core.cache import cache
from rest_framework.response import Response

from .exceptions import ApiError

IDEMPOTENCY_HEADER = 'Idempotency-Key'
IDEMPOTENCY_TTL = 600


def _request_digest(request):
    payload = {
        'method': request.method,
        'path': request.path,
        'query': sorted(request.query_params.items()),
        'data': request.data,
    }
    raw = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


class IdempotencyMixin:
    """为 POST/PUT/PATCH 增加幂等键校验与结果缓存（DELETE 天然幂等，不强制）。"""

    def idempotency_digest(self, request):
        """请求摘要；文件上传等场景可覆写为基于内容的摘要。"""
        return _request_digest(request)

    def post(self, request, *args, **kwargs):
        return self._idempotent(super().post, request, *args, **kwargs)

    def put(self, request, *args, **kwargs):
        return self._idempotent(super().put, request, *args, **kwargs)

    def patch(self, request, *args, **kwargs):
        return self._idempotent(super().patch, request, *args, **kwargs)

    def _idempotent(self, handler, request, *args, **kwargs):
        key = request.headers.get(IDEMPOTENCY_HEADER)
        if not key:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='缺少幂等键',
                status_code=400,
                field_errors={IDEMPOTENCY_HEADER: ['该请求头为必填项。']},
            )
        user_id = getattr(request.user, 'id', 'anon')
        cache_key = f'idem:{user_id}:{request.method}:{request.path}:{key}'
        digest = self.idempotency_digest(request)
        cached = cache.get(cache_key)
        if cached is not None:
            if cached['digest'] != digest:
                raise ApiError(
                    code='CONFLICT',
                    message='幂等键已被其他请求使用',
                    status_code=409,
                )
            return Response(cached['data'], status=cached['status'])
        response = handler(request, *args, **kwargs)
        if 200 <= response.status_code < 300:
            cache.set(
                cache_key,
                {'digest': digest, 'status': response.status_code, 'data': response.data},
                IDEMPOTENCY_TTL,
            )
        return response