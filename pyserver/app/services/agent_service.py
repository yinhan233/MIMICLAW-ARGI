from typing import Optional, Dict, Any
from uuid import UUID
from sqlalchemy.orm import Session
from app.models import (
    Device, DeviceProfile, CropSpecies, CropProfile,
    DeviceLLMOverride, UserLLMCredential, TelemetryLog, AgentRun, Command
)
from app.services.rag_service import rag_client


async def evaluate_telemetry(db: Session, device_id: UUID, telemetry_id: int,
                              trigger_type: str = "telemetry") -> AgentRun:
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise ValueError("Device not found")

    profile = device.profile
    crop_species = profile.crop_species if profile else None
    crop_code = crop_species.code if crop_species else None
    stage_code = profile.crop_species_id and db.query(CropProfile).filter(
        CropProfile.crop_species_id == profile.crop_species_id,
        CropProfile.stage_code == _infer_stage(profile)
    ).first().stage_code if profile else None

    latest_telemetry = db.query(TelemetryLog).filter(TelemetryLog.id == telemetry_id).first()

    rag_result = await rag_client.query(
        query=f"作物={crop_code or '通用'}, 阶段={stage_code or '通用'}, 当前指标: lux={latest_telemetry.lux}, temp={latest_telemetry.temperature_c}",
        crop_code=crop_code,
        stage_code=stage_code,
        limit=5
    )

    decision, reason, command_type, command_payload = _decide_action(
        latest_telemetry, profile, rag_result.get("answer", "")
    )

    agent_run = AgentRun(
        device_id=device_id,
        telemetry_log_id=telemetry_id,
        trigger_type=trigger_type,
        input_summary=f"lux={latest_telemetry.lux}, temp={latest_telemetry.temperature_c}, humidity={latest_telemetry.humidity_pct}",
        rag_context_summary=rag_result.get("answer", "")[:500] if rag_result else None,
        decision=decision,
        decision_reason=reason,
        recommended_command_type=command_type,
        recommended_payload=command_payload,
        status="success"
    )
    db.add(agent_run)
    db.commit()
    db.refresh(agent_run)

    if command_type and profile and _check_auto_enabled(command_type, profile):
        cmd = Command(
            device_id=device_id,
            agent_run_id=agent_run.id,
            command_type=command_type,
            payload=command_payload,
            source="agent",
            dedupe_key=f"agent_{device_id}_{command_type}_{latest_telemetry.id}"
        )
        db.add(cmd)
        db.commit()

    return agent_run


def _decide_action(telemetry: TelemetryLog, profile: Optional[DeviceProfile], rag_context: str) -> tuple:
    decisions = []

    if telemetry.lux is not None:
        if profile and profile.override_json and "light_min_lux" in profile.override_json:
            light_min = profile.override_json["light_min_lux"]
        else:
            light_min = 30000

        if telemetry.lux < light_min:
            decisions.append(("need_light", f"当前 lux={telemetry.lux}, 低于阈值 {light_min}", "led_control",
                              {"index": 255, "r": 255, "g": 180, "b": 120}))

    if telemetry.temperature_c is not None:
        if profile and profile.override_json and "temp_max_c" in profile.override_json:
            temp_max = profile.override_json["temp_max_c"]
        else:
            temp_max = 35.0
        if telemetry.temperature_c > temp_max:
            decisions.append(("need_ventilate", f"温度={telemetry.temperature_c}°C 偏高", "fan_run", {"seconds": 300}))

    if telemetry.soil_moisture_pct is not None:
        if profile and profile.override_json and "soil_moisture_min" in profile.override_json:
            soil_min = profile.override_json["soil_moisture_min"]
        else:
            soil_min = 50.0
        if telemetry.soil_moisture_pct < soil_min:
            decisions.append(("need_irrigation", f"土壤湿度={telemetry.soil_moisture_pct}% 偏低", "water_pump_run", {"seconds": 30}))

    if decisions:
        d = decisions[0]
        return d[0], d[1], d[2], d[3]
    return "no_action", "所有指标均在正常范围内", None, None


def _check_auto_enabled(command_type: str, profile: Optional[DeviceProfile]) -> bool:
    if not profile:
        return True
    if command_type == "led_control" and not profile.auto_light_enabled:
        return False
    if command_type in ("water_pump_run",) and not profile.auto_irrigation_enabled:
        return False
    return True


def _infer_stage(profile: Optional[DeviceProfile]) -> str:
    return "vegetative"
