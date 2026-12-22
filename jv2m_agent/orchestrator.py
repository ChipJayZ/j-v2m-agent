"""Provider-neutral orchestration for Markdown Skills."""

from __future__ import annotations

from dataclasses import dataclass
from contextlib import nullcontext
from copy import deepcopy
from typing import Any, Protocol

from .skill_registry import SkillRegistry, SkillSpec, WorkflowStep
from .contracts import InvalidOutput, validate


class SkillAdapter(Protocol):
    def complete(self, *, prompt: str, skill: SkillSpec, context: dict[str, Any]) -> dict[str, Any]:
        """Return one JSON-compatible object without performing side effects."""


OrchestrationError = InvalidOutput


@dataclass(frozen=True)
class SkillRun:
    step: WorkflowStep
    skill: SkillSpec
    prompt: str
    output: dict[str, Any]


class SkillOrchestrator:
    """Load a Skill, assemble its context, and validate the adapter boundary."""

    def __init__(self, registry: SkillRegistry | None = None):
        self.registry = registry or SkillRegistry()

    def available(self) -> list[dict[str, str]]:
        return [
            {"id": skill.skill_id, "description": skill.description, "path": str(skill.path)}
            for skill in self.registry.list()
        ]

    def execute(self, step_id: str, context: dict[str, Any], adapter: SkillAdapter, *,
                specialist=None, observe=None) -> SkillRun:
        if not isinstance(context, dict):
            raise OrchestrationError("Skill context must be an object")
        step = self.registry.step(step_id)
        skill = self.registry.load(step.skill_id)
        prompt = self.registry.prompt(step_id, context)
        if specialist:
            prompt = specialist.prompt(step.agent_id, prompt, context)
        with observe('execute') if observe else nullcontext():
            output = deepcopy(adapter.complete(prompt=prompt, skill=skill, context=deepcopy(context)))
        with observe('validate') if observe else nullcontext():
            validate(step_id, output, context)
        return SkillRun(step=step, skill=skill, prompt=prompt, output=output)
