import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jv2m_agent.demo import replay
from jv2m_agent.local_model import LocalChat
from jv2m_agent import SkillRegistry


class PublicDemoTest(unittest.TestCase):
    def test_replay_returns_the_revision_and_keeps_demo_cases_isolated(self):
        with tempfile.TemporaryDirectory() as folder:
            result = replay(folder)
            page = Path(result['trace']).read_text(encoding='utf-8')
            self.assertEqual(result['specialists'], 8)
            self.assertEqual(result['repairs'], 1)
            self.assertEqual(result['evidence'], 'C2')
            self.assertIn('A customer paid $49.', page)
            self.assertIn('Payment remains unverified.', page)
            self.assertNotIn('A customer paid $49.', Path(result['report']).read_text(encoding='utf-8'))
            self.assertFalse(list(Path(folder).glob('*.json')))

    @patch('jv2m_agent.local_model.http.client.HTTPConnection')
    def test_inference_uses_local_address_and_a_diagnosis_schema(self, http):
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({'message': {'content': '{"evidence_level":"C1"}'}}).encode()
        skill = SkillRegistry().load('commercial-diagnosis')
        result = LocalChat('test').complete(prompt='example', skill=skill, context={})
        http.assert_called_once_with('127.0.0.1', 11434, timeout=180)
        body = json.loads(http.return_value.request.call_args.args[2])
        self.assertEqual(body['format']['properties']['evidence_level']['enum'], ['C0', 'C1'])
        self.assertEqual(result['evidence_level'], 'C1')
        http.return_value.close.assert_called_once()
