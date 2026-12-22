"""Fictional specialist responses, real routing, review, repair and persistence."""
import json
from pathlib import Path
import tempfile

from .core import Jv2mAgent
from .dashboard import dashboard
from .skill_registry import package_path


DAY = '2026-06-07'
RELEASE = dict(url='https://example.org/releases/demo', checked_on=DAY, event_date=DAY,
               source_type='release', finding='Fictional release adds CSV-to-storyboard import.')
PRICE = dict(url='https://example.org/plans', checked_on=DAY, event_date=DAY,
             source_type='pricing', finding='Fictional listing at $49 per clip. Orders unknown.')


class Replay:
    def __init__(self, agent, case):
        diagnosis = agent._diagnose(case)
        landing = agent._land(case, diagnosis)
        landing.update(ai_action='Map each inventory row to one scene and check the count.',
                       human_checks=['Compare every quantity against the CSV.', 'Time the three scenes.'])
        self.outputs = {
            'commercial-diagnosis': diagnosis,
            'demand-discovery': diagnosis['discovery'],
            'ai-application-landing': landing,
            'pilot-validation': agent._pilot(case, diagnosis, landing),
            'feedback-review': dict(classification='trial_used', evidence_level='C2',
                                    supports='One simulated use', limits='Payment unknown',
                                    recommendation='Repeat with a different input.'),
        }

    def complete(self, *, prompt, skill, context):
        if skill.skill_id == 'commercial-research':
            record = dict(PRICE, status='case', query='demo clip pricing', buyer='Product teams (hypothesis)',
                          deliverable='15-second clip', pricing='$49 list price', channel='Pricing page',
                          evidence='C0 · seller listing only')
            return dict(period=dict(start='2026-06-01', end=DAY, checked_on=DAY), commercial_evidence=[record])
        if skill.skill_id == 'ai-weekly-brief':
            item = dict(who='Inventory software team', task='Explain low stock in 15 seconds',
                        input_action_output='Three rows → draft shot list → human count check',
                        technical_stage='T1', commercial_stage='C0', event_date=DAY, checked_on=DAY,
                        unverified='Actual orders', first_test='Check all quantities against source rows.')
            judgment = 'A customer paid $49.'
            if 'repair' in context:
                judgment = 'The seller lists $49 per clip. Payment remains unverified.'
            return dict(**context['commercial_research'], template_id='ai-weekly-v3', edition='research',
                        judgment=judgment, artifacts=[], source_gaps=['Fictional sources only'],
                        directions=dict(git_frontier=[dict(item, change='CSV import', source_url=RELEASE['url'])],
                                        ai_application_commercial=[dict(item, change='Listed price', source_url=PRICE['url'])]),
                        next_validation=['Ask a pilot user to check the low-stock count.'])
        if skill.skill_id == 'weekly-review':
            issues = []
            if 'paid' in context['candidate']['judgment']:
                issues.append('The source shows a list price. Remove the payment claim.')
            return dict(technology=dict(basis='Release describes CSV import.', issues=[]),
                        commercial=dict(basis=PRICE['finding'], issues=issues),
                        practice=dict(basis='Run still pending.', issues=[]),
                        report=dict(basis='Both directions present.', issues=[]))
        return self.outputs[skill.skill_id]


def replay(state_dir=None):
    base = Path(state_dir).expanduser() if state_dir else Path.cwd()
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='jv2m-demo-', dir=base.resolve()))
    agent = Jv2mAgent(folder / 'cases')
    sample = package_path() / 'examples/product-demo-case.json'
    case = json.loads(sample.read_text(encoding='utf-8'))
    case['idea'] = 'Demo · Inventory walkthrough / 虚构案例'
    state = agent.init(case)
    cid = state['case_id']
    adapter = Replay(agent, state['case'])
    for step in ('diagnose', 'discover', 'land'):
        agent.execute_skill(cid, step, adapter)
    agent.execute_skill(cid, 'weekly-brief', adapter, sources=[RELEASE, PRICE])
    agent.execute_skill(cid, 'pilot', adapter)
    agent.add_feedback(cid, dict(signal='trial_used', observed='Simulated user tried the clip once.', source='fictional'))
    agent.execute_skill(cid, 'review-feedback', adapter)
    state = agent.decide(cid)
    spans = [span for trace in state['traces'] for span in trace['spans']]
    trace = dashboard(agent, cid, folder / 'trace.html')
    report = folder / 'decision.md'
    label = '> Fictional replay · 虚构案例演示'
    report.write_text(label + chr(10) * 2 + agent.export_markdown(cid), encoding='utf-8')
    return dict(mode='Offline replay · fictional data', case_id=cid,
                specialists=len({span['agent'] for span in spans if span['phase'] == 'skill'}),
                repairs=sum(span['phase'] == 'repair' for span in spans),
                finding=agent.report(cid)['weekly_brief']['judgment'],
                evidence=state['decision']['evidence_level'], decision=state['decision']['recommendation'],
                trace=trace['output'], report=str(report))
