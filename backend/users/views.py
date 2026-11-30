from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import User
from .serializers import LoginSerializer, UserSerializer

# One-click demo logins (DEMO_MODE only). The accounts are created by `seed_demo`.
DEMO_LOGINS = {
    "admin": "admin@demo.example.com",
    "manager": "manager@demo.example.com",
}


class CsrfView(APIView):
    """Sets the csrftoken cookie so the SPA can send it back in a header."""

    permission_classes = [AllowAny]  # noqa: RUF012
    authentication_classes = []  # noqa: RUF012

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"detail": "CSRF cookie set"})


class LoginView(APIView):
    permission_classes = [AllowAny]  # noqa: RUF012
    authentication_classes = []  # noqa: RUF012
    throttle_classes = [ScopedRateThrottle]  # noqa: RUF012
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["email"].lower(),
            password=serializer.validated_data["password"],
        )
        if user is None:
            return Response(
                {"detail": "Invalid email or password"}, status=status.HTTP_400_BAD_REQUEST
            )
        login(request, user)
        return Response(UserSerializer(user).data)


class DemoLoginView(APIView):
    """GET: are demo logins enabled? POST {"role": "admin" | "manager"}: log in as that demo user."""

    permission_classes = [AllowAny]  # noqa: RUF012
    authentication_classes = []  # noqa: RUF012
    throttle_classes = [ScopedRateThrottle]  # noqa: RUF012
    throttle_scope = "login"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        return Response({"enabled": settings.DEMO_MODE, "roles": list(DEMO_LOGINS)})

    def post(self, request):
        if not settings.DEMO_MODE:
            return Response(status=status.HTTP_404_NOT_FOUND)
        email = DEMO_LOGINS.get(request.data.get("role"))
        if email is None:
            return Response({"detail": "Unknown demo role"}, status=status.HTTP_400_BAD_REQUEST)
        user = User.objects.filter(email=email, is_active=True).first()
        if user is None:
            return Response(
                {"detail": "Demo data is not loaded"}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class TeamView(generics.ListAPIView):
    """Active team members, for the owner filter and the "assign to" dropdown."""

    serializer_class = UserSerializer
    pagination_class = None
    permission_classes = [IsAuthenticated]  # noqa: RUF012
    queryset = User.objects.filter(is_active=True).order_by("first_name", "email")
    filter_backends = []  # noqa: RUF012
