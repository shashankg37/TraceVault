from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.agents.common import ScopeError
from app.agents.runner import AGENTS, run_agents, run_investigation
from app.agents.investigation import sync_rag

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentRequest(BaseModel):
    caseCtx: dict[str, Any]
    agents: list[str] | None = None


class RagRequest(BaseModel):
    caseCtx: dict[str, Any]
    question: str = Field(min_length=1, max_length=4000)


class InvestigationRequest(BaseModel):
    caseCtx: dict[str, Any]
    objective: str = Field(min_length=1, max_length=4000)


@router.post("/run")
def run(request: AgentRequest, x_internal_secret: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize(x_internal_secret)
    try:
        return run_agents(request.caseCtx, request.agents)
    except (ValueError, ScopeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/rag")
def rag(request: RagRequest, x_internal_secret: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize(x_internal_secret)
    try:
        return {"caseId": request.caseCtx.get("caseId"), "result": sync_rag(request.caseCtx, request.question), "persistence": "caller_persists_json"}
    except ScopeError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/investigate")
def investigate(request: InvestigationRequest, x_internal_secret: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize(x_internal_secret)
    try:
        return run_investigation(request.caseCtx, request.objective)
    except (ValueError, ScopeError) as exc:
        raise HTTPException(422, str(exc)) from exc


def _authorize(value: str | None) -> None:
    expected = os.getenv("INTERNAL_SECRET")
    if expected and value != expected:
        raise HTTPException(401, "Invalid internal service credential")
