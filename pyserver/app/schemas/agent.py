from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Any, Dict


class AgentEvaluateReq(BaseModel):
    device_id: UUID
    trigger_type: str = "manual"


class RecommendedCommand(BaseModel):
    command_type: str
    payload: Dict[str, Any]


class AgentEvaluateResp(BaseModel):
    agent_run_id: UUID
    decision: str
    decision_reason: str
    recommended_command: Optional[RecommendedCommand] = None


class AgentRunItem(BaseModel):
    id: UUID
    device_id: UUID
    trigger_type: str
    input_summary: str
    rag_context_summary: Optional[str] = None
    decision: Optional[str] = None
    decision_reason: Optional[str] = None
    recommended_command_type: Optional[str] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
