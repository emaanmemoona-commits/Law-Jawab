import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import create_access_token, create_refresh_token, decode_token
from app.db.session import Base, get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.role import Role
from app.models.user import User


@pytest.fixture
def auth_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_tables = [table for table in Base.metadata.sorted_tables if table.name != "legal_chunks"]
    Base.metadata.create_all(engine, tables=test_tables)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, test_session
    app.dependency_overrides.clear()
    engine.dispose()


def create_role(session_factory, role_name: str) -> None:
    with session_factory() as db:
        db.add(Role(name=role_name))
        db.commit()


def create_user(
    session_factory,
    role_name: str,
    *,
    is_active: bool = True,
    password_hash: str = "test-hash",
) -> tuple[int, str]:
    with session_factory() as db:
        role = Role(name=role_name)
        db.add(role)
        db.flush()
        user = User(
            email=f"{role_name}@example.com",
            password_hash=password_hash,
            full_name="Test User",
            role=role,
            is_active=is_active,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id, role.name


def test_registration_hashes_password(auth_client):
    client, session_factory = auth_client
    create_role(session_factory, "student_general")
    password = "StrongPassword123"

    response = client.post(
        "/api/auth/register",
        json={
            "email": "new.user@example.com",
            "password": password,
            "full_name": "New User",
        },
    )

    assert response.status_code == 200
    assert response.json()["role"] == "student_general"
    with session_factory() as db:
        user = db.query(User).filter_by(email="new.user@example.com").one()
        assert user.password_hash != password
        assert verify_password(password, user.password_hash)
        event = db.query(AuditLog).one()
        assert event.action == "auth.registration.succeeded"
        assert event.actor_user_id == user.id


def test_registration_rejects_duplicate_email(auth_client):
    client, session_factory = auth_client
    create_role(session_factory, "student_general")
    payload = {
        "email": "duplicate@example.com",
        "password": "StrongPassword123",
        "full_name": "Duplicate User",
    }

    first_response = client.post("/api/auth/register", json=payload)
    second_response = client.post("/api/auth/register", json=payload)

    assert first_response.status_code == 200
    assert second_response.status_code == 409


def test_login_returns_access_token_and_httponly_refresh_cookie(auth_client):
    client, session_factory = auth_client
    password = "StrongPassword123"
    create_user(
        session_factory,
        "student_general",
        password_hash=hash_password(password),
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "student_general@example.com", "password": password},
    )

    assert response.status_code == 200
    body = response.json()
    access_claims = decode_token(body["access_token"], expected_type="access")
    refresh_cookie = response.cookies.get("refresh_token")
    assert access_claims["role"] == "student_general"
    assert refresh_cookie is not None
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "refresh_token" not in body
    with session_factory() as db:
        event = db.query(AuditLog).one()
        assert event.action == "auth.login.succeeded"
        stored_values = " ".join(
            str(getattr(event, field))
            for field in (
                "action",
                "resource_type",
                "resource_id",
                "ip_address",
                "user_agent",
            )
        )
        assert password not in stored_values
        assert body["access_token"] not in stored_values
        assert refresh_cookie not in stored_values


def test_login_rejects_incorrect_password(auth_client):
    client, session_factory = auth_client
    create_user(
        session_factory,
        "student_general",
        password_hash=hash_password("StrongPassword123"),
    )

    response = client.post(
        "/api/auth/login",
        json={
            "email": "student_general@example.com",
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == 401
    with session_factory() as db:
        event = db.query(AuditLog).one()
        assert event.action == "auth.login.failed"
        assert event.actor_user_id is None


def test_refresh_returns_new_access_token(auth_client):
    client, session_factory = auth_client
    password = "StrongPassword123"
    create_user(
        session_factory,
        "student_general",
        password_hash=hash_password(password),
    )
    login_response = client.post(
        "/api/auth/login",
        json={"email": "student_general@example.com", "password": password},
    )
    assert login_response.status_code == 200

    response = client.post("/api/auth/refresh")

    assert response.status_code == 200
    claims = decode_token(response.json()["access_token"], expected_type="access")
    assert claims["role"] == "student_general"
    with session_factory() as db:
        events = db.query(AuditLog).order_by(AuditLog.id).all()
        assert [event.action for event in events] == [
            "auth.login.succeeded",
            "auth.refresh.succeeded",
        ]


def test_inactive_user_cannot_login_or_use_access_token(auth_client):
    client, session_factory = auth_client
    password = "StrongPassword123"
    user_id, role_name = create_user(
        session_factory,
        "student_general",
        is_active=False,
        password_hash=hash_password(password),
    )

    login_response = client.post(
        "/api/auth/login",
        json={"email": "student_general@example.com", "password": password},
    )
    me_response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": (
                f"Bearer {create_access_token(user_id=user_id, role=role_name)}"
            )
        },
    )

    assert login_response.status_code == 401
    assert me_response.status_code == 401


