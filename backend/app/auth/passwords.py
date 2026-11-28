import re

from passlib.context import CryptContext

_password_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
)

_ARGON2_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).+$")


def validate_password(password: str) -> str | None:
    if len(password) < 12:
        return "Password must be at least 12 characters long."

    if len(password) > 128:
        return "Password must be no more than 128 characters long."

    if not _ARGON2_PATTERN.match(password):
        return "Password must contain uppercase, lowercase, and numeric characters."

    return None


def hash_password(password: str) -> str:
    error = validate_password(password)
    if error:
        raise ValueError(error)

    return _password_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_context.verify(password, password_hash)
    except (TypeError, ValueError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _password_context.needs_update(password_hash)