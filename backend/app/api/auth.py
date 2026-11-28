from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.passwords import (
    hash_password,
    password_needs_rehash,
    validate_password,
    verify_password,
)
from app.auth.tokens import (
    InvalidTokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.config import settings
from app.db.session import get_db
from app.models.role import Role
from app.models.user import User
from app.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["Auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=2, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/register")
def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    password_error = validate_password(payload.password)
    if password_error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=password_error,
        )

    email = str(payload.email).strip().lower()
    existing_user = db.query(User).filter(User.email == email).first()

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = db.query(Role).filter_by(name="student_general").one_or_none()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Default user role is not configured.",
        )

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    user = User(
        email=email,
        password_hash=password_hash,
        full_name=payload.full_name,
        role=role,
        is_active=True,
    )

    db.add(user)
    db.flush()
    record_audit_event(
        db,
        action="auth.registration.succeeded",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)

    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name,
    }


@router.get("/me")
def get_me(current_user: Annotated[User, Depends(get_current_user)]):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role.name,
    }


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if user is None or not verify_password(password, user.password_hash):
        return None

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.commit()

    return user


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
):
    user = authenticate_user(db, str(payload.email), payload.password)
    if user is None or not user.is_active:
        record_audit_event(
            db,
            action="auth.login.failed",
            resource_type="auth",
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    record_audit_event(
        db,
        action="auth.login.succeeded",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        request=request,
    )
    db.commit()
    response.set_cookie(
        key="refresh_token",
        value=create_refresh_token(user_id=user.id, role=user.role.name),
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/api/auth",
    )
    return {
        "access_token": create_access_token(user_id=user.id, role=user.role.name),
        "token_type": "bearer",
        "role": user.role.name,
    }


@router.post("/refresh")
def refresh_access_token(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    refresh_token: Annotated[str | None, Cookie()] = None,
):
    if refresh_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is required",
        )

    try:
        claims = decode_token(refresh_token, expected_type="refresh")
        user_id = int(claims["sub"])
    except (InvalidTokenError, TypeError, ValueError) as exc:
        record_audit_event(
            db,
            action="auth.refresh.failed",
            resource_type="auth",
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        record_audit_event(
            db,
            action="auth.refresh.failed",
            resource_type="auth",
            request=request,
        )
        db.commit()
        response.delete_cookie(key="refresh_token", path="/api/auth")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    record_audit_event(
        db,
        action="auth.refresh.succeeded",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        request=request,
    )
    db.commit()
    return {
        "access_token": create_access_token(user_id=user.id, role=user.role.name),
        "token_type": "bearer",
        "role": user.role.name,
    }