import json
from pathlib import Path
import unittest
import tempfile

from jv2m_agent import (
    AgentRegistry,
    CoordinatorError,
    MultiAgentCoordinator,
    OrchestrationError,
    SkillOrchestrator,
    SkillRegistry,
    SkillRegistryError,
)


ROOT = Path(__file__).resolve().parents[1]


class RecordingAdapter:
    def __init__(self, output):
        self.output = output
        self.prompt = None
        self.skill = None

    def complete(self, *, prompt, skill, context):
        self.prompt = prompt
        self.skill = skill
        return self.output


class OrchestrationTest(unittest.TestCase):
    def test_registry_loads_declared_markdown_skills_and_workflow(self):
        registry = SkillRegistry(ROOT)
        self.assertEqual(len(registry.list()), 8)
        self.assertEqual(registry.step("discover").skill_id, "demand-discovery")
        self.assertEqual(registry.step("discover").agent_id, "demand-discovery")
        self.assertIn("recent instance", registry.load("demand-discovery").instructions)

    def test_agent_registry_loads_specialists_and_validates_skill_ownership(self):
        registry = AgentRegistry(ROOT)
        registry.validate()
        self.assertEqual(len(registry.list()), 9)
        self.assertEqual(registry.for_skill("demand-discovery").agent_id, "demand-discovery")
        self.assertIn("recent-", registry.load("demand-discovery").instructions)

    def test_every_workflow_step_has_a_declared_owner(self):
        registry = AgentRegistry(ROOT)
        for step in registry.skill_registry.workflow:
            self.assertIn(step.skill_id, registry.load(step.agent_id).skills)

    def test_weekly_brief_routes_to_optional_agent(self):
        registry = AgentRegistry(ROOT)
        step = registry.skill_registry.step("weekly-brief")
        self.assertEqual(step.agent_id, "ai-weekly-brief")
        self.assertEqual(step.skill_id, "ai-weekly-brief")
        self.assertEqual(step.from_status, "landing_ready")
        self.assertEqual(step.next_status, "landing_ready")

    def test_coordinator_routes_agent_and_includes_role_contract(self):
        adapter = RecordingAdapter(dict(target_profile='buyer', why_this_person='recent order',
            participant_route='existing reader', first_invitation='May we talk?', approval_boundary='draft',
            interview_questions=['Last order?'], contact_log=['permission'],
            reach_paths=[dict(priority=i, route=r, action='ask') for i, r in enumerate(['reader', 'referral'])]))
        run = MultiAgentCoordinator(ROOT).execute("discover", {"task": "x"}, adapter)
        self.assertEqual(run.agent.agent_id, "demand-discovery")
        self.assertEqual(run.skill_run.skill.skill_id, "demand-discovery")
        self.assertIn("specialist Agent", adapter.prompt)
        self.assertIn("permission-based", adapter.prompt)

    def test_coordinator_rejects_unauthorized_handoff(self):
        coordinator = MultiAgentCoordinator(ROOT)
        with self.assertRaisesRegex(CoordinatorError, "cannot hand off"):
            coordinator.handoff("commercial-diagnosis", "pilot-validation", case_id="jv2m-demo-123", input_artifacts=[])

    def test_orchestrator_builds_prompt_and_returns_structured_output(self):
        adapter = RecordingAdapter(dict(task_statement='example', hypothesis='test', payer='team',
                                        unknowns=['cost'], evidence_level='C0'))
        run = SkillOrchestrator().execute("diagnose", {"idea": "x", "task": "y"}, adapter)
        self.assertEqual(run.skill.skill_id, "commercial-diagnosis")
        self.assertEqual(run.output, adapter.output)
        self.assertIn("commercial-diagnosis", adapter.prompt)
        self.assertIn('"task": "y"', adapter.prompt)

    def test_orchestrator_rejects_non_object_adapter_output(self):
        adapter = RecordingAdapter(["not", "an", "object"])
        with self.assertRaisesRegex(OrchestrationError, "non-object"):
            SkillOrchestrator().execute("discover", {}, adapter)

    def test_manifest_declares_every_workflow_skill(self):
        manifest = json.loads((ROOT / "agent.json").read_text(encoding="utf-8"))
        declared = set(manifest["skills"])
        self.assertTrue(all(step["skill"] in declared for step in manifest["workflow"]))

    def test_missing_skill_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            package_root = Path(directory)
            (package_root / "agent.json").write_text(json.dumps({
                "skills": ["commercial-diagnosis"],
                "workflow": [{
                    "id": "diagnose",
                    "from_status": "diagnose_ready",
                    "skill": "commercial-diagnosis",
                    "artifact": "diagnose",
                    "next_status": "diagnosis_ready",
                }],
            }), encoding="utf-8")
            registry = SkillRegistry(package_root)
            with self.assertRaisesRegex(SkillRegistryError, "missing Skill file"):
                registry.load("commercial-diagnosis")


if __name__ == "__main__":
    unittest.main()
