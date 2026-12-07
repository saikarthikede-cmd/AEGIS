"""Authenticated read-only view of the fixed local agent registry."""

from fastapi import APIRouter, Depends

from app.api.dependencies import require_token
from app.orchestrator.agents import AGENTS
from app.orchestrator.schemas import AgentList, AgentOut

router = APIRouter(
    prefix="/agents",
    tags=["agents"],
    dependencies=[Depends(require_token)],
)

_DESCRIPTIONS = {
    "architecture_analysis": (
        "Reviews architecture and technical design using only the approved, sanitized context."
    ),
    "security_analysis": "Reviews security risks using only the approved, sanitized context.",
}


@router.get("", response_model=AgentList)
def list_agents() -> AgentList:
    items = [
        AgentOut(
            name=agent.name,
            title=agent.title,
            description=_DESCRIPTIONS.get(agent.name, "Specialized local review agent."),
        )
        for agent in AGENTS.values()
    ]
    return AgentList(items=items, total=len(items))
