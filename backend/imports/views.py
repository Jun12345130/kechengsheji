"""导入接口：模板下载、dry_run / 正式导入、记录查询。"""

import csv
import hashlib
import io
import json

from django.http import HttpResponse
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import CanViewImports, IsImportWriter
from catalog.models import DataVersion
from core.exceptions import ApiError
from core.idempotency import IdempotencyMixin

from .models import ImportJob
from .services import job_payload, run_import
from .specs import ENTITY_SPECS, columns_of


def _parse_dry_run(value):
    if value is None:
        return True
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', '是'):
        return True
    if text in ('false', '0', 'no', '否'):
        return False
    raise ApiError(
        code='VALIDATION_ERROR',
        message='dry_run 参数不合法',
        status_code=400,
        field_errors={'dry_run': ['只能是 true 或 false']},
    )


class ImportCreateView(IdempotencyMixin, APIView):
    permission_classes = [IsAuthenticated, IsImportWriter]
    parser_classes = [MultiPartParser, FormParser]

    def idempotency_digest(self, request):
        upload = request.FILES.get('file')
        file_digest = ''
        if upload is not None:
            hasher = hashlib.sha256()
            for chunk in upload.chunks():
                hasher.update(chunk)
            upload.seek(0)
            file_digest = hasher.hexdigest()
        payload = {
            'method': request.method,
            'path': request.path,
            'entity': request.data.get('entity', ''),
            'data_version_id': str(request.data.get('data_version_id', '')),
            'dry_run': str(request.data.get('dry_run', '')),
            'file': file_digest,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()

    def post(self, request, *args, **kwargs):
        return self._idempotent(self._handle_post, request, *args, **kwargs)

    def _handle_post(self, request):
        entity = (request.data.get('entity') or '').strip()
        if entity not in ENTITY_SPECS:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='导入类型不合法',
                status_code=400,
                field_errors={'entity': ['必须是六类实体之一']},
            )

        upload = request.FILES.get('file')
        if upload is None:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='请上传 CSV 文件',
                status_code=400,
                field_errors={'file': ['该字段为必填项。']},
            )
        if not (upload.name or '').lower().endswith('.csv'):
            raise ApiError(
                code='UNSUPPORTED_FORMAT',
                message='仅支持 CSV 文件',
                status_code=400,
                field_errors={'file': ['仅支持 .csv 格式']},
            )

        raw_version_id = request.data.get('data_version_id')
        if raw_version_id in (None, ''):
            raise ApiError(
                code='VALIDATION_ERROR',
                message='缺少数据版本',
                status_code=400,
                field_errors={'data_version_id': ['该字段为必填项。']},
            )
        try:
            version_id = int(raw_version_id)
        except (TypeError, ValueError):
            raise ApiError(
                code='VALIDATION_ERROR',
                message='数据版本不合法',
                status_code=400,
                field_errors={'data_version_id': ['必须是整数']},
            )

        version = DataVersion.objects.filter(pk=version_id).first()
        if version is None:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='数据版本不存在',
                status_code=400,
                field_errors={'data_version_id': ['数据版本不存在']},
            )
        if version.status == DataVersion.STATUS_LOCKED:
            raise ApiError(
                code='DATA_VERSION_LOCKED',
                message='当前数据版本已锁定，不可导入',
                status_code=409,
            )
        if version.data_frozen:
            raise ApiError(
                code='DATA_FROZEN',
                message='当前数据版本数据已冻结，不可导入；如需修改请先申请解冻',
                status_code=409,
            )
        if version.is_derived:
            raise ApiError(
                code='DERIVED_VERSION_READ_ONLY',
                message='派生版本仅允许修改志愿与规则参数，不支持批量导入基础数据',
                status_code=409,
                detail={
                    'data_version_id': version.id,
                    'source_version_id': version.source_version_id,
                },
            )

        dry_run = _parse_dry_run(request.data.get('dry_run'))
        job = run_import(version, entity, upload, dry_run, request.user)
        return Response(job_payload(job), status=200 if dry_run else 201)


class ImportDetailView(APIView):
    permission_classes = [IsAuthenticated, CanViewImports]

    def get(self, request, pk):
        job = ImportJob.objects.select_related('operator').filter(pk=pk).first()
        if job is None:
            raise ApiError(code='NOT_FOUND', message='导入记录不存在', status_code=404)
        return Response(job_payload(job, with_meta=True))


class ImportTemplateView(APIView):
    permission_classes = [IsAuthenticated, CanViewImports]

    def get(self, request, entity):
        if entity not in ENTITY_SPECS:
            raise ApiError(
                code='VALIDATION_ERROR',
                message='导入类型不合法',
                status_code=400,
                field_errors={'entity': ['必须是六类实体之一']},
            )
        buffer = io.StringIO(newline='')
        writer = csv.writer(buffer, lineterminator='\r\n')
        writer.writerow(columns_of(entity))
        content = '\ufeff' + buffer.getvalue()
        response = HttpResponse(content.encode('utf-8'), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="template_{entity}.csv"'
        return response
