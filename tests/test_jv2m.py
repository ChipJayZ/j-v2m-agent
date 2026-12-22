import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jv2m_agent import Jv2mAgent, Jv2mError


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/product-demo-case.json"


class Jv2mTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.agent = Jv2mAgent(self.temp.name)
        self.case = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_complete_case_runs_to_feedback_boundary(self):
        state = self.agent.init(self.case)
        state = self.agent.run(state["case_id"])
        self.assertEqual(state["status"], "awaiting_feedback")
        report = self.agent.report(state["case_id"])
        self.assertEqual(report["evidence_level"], "C1")
        self.assertIsNotNone(report["diagnosis"])
        self.assertIsNotNone(report["discovery"])
        self.assertIsNotNone(report["landing"])
        self.assertIsNotNone(report["pilot"])
        self.assertEqual(len(state["artifacts"]), 4)
        self.assertIn("first_invitation", report["discovery"])
        output = self.agent.export_markdown(state["case_id"])
        self.assertIn("已有关系或转介绍", output)

    def test_missing_context_stops_before_landing(self):
        state = self.agent.init({"idea": "做一个 AI 工具", "task": "自动化一些工作"})
        case_id = state["case_id"]
        state = self.agent.run(case_id)
        self.assertEqual(state["status"], "needs_input")
        self.assertEqual(len(state["artifacts"]), 2)
        self.assertCountEqual(
            state["artifacts"][0]["content"]["blockers"],
            ["actor", "situation", "current_solution", "desired_result"],
        )
        self.agent.update_case(case_id, {
            "actor": "一个小团队",
            "situation": "每周整理客户反馈",
            "current_solution": "手工复制到表格",
            "desired_result": "一张可检查的行动清单",
        })
        state = self.agent.run(case_id)
        self.assertEqual(state["status"], "awaiting_feedback")

    def test_feedback_levels_are_not_inferred_from_tone(self):
        state = self.agent.init(self.case)
        case_id = state["case_id"]
        self.agent.run(case_id)
        self.agent.add_feedback(case_id, {"signal": "praise", "observed": "对方说看起来不错"})
        self.agent.add_feedback(case_id, {"signal": "trial_used", "observed": "对方实际使用了一次"})
        self.agent.add_feedback(case_id, {"signal": "payment", "observed": "示例付款记录，待凭证核对"})
        report = self.agent.decide(case_id)
        self.assertEqual([item["level"] for item in report["signals"]], ["C0", "C2", "C1"])
        self.assertEqual(report["decision"]["evidence_level"], "C2")
        self.assertEqual(report["decision"]["recommendation"], "verify_payment_or_collect_stronger_evidence")
        self.assertIn("市场规模", report["decision"]["not_proven"])

    def test_verified_payment_requires_reference_and_reaches_c3(self):
        state = self.agent.init(self.case)
        case_id = state["case_id"]
        self.agent.run(case_id)
        with self.assertRaisesRegex(Jv2mError, "evidence_ref"):
            self.agent.add_feedback(case_id, {
                "signal": "payment",
                "observed": "付款已核对",
                "verified": True,
            })
        self.agent.add_feedback(case_id, {
            "signal": "payment",
            "observed": "付款凭证已由输入者核对",
            "source": "redacted_order_record",
            "verified": True,
            "evidence_ref": "redacted-order-001",
        })
        report = self.agent.decide(case_id)
        self.assertEqual(report["decision"]["evidence_level"], "C3")
        self.assertEqual(report["decision"]["recommendation"], "continue_and_define_scope")

    def test_feedback_and_decision_require_pilot_boundary(self):
        state = self.agent.init(self.case)
        case_id = state["case_id"]
        with self.assertRaisesRegex(Jv2mError, "after the pilot"):
            self.agent.add_feedback(case_id, {"signal": "trial_used", "observed": "还没有开始试用"})
        with self.assertRaisesRegex(Jv2mError, "completed diagnosis"):
            self.agent.decide(case_id)

    def test_new_feedback_reopens_a_decision_without_stale_recommendation(self):
        state = self.agent.init(self.case)
        case_id = state["case_id"]
        self.agent.run(case_id)
        self.agent.add_feedback(case_id, {
            "signal": "payment",
            "observed": "付款说法尚未核验",
        })
        first = self.agent.decide(case_id)
        self.assertEqual(first["status"], "decided")
        self.agent.add_feedback(case_id, {
            "signal": "payment",
            "observed": "付款凭证已核对",
            "verified": True,
            "evidence_ref": "redacted-order-002",
        })
        reopened = self.agent.get(case_id)
        self.assertEqual(reopened["status"], "feedback_recorded")
        self.assertNotIn("decision", reopened)
        final = self.agent.decide(case_id)
        self.assertEqual(final["decision"]["evidence_level"], "C3")

    def test_manifest_skills_can_execute_through_agent_state(self):
        state = self.agent.init(self.case)
        self.case = state['case']
        diagnosis = self.agent._diagnose(self.case)
        landing = self.agent._land(self.case, diagnosis)
        research = dict(period=dict(start='2026-12-14', end='2026-12-20', checked_on='2026-12-20'),
                        commercial_evidence=[dict(status='excluded', url='https://example.org/',
                            query='order', checked_on='2026-12-20', finding='only ads', reason='no order')])
        results = {
            'commercial-diagnosis': diagnosis, 'demand-discovery': diagnosis['discovery'],
            'ai-application-landing': landing, 'commercial-research': research,
            'ai-weekly-brief': dict(**research, template_id='ai-weekly-v3', edition='research',
                judgment='missing data', directions=dict(git_frontier=[], ai_application_commercial=[]),
                artifacts=[], source_gaps=['no sources'], next_validation=['check orders']),
            'weekly-review': {area: dict(basis='no claims', issues=[]) for area in
                              ('technology', 'commercial', 'practice', 'report')},
            'pilot-validation': self.agent._pilot(self.case, diagnosis, landing),
            'feedback-review': dict(classification='trial', evidence_level='C2', supports='used',
                                    limits='no sale', recommendation='continue'),
        }

        class Adapter:
            def complete(self, *, prompt, skill, context):
                return dict(results[skill.skill_id], executed_skill=skill.skill_id)

        case_id = state["case_id"]
        adapter = Adapter()
        for step_id, expected_status, expected_agent in [
            ("diagnose", "diagnosis_ready", "commercial-diagnosis"),
            ("discover", "discovery_ready", "demand-discovery"),
            ("land", "landing_ready", "ai-application-landing"),
        ]:
            state = self.agent.execute_skill(case_id, step_id, adapter)
            self.assertEqual(state["status"], expected_status)
            self.assertEqual(state["events"][-1]["agent"], expected_agent)
            self.assertIn("skill", state["events"][-1])
        state = self.agent.execute_skill(case_id, "weekly-brief", adapter)
        self.assertEqual(state["status"], "landing_ready")
        self.assertEqual(state["artifacts"][-1]["mode"], "weekly_brief")
        report = self.agent.report(case_id)
        self.assertEqual(report["weekly_brief"]["executed_skill"], "ai-weekly-brief")
        self.assertIn("AI 应用周报", self.agent.export_markdown(case_id))
        state = self.agent.execute_skill(case_id, "pilot", adapter)
        self.assertEqual(state["status"], "awaiting_feedback")
        self.agent.add_feedback(case_id, {"signal": "trial_used", "observed": "真实试用一次"})
        state = self.agent.execute_skill(case_id, "review-feedback", adapter)
        self.assertEqual(state["status"], "feedback_reviewed")
        state = self.agent.decide(case_id)
        self.assertEqual(state["status"], "decided")

    def test_repair_preserves_bad_output_and_respects_retry_limit(self):
        from jv2m_agent.dashboard import dashboard
        state = self.agent.init(self.case)
        cid = state['case_id']
        dashboard(self.agent)
        valid = self.agent._diagnose(state['case'])
        calls = []

        class Adapter:
            def complete(self, *, prompt, skill, context):
                calls.append(context)
                if 'repair' in context:
                    return valid
                return dict(valid, evidence_level='C1 <script>bad()</script>')

        result = self.agent.execute_skill(cid, 'diagnose', Adapter())
        self.assertIn('evidence_level', calls[1]['repair']['issues'][0])
        spans = result['traces'][0]['spans']
        self.assertEqual([s['phase'] for s in spans],
                         ['workflow', 'skill', 'execute', 'validate', 'repair', 'revalidate'])
        self.assertEqual(spans[2]['rejected_output'], calls[1]['repair']['previous_output'])
        self.assertEqual(spans[3]['status'], 'failed')
        self.assertTrue(all(s['duration_ms'] >= 0 for s in spans))
        self.assertEqual(spans[4]['parent_span_id'], spans[1]['span_id'])
        html = (self.agent.state_dir / 'traces.html').read_text()
        self.assertIn(result['traces'][0]['trace_id'], html)
        self.assertNotIn('<script>bad()', html)
        calls.clear()
        with self.assertRaises(Jv2mError):
            self.agent.execute_skill(cid, 'discover', Adapter())
        latest = self.agent.get(cid)
        self.assertEqual(len(calls), 3)
        self.assertEqual(latest['status'], 'diagnosis_ready')
        self.assertEqual(latest['artifacts'], result['artifacts'])
        self.assertEqual(latest['events'][-1]['type'], 'skill_failed')

    def test_legacy_diagnosis_and_concurrent_case_update(self):
        state = self.agent.init(self.case)
        cid = state['case_id']
        stale = self.agent.get(cid)
        self.agent._artifact(state, 'diagnose', {'evidence_level': 'C1 用户反馈'})
        self.agent._save(state)
        self.assertEqual(self.agent.report(cid)['evidence_level'], 'C1')
        with self.assertRaisesRegex(Jv2mError, 'changed'):
            self.agent._save(stale)

    def test_export_does_not_expose_internal_events(self):
        state = self.agent.init(self.case)
        self.agent.run(state["case_id"])
        output = self.agent.export_markdown(state["case_id"])
        self.assertIn("J V2M", output)
        self.assertIn("## 试点", output)
        self.assertNotIn("case_created", output)
        self.assertNotIn(str(self.temp.name), output)

    def test_invalid_signal_is_rejected_without_mutation(self):
        state = self.agent.init(self.case)
        case_id = state["case_id"]
        self.agent.run(case_id)
        before = self.agent.get(case_id)
        with self.assertRaisesRegex(Jv2mError, "unknown signal"):
            self.agent.add_feedback(case_id, {"signal": "likes", "observed": "很多人点赞"})
        after = self.agent.get(case_id)
        self.assertEqual(before["revision"], after["revision"])
        self.assertEqual(after["signals"], [])

    def test_approval_is_recorded_without_external_side_effect(self):
        state = self.agent.init(self.case)
        updated = self.agent.approve(state["case_id"], "external_contact")
        self.assertEqual(updated["approvals"], ["external_contact"])
        with self.assertRaisesRegex(Jv2mError, "unknown approval"):
            self.agent.approve(state["case_id"], "send_message")

    def test_cli_init_run_and_export(self):
        with tempfile.TemporaryDirectory() as state_dir, tempfile.TemporaryDirectory() as output_dir:
            init = subprocess.run(
                [sys.executable, "-m", "jv2m_agent", "--state-dir", state_dir,
                 "init", "--input", str(EXAMPLE)],
                cwd=ROOT, text=True, capture_output=True, check=True,
            )
            case_id = json.loads(init.stdout)["case_id"]
            subprocess.run(
                [sys.executable, "-m", "jv2m_agent", "--state-dir", state_dir,
                 "run", case_id],
                cwd=ROOT, text=True, capture_output=True, check=True,
            )
            report_path = Path(output_dir) / "report.md"
            subprocess.run(
                [sys.executable, "-m", "jv2m_agent", "--state-dir", state_dir,
                 "export", case_id, "--output", str(report_path)],
                cwd=ROOT, text=True, capture_output=True, check=True,
            )
            self.assertTrue(report_path.exists())
            self.assertIn("J V2M", report_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
