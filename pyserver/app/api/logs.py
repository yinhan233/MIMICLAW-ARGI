from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timezone
from app.database import get_db
from app.models import Device, Conversation, ConversationMessage, TelemetryLog, AgentRun, DeviceBinding
from app.schemas.logs import ChatSendReq, ChatSendResp, ConversationItem, ConversationMessageItem, DeviceLogsResp, LogEntry
from app.services.rag_service import rag_client
from app.api.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/api/v1", tags=["对话与日志"])


@router.post("/chat/send", response_model=ChatSendResp)
async def chat_send(req: ChatSendReq, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    device = db.query(Device).filter(Device.id == req.device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == req.device_id,
        DeviceBinding.user_id == current_user.id,
        DeviceBinding.is_active == True
    ).first()
    if not binding:
        raise HTTPException(status_code=4002, detail="无权限操作该设备")

    profile = device.profile
    crop_code = profile.crop_species.code if profile and profile.crop_species else None
    stage_code = profile.override_json.get("stage_code", "vegetative") if profile and profile.override_json else "vegetative"

    conv = Conversation(device_id=req.device_id, channel="web")
    db.add(conv)
    db.commit()
    db.refresh(conv)

    user_msg = ConversationMessage(
        conversation_id=conv.id, sender_type="user", content=req.message
    )
    db.add(user_msg)
    db.commit()

    rag_result = await rag_client.query(
        query=f"用户问: {req.message}。设备当前种植: {crop_code or '未知'}, 阶段: {stage_code}",
        crop_code=crop_code, stage_code=stage_code, limit=3
    )
    rag_context = rag_result.get("answer", "")

    rag_summary = rag_context[:300] if rag_context else ""
    context_for_llm = f"你是智能盆栽助手。作物: {crop_code or '未知'}, 阶段: {stage_code}。知识参考: {rag_summary[:200]}"

    latest = db.query(TelemetryLog).filter(TelemetryLog.device_id == req.device_id).order_by(
        TelemetryLog.ts.desc()
    ).first()
    sensor_info = ""
    if latest:
        sensor_info = f"当前传感器数据: 光照={latest.lux}lux, 温度={latest.temperature_c}°C, 湿度={latest.humidity_pct}%, 土壤湿度={latest.soil_moisture_pct}%"

    reply = f"根据知识库信息: {rag_summary[:150] or '暂无相关知识'}"
    if sensor_info:
        reply += f"\n\n{sensor_info}"
    reply += f"\n\n{_simple_intent_reply(req.message, latest, rag_summary)}"

    agent_msg = ConversationMessage(
        conversation_id=conv.id, sender_type="agent", content=reply,
        tool_calls_json={"rag_used": True, "device_id": str(req.device_id)}
    )
    db.add(agent_msg)
    db.commit()

    return ChatSendResp(conversation_id=conv.id, reply=reply)


def _simple_intent_reply(message: str, latest, rag_summary: str) -> str:
    msg = message.lower()
    if any(k in msg for k in ["补光", "光照", "light", "lux"]):
        if latest and latest.lux:
            return f"当前光照为 {latest.lux}lux。" + ("建议开启补光灯。" if latest.lux < 30000 else "光照充足，暂不需要补光。")
    if any(k in msg for k in ["浇水", "灌溉", "water", "soil"]):
        if latest and latest.soil_moisture_pct:
            return f"当前土壤湿度为 {latest.soil_moisture_pct}%。" + ("土壤偏干，建议浇水。" if latest.soil_moisture_pct < 50 else "水分充足，暂不需要浇水。")
    if any(k in msg for k in ["温度", "temp"]):
        if latest and latest.temperature_c:
            return f"当前温度为 {latest.temperature_c}°C。" + ("温度偏高，建议通风。" if latest.temperature_c > 32 else "温度正常。")
    return "请问还有什么需要帮助的？"


@router.get("/devices/{device_id}/conversations", response_model=dict)
def list_conversations(device_id: UUID, page: int = 1, page_size: int = 20, db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == device_id,
        DeviceBinding.user_id == current_user.id,
        DeviceBinding.is_active == True
    ).first()
    if not binding:
        raise HTTPException(status_code=4002, detail="无权限查看该设备")
    convs = db.query(Conversation).filter(Conversation.device_id == device_id).order_by(
        Conversation.updated_at.desc()
    ).offset((page - 1) * page_size).limit(page_size).all()
    items = []
    for c in convs:
        count = db.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == c.id
        ).count()
        items.append(ConversationItem(
            id=c.id, device_id=c.device_id, channel=c.channel,
            title=c.title, created_at=c.created_at, updated_at=c.updated_at,
            message_count=count
        ))
    return {"items": items, "total": db.query(Conversation).filter(Conversation.device_id == device_id).count()}


