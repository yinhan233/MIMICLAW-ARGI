from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timezone
from app.database import get_db
from app.models import Device, Command, CommandResult, DeviceBinding
from app.schemas.command import (
    CommandCreateReq, CommandItem, CommandPullResp,
    CommandAckReq, CommandHistoryItem
)
from app.utils.security import verify_password
from app.api.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/api/v1", tags=["命令"])


def _auth_user_device(device_id: UUID, user_id: UUID, db: Session):
    binding = db.query(DeviceBinding).filter(
        DeviceBinding.device_id == device_id,
        DeviceBinding.user_id == user_id,
        DeviceBinding.is_active == True
    ).first()
    if not binding:
        raise HTTPException(status_code=4002, detail="无权限操作该设备")
    return binding


@router.post("/devices/{device_id}/commands", response_model=dict)
def create_command(device_id: UUID, req: CommandCreateReq, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=4003, detail="设备不存在")
    _auth_user_device(device_id, current_user.id, db)
    dedupe = f"manual_{device_id}_{req.command_type}"
    existing = db.query(Command).filter(
        Command.device_id == device_id,
        Command.dedupe_key == dedupe,
        Command.status.in_(["pending", "sent"])
    ).first()
    if existing:
        return {"command_id": existing.id, "status": existing.status, "duplicate": True}
    cmd = Command(
        device_id=device_id,
        command_type=req.command_type,
        payload=req.payload,
        source=req.source,
        status="pending",
        dedupe_key=dedupe,
        expires_at=datetime.now(timezone.utc)
    )
    db.add(cmd)
    db.commit()
    db.refresh(cmd)
    return {"command_id": cmd.id, "status": cmd.status}


@router.get("/device/commands/pull", response_model=CommandPullResp)
def pull_commands(x_device_id: UUID, x_device_token: str, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == x_device_id).first()
    if not device or not verify_password(x_device_token, device.device_token_hash or ""):
        raise HTTPException(status_code=4001, detail="设备认证失败")
    pending = db.query(Command).filter(
        Command.device_id == x_device_id,
        Command.status == "pending"
    ).order_by(Command.issued_at).limit(10).all()
    for cmd in pending:
        cmd.status = "sent"
    db.commit()
    return CommandPullResp(items=[
        CommandItem(
            command_id=c.id,
            command_type=c.command_type,
            payload=c.payload,
            issued_at=c.issued_at,
            status=c.status
        ) for c in pending
    ])


@router.post("/device/commands/{command_id}/ack")
def ack_command(command_id: UUID, req: CommandAckReq, db: Session = Depends(get_db)):
    cmd = db.query(Command).filter(Command.id == command_id).first()
    if not cmd:
        raise HTTPException(status_code=4003, detail="命令不存在")
    cmd.status = "acked" if req.status == "done" else "failed"
    result = CommandResult(
        command_id=cmd.id,
        device_id=cmd.device_id,
        ack_status=req.status,
        result_payload=req.result_payload,
        error_code=req.error_code,
        error_message=req.error_message,
        acked_at=datetime.now(timezone.utc)
    )
    db.add(result)
    db.commit()
    return {"ack_received": True}


@router.get("/devices/{device_id}/commands", response_model=dict)
def list_commands(device_id: UUID, page: int = 1, page_size: int = 20, db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    _auth_user_device(device_id, current_user.id, db)
    cmds = db.query(Command).filter(Command.device_id == device_id).order_by(
        Command.issued_at.desc()
    ).offset((page - 1) * page_size).limit(page_size).all()
    total = db.query(Command).filter(Command.device_id == device_id).count()
    results_map = {r.command_id: r for r in db.query(CommandResult).filter(
        CommandResult.command_id.in_([c.id for c in cmds])).all()}
    items = []
    for c in cmds:
        r = results_map.get(c.id)
        items.append(CommandHistoryItem(
            command_id=c.id, command_type=c.command_type,
            payload=c.payload, status=c.status,
            issued_at=c.issued_at,
            acked_at=r.acked_at if r else None,
            result_payload=r.result_payload if r else None,
            error_code=r.error_code if r else None
        ))
    return {"items": items, "total": total, "page": page, "page_size": page_size}
