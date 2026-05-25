from pydantic import BaseModel
from uuid import UUID
from typing import Optional, Dict, Any


class DemoLightCheckReq(BaseModel):
    device_id: UUID
    lux: float


class DemoLightCheckResp(BaseModel):
    device_id: UUID
    user: str
    crop_code: str
    stage_code: str
    rag_summary: str
    decision: str
    command: Optional[Dict[str, Any]] = None
