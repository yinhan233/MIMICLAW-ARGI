from app.database import SessionLocal
from app.models import AuditLog
from uuid import UUID
from datetime import datetime, timezone


def write_audit(actor_type: str, actor_id: UUID | None, action: str,
                 resource_type: str = None, resource_id: str = None,
                 detail: dict = None, ip: str = None):
    db = SessionLocal()
    try:
        log = AuditLog(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            detail_json=detail,
            ip=ip
        )
        db.add(log)
        db.commit()
    finally:
        db.close()
