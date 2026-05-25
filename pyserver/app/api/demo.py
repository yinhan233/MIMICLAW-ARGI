from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from app.database import get_db
from app.models import Device, DeviceBinding, DeviceProfile, TelemetryLog, AgentRun
from app.schemas.demo import DemoLightCheckReq, DemoLightCheckResp
from app.services.agent_service import evaluate_telemetry
from app.services.rag_service import rag_client

router = APIRouter(prefix="/api/v1/demo", tags=["演示"])


@router.post("/run-light-check", response_model=DemoLightCheckResp)
async def demo_light_check(req: DemoLightCheckReq, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == req.device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")

    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == req.device_id,
        DeviceBinding.is_active == True
    ).first()
    user_name = "未知用户"
    if binding:
        user_name = binding.user.display_name or binding.user.username

    profile = device.profile
    crop_code = None
    stage_code = "vegetative"
    if profile and profile.crop_species:
        crop_code = profile.crop_species.code
        stage_code = profile.override_json.get("stage_code", "vegetative") if profile.override_json else "vegetative"

    rag_result = await rag_client.query(
        query=f"番茄{stage_code}阶段光照阈值和补光建议",
        crop_code=crop_code, stage_code=stage_code, limit=3
    )
    rag_summary = rag_result.get("answer", "暂无知识")

    temp_log = TelemetryLog(
        device_id=req.device_id,
        ts=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        lux=req.lux
    )
    db.add(temp_log)
    db.commit()
    db.refresh(temp_log)

    agent_run = await evaluate_telemetry(db, req.device_id, temp_log.id, trigger_type="demo")

    command = None
    if agent_run.recommended_command_type and agent_run.recommended_payload:
        command = {
            "command_type": agent_run.recommended_command_type,
            "payload": agent_run.recommended_payload
        }

    return DemoLightCheckResp(
        device_id=req.device_id,
        user=user_name,
        crop_code=crop_code or "未配置",
        stage_code=stage_code,
        rag_summary=rag_summary[:200],
        decision=agent_run.decision or "no_action",
        command=command
    )
