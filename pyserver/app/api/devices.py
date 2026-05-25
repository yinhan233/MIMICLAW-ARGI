from fastapi import APIRouter, Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from uuid import UUID
from typing import Optional
from app.database import get_db
from app.models import (
    User, Device, DeviceBinding, DeviceProfile, DeviceLLMOverride,
    DeviceGroup, DeviceGroupMember, CropSpecies, CropProfile
)
from app.schemas.device import (
    DeviceRegisterReq, DeviceRegisterResp, DeviceBindReq, DeviceBindResp,
    DeviceConfigReq, DeviceProfileReq, DeviceListItem, DeviceDetail,
    DeviceProfileData, CropSpeciesItem, CropProfileItem, DeviceGroupReq,
    DeviceGroupItem, LLMOverrideReq, BehaviorConfigReq
)
from app.utils.security import (
    hash_password, generate_device_code, generate_device_token, decode_token
)

router = APIRouter(prefix="/api/v1", tags=["设备"])
router_device = APIRouter(prefix="/api/v1/device", tags=["设备端"])
security = HTTPBearer()


def get_current_user(
    cred: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id")
) -> Optional[User]:
    if x_user_id:
        try:
            uid = UUID(x_user_id)
            return db.query(User).filter(User.id == uid).first()
        except Exception:
            pass
    if cred:
        payload = decode_token(cred.credentials)
        if payload and payload.get("type") == "access":
            try:
                uid = UUID(payload["sub"])
                return db.query(User).filter(User.id == uid).first()
            except Exception:
                pass
    return None


@router.post("/device/register", response_model=DeviceRegisterResp)
def register_device(req: DeviceRegisterReq, db: Session = Depends(get_db)):
    existing = db.query(Device).filter(Device.mac_address == req.mac_address).first()
    if existing:
        device_token = generate_device_token()
        existing.device_token_hash = hash_password(device_token)
        existing.claim_status = "unclaimed"
        existing.firmware_version = req.firmware_version
        existing.hardware_version = req.hardware_version
        existing.capabilities = req.capabilities
        db.commit()
        return DeviceRegisterResp(
            device_id=existing.id,
            device_token=device_token,
            claim_status="unclaimed"
        )
    device_token = generate_device_token()
    device = Device(
        device_code=generate_device_code(),
        mac_address=req.mac_address,
        device_token_hash=hash_password(device_token),
        firmware_version=req.firmware_version,
        hardware_version=req.hardware_version,
        capabilities=req.capabilities,
        claim_status="unclaimed",
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    return DeviceRegisterResp(device_id=device.id, device_token=device_token, claim_status="unclaimed")


@router.post("/devices/{device_id}/bind", response_model=DeviceBindResp)
def bind_device(device_id: UUID, req: DeviceBindReq, db: Session = Depends(get_db),
                current_user: Optional[User] = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=4001, detail="请先登录")
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    if device.mac_address != req.mac_address:
        raise HTTPException(status_code=4000, detail="MAC地址不匹配")
    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == device_id,
        DeviceBinding.user_id == current_user.id,
        DeviceBinding.is_active == True
    ).first()
    if binding:
        raise HTTPException(status_code=4005, detail="已绑定该设备")
    binding = DeviceBinding(
        device_id=device_id,
        user_id=current_user.id,
        binding_name=req.binding_name,
        binding_role="owner",
        is_active=True
    )
    db.add(binding)
    device.claim_status = "claimed"
    if not device.name or device.name == "未命名设备":
        device.name = req.binding_name or "盆栽设备"
    db.commit()
    return DeviceBindResp(device_id=device_id, user_id=current_user.id, binding_status="active")


@router.get("/devices", response_model=dict)
def list_devices(db: Session = Depends(get_db),
                 current_user: Optional[User] = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=4001, detail="请先登录")
    bindings = db.query(DeviceBinding).filter(
        DeviceBinding.user_id == current_user.id,
        DeviceBinding.is_active == True
    ).all()
    device_ids = [b.device_id for b in bindings]
    if not device_ids:
        return {"items": [], "total": 0}
    devices = db.query(Device).filter(Device.id.in_(device_ids)).all()
    items = []
    for d in devices:
        profile = db.query(DeviceProfile).filter(DeviceProfile.device_id == d.id).first()
        crop_code = None
        stage_code = None
        if profile and profile.crop_species:
            crop_code = profile.crop_species.code
            stage_code = _get_stage_from_profile(profile)
        items.append(DeviceListItem(
            device_id=d.id, name=d.name, mac_address=d.mac_address,
            online_status=d.online_status, last_seen_at=d.last_seen_at,
            crop_code=crop_code, stage_code=stage_code
        ))
    return {"items": items, "total": len(items)}


@router.get("/devices/{device_id}", response_model=DeviceDetail)
def get_device(device_id: UUID, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    profile = db.query(DeviceProfile).filter(DeviceProfile.device_id == device_id).first()
    crop_code = None
    stage_code = None
    prof_data = None
    if profile:
        if profile.crop_species:
            crop_code = profile.crop_species.code
        stage_code = _get_stage_from_profile(profile)
        prof_data = DeviceProfileData(
            crop_code=crop_code or "unknown",
            stage_code=stage_code,
            nickname=profile.nickname,
            auto_light_enabled=profile.auto_light_enabled,
            auto_irrigation_enabled=profile.auto_irrigation_enabled,
            auto_fertilization_enabled=profile.auto_fertilization_enabled,
            threshold_overrides=profile.override_json
        )
    return DeviceDetail(
        device_id=device.id, name=device.name, mac_address=device.mac_address,
        firmware_version=device.firmware_version, hardware_version=device.hardware_version,
        online_status=device.online_status, last_seen_at=device.last_seen_at,
        profile=prof_data
    )


def _get_stage_from_profile(profile: DeviceProfile) -> str:
    return profile.override_json.get("stage_code", "vegetative") if profile.override_json else "vegetative"


@router.post("/devices/{device_id}/config")
def update_device_config(device_id: UUID, req: DeviceConfigReq, db: Session = Depends(get_db),
                         current_user: Optional[User] = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=4001, detail="请先登录")
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == device_id,
        DeviceBinding.user_id == current_user.id,
        DeviceBinding.binding_role == "owner"
    ).first()
    if not binding:
        raise HTTPException(status_code=4002, detail="无权限操作该设备")
    if req.behavior:
        profile = db.query(DeviceProfile).filter(DeviceProfile.device_id == device_id).first()
        if not profile:
            profile = DeviceProfile(device_id=device_id)
            db.add(profile)
        if req.behavior.auto_light_enabled is not None:
            profile.auto_light_enabled = req.behavior.auto_light_enabled
        if req.behavior.auto_irrigation_enabled is not None:
            profile.auto_irrigation_enabled = req.behavior.auto_irrigation_enabled
        if req.behavior.auto_fertilization_enabled is not None:
            profile.auto_fertilization_enabled = req.behavior.auto_fertilization_enabled
    if req.llm:
        override = db.query(DeviceLLMOverride).filter(DeviceLLMOverride.device_id == device_id).first()
        if not override:
            override = DeviceLLMOverride(device_id=device_id)
            db.add(override)
        if req.llm.provider:
            override.prompt_preset = req.llm.provider
        if req.llm.base_url:
            override.prompt_preset = (override.prompt_preset or "") + f"|{req.llm.base_url}"
        if req.llm.api_key:
            override.prompt_preset = (override.prompt_preset or "") + f"|key"
    db.commit()
    return {"device_id": device_id, "updated": True}


@router.post("/devices/{device_id}/profile")
def update_device_profile(device_id: UUID, req: DeviceProfileReq, db: Session = Depends(get_db),
                          current_user: Optional[User] = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=4001, detail="请先登录")
    crop = db.query(CropSpecies).filter(CropSpecies.code == req.crop_code).first()
    if not crop:
        raise HTTPException(status_code=4003, detail=f"作物 {req.crop_code} 不存在")
    profile = db.query(DeviceProfile).filter(DeviceProfile.device_id == device_id).first()
    if not profile:
        profile = DeviceProfile(device_id=device_id)
        db.add(profile)
    profile.crop_species_id = crop.id
    profile.nickname = req.nickname
    if req.threshold_overrides:
        override = profile.override_json or {}
        if req.threshold_overrides.light_min_lux is not None:
            override["light_min_lux"] = req.threshold_overrides.light_min_lux
        if req.threshold_overrides.light_max_lux is not None:
            override["light_max_lux"] = req.threshold_overrides.light_max_lux
        if req.threshold_overrides.temp_min_c is not None:
            override["temp_min_c"] = req.threshold_overrides.temp_min_c
        if req.threshold_overrides.temp_max_c is not None:
            override["temp_max_c"] = req.threshold_overrides.temp_max_c
        override["stage_code"] = req.stage_code
        profile.override_json = override
    db.commit()
    return {"device_id": device_id, "profile_updated": True}


@router.get("/crops", response_model=dict)
def list_crops(db: Session = Depends(get_db)):
    crops = db.query(CropSpecies).all()
    return {"items": [
        CropSpeciesItem(crop_code=c.code, name_zh=c.name_zh, name_en=c.name_en, category=c.category)
        for c in crops
    ]}


@router.get("/crops/{crop_code}/profiles", response_model=dict)
def get_crop_profiles(crop_code: str, db: Session = Depends(get_db)):
    crop = db.query(CropSpecies).filter(CropSpecies.code == crop_code).first()
    if not crop:
        raise HTTPException(status_code=4003, detail="作物不存在")
    profiles = db.query(CropProfile).filter(CropProfile.crop_species_id == crop.id).all()
    return {"items": [
        CropProfileItem(
            crop_code=crop_code, stage_code=p.stage_code, profile_name=p.profile_name,
            light_min_lux=float(p.light_min_lux) if p.light_min_lux else None,
            light_max_lux=float(p.light_max_lux) if p.light_max_lux else None,
            temp_min_c=float(p.temp_min_c) if p.temp_min_c else None,
            temp_max_c=float(p.temp_max_c) if p.temp_max_c else None,
            humidity_min_pct=float(p.humidity_min_pct) if p.humidity_min_pct else None,
            humidity_max_pct=float(p.humidity_max_pct) if p.humidity_max_pct else None,
            soil_moisture_min=float(p.soil_moisture_min) if p.soil_moisture_min else None,
            soil_moisture_max=float(p.soil_moisture_max) if p.soil_moisture_max else None,
            ec_min=float(p.ec_min) if p.ec_min else None,
            ec_max=float(p.ec_max) if p.ec_max else None,
            ph_min=float(p.ph_min) if p.ph_min else None,
            ph_max=float(p.ph_max) if p.ph_max else None,
        ) for p in profiles
    ]}


@router.post("/device-groups", response_model=dict)
def create_device_group(req: DeviceGroupReq, db: Session = Depends(get_db),
                       current_user: Optional[User] = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=4001, detail="请先登录")
    group = DeviceGroup(user_id=current_user.id, name=req.name)
    db.add(group)
    db.commit()
    db.refresh(group)
    for dev_id in req.device_ids:
        member = DeviceGroupMember(group_id=group.id, device_id=dev_id)
        db.add(member)
    db.commit()
    return {"group_id": group.id, "created": True}


@router.get("/device-groups", response_model=dict)
def list_device_groups(db: Session = Depends(get_db),
                       current_user: Optional[User] = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=4001, detail="请先登录")
    groups = db.query(DeviceGroup).filter(DeviceGroup.user_id == current_user.id).all()
    items = []
    for g in groups:
        count = db.query(DeviceGroupMember).filter(DeviceGroupMember.group_id == g.id).count()
        items.append(DeviceGroupItem(
            id=g.id, name=g.name, description=g.description,
            device_count=count, created_at=g.created_at
        ))
    return {"items": items}


@router.get("/devices/{device_id}/latest-telemetry", response_model=dict)
def get_latest_telemetry(device_id: UUID, db: Session = Depends(get_db)):
    from app.models import TelemetryLog
    latest = db.query(TelemetryLog).filter(
        TelemetryLog.device_id == device_id
    ).order_by(TelemetryLog.ts.desc()).first()
    if not latest:
        raise HTTPException(status_code=4003, detail="暂无遥测数据")
    return {
        "telemetry_id": latest.id,
        "ts": latest.ts.isoformat() if latest.ts else None,
        "lux": float(latest.lux) if latest.lux else None,
        "temperature_c": float(latest.temperature_c) if latest.temperature_c else None,
        "humidity_pct": float(latest.humidity_pct) if latest.humidity_pct else None,
        "soil_moisture_pct": float(latest.soil_moisture_pct) if latest.soil_moisture_pct else None,
        "ec_us_cm": float(latest.ec_us_cm) if latest.ec_us_cm else None,
        "ph": float(latest.ph) if latest.ph else None,
        "water_level_cm": float(latest.water_level_cm) if latest.water_level_cm else None,
    }
