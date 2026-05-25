from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Optional, List


class DeviceRegisterReq(BaseModel):
    mac_address: str = Field(..., pattern=r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
    firmware_version: Optional[str] = None
    hardware_version: Optional[str] = None
    capabilities: Optional[List[str]] = []


class DeviceRegisterResp(BaseModel):
    device_id: UUID
    device_token: str
    claim_status: str = "unclaimed"


class DeviceBindReq(BaseModel):
    binding_name: Optional[str] = None
    mac_address: str


class DeviceBindResp(BaseModel):
    device_id: UUID
    user_id: UUID
    binding_status: str = "active"


class LLMOverrideReq(BaseModel):
    provider: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None


class BehaviorConfigReq(BaseModel):
    auto_light_enabled: Optional[bool] = None
    auto_irrigation_enabled: Optional[bool] = None
    auto_fertilization_enabled: Optional[bool] = None


class DeviceConfigReq(BaseModel):
    llm: Optional[LLMOverrideReq] = None
    behavior: Optional[BehaviorConfigReq] = None


class ThresholdOverrides(BaseModel):
    light_min_lux: Optional[float] = None
    light_max_lux: Optional[float] = None
    temp_min_c: Optional[float] = None
    temp_max_c: Optional[float] = None


class DeviceProfileReq(BaseModel):
    crop_code: str
    stage_code: str
    nickname: Optional[str] = None
    threshold_overrides: Optional[ThresholdOverrides] = None


class CropSpeciesItem(BaseModel):
    crop_code: str
    name_zh: str
    name_en: Optional[str] = None
    category: Optional[str] = None

    class Config:
        from_attributes = True


class CropProfileItem(BaseModel):
    crop_code: str
    stage_code: str
    profile_name: str
    light_min_lux: Optional[float] = None
    light_max_lux: Optional[float] = None
    temp_min_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    humidity_min_pct: Optional[float] = None
    humidity_max_pct: Optional[float] = None
    soil_moisture_min: Optional[float] = None
    soil_moisture_max: Optional[float] = None
    ec_min: Optional[float] = None
    ec_max: Optional[float] = None
    ph_min: Optional[float] = None
    ph_max: Optional[float] = None

    class Config:
        from_attributes = True


class DeviceProfileData(BaseModel):
    crop_code: str
    stage_code: str
    nickname: Optional[str] = None
    auto_light_enabled: bool = True
    auto_irrigation_enabled: bool = True
    auto_fertilization_enabled: bool = False
    threshold_overrides: Optional[dict] = None

    class Config:
        from_attributes = True


class DeviceListItem(BaseModel):
    device_id: UUID
    name: str
    mac_address: str
    online_status: str
    last_seen_at: Optional[datetime] = None
    crop_code: Optional[str] = None
    stage_code: Optional[str] = None

    class Config:
        from_attributes = True


class DeviceDetail(BaseModel):
    device_id: UUID
    name: str
    mac_address: str
    firmware_version: Optional[str] = None
    hardware_version: Optional[str] = None
    online_status: str
    last_seen_at: Optional[datetime] = None
    profile: Optional[DeviceProfileData] = None

    class Config:
        from_attributes = True


class DeviceGroupReq(BaseModel):
    name: str
    device_ids: List[UUID]


class DeviceGroupItem(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    device_count: int = 0
    created_at: datetime

    class Config:
        from_attributes = True
