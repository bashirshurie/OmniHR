"""Auth business logic (X01, BR-34). Views stay thin and only deal with HTTP/cookies."""

from dataclasses import dataclass

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.services import log_action

from .models import User, normalize_email

USER_ENTITY = "User"


@dataclass(frozen=True)
class TokenPair:
    access: str
    refresh: str


def issue_tokens(user: User) -> TokenPair:
    refresh = RefreshToken.for_user(user)
    return TokenPair(access=str(refresh.access_token), refresh=str(refresh))


def login(*, email: str, password: str, ip: str | None, request=None) -> tuple[User, TokenPair]:
    """Check credentials and issue tokens. Every attempt is audited; failures record only the
    email that was tried and the IP, never the password (BR-36)."""
    email = normalize_email(email)
    user = authenticate(request, email=email, password=password)
    if user is None:
        known = User.objects.filter(email__iexact=email).values("pk", "company_id").first() or {}
        log_action(
            actor=None,
            action="auth.login_failed",
            entity=USER_ENTITY,
            entity_id=known.get("pk") or "",
            changes={"email": email},
            ip=ip,
            company_id=known.get("company_id"),  # the targeted account's HR sees the attempt
        )
        raise AuthenticationFailed("Invalid email or password.", code="invalid_credentials")

    tokens = issue_tokens(user)  # also updates last_login (UPDATE_LAST_LOGIN)
    log_action(actor=user, action="auth.login", entity=USER_ENTITY, entity_id=user.pk, ip=ip)
    return user, tokens


def refresh(*, raw_refresh: str | None) -> tuple[User, TokenPair]:
    """Rotate: the old refresh token is blacklisted, a new pair is returned (BR-34)."""
    if not raw_refresh:
        raise InvalidToken("No refresh token.")
    serializer = TokenRefreshSerializer(data={"refresh": raw_refresh})
    try:
        serializer.is_valid(raise_exception=True)
    except TokenError as exc:
        raise InvalidToken(str(exc)) from exc
    data = serializer.validated_data
    new_refresh = RefreshToken(data["refresh"])
    user = User.objects.get(pk=new_refresh["user_id"])
    return user, TokenPair(access=data["access"], refresh=data["refresh"])


def logout(*, raw_refresh: str | None, ip: str | None) -> None:
    """Blacklist the refresh token. Idempotent: an invalid/missing token is not an error."""
    if not raw_refresh:
        return
    try:
        token = RefreshToken(raw_refresh)
    except TokenError:
        return
    token.blacklist()
    user = User.objects.filter(pk=token.get("user_id")).first()
    log_action(actor=user, action="auth.logout", entity=USER_ENTITY, entity_id=token.get("user_id"), ip=ip)


def revoke_all_sessions(user: User) -> int:
    """Blacklist every outstanding refresh token of `user` (offboarding, BR-32). Returns how many."""
    count = 0
    for outstanding in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=outstanding)
        count += created
    return count


@transaction.atomic
def change_password(*, user: User, current_password: str, new_password: str, ip: str | None) -> TokenPair:
    """Change password, clear must_change_password, kill every other session (all outstanding
    refresh tokens are blacklisted) and return a fresh token pair for this session."""
    if not user.check_password(current_password):
        raise ValidationError({"current_password": ["Current password is incorrect."]})
    if current_password == new_password:
        raise ValidationError({"new_password": ["New password must differ from the current one."]})
    try:
        validate_password(new_password, user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc

    was_forced = user.must_change_password
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password", "updated_at"])

    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)

    log_action(
        actor=user,
        action="auth.password_changed",
        entity=USER_ENTITY,
        entity_id=user.pk,
        changes={"must_change_password": [True, False]} if was_forced else {},
        ip=ip,
    )
    return issue_tokens(user)
