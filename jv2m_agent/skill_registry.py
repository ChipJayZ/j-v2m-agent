"""Load and validate the Markdown Skills bundled with J V2M."""

from __future__ import annotations

from ast import literal_eval
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


def package_path() -> Path:
    here = Path(__file__).resolve().parent
    bundle = here / "bundle"
    return bundle if (bundle / "agent.json").is_file() else here.parent


class SkillRegistryError(ValueError):
    """Raised when the agent manifest and bundled Skills are inconsistent."""


@dataclass(frozen=True)
class SkillSpec:
    skill_id: str
    path: Path
    metadata: dict[str, str]
    instructions: str

    @property
    def description(self) -> str:
        return self.metadata.get("description", "")


@dataclass(frozen=True)
class WorkflowStep:
    step_id: str
    from_status: str
    skill_id: str
    artifact: str
    next_status: str
    agent_id: str = "coordinator"


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise SkillRegistryError("SKILL.md must start with YAML frontmatter")
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].strip() == "---")
    except StopIteration as error:
        raise SkillRegistryError("SKILL.md frontmatter is not closed") from error
    metadata: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or ":" not in line:
            continue
        key, raw_value = line.split(":", 1)
        key = key.strip()
        raw_value = raw_value.strip()
        try:
            value = literal_eval(raw_value) if raw_value else ""
        except (SyntaxError, ValueError):
            value = raw_value
        metadata[key] = value if isinstance(value, str) else str(value)
    instructions = "\n".join(lines[end + 1:]).strip()
    if not instructions:
        raise SkillRegistryError("SKILL.md instructions are empty")
    return metadata, instructions


class SkillRegistry:
    """Resolve manifest Skill IDs to local, provider-neutral instructions."""

    def __init__(self, package_root: str | Path | None = None):
        self.package_root = Path(package_root or package_path()).resolve()
        self.manifest_path = self.package_root / "agent.json"
        try:
            self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise SkillRegistryError(f"cannot read agent manifest: {self.manifest_path}") from error
        self._skill_ids = tuple(self.manifest.get("skills", []))
        if not self._skill_ids or not all(isinstance(item, str) for item in self._skill_ids):
            raise SkillRegistryError("agent.json skills must be a non-empty string array")
        self._workflow = self._load_workflow()

    def _load_workflow(self) -> tuple[WorkflowStep, ...]:
        steps = self.manifest.get("workflow", [])
        if not isinstance(steps, list) or not steps:
            raise SkillRegistryError("agent.json workflow must be a non-empty array")
        result = []
        seen = set()
        for raw in steps:
            if not isinstance(raw, dict):
                raise SkillRegistryError("workflow entries must be objects")
            required = ("id", "from_status", "skill", "artifact", "next_status")
            if any(not isinstance(raw.get(key), str) or not raw[key].strip() for key in required):
                raise SkillRegistryError("workflow entries require non-empty string fields")
            if raw["id"] in seen:
                raise SkillRegistryError(f"duplicate workflow step: {raw['id']}")
            if raw["skill"] not in self._skill_ids:
                raise SkillRegistryError(f"workflow references undeclared Skill: {raw['skill']}")
            agent_id = raw.get("agent", "coordinator")
            if not isinstance(agent_id, str) or not agent_id.strip():
                raise SkillRegistryError("workflow agent must be a non-empty string")
            seen.add(raw["id"])
            result.append(
                WorkflowStep(
                    raw["id"], raw["from_status"], raw["skill"], raw["artifact"], raw["next_status"], agent_id
                )
            )
        return tuple(result)

    @property
    def workflow(self) -> tuple[WorkflowStep, ...]:
        return self._workflow

    def list(self) -> list[SkillSpec]:
        return [self.load(skill_id) for skill_id in self._skill_ids]

    def step(self, step_id: str) -> WorkflowStep:
        for step in self._workflow:
            if step.step_id == step_id:
                return step
        raise SkillRegistryError(f"unknown workflow step: {step_id}")

    def load(self, skill_id: str) -> SkillSpec:
        if skill_id not in self._skill_ids:
            raise SkillRegistryError(f"undeclared Skill: {skill_id}")
        path = (self.package_root / "skills" / skill_id / "SKILL.md").resolve()
        skills_root = (self.package_root / "skills").resolve()
        if skills_root not in path.parents or not path.is_file():
            raise SkillRegistryError(f"missing Skill file: {path}")
        metadata, instructions = _parse_frontmatter(path.read_text(encoding="utf-8"))
        if metadata.get("name") != skill_id:
            raise SkillRegistryError(f"Skill name mismatch in {path}")
        return SkillSpec(skill_id, path, metadata, instructions)

    def prompt(self, step_id: str, context: dict[str, Any]) -> str:
        from .contracts import ARRAY_FIELDS, TEXT_FIELDS
        step = self.step(step_id)
        skill = self.load(step.skill_id)
        payload = json.dumps(context, ensure_ascii=False, indent=2, sort_keys=True)
        contract = ''
        if step_id in TEXT_FIELDS:
            contract = f'Required nonempty strings: {TEXT_FIELDS[step_id]}.\n'
            if step_id in ARRAY_FIELDS:
                contract += 'Required string arrays: ' + ', '.join(ARRAY_FIELDS[step_id]) + '.\n'
            if step_id == 'discover':
                contract += 'reach_paths: 2-3 objects with route, action, priority.\n'
            contract += 'Use only C0, C1, C2 or C3 for evidence_level. Put explanations in evidence_note.\n'
        return (
            f"You are executing the J V2M Skill `{skill.skill_id}`.\n"
            f"Workflow step: `{step.step_id}`. Return one JSON object only.\n\n"
            f"{skill.instructions}\n\n"
            f"{contract}"
            "Execution boundaries:\n"
            "- Preserve unknowns and evidence levels; do not invent facts.\n"
            "- Do not contact people, publish, spend money, or access a network.\n"
            "- Keep personal contact details and credentials out of the output.\n\n"
            f"Case context:\n```json\n{payload}\n```"
        )
