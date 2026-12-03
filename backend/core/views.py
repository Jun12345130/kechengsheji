from django.db import connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    """健康检查：验证后端服务与数据库连接是否正常。"""
    db_ok = False
    db_error = ''
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        db_ok = True
    except Exception as exc:  # noqa: BLE001
        db_error = str(exc)

    return Response({
        'status': 'ok',
        'service': 'gz-admission-backend',
        'database': 'ok' if db_ok else 'error',
        'database_engine': connection.vendor,
        'database_name': connection.settings_dict.get('NAME'),
        'error': db_error,
    })