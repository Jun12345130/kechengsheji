"""CSV 读取：编码回退、表头校验、逐行解析。"""

import csv
import hashlib
import io

from core.exceptions import ApiError

from .specs import ENTITY_SPECS

MAX_FILE_SIZE = 5 * 1024 * 1024
SUPPORTED_ENCODINGS = ('utf-8-sig', 'gbk')


def read_upload(upload):
    """读取上传文件，返回 (文本, 摘要, 字节数)。"""
    size = getattr(upload, 'size', None) or 0
    if size > MAX_FILE_SIZE:
        raise ApiError(
            code='FILE_TOO_LARGE',
            message='文件超过 5 MB 上限',
            status_code=400,
            field_errors={'file': ['文件不能超过 5 MB']},
        )
    raw = upload.read()
    digest = hashlib.sha256(raw).hexdigest()

    for encoding in SUPPORTED_ENCODINGS:
        try:
            return raw.decode(encoding), digest, len(raw)
        except UnicodeDecodeError:
            continue

    raise ApiError(
        code='IMPORT_BAD_ENCODING',
        message='无法识别文件编码，请使用 UTF-8 或 GBK 保存 CSV',
        status_code=422,
        field_errors={'file': ['仅支持 UTF-8 / GBK 编码']},
    )


def parse_rows(text, entity):
    """解析 CSV，返回 [(行号, {列名: 值})]；空行不返回。"""
    spec = ENTITY_SPECS[entity]
    required = list(spec['required'])
    allowed = set(required) | set(spec['optional'])

    reader = csv.reader(io.StringIO(text, newline=''))
    try:
        header = next(reader)
    except StopIteration:
        header = []
    except csv.Error as exc:
        raise ApiError(
            code='IMPORT_BAD_HEADER',
            message=f'CSV 文件格式有误：{exc}',
            status_code=422,
            field_errors={'file': ['CSV 无法解析']},
        ) from exc

    header = [cell.strip() for cell in header]
    if not header or not any(header):
        raise ApiError(
            code='IMPORT_BAD_HEADER',
            message='CSV 缺少表头',
            status_code=422,
            field_errors={'file': ['首行必须是列名']},
        )

    non_empty = [cell for cell in header if cell]
    duplicates = sorted({cell for cell in non_empty if non_empty.count(cell) > 1})
    if duplicates:
        raise ApiError(
            code='IMPORT_BAD_HEADER',
            message='CSV 表头存在重复列名',
            status_code=422,
            field_errors={cell: ['列名重复'] for cell in duplicates},
        )

    missing = [column for column in required if column not in header]
    if missing:
        raise ApiError(
            code='IMPORT_BAD_HEADER',
            message='CSV 缺少必需列：' + '、'.join(missing),
            status_code=422,
            field_errors={column: ['缺少必需列'] for column in missing},
        )

    rows = []
    try:
        for row_no, values in enumerate(reader, start=2):
            if not any(cell.strip() for cell in values):
                continue
            data = {}
            for index, column in enumerate(header):
                if column not in allowed:
                    continue
                data[column] = values[index].strip() if index < len(values) else ''
            rows.append((row_no, data))
    except csv.Error as exc:
        raise ApiError(
            code='IMPORT_BAD_HEADER',
            message=f'CSV 文件格式有误：{exc}',
            status_code=422,
            field_errors={'file': ['CSV 无法解析']},
        ) from exc

    return rows