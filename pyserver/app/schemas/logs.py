from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Optional, List


class ChatSendReq(BaseModel):
    device_id: UUID
    message: str


class ChatSendResp(BaseModel):
    conversation_id: UUID
    reply: str


class ConversationItem(BaseModel):
    id: UUID
    device_id: Optional[UUID] = None
    channel: str
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    class Config:
        from_attributes = True


class ConversationMessageItem(BaseModel):
    id: UUID
    sender_type: str
    content: str
    tool_calls_json: Optional[dict] = None
    created_at: datetime

    class Config:
        from_attributes = True


class LogEntry(BaseModel):
    log_id: str
    log_type: str
    ts: datetime
    summary: str
    detail: Optional[dict] = None

    class Config:
        from_attributes = True


class DeviceLogsResp(BaseModel):
    items: List[LogEntry]
    total: int
