"""Load and validate the specialist Agents bundled with J V2M."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from .skill_registry import SkillRegistry, package_path


class AgentRegistryError(ValueError):
    """Raised when the Agent catalog or a specialist contract is invalid."""


@dataclass(frozen=True)
class AgentSpec:
    agent_id: str
    path: Path
    manifest: dict[str, Any]
    instructions: str

    @property
    def job(self) -> str:
        return str(self.manifest.get("job", ""))

    @property
    def skills(self) -> tuple[str, ...]:
        return tuple(self.manifest.get("skills", []))

    @property
    def handoff_to(self) -> tuple[str, ...]:
        return tuple(self.manifest.get("handoff_to", []))


class AgentRegistry:
    """Resolve Agent IDs to local role contracts and declared Skills."""

    def __init__(self, package_root: str | Path | None = None):
        self.package_root = Path(package_root or package_path()).resolve()
        self.catalog_path = self.package_root / "agents" / "catalog.json"
        try:
            catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise AgentRegistryError(f"cannot read Agent catalog: {self.catalog_path}") from error
        entries = catalog.get("agents")
        if not isinstance(entries, list) or not entries:
            raise AgentRegistryError("agents/catalog.json agents must be a non-empty array")
        self._entries: dict[str, str] = {}
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                raise AgentRegistryError("Agent catalog entries require an id")
            agent_id = entry["id"].strip()
            relative_path = entry.get("path", agent_id)
            if not agent_id or not isinstance(relative_path, str) or not relative_path.strip():
                raise AgentRegistryError("Agent catalog entries require a non-empty path")
            if agent_id in self._entries:
                raise AgentRegistryError(f"duplicate Agent: {agent_id}")
            self._entries[agent_id] = relative_path
        self.skill_registry = SkillRegistry(self.package_root)
        declared_agents = self.skill_registry.manifest.get("agents")
        if not isinstance(declared_agents, list) or set(declared_agents) != set(self._entries):
            raise AgentRegistryError("root agent.json agents must match agents/catalog.json")

    def list(self) -> list[AgentSpec]:
        return [self.load(agent_id) for agent_id in self._entries]

    def load(self, agent_id: str) -> AgentSpec:
        if agent_id not in self._entries:
            raise AgentRegistryError(f"unknown Agent: {agent_id}")
        relative_path = Path(self._entries[agent_id])
        agents_root = (self.package_root / "agents").resolve()
        agent_path = (agents_root / relative_path).resolve()
        if agents_root not in agent_path.parents:
            raise AgentRegistryError(f"Agent path escapes catalog root: {agent_id}")
        manifest_path = agent_path / "agent.json"
        instructions_path = agent_path / "AGENT.md"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            raw_instructions = instructions_path.read_text(encoding="utf-8")
        except (OSError, json.JSONDecodeError) as error:
            raise AgentRegistryError(f"cannot load Agent: {agent_id}") from error
        if manifest.get("id") != agent_id:
            raise AgentRegistryError(f"Agent id mismatch in {manifest_path}")
        skills = manifest.get("skills", [])
        if not isinstance(skills, list) or not all(isinstance(item, str) for item in skills):
            raise AgentRegistryError(f"Agent skills must be a string array: {agent_id}")
        for skill_id in skills:
            self.skill_registry.load(skill_id)
        handoff_to = manifest.get("handoff_to", [])
        if not isinstance(handoff_to, list) or not all(isinstance(item, str) for item in handoff_to):
            raise AgentRegistryError(f"Agent handoff_to must be a string array: {agent_id}")
        if not raw_instructions.strip():
            raise AgentRegistryError(f"Agent instructions are empty: {instructions_path}")
        return AgentSpec(agent_id, agent_path, manifest, raw_instructions.strip())

    def validate(self) -> None:
        for agent in self.list():
            for target in agent.handoff_to:
                if target not in self._entries:
                    raise AgentRegistryError(f"Agent {agent.agent_id} hands off to undeclared Agent: {target}")
        for step in self.skill_registry.workflow:
            if step.agent_id not in self._entries:
                raise AgentRegistryError(
                    f"workflow step {step.step_id} references undeclared Agent: {step.agent_id}"
                )
            agent = self.load(step.agent_id)
            if step.skill_id not in agent.skills:
                raise AgentRegistryError(
                    f"workflow step {step.step_id} assigns Skill {step.skill_id} to Agent {step.agent_id}"
                )

    def for_skill(self, skill_id: str) -> AgentSpec:
        matches = [agent for agent in self.list() if skill_id in agent.skills]
        if len(matches) != 1:
            raise AgentRegistryError(
                f"Skill {skill_id} must belong to exactly one specialist Agent; found {len(matches)}"
            )
        return matches[0]

    def prompt(self, agent_id: str, skill_prompt: str, context: dict[str, Any]) -> str:
        agent = self.load(agent_id)
        return (
            f"You are the specialist Agent `{agent.agent_id}` in the J V2M collaboration.\n"
            f"Job: {agent.job}\n\n"
            f"{agent.instructions}\n\n"
            "Return one JSON object only. Preserve evidence, unknowns, permissions, and handoff limits.\n\n"
            f"Assigned Skill instructions:\n{skill_prompt}"
        )
