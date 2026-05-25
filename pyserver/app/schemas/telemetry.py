from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Optional, List


class DeviceHeartbeatReq(BaseModel):
    device_id: UUID
    mac_address: str
    firmware_version: Optional[str] = None
    ip: Optional[str] = None
    status: str = "online"


class TelemetryMetrics(BaseModel):
    lux: Optional[float] = None
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    soil_moisture_pct: Optional[float] = None
    soil_temp_c: Optional[float] = None
    ec_us_cm: Optional[float] = None
    ph: Optional[float] = None
    nitrogen_mgkg: Optional[float] = None
    phosphorus_mgkg: Optional[float] = None
    potassium_mgkg: Optional[float] = None
    water_level_cm: Optional[float] = None
    fertilizer_level_cm: Optional[float] = None


class TelemetryUploadReq(BaseModel):
    device_id: UUID
    mac_address: str
    ts: Optional[datetime] = None
    metrics: TelemetryMetrics


class TelemetryUploadResp(BaseModel):
    telemetry_id: int
    accepted: bool = True
    next_action: str = "agent_evaluate"


class LatestTelemetry(BaseModel):
    telemetry_id: int
    ts: datetime
    lux: Optional[float] = None
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    soil_moisture_pct: Optional[float] = None
    ec_us_cm: Optional[float] = None
    ph: Optional[float] = None
    water_level_cm: Optional[float] = None
    fertilizer_level_cm: Optional[float] = None

    class Config:
        from_attributes = True
