"""导入编排：解析 → 校验 → 记录 → 落库。"""

from django.db import transaction
from django.utils import timezone

from catalog.models import (
    Choice,
    HighSchool,
    JuniorSchool,
    Plan,
    Qualification,
    Student,
)
from catalog.audit import log_student_create
from core.exceptions import ApiError

from .models import ImportJob
from .parsers import parse_rows, read_upload
from .validators import VALIDATORS

ENTITY_MODELS = {
    'high_schools': HighSchool,
    'junior_schools': JuniorSchool,
    'students': Student,
    'plans': Plan,
    'qualifications': Qualification,
    'choices': Choice,
}


def job_payload(job, with_meta=False):
    payload = {
        'import_id': job.id,
        'entity': job.entity,
        'status': job.status,
        'dry_run': job.dry_run,
        'total': job.total,
        'imported': job.imported,
        'skipped': job.skipped,
        'valid': job.valid,
        'invalid': job.invalid,
        'errors': job.errors,
    }
    if with_meta:
        payload.update(
            {
                'filename': job.filename,
                'file_size': job.file_size,
                'created_at': timezone.localtime(job.created_at).isoformat()
                if timezone.is_aware(job.created_at)
                else job.created_at.isoformat(),
                'operator': (
                    {'id': job.operator_id, 'username': job.operator.username}
                    if job.operator_id
                    else None
                ),
            }
        )
    return payload


def run_import(version, entity, upload, dry_run, operator):
    text, digest, size = read_upload(upload)
    rows = parse_rows(text, entity)

    valid, errors = VALIDATORS[entity](version, rows)
    total = len(rows)
    invalid = len(errors)
    valid_count = len(valid)

    if total == 0 or valid_count == 0:
        job = ImportJob.objects.create(
            data_version=version,
            entity=entity,
            status=ImportJob.STATUS_FAILED,
            dry_run=dry_run,
            total=total,
            valid=valid_count,
            invalid=invalid,
            imported=0,
            skipped=invalid,
            errors=errors,
            filename=getattr(upload, 'name', '')[:255],
            file_size=size,
            content_sha256=digest,
            operator=operator,
        )
        raise ApiError(
            code='IMPORT_NO_VALID_ROWS',
            message='文件没有合法数据行，未导入任何数据',
            status_code=422,
            detail=job_payload(job, with_meta=True),
        )

    if invalid == 0:
        status = ImportJob.STATUS_VALIDATED if dry_run else ImportJob.STATUS_SUCCESS
    else:
        status = ImportJob.STATUS_VALIDATED if dry_run else ImportJob.STATUS_PARTIAL

    if dry_run:
        job = ImportJob.objects.create(
            data_version=version,
            entity=entity,
            status=status,
            dry_run=True,
            total=total,
            valid=valid_count,
            invalid=invalid,
            imported=0,
            skipped=invalid,
            errors=errors,
            filename=getattr(upload, 'name', '')[:255],
            file_size=size,
            content_sha256=digest,
            operator=operator,
        )
        return job

    with transaction.atomic():
        model = ENTITY_MODELS[entity]
        created_rows = model.objects.bulk_create([model(**row) for row in valid])
        job = ImportJob.objects.create(
            data_version=version,
            entity=entity,
            status=status,
            dry_run=False,
            total=total,
            valid=valid_count,
            invalid=invalid,
            imported=valid_count,
            skipped=invalid,
            errors=errors,
            filename=getattr(upload, 'name', '')[:255],
            file_size=size,
            content_sha256=digest,
            operator=operator,
        )
        if entity == 'students':
            # 批量导入的考生也写入成绩变更审计（source=import）。
            # MySQL 下 bulk_create 不一定回填主键，按考生号从库中回查。
            student_nos = [row.get('student_no') for row in valid]
            for student in Student.objects.filter(
                data_version=version, student_no__in=student_nos
            ):
                log_student_create(
                    version,
                    student,
                    'import',
                    operator,
                    reason=f'CSV 批量导入（ImportJob #{job.id}）',
                )
    return job
