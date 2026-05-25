import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, DateTime, Text, ForeignKey, Numeric, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Device(Base):
    __tablename__ = "devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_code = Column(String(32), unique=True, nullable=False, index=True)
    mac_address = Column(String(17), unique=True, nullable=False, index=True)
    serial_no = Column(String(64), nullable=True)
    device_token_hash = Column(String(255), nullable=True)
    claim_status = Column(String(16), default="unclaimed")
    name = Column(String(64), nullable=False, default="未命名设备")
    model = Column(String(64), nullable=True)
    firmware_version = Column(String(32), nullable=True)
    hardware_version = Column(String(32), nullable=True)
    capabilities = Column(JSONB, nullable=True, default=list)
    online_status = Column(String(16), default="offline")
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    registered_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    bindings = relationship("DeviceBinding", back_populates="device", cascade="all, delete-orphan")
    profile = relationship("DeviceProfile", back_populates="device", uselist=False, cascade="all, delete-orphan")
    llm_override = relationship("DeviceLLMOverride", back_populates="device", uselist=False, cascade="all, delete-orphan")
    group_memberships = relationship("DeviceGroupMember", back_populates="device", cascade="all, delete-orphan")
    telemetry_logs = relationship("TelemetryLog", back_populates="device", cascade="all, delete-orphan")
    commands = relationship("Command", back_populates="device", cascade="all, delete-orphan")
    command_results = relationship("CommandResult", back_populates="device", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="device")
    agent_runs = relationship("AgentRun", back_populates="device", cascade="all, delete-orphan")


class DeviceBinding(Base):
    __tablename__ = "device_bindings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    binding_name = Column(String(64), nullable=True)
    binding_role = Column(String(16), default="owner")
    is_active = Column(Boolean, default=True)
    bound_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    unbound_at = Column(DateTime(timezone=True), nullable=True)

    device = relationship("Device", back_populates="bindings")
    user = relationship("User", back_populates="bindings")


class DeviceGroup(Base):
    __tablename__ = "device_groups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    name = Column(String(64), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="device_groups")
    members = relationship("DeviceGroupMember", back_populates="device_group", cascade="all, delete-orphan")


class DeviceGroupMember(Base):
    __tablename__ = "device_group_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id = Column(UUID(as_uuid=True), ForeignKey("device_groups.id"), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    device_group = relationship("DeviceGroup", back_populates="members")
    device = relationship("Device", back_populates="group_memberships")


class DeviceProfile(Base):
    __tablename__ = "device_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False, unique=True)
    crop_species_id = Column(UUID(as_uuid=True), ForeignKey("crop_species.id"), nullable=True)
    nickname = Column(String(64), nullable=True)
    location_text = Column(String(128), nullable=True)
    auto_light_enabled = Column(Boolean, default=True)
    auto_irrigation_enabled = Column(Boolean, default=True)
    auto_fertilization_enabled = Column(Boolean, default=False)
    safety_lock = Column(Boolean, default=True)
    override_json = Column(JSONB, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    device = relationship("Device", back_populates="profile")
    crop_species = relationship("CropSpecies")


class DeviceLLMOverride(Base):
    __tablename__ = "device_llm_overrides"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False, unique=True)
    credential_id = Column(UUID(as_uuid=True), ForeignKey("user_llm_credentials.id"), nullable=True)
    prompt_preset = Column(String(64), nullable=True)
    temperature = Column(Numeric(4, 2), nullable=True)
    max_tokens = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    device = relationship("Device", back_populates="llm_override")
    credential = relationship("UserLLMCredential")
