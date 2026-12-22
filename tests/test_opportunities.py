import json
from pathlib import Path
import tempfile
import unittest

from jv2m_agent import Jv2mAgent
from jv2m_agent.memory import recall, records, remember
from jv2m_agent.opportunities import rank


def example(name):
    path = Path(__file__).resolve().parents[1] / 'examples' / (name + '.json')
    return json.loads(path.read_text(encoding='utf-8'))


class OpportunityTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.agent = Jv2mAgent(folder.name)
        self.data = example('opportunities')
        self.item = self.data['candidates'][0]

    def assess(self, **kwargs):
        return rank(self.agent, data=self.data, **kwargs)

    def test_profiles_change_order_and_respect_limits(self):
        for name, first in [('retail', '核对库存差异'), ('media', '生成产品演示短片')]:
            result = self.assess(profile=example('profile-' + name))
            self.assertEqual(result['recommendation'], first)
            self.assertEqual(len(result['deferred'][0]['hold']), 2)
            self.assertIn('补齐技能', str(result['ranked'][1]['gaps']))
        del self.item['cost']
        self.assertIsNone(self.assess(profile={'budget': 0})['recommendation'])
        self.assertIsNone(self.assess(profile={'max_hours': 1})['recommendation'])

    def test_source_and_time_and_duplicate_handling(self):
        self.data['candidates'] = [self.item, self.item, dict(self.item, source_url=''),
                                   dict(self.item, event_date='2026-05-31')]
        result = self.assess()
        self.assertEqual(len(result['ranked']), 1)
        self.assertEqual(len(result['deferred']), 3)
        self.data['period']['start'] = '2026-05-31'
        with self.assertRaises(ValueError):
            self.assess()

    def test_no_evidence_upgrade_by_attention_or_missing_receipt(self):
        self.data['candidates'] = [self.item]
        self.item.update(stars=1000000, commercial_stage='C3')
        for changes, expected in [({}, 'C1'), ({'signal': 'praise'}, 'C0'),
                                  (dict(signal='payment', verified=True), 'C1'),
                                  (dict(evidence_ref='   '), 'C1'), (dict(evidence_ref='receipt'), 'C3')]:
            self.item.update(changes)
            row = self.assess()['ranked'][0]
            self.assertEqual(row['scored_stage'], expected)
            self.assertNotIn('evidence_ref', row)
        self.item.update(signal='rejected')
        self.assertIsNone(self.assess()['recommendation'])

    def test_policy_and_private_detail_overrides(self):
        self.assertEqual(self.assess(profile=dict(weights={'technical': 90}))['recommendation'], '识别货架空位')
        for bad in [{'budget': True}, {'max_hours': -1}, {'budget': float('nan')}, {'weights': {'stars': 1}},
                    {'details': {self.item['source_url']: {'commercial_stage': 'C3'}}}]:
            with self.assertRaises(ValueError):
                self.assess(profile=bad)

    def test_private_notes_and_cases_are_explicit_and_isolated(self):
        note = example('observation')
        remember(self.agent, note)
        remember(self.agent, note)
        self.assertEqual(len(records(self.agent)), 1)
        self.assertEqual(recall(records(self.agent), '库存', industry='软件'), [])
        self.assertEqual(recall(records(self.agent), '盘点')[0]['source'], note['source'])
        state = self.agent.init(dict(example('product-demo-case'), task=note['task']))
        cid = state['case_id']
        self.agent.run(cid)
        self.agent.add_feedback(cid, dict(signal='rejected', observed='第三方复核耗时过长'))
        self.agent.decide(cid)
        self.assertEqual(recall(records(self.agent), '第三方复核')[0]['decision'], 'narrow_or_stop')
        before = self.agent.get(cid)
        self.data['candidates'] = [self.item]
        plain = self.assess()['ranked'][0]
        self.assertNotIn('history', plain)
        enriched = self.assess(history=True)['ranked'][0]
        self.assertEqual(enriched['score'], plain['score'])
        self.assertEqual(len(enriched['history']), 2)
        self.assertIn('拒绝', enriched['gaps'][-1])
        self.assertEqual(before, self.agent.get(cid))
        self.assertNotIn(note['finding'], str(enriched) + self.agent.export_markdown(cid) + str(before))
        self.assertEqual(records(Jv2mAgent(self.agent.state_dir / 'other')), [])

    def test_weekly_both_directions_and_local_estimates(self):
        item = dict(self.item, input_action_output='A → B', change='new export', unverified='orders',
                    commercial_stage='C3', signal='payment', verified=True, evidence_ref='generated')
        del item['cost']
        other = dict(item, source_url='https://example.org/other')
        data = dict(template_id='ai-weekly-v3', edition='research', period=self.data['period'],
                    directions=dict(git_frontier=[item], ai_application_commercial=[other]),
                    commercial_evidence=[dict(status='excluded', url=item['source_url'], query='orders',
                                              checked_on=item['checked_on'], finding='none', reason='no orders')],
                    artifacts=[], judgment='research', source_gaps=['orders'], next_validation=['pilot'])
        result = rank(self.agent, data=data, profile=dict(budget=100, interests=['export'],
                      details={item['source_url']: {'cost': 3}}))
        row, = result['ranked']
        self.assertEqual(row['scored_stage'], 'C1')
        self.assertEqual(row['points']['interest'], 4)
        self.assertEqual(result['deferred'][0]['direction'], 'ai_application_commercial')
        self.assertNotIn('cost', item)
