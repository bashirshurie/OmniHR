from django.middleware.csrf import get_token, rotate_token
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import TenantScopedViewSetMixin
from apps.core.utils import client_ip

from . import services
from .cookies import clear_refresh_cookie, enforce_csrf, get_refresh_cookie, set_refresh_cookie
from .filters import UserLookupFilter
from .models import User
from .permissions import IsHROrHiringManager
from .serializers import (
    AuthTokenResponseSerializer,
    ChangePasswordSerializer,
    CsrfResponseSerializer,
    LoginSerializer,
    MeSerializer,
    UserLookupSerializer,
)
from .throttles import LoginRateThrottle

AUTH_TAG = ["auth"]


class CookieAuthView(APIView):
    """Endpoints authenticated by the refresh cookie (or not at all), not by a Bearer token.
    A stale Authorization header must not break login/refresh/logout."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get_authenticate_header(self, request):
        # Keep 401 as 401 (DRF turns it into 403 when no authenticator offers a header).
        return 'Bearer realm="api"'


def _token_response(user, tokens, request, status_code=status.HTTP_200_OK) -> Response:
    response = Response(
        {"access": tokens.access, "user": MeSerializer(user).data}, status=status_code
    )
    set_refresh_cookie(response, tokens.refresh)
    get_token(request._request)  # make sure the CSRF cookie is (re)sent
    return response


@extend_schema(tags=AUTH_TAG, responses=CsrfResponseSerializer)
class CsrfView(CookieAuthView):
    """GET auth/csrf/ — sets the csrftoken cookie (readable by JS, CSRF_COOKIE_HTTPONLY=False)."""

    tenant_exempt = "Issues a CSRF cookie; reads no data."

    def get(self, request):
        return Response({"csrf_token": get_token(request._request)})


@extend_schema(
    tags=AUTH_TAG,
    request=LoginSerializer,
    responses={
        200: AuthTokenResponseSerializer,
        401: OpenApiResponse(description="invalid_credentials"),
        429: OpenApiResponse(description="throttled (LOGIN_THROTTLE_RATE per IP, default 5/min)"),
    },
)
class LoginView(CookieAuthView):
    """POST auth/login/ — access token in the body; refresh token as an httpOnly cookie."""

    tenant_exempt = "Authenticates by globally unique email; returns only the caller's own user."
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = services.login(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            ip=client_ip(request),
            request=request._request,
        )
        rotate_token(request._request)  # new CSRF secret per login
        return _token_response(user, tokens, request)


@extend_schema(
    tags=AUTH_TAG,
    request=None,
    responses={
        200: AuthTokenResponseSerializer,
        401: OpenApiResponse(description="token_not_valid"),
        403: OpenApiResponse(description="csrf_failed"),
    },
)
class RefreshView(CookieAuthView):
    """POST auth/refresh/ — reads the refresh cookie, requires X-CSRFToken; rotates + blacklists."""

    tenant_exempt = "Rotates the caller's own refresh token; returns only the caller's own user."

    def post(self, request):
        enforce_csrf(request)
        user, tokens = services.refresh(raw_refresh=get_refresh_cookie(request))
        return _token_response(user, tokens, request)


@extend_schema(
    tags=AUTH_TAG,
    request=None,
    responses={204: None, 403: OpenApiResponse(description="csrf_failed")},
)
class LogoutView(CookieAuthView):
    """POST auth/logout/ — blacklists the refresh cookie and clears it. Requires X-CSRFToken."""

    tenant_exempt = "Blacklists the caller's own refresh token; reads no other data."
    allow_password_change_pending = True

    def post(self, request):
        enforce_csrf(request)
        services.logout(raw_refresh=get_refresh_cookie(request), ip=client_ip(request))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


@extend_schema(
    tags=AUTH_TAG,
    request=ChangePasswordSerializer,
    responses={200: AuthTokenResponseSerializer},
)
class ChangePasswordView(APIView):
    """POST auth/change-password/ — clears must_change_password; other sessions are logged out
    and this session gets a fresh token pair."""

    tenant_exempt = "Changes request.user's own password only."
    allow_password_change_pending = True

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.change_password(
            user=request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
            ip=client_ip(request),
        )
        return _token_response(request.user, tokens, request)


@extend_schema(tags=["me"], responses=MeSerializer)
class MeView(APIView):
    """GET me/ — the current user."""

    tenant_exempt = "Returns request.user (and their own company) only."
    allow_password_change_pending = True

    def get(self, request):
        return Response(MeSerializer(request.user).data)


@extend_schema(tags=["users"])
class UserLookupViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """D-23: active users of the caller's company for pickers (interviewer, filters).
    HR Admin and Hiring Manager only; other roles → 403. Another company's user → 404."""

    queryset = User.objects.filter(is_active=True)
    serializer_class = UserLookupSerializer
    permission_classes = [IsHROrHiringManager]
    filterset_class = UserLookupFilter
    search_fields = ["full_name"]
    ordering_fields = ["full_name"]
    ordering = ["full_name", "id"]
