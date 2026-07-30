import hmac

from fastapi import Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import settings

_serializer = URLSafeTimedSerializer(settings.secret_key, salt="admin-session")
SESSION_COOKIE = "admin_session"
SESSION_MAX_AGE = 60 * 60 * 12  # 12 часов


def check_credentials(username: str, password: str) -> bool:
    return hmac.compare_digest(username, settings.admin_username) and hmac.compare_digest(
        password, settings.admin_password
    )


def make_session_token() -> str:
    return _serializer.dumps({"user": settings.admin_username})


def is_authenticated(request: Request) -> bool:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return False
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return False
    return data.get("user") == settings.admin_username


def require_admin(request: Request) -> RedirectResponse | None:
    """Возвращает redirect на форму входа, если сессии нет; иначе None."""
    if not is_authenticated(request):
        return RedirectResponse(url="/admin/login", status_code=303)
    return None
