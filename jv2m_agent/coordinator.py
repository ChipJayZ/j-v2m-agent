"""Provider-neutral coordination between the J V2M specialist Agents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .agent_registry import AgentRegistry, AgentSpec
from .orchestrator import SkillAdapter, SkillOrchestrator, SkillRun


class CoordinatorError(ValueError):
    """Raised when a workflow handoff cannot be made safely."""


@dataclass(frozen=True)
class AgentRun:
    agent: AgentSpec
    skill_run: SkillRun
    prompt: str


class MultiAgentCoordinator:
    """Route one workflow step to one declared specialist Agent."""

    def __init__(self, package_root=None, agent_registry: AgentRegistry | None = None):
        self.agents = agent_registry or AgentRegistry(package_root)
        self.skills = SkillOrchestrator(self.agents.skill_registry)
        self.agents.validate()

    def route(self, step_id: str) -> AgentSpec:
        step = self.skills.registry.step(step_id)
        agent_id = step.agent_id
        agent = self.agents.load(agent_id)
        if step.skill_id not in agent.skills:
            raise CoordinatorError(f"Agent {agent_id} does not declare Skill {step.skill_id}")
        return agent

    def execute(self, step_id: str, context: dict[str, Any], adapter: SkillAdapter, *, observe=None) -> AgentRun:
        if not isinstance(context, dict):
            raise CoordinatorError("Agent context must be an object")
        agent = self.route(step_id)
        run = self.skills.execute(step_id, context, adapter, specialist=self.agents, observe=observe)
        return AgentRun(agent=agent, skill_run=run, prompt=run.prompt)

    def handoff(self, from_agent: str, to_agent: str, *, case_id: str,
                input_artifacts: list[str], evidence_level: str = "C0",
                unknowns: list[str] | None = None,
                permissions_required: list[str] | None = None) -> dict[str, Any]:
        source = self.agents.load(from_agent)
        self.agents.load(to_agent)
        if to_agent not in source.handoff_to:
            raise CoordinatorError(f"Agent {from_agent} cannot hand off to {to_agent}")
        return {
            "from_agent": from_agent,
            "to_agent": to_agent,
            "case_id": case_id,
            "input_artifacts": input_artifacts,
            "evidence_level": evidence_level,
            "unknowns": unknowns or [],
            "permissions_required": permissions_required or [],
            "status": "ready",
        }
