"""统一分页：page / page_size，响应 {count, results}。"""

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .exceptions import ApiError


class StandardPagination(PageNumberPagination):
    """契约 0.3：page 默认 1，page_size 默认 20、上限 200。"""

    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 200

    def get_paginated_response(self, data):
        """契约 C2：列表响应只包含 count 与 results。"""
        return Response({'count': self.page.paginator.count, 'results': data})

    def paginate_queryset(self, queryset, request, view=None):
        field_errors = {}
        self._positive_int(request.query_params.get(self.page_query_param), 'page', field_errors)
        size = self._positive_int(
            request.query_params.get(self.page_size_query_param), 'page_size', field_errors
        )
        if size is not None and size > self.max_page_size:
            field_errors['page_size'] = [f'不能超过 {self.max_page_size}']
        if field_errors:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='分页参数有误',
                status_code=400,
                field_errors=field_errors,
            )
        return super().paginate_queryset(queryset, request, view)

    @staticmethod
    def _positive_int(raw, name, field_errors):
        if raw in (None, ''):
            return None
        try:
            value = int(raw)
        except (TypeError, ValueError):
            field_errors[name] = ['必须是正整数']
            return None
        if value < 1:
            field_errors[name] = ['必须是正整数']
            return None
        return value