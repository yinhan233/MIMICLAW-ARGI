from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Any


class BatchConfigReq(BaseModel):
    target_type: str = Field(..., pattern=r"^(group|devices)$")
    target_id: Optional[str] = None
    device_ids: Optional[List[UUID]] = None
    config: Dict[str, Any]


class BatchProfileReq(BaseModel):
    target_type: str = Field(..., pattern=r"^(group|devices)$")
    target_id: Optional[str] = None
    device_ids: Optional[List[UUID]] = None
    profile: Dict[str, Any]


class BatchTaskResp(BaseModel):
    batch_task_id: UUID
    status: str


class BatchTaskTargetItem(BaseModel):
    device_id: UUID
    status: str
    result_json: Optional[dict] = None
    updated_at: datetime

    class Config:
        from_attributes = True


class BatchTaskDetail(BaseModel):
    id: UUID
    task_type: str
    target_scope: str
    payload: dict
    status: str
    created_at: datetime
    finished_at: Optional[datetime] = None
    targets: List[BatchTaskTargetItem] = []

    class Config:
        from_attributes = True
