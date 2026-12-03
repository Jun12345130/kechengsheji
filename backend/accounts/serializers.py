"""登录参数校验。"""

from django.contrib.auth import authenticate
from rest_framework import serializers

from core.exceptions import ApiError


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get('request'),
            username=attrs['username'],
            password=attrs['password'],
        )
        if user is None:
            # 用户不存在、密码错误、账号停用统一响应，避免账号枚举
            raise ApiError(
                code='INVALID_CREDENTIALS',
                message='用户名或密码错误',
                status_code=400,
            )
        attrs['user'] = user
        return attrs