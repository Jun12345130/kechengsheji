"""结果、统计、导出与运行对比接口（只读）。"""

from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import CanViewResults
from core.masking import is_viewer_request, mask_for_viewer
from core.pagination import StandardPagination

from . import exports, services


class StudentResultListView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]
    pagination_class = StandardPagination

    def get(self, request, run_id):
        run = services.get_finished_run(run_id)
        queryset = services.student_queryset(run, request.query_params)
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            mask_for_viewer(services.build_student_list(run, page), request)
        )


class StudentResultDetailView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]

    def get(self, request, run_id, student_id):
        run = services.get_finished_run(run_id)
        return Response(mask_for_viewer(services.get_student_detail(run, student_id), request))


class PlanResultListView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]
    pagination_class = StandardPagination

    def get(self, request, run_id):
        run = services.get_finished_run(run_id)
        queryset = services.plan_queryset(run, request.query_params)
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            mask_for_viewer(services.build_plan_list(run, page), request)
        )


class PlanResultDetailView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]
    pagination_class = StandardPagination

    def get(self, request, run_id, plan_id):
        run = services.get_finished_run(run_id)
        plan = services.get_plan_or_404(run, plan_id)
        queryset = services.plan_admissions_queryset(run, plan)
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        payload = services.build_plan_detail(
            run, plan, page, paginator.page.paginator.count
        )
        return Response(mask_for_viewer(payload, request))


class JuniorSchoolResultView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]

    def get(self, request, run_id, junior_school_id):
        run = services.get_finished_run(run_id)
        return Response(
            mask_for_viewer(
                services.build_junior_school_result(run, junior_school_id), request
            )
        )


class RunStatsView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]

    def get(self, request, run_id):
        run = services.get_finished_run(run_id)
        return Response(mask_for_viewer(services.build_stats(run), request))


class RunExportView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]

    def perform_content_negotiation(self, request, force=False):
        # `format` 是契约中的导出格式参数（csv/xlsx），不能被 DRF 当成渲染器后缀，
        # 否则 `?format=xlsx` 会在内容协商阶段直接 404，无法返回 UNSUPPORTED_FORMAT。
        return JSONRenderer(), 'application/json'

    def get(self, request, run_id):
        run = services.get_finished_run(run_id)
        return exports.export_csv(
            run,
            request.query_params.get('type'),
            request.query_params,
            mask_viewer=is_viewer_request(request),
        )


class RunDiffView(APIView):
    permission_classes = [IsAuthenticated, CanViewResults]

    def get(self, request, run_id, other_run_id):
        base_run = services.get_finished_run(run_id)
        other_run = services.get_finished_run(other_run_id)
        return Response(
            mask_for_viewer(
                services.build_diff(base_run, other_run, request.query_params), request
            )
        )
