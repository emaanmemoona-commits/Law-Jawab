from fastapi import Request
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    request: Request,
    actor_user_id: int | None = None,
    resource_id: str | None = None,
) -> None:
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=client_ip,
            user_agent=user_agent[:512] if user_agent else None,
        )
    )
