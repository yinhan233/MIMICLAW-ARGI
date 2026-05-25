from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timezone
from app.database import get_db
from app.schemas.rag import (
    RAGQueryReq, RAGQueryResp, RAGResultItem,
    ReindexResp
)
from app.schemas.agent import AgentEvaluateReq, AgentEvaluateResp, AgentRunItem, RecommendedCommand
from app.services.agent_service import evaluate_telemetry
from app.services.rag_service import rag_client
from app.models import AgentRun, TelemetryLog
from app.config import settings

router = APIRouter(prefix="/api/v1", tags=["RAG与Agent"])


@router.post("/rag/query", response_model=RAGQueryResp)
async def rag_query(req: RAGQueryReq):
    result = await rag_client.query(
        query=req.query,
        crop_code=req.crop_code,
        stage_code=req.stage_code,
        limit=req.limit
    )
    results = []
    for item in result.get("results", []):
        results.append(RAGResultItem(
            source=item.get("source", ""),
            heading=item.get("heading"),
            snippet=item.get("snippet", ""),
            score=item.get("score", 0.0)
        ))
    return RAGQueryResp(
        answer=result.get("answer", "未找到相关信息"),
        results=results
    )


@router.post("/rag/reindex", response_model=ReindexResp)
async def rag_reindex():
    result = await rag_client.reindex()
    return ReindexResp(
        documents=result.get("documents", 0),
        chunks=result.get("chunks", 0)
    )


@router.get("/rag/settings-url", response_model=dict)
def rag_settings_url():
    base = (settings.RAG_SERVER_URL or "").rstrip("/")
    return {"url": f"{base}/settings"}


@router.get("/rag/documents", response_model=dict)
def list_documents(db: Session = Depends(get_db)):
    import json
    import os

    manifest_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "knowledge_manifest.json")
    if not os.path.exists(manifest_path):
        return {"items": [], "note": "knowledge_manifest.json 不存在；请先启动 knowledge_server 并完成索引构建"}

    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        items = []
        for k, v in manifest.items():
            items.append(
                {
                    "source_path": k,
                    "chunks": v.get("chunks"),
                    "last_indexed_at": v.get("last_indexed_at"),
                }
            )
        return {"items": items, "total": len(items)}
    except Exception as e:
        return {"items": [], "error": str(e)}


@router.post("/agent/evaluate", response_model=AgentEvaluateResp)
async def agent_evaluate(req: AgentEvaluateReq, db: Session = Depends(get_db)):
    latest = db.query(TelemetryLog).filter(
        TelemetryLog.device_id == req.device_id
    ).order_by(TelemetryLog.ts.desc()).first()
    if not latest:
        raise HTTPException(status_code=4003, detail="无遥测数据，请先上报")
    agent_run = await evaluate_telemetry(db, req.device_id, latest.id, req.trigger_type)
    recommended = None
    if agent_run.recommended_command_type and agent_run.recommended_payload:
        recommended = RecommendedCommand(
            command_type=agent_run.recommended_command_type,
            payload=agent_run.recommended_payload
        )
    return AgentEvaluateResp(
        agent_run_id=agent_run.id,
        decision=agent_run.decision or "no_action",
        decision_reason=agent_run.decision_reason or "",
        recommended_command=recommended
    )


@router.get("/agent/runs/{agent_run_id}", response_model=dict)
def get_agent_run(agent_run_id: UUID, db: Session = Depends(get_db)):
    run = db.query(AgentRun).filter(AgentRun.id == agent_run_id).first()
    if not run:
        raise HTTPException(status_code=4003, detail="推理记录不存在")
    return {
        "agent_run_id": run.id,
        "device_id": run.device_id,
        "trigger_type": run.trigger_type,
        "input_summary": run.input_summary,
        "rag_context_summary": run.rag_context_summary,
        "decision": run.decision,
        "decision_reason": run.decision_reason,
        "recommended_command_type": run.recommended_command_type,
        "recommended_payload": run.recommended_payload,
        "status": run.status,
        "created_at": run.created_at.isoformat()
    }


@router.get("/devices/{device_id}/agent-runs", response_model=dict)
def list_agent_runs(device_id: UUID, page: int = 1, page_size: int = 20, db: Session = Depends(get_db)):
    runs = db.query(AgentRun).filter(AgentRun.device_id == device_id).order_by(
        AgentRun.created_at.desc()
    ).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            AgentRunItem(
                id=r.id, device_id=r.device_id, trigger_type=r.trigger_type,
                input_summary=r.input_summary, rag_context_summary=r.rag_context_summary,
                decision=r.decision, decision_reason=r.decision_reason,
                recommended_command_type=r.recommended_command_type,
                status=r.status, created_at=r.created_at
            ) for r in runs
        ],
        "total": db.query(AgentRun).filter(AgentRun.device_id == device_id).count()
    }
