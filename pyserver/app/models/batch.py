import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, SmallInteger
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class BatchTask(Base):
    __tablename__ = "batch_tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    task_type = Column(String(32), nullable=False)
    target_scope = Column(String(16), nullable=False)
    payload = Column(JSONB, nullable=False)
    status = Column(String(16), default="pending", index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    finished_at = Column(DateTime(timezone=True), nullable=True)

    targets = relationship("BatchTaskTarget", back_populates="batch_task", cascade="all, delete-orphan")


class BatchTaskTarget(Base):
    __tablename__ = "batch_task_targets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_task_id = Column(UUID(as_uuid=True), ForeignKey("batch_tasks.id"), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    status = Column(String(16), default="pending")
    result_json = Column(JSONB, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    batch_task = relationship("BatchTask", back_populates="targets")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_type = Column(String(16), nullable=False)
    actor_id = Column(UUID(as_uuid=True), nullable=True)
    action = Column(String(64), nullable=False, index=True)
    resource_type = Column(String(32), nullable=True)
    resource_id = Column(String(64), nullable=True)
    detail_json = Column(JSONB, nullable=True)
    ip = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
