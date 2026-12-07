"""Static agent registry API schemas."""

from pydantic import BaseModel


class AgentOut(BaseModel):
    name: str
    title: str
    description: str
    execution_mode: str = "manual approval required"


class AgentList(BaseModel):
    items: list[AgentOut]
    total: int