def test_me_requires_access_token(auth_client):
    client, _ = auth_client

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_rejects_refresh_token(auth_client):
    client, session_factory = auth_client
    user_id, role_name = create_user(session_factory, "student_general")
    token = create_refresh_token(user_id=user_id, role=role_name)

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_me_returns_authenticated_user(auth_client):
    client, session_factory = auth_client
    user_id, role_name = create_user(session_factory, "student_general")
    token = create_access_token(user_id=user_id, role=role_name)

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == user_id
    assert response.json()["role"] == "student_general"


def test_admin_route_rejects_non_admin(auth_client):
    client, session_factory = auth_client
    user_id, role_name = create_user(session_factory, "student_general")
    token = create_access_token(user_id=user_id, role=role_name)

    response = client.get(
        "/api/admin/ingestion",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_admin_route_accepts_admin(auth_client):
    client, session_factory = auth_client
    user_id, role_name = create_user(session_factory, "admin")
    token = create_access_token(user_id=user_id, role=role_name)

    response = client.get(
        "/api/admin/ingestion",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200


def test_admin_document_status_request_is_audited(auth_client):
    client, session_factory = auth_client
    user_id, role_name = create_user(session_factory, "admin")
    token = create_access_token(user_id=user_id, role=role_name)

    response = client.patch(
        "/api/admin/documents/42/status",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    with session_factory() as db:
        event = db.query(AuditLog).one()
        assert event.action == "admin.document_status.requested"
        assert event.actor_user_id == user_id
        assert event.resource_id == "42"


def test_workspace_routes_require_authentication(auth_client):
    client, _ = auth_client

    list_response = client.get("/api/workspaces")
    create_response = client.post("/api/workspaces", json={"title": "Research"})

    assert list_response.status_code == 401
    assert create_response.status_code == 401


def test_workspace_create_and_list_are_scoped_to_authenticated_owner(auth_client):
    client, session_factory = auth_client
    owner_a_id, owner_a_role = create_user(session_factory, "student_general")
    owner_b_id, owner_b_role = create_user(session_factory, "lawyer_researcher")
    owner_a_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=owner_a_id, role=owner_a_role)}"
    }
    owner_b_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=owner_b_id, role=owner_b_role)}"
    }

    create_a = client.post(
        "/api/workspaces",
        headers=owner_a_headers,
        json={"title": "A's workspace"},
    )
    create_b = client.post(
        "/api/workspaces",
        headers=owner_b_headers,
        json={"title": "B's workspace"},
    )

    assert create_a.status_code == 201
    assert create_a.json()["owner_id"] == owner_a_id
    assert create_b.status_code == 201
    assert create_b.json()["owner_id"] == owner_b_id

    list_a = client.get("/api/workspaces", headers=owner_a_headers)
    list_b = client.get("/api/workspaces", headers=owner_b_headers)

    assert [workspace["title"] for workspace in list_a.json()] == ["A's workspace"]
    assert [workspace["title"] for workspace in list_b.json()] == ["B's workspace"]

    spoofed_owner = client.post(
        "/api/workspaces",
        headers=owner_a_headers,
        json={"title": "Spoofed", "owner_id": owner_b_id},
    )
    assert spoofed_owner.status_code == 422