@router.get("/conversations/{conversation_id}/messages", response_model=dict)
def list_messages(conversation_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=4003, detail="会话不存在")
    if conv.device_id:
        binding = db.query(DeviceBinding).filter(
            DeviceBinding.device_id == conv.device_id,
            DeviceBinding.user_id == current_user.id,
            DeviceBinding.is_active == True
        ).first()
        if not binding:
            raise HTTPException(status_code=4002, detail="无权限查看该会话")
    msgs = db.query(ConversationMessage).filter(
        ConversationMessage.conversation_id == conversation_id
    ).order_by(ConversationMessage.created_at).all()
    return {
        "items": [
            ConversationMessageItem(
                id=m.id, sender_type=m.sender_type,
                content=m.content, tool_calls_json=m.tool_calls_json,
                created_at=m.created_at
            ) for m in msgs
        ]
    }


@router.get("/devices/{device_id}/logs", response_model=DeviceLogsResp)
def get_device_logs(device_id: UUID, log_type: str = None, page: int = 1, page_size: int = 20, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == device_id,
        DeviceBinding.user_id == current_user.id,
        DeviceBinding.is_active == True
    ).first()
    if not binding:
        raise HTTPException(status_code=4002, detail="无权限查看该设备")
    from app.models import Command, CommandResult
    items = []
    total = 0

    if not log_type or log_type == "telemetry":
        tqs = db.query(TelemetryLog).filter(TelemetryLog.device_id == device_id).order_by(
            TelemetryLog.ts.desc()
        ).offset((page - 1) * page_size).limit(page_size)
        for t in tqs:
            items.append(LogEntry(
                log_id=str(t.id), log_type="telemetry", ts=t.ts,
                summary=f"lux={t.lux}, temp={t.temperature_c}°C, hum={t.humidity_pct}%",
                detail={"lux": t.lux, "temperature_c": t.temperature_c, "humidity_pct": t.humidity_pct,
                        "soil_moisture_pct": t.soil_moisture_pct, "ec_us_cm": t.ec_us_cm}
            ))
        total += db.query(TelemetryLog).filter(TelemetryLog.device_id == device_id).count()

    if not log_type or log_type == "command":
        cmds = db.query(Command).filter(Command.device_id == device_id).order_by(
            Command.issued_at.desc()
        ).limit(page_size)
        for c in cmds:
            items.append(LogEntry(
                log_id=str(c.id), log_type="command", ts=c.issued_at,
                summary=f"命令: {c.command_type} -> {c.status}",
                detail={"command_type": c.command_type, "payload": c.payload, "status": c.status}
            ))
        total += db.query(Command).filter(Command.device_id == device_id).count()

    if not log_type or log_type == "agent":
        runs = db.query(AgentRun).filter(AgentRun.device_id == device_id).order_by(
            AgentRun.created_at.desc()
        ).limit(page_size)
        for r in runs:
            items.append(LogEntry(
                log_id=str(r.id), log_type="agent", ts=r.created_at,
                summary=f"推理: {r.decision or 'no_action'} - {r.decision_reason or ''[:60]}",
                detail={"decision": r.decision, "reason": r.decision_reason,
                        "command_type": r.recommended_command_type, "payload": r.recommended_payload}
            ))
        total += db.query(AgentRun).filter(AgentRun.device_id == device_id).count()

    items.sort(key=lambda x: x.ts, reverse=True)
    return DeviceLogsResp(items=items[:page_size], total=len(items))
