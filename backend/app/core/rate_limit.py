from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request
from app.core.config import settings

limiter = Limiter(key_func=get_remote_address)

def get_user_identifier(request: Request) -> str:
    """Get user identifier for rate limiting (IP or user_id if authenticated)"""
    if settings.DEBUG:
        return "testing"

    user = getattr(request.state, "user", None)
    if user and user.get("user_id"):
        return f"user:{user['user_id']}"
    return get_remote_address(request)

user_limiter = Limiter(key_func=get_user_identifier, enabled=not settings.DEBUG)
