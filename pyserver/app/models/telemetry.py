import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, BigInteger, Numeric
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class TelemetryLog(Base):
    __tablename__ = "telemetry_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False, index=True)
    ts = Column(DateTime(timezone=True), nullable=False, index=True)
    metric_type = Column(String(32), default="environment")
    lux = Column(Numeric(10, 2), nullable=True)
    temperature_c = Column(Numeric(5, 2), nullable=True)
    humidity_pct = Column(Numeric(5, 2), nullable=True)
    soil_temp_c = Column(Numeric(5, 2), nullable=True)
    soil_moisture_pct = Column(Numeric(10, 2), nullable=True)
    ec_us_cm = Column(Numeric(10, 2), nullable=True)
    ph = Column(Numeric(5, 2), nullable=True)
    nitrogen_mgkg = Column(Numeric(10, 2), nullable=True)
    phosphorus_mgkg = Column(Numeric(10, 2), nullable=True)
    potassium_mgkg = Column(Numeric(10, 2), nullable=True)
    water_level_cm = Column(Numeric(10, 2), nullable=True)
    fertilizer_level_cm = Column(Numeric(10, 2), nullable=True)
    raw_payload = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    device = relationship("Device", back_populates="telemetry_logs")
    agent_runs = relationship("AgentRun", back_populates="telemetry_log")


class DeviceEvent(Base):
    __tablename__ = "device_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False, index=True)
    event_type = Column(String(32), nullable=False)
    severity = Column(String(16), default="info")
    message = Column(Text, nullable=False)
    payload = Column(JSONB, nullable=True)
    ts = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
