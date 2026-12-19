from collections.abc import Mapping

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import LoginSerializer, RegisterSerializer, UserSerializer
from .services import ensure_teacher_invite


class RegisterView(generics.GenericAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    @extend_schema(responses={201: UserSerializer})
    def post(self, request):
        # Order of checks in the contract: 403 (wrong invite code) comes before 400 (bad body).
        data = request.data if isinstance(request.data, Mapping) else {}
        ensure_teacher_invite(data.get("role"), data.get("invite_code"))

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    # SimpleJWT views already have authentication_classes = () and permission_classes = ().
    serializer_class = LoginSerializer


class RefreshView(TokenRefreshView):
    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except InvalidToken as exc:
            raise AuthenticationFailed(
                "Refresh token is invalid or expired.", code="token_invalid"
            ) from exc


class MeView(generics.RetrieveAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user
