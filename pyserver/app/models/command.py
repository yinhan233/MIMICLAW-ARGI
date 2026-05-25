import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, SmallInteger
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Command(Base):
    __tablename__ = "commands"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False, index=True)
    agent_run_id = Column(UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=True)
    command_type = Column(String(32), nullable=False)
    payload = Column(JSONB, nullable=False)
    priority = Column(SmallInteger, default=0)
    status = Column(String(16), default="pending", index=True)
    source = Column(String(32), default="agent")
    dedupe_key = Column(String(128), nullable=True, index=True)
    issued_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime(timezone=True), nullable=True)

    device = relationship("Device", back_populates="commands")
    result = relationship("CommandResult", back_populates="command", uselist=False, cascade="all, delete-orphan")
    agent_run = relationship("AgentRun", back_populates="commands")


class CommandResult(Base):
    __tablename__ = "command_results"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    command_id = Column(UUID(as_uuid=True), ForeignKey("commands.id"), nullable=False, unique=True)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    ack_status = Column(String(16), default="accepted")
    result_payload = Column(JSONB, nullable=True)
    error_code = Column(String(64), nullable=True)
    error_message = Column(Text, nullable=True)
    acked_at = Column(DateTime(timezone=True), nullable=True)

    command = relationship("Command", back_populates="result")
    device = relationship("Device", back_populates="command_results")
