from fastapi import APIRouter, Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timezone
from typing import Optional
from app.database import get_db
from app.models import (
    User, Device, DeviceBinding, DeviceProfile, BatchTask, BatchTaskTarget,
    CropSpecies, CropProfile, DeviceGroupMember
)
from app.schemas.batch import (
    BatchConfigReq, BatchProfileReq, BatchTaskResp, BatchTaskDetail,
    BatchTaskTargetItem
)
from app.utils.security import decode_token

router = APIRouter(prefix="/api/v1", tags=["批量操作"])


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


def _apply_device_config(db: Session, device_id: UUID, config: dict):
    behavior = config.get("behavior", {})
    profile = db.query(DeviceProfile).filter(DeviceProfile.device_id == device_id).first()
    if not profile:
        profile = DeviceProfile(device_id=device_id)
        db.add(profile)
    if "auto_light_enabled" in behavior:
        profile.auto_light_enabled = behavior["auto_light_enabled"]
    if "auto_irrigation_enabled" in behavior:
        profile.auto_irrigation_enabled = behavior["auto_irrigation_enabled"]
    if "auto_fertilization_enabled" in behavior:
        profile.auto_fertilization_enabled = behavior["auto_fertilization_enabled"]
    db.commit()


@router.post("/batch/config", response_model=BatchTaskResp)
def batch_config(req: BatchConfigReq, db: Session = Depends(get_db),
                current_user: Optional[User] = Depends(get_current_user)):
    user_id = current_user.id if current_user else UUID("00000000-0000-0000-0000-000000000001")
    task = BatchTask(
        user_id=user_id,
        task_type="batch_config",
        target_scope=req.target_type,
        payload=req.config,
        status="pending"
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    target_ids = []
    if req.target_type == "devices":
        target_ids = req.device_ids or []
    elif req.target_type == "group" and req.target_id:
        members = db.query(DeviceGroupMember).filter(
            DeviceGroupMember.group_id == UUID(req.target_id)
        ).all()
        target_ids = [m.device_id for m in members]

    for dev_id in target_ids:
        binding = db.query(DeviceBinding).filter(
            DeviceBinding.device_id == dev_id,
            DeviceBinding.is_active == True
        ).first()
        if not binding:
            continue
        _apply_device_config(db, dev_id, req.config)
        target = BatchTaskTarget(batch_task_id=task.id, device_id=dev_id, status="done")
        db.add(target)
    db.commit()
    task.status = "done"
    task.finished_at = datetime.now(timezone.utc)
    db.commit()
    return BatchTaskResp(batch_task_id=task.id, status="done")


@router.post("/batch/profile", response_model=BatchTaskResp)
def batch_profile(req: BatchProfileReq, db: Session = Depends(get_db),
                 current_user: Optional[User] = Depends(get_current_user)):
    crop = db.query(CropSpecies).filter(CropSpecies.code == req.profile.get("crop_code")).first()
    if not crop:
        raise HTTPException(status_code=4003, detail=f"作物 {req.profile.get('crop_code')} 不存在")
    user_id = current_user.id if current_user else UUID("00000000-0000-0000-0000-000000000001")
    task = BatchTask(
        user_id=user_id,
        task_type="batch_profile",
        target_scope=req.target_type,
        payload=req.profile,
        status="pending"
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    target_ids = []
    if req.target_type == "devices":
        target_ids = req.device_ids or []
    elif req.target_type == "group" and req.target_id:
        members = db.query(DeviceGroupMember).filter(
            DeviceGroupMember.group_id == UUID(req.target_id)
        ).all()
        target_ids = [m.device_id for m in members]

    for dev_id in target_ids:
        profile = db.query(DeviceProfile).filter(DeviceProfile.device_id == dev_id).first()
        if not profile:
            profile = DeviceProfile(device_id=dev_id)
            db.add(profile)
        profile.crop_species_id = crop.id
        if req.profile.get("stage_code"):
            override = profile.override_json or {}
            override["stage_code"] = req.profile["stage_code"]
            profile.override_json = override
        db.commit()
        target = BatchTaskTarget(batch_task_id=task.id, device_id=dev_id, status="done")
        db.add(target)
    db.commit()
    task.status = "done"
    task.finished_at = datetime.now(timezone.utc)
    db.commit()
    return BatchTaskResp(batch_task_id=task.id, status="done")


@router.get("/batch/tasks/{batch_task_id}", response_model=BatchTaskDetail)
def get_batch_task(batch_task_id: UUID, db: Session = Depends(get_db)):
    task = db.query(BatchTask).filter(BatchTask.id == batch_task_id).first()
    if not task:
        raise HTTPException(status_code=4003, detail="任务不存在")
    targets = db.query(BatchTaskTarget).filter(BatchTaskTarget.batch_task_id == batch_task_id).all()
    return BatchTaskDetail(
        id=task.id, task_type=task.task_type, target_scope=task.target_scope,
        payload=task.payload, status=task.status,
        created_at=task.created_at, finished_at=task.finished_at,
        targets=[
            BatchTaskTargetItem(
                device_id=t.device_id, status=t.status,
                result_json=t.result_json, updated_at=t.updated_at
            ) for t in targets
        ]
    )
