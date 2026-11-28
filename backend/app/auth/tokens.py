import time
from uuid import uuid4

from jose import JWTError, jwt

from app.core.config import settings

ALGORITHM = "HS256"


class InvalidTokenError(Exception):
    pass


def _create_token(*, user_id: int, role: str, token_type: str, lifetime: int) -> str:
    now = int(time.time())
    claims = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + lifetime,
        "type": token_type,
    }
    if token_type == "refresh":
        claims["jti"] = str(uuid4())

    return jwt.encode(claims, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_access_token(*, user_id: int, role: str) -> str:
    return _create_token(
        user_id=user_id,
        role=role,
        token_type="access",
        lifetime=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def create_refresh_token(*, user_id: int, role: str) -> str:
    return _create_token(
        user_id=user_id,
        role=role,
        token_type="refresh",
        lifetime=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
    )


def decode_token(token: str, *, expected_type: str) -> dict:
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[ALGORITHM],
        )
    except JWTError as exc:
        raise InvalidTokenError("Invalid or expired token") from exc

    required = ("sub", "role", "iat", "exp", "type")
    if any(claim not in claims for claim in required):
        raise InvalidTokenError("Token is missing required claims")

    if claims["type"] != expected_type:
        raise InvalidTokenError("Wrong token type")

    return claims