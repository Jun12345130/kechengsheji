"""认证接口：登录、当前用户、登出。"""

from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import resolve_role
from .serializers import LoginSerializer


def serialize_user(user):
    return {
        'id': user.id,
        'username': user.username,
        'role': resolve_role(user),
    }


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        token, _created = Token.objects.get_or_create(user=user)
        return Response({'user': serialize_user(user), 'token': token.key})


class MeView(APIView):
    def get(self, request):
        return Response(serialize_user(request.user))


class LogoutView(APIView):
    def post(self, request):
        token = request.auth
        if isinstance(token, Token):
            token.delete()
        else:
            Token.objects.filter(user=request.user).delete()
        return Response({'detail': '已退出登录'})