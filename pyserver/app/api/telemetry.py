from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timezone
from app.database import get_db
from app.models import Device, TelemetryLog, DeviceBinding
from app.schemas.telemetry import (
    TelemetryUploadReq, TelemetryUploadResp,
    LatestTelemetry, DeviceHeartbeatReq
)
from app.utils.security import verify_password, decode_token
from app.services.agent_service import evaluate_telemetry
from app.models import User

router = APIRouter(prefix="/api/v1/device", tags=["设备端"])


def _auth_device(x_device_id: str, x_device_token: str, db: Session):
    try:
        device_id = UUID(x_device_id)
    except Exception:
        raise HTTPException(status_code=4001, detail="无效device_id")
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    if not device.device_token_hash:
        raise HTTPException(status_code=4001, detail="设备未授权")
    if not verify_password(x_device_token, device.device_token_hash):
        raise HTTPException(status_code=4001, detail="设备token错误")
    return device


@router.post("/heartbeat")
def heartbeat(req: DeviceHeartbeatReq, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == req.device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    if device.mac_address != req.mac_address:
        raise HTTPException(status_code=4000, detail="MAC不匹配")
    device.online_status = req.status
    device.last_seen_at = datetime.now(timezone.utc)
    if req.firmware_version:
        device.firmware_version = req.firmware_version
    db.commit()
    return {"ok": True}


@router.post("/telemetry", response_model=TelemetryUploadResp)
async def upload_telemetry(
    req: TelemetryUploadReq,
    db: Session = Depends(get_db),
    x_device_id: str | None = Header(None, alias="X-Device-Id"),
    x_device_token: str | None = Header(None, alias="X-Device-Token"),
):
    device = db.query(Device).filter(Device.id == req.device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    if device.mac_address != req.mac_address:
        raise HTTPException(status_code=4000, detail="MAC不匹配")
    if x_device_id and x_device_token:
        auth_dev = _auth_device(x_device_id, x_device_token, db)
        if auth_dev.id != device.id:
            raise HTTPException(status_code=4001, detail="设备鉴权不匹配")
    log = TelemetryLog(
        device_id=req.device_id,
        ts=req.ts or datetime.now(timezone.utc),
        lux=req.metrics.lux,
        temperature_c=req.metrics.temperature_c,
        humidity_pct=req.metrics.humidity_pct,
        soil_moisture_pct=req.metrics.soil_moisture_pct,
        soil_temp_c=req.metrics.soil_temp_c,
        ec_us_cm=req.metrics.ec_us_cm,
        ph=req.metrics.ph,
        nitrogen_mgkg=req.metrics.nitrogen_mgkg,
        phosphorus_mgkg=req.metrics.phosphorus_mgkg,
        potassium_mgkg=req.metrics.potassium_mgkg,
        water_level_cm=req.metrics.water_level_cm,
        fertilizer_level_cm=req.metrics.fertilizer_level_cm,
        raw_payload=req.metrics.model_dump(),
    )
    db.add(log)
    device.last_seen_at = datetime.now(timezone.utc)
    device.online_status = "online"
    db.commit()
    db.refresh(log)

    if device.claim_status == "claimed":
        try:
            await evaluate_telemetry(db, req.device_id, log.id, trigger_type="telemetry")
        except Exception:
            pass

    return TelemetryUploadResp(telemetry_id=log.id, accepted=True, next_action="agent_evaluate")
