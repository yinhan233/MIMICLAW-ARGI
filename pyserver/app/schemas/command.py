from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Any


class CommandCreateReq(BaseModel):
    command_type: str
    payload: Dict[str, Any]
    source: str = "user_manual"


class CommandItem(BaseModel):
    command_id: UUID
    command_type: str
    payload: Dict[str, Any]
    issued_at: datetime
    status: str

    class Config:
        from_attributes = True


class CommandPullResp(BaseModel):
    items: List[CommandItem]


class CommandAckReq(BaseModel):
    status: str = Field(..., pattern=r"^(done|accepted|failed)$")
    result_payload: Optional[Dict[str, Any]] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class CommandHistoryItem(BaseModel):
    command_id: UUID
    command_type: str
    payload: Dict[str, Any]
    status: str
    issued_at: datetime
    acked_at: Optional[datetime] = None
    result_payload: Optional[Dict[str, Any]] = None
    error_code: Optional[str] = None

    class Config:
        from_attributes = True
