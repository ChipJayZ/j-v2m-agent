import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

scripts=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(scripts))
spec=importlib.util.spec_from_file_location('weekly_renderer',scripts/'render_weekly.py')
renderer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


class WeeklyExportChecks(unittest.TestCase):
    def test_v3_export_matches_reviewed_v2m_case_and_commercial_source(self):
        project = scripts.parents[2]
        sys.path.insert(0, str(project))
        self.addCleanup(sys.path.remove, str(project))
        from jv2m_agent import Jv2mAgent

        cases = self.root / 'cases'
        agent = Jv2mAgent(cases)
        source = json.loads((project / 'examples/product-demo-case.json').read_text())
        case_id = agent.init(source)['case_id']
        from copy import deepcopy
        from jv2m_agent.contracts import check_brief
        from jv2m_agent import Jv2mError
        sections = '本期判断 本期雷达与任务选型 新兴技术与应用落地 重点应用深拆 AI应用产物 本期实物与验证 商业案例与收入核验 补充线索 本周先做什么 来源与采集范围 上期跟进与下期验证'.split()
        sections[4] = 'AI 应用产物'
        self.template.write_text('---\n' + yaml.safe_dump(dict(template_id='ai-weekly-v3',
            template_version=3, required_sections=sections), allow_unicode=True) + '---\n')
        self.meta.update(template_id='ai-weekly-v3', template_version=3)
        self.body = '# 周报\n' + ''.join(f'\n## {name}\n\n未取得实测样本。\n' for name in sections)
        article = '机构按条采购字幕，仍在询价，成交金额未知。[采购](https://example.org/order)'
        self.body = self.body.replace('## 商业案例与收入核验\n\n未取得实测样本。', '## 商业案例与收入核验\n\n' + article)
        self.write()
        checked = '2026-10-28'
        record = dict(status='case', query='字幕采购', url='https://example.org/order', checked_on=checked,
                      finding='询价', buyer='机构', deliverable='字幕', pricing='按条', channel='公开采购', evidence='仅询价')
        item = dict(who='机构', task='字幕采购', change='初稿', input_action_output='音频转字幕',
                    technical_stage='T1', commercial_stage='C1', event_date=checked, checked_on=checked,
                    unverified='付款', first_test='抽检', source_url=record['url'])
        research = dict(period=dict(start='2026-10-22', end=checked, checked_on=checked), commercial_evidence=[record])
        brief = dict(**research, judgment='待核价', artifacts=[], source_gaps=['无技术事件'], next_validation=['查成交'],
                     directions=dict(git_frontier=[], ai_application_commercial=[item]), template_id='ai-weekly-v3',
                     edition='research', report_markdown=self.report.read_text(),
                     reviews=dict(technology=True, commercial=True, practice=True, report=True))
        diagnosis = agent._diagnose(source)
        outputs = {'commercial-diagnosis': diagnosis, 'demand-discovery': diagnosis['discovery'],
                   'ai-application-landing': agent._land(source, diagnosis), 'commercial-research': research,
                   'ai-weekly-brief': brief, 'weekly-review': {area: dict(basis='询价未成交', issues=[])
                                                            for area in brief['reviews']}}

        class Adapter:
            def complete(self, *, prompt, skill, context):
                return outputs[skill.skill_id]

        def export():
            renderer.render(self.report, self.template, self.root, self.output, True,
                            case_id=case_id, state_dir=cases)

        for step in ('diagnose', 'discover', 'land', 'weekly-brief'):
            agent.execute_skill(case_id, step, Adapter())
        export()
        original = agent.get(case_id)['artifacts']
        for fault in ('evidence', 'reviews', 'candidates', 'empty', 'link', 'tech_only', 'stale'):
            with self.subTest(fault=fault):
                bad = deepcopy(brief)
                if fault == 'evidence':
                    bad['commercial_evidence'] = []
                elif fault == 'reviews':
                    del bad['reviews']['commercial']
                elif fault == 'candidates':
                    bad['directions']['ai_application_commercial'] = []
                elif fault == 'stale':
                    bad['commercial_evidence'][0]['checked_on'] = '2021-01-01'
                else:
                    link = '' if fault == 'empty' else '[采购](https://example.org/order)'
                    bad['report_markdown'] = bad['report_markdown'].replace(article, link)
                    if fault == 'tech_only':
                        bad['report_markdown'] = bad['report_markdown'].replace('未取得实测样本。', '待补充')
                outputs['ai-weekly-brief'] = bad
                with self.assertRaises(Jv2mError):
                    agent.execute_skill(case_id, 'weekly-brief', Adapter(), max_repairs=0)
                self.assertEqual(agent.get(case_id)['artifacts'], original)
                with self.assertRaises(ValueError):
                    check_brief(bad, meta=self.meta)
        outputs['ai-weekly-brief'] = brief

        class Downgrade(Adapter):
            def complete(self, *, prompt, skill, context):
                result = deepcopy(outputs[skill.skill_id])
                if skill.skill_id == 'ai-weekly-brief':
                    del result['reviews']
                    if 'repair' in context:
                        del result['report_markdown']
                return result

        with self.assertRaisesRegex(Jv2mError, 'report_markdown'):
            agent.execute_skill(case_id, 'weekly-brief', Downgrade())
        self.assertEqual(agent.get(case_id)['artifacts'], original)
        calls = []

        class RejectOnce(Adapter):
            def complete(self, *, prompt, skill, context):
                calls.append(skill.skill_id)
                result = deepcopy(outputs[skill.skill_id])
                if skill.skill_id == 'weekly-review' and calls.count('weekly-review') == 1:
                    result['commercial']['issues'] = ['请说明未成交']
                if skill.skill_id == 'ai-weekly-brief' and 'repair' in context:
                    result['judgment'] = '询价尚未成交'
                return result

        final = agent.execute_skill(case_id, 'weekly-brief', RejectOnce(), sources=[record])
        self.assertEqual(calls, ['commercial-research', 'ai-weekly-brief', 'weekly-review',
                                 'ai-weekly-brief', 'weekly-review'])
        self.assertEqual(final['artifacts'][-1]['content']['judgment'], '询价尚未成交')
        export()
        approved = self.output.read_bytes()
        self.body += '改稿'
        self.write()
        with self.assertRaisesRegex(ValueError, '正文'):
            export()
        self.assertEqual(self.output.read_bytes(), approved)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'vault'
        self.root.mkdir()
        self.template=self.root/'template.md'
        self.template.write_text('---\ntemplate_id: test-weekly\ntemplate_version: 1\nrequired_sections: [判断, 本期实物与验证]\n---\n')
        self.report=self.root/'report.md'
        self.output=self.root/'report.html'
        (self.root/'internal.md').write_text('INTERNAL_PRIVATE_VALUE')
        (self.root/'sources.md').write_text('SOURCE_RESEARCH_ONLY')
        self.meta=dict(template_id='test-weekly',template_version=1,issue='03',edition='research',
            period_start='2026-10-22',period_end='2026-10-28',checked_on='2026-10-28',audience='门店运营',
            proof_status='not_tested',source_record='sources.md',internal_file='internal.md',public_assets=[])
        self.body='# 本期应用\n\n## 判断\n任务分析。\n\n## 本期实物与验证\n本期未测。\n'

    def write(self):
        self.report.write_text('---\n'+yaml.safe_dump(self.meta,allow_unicode=True)+'---\n'+self.body)

    def render(self,replace=False):
        self.write()
        return renderer.render(self.report,self.template,self.root,self.output,replace)

    def test_research_export_keeps_status_and_excludes_internal_metadata(self):
        result=self.render()
        html=self.output.read_text()
        self.assertEqual(result['edition'],'research')
        self.assertIn('本期尚未完成应用实测',html)
        self.assertNotIn('internal.md',html)
        self.assertNotIn('INTERNAL_PRIVATE_VALUE',html)
        self.assertNotIn('sources.md',html)

    def test_standard_cannot_be_claimed_without_an_actual_deliverable(self):
        self.meta['edition']='standard'
        with self.assertRaises(ValueError):self.render()
        self.assertFalse(self.output.exists())
        self.meta.update(proof_status='tested',proof_asset='missing.mp4',proof_record='sources.md')
        with self.assertRaises(ValueError):self.render()

    def test_internal_link_is_rejected_even_if_file_exists(self):
        self.body+='\n[资料](internal.md)\n'
        with self.assertRaises(ValueError):self.render()
        self.meta['public_assets']=['internal.md']
        with self.assertRaises(ValueError):self.render()

    def test_existing_external_file_and_unlisted_asset_are_not_exportable(self):
        (self.root.parent/'private.txt').write_text('private')
        self.meta['public_assets']=['../private.txt']
        with self.assertRaises(ValueError):self.render()
        self.meta['public_assets']=[]
        (self.root/'sample.csv').write_text('name,total\ntest,2')
        self.body+='\n[成果](sample.csv)\n'
        with self.assertRaises(ValueError):self.render()

    def test_declared_tested_artifact_is_usable_and_overwrite_is_explicit(self):
        (self.root/'sample.csv').write_text('name,total\ntest,2')
        self.meta.update(edition='standard',proof_status='tested',proof_asset='sample.csv',
                         proof_record='sources.md',public_assets=['sample.csv'])
        self.render()
        links=renderer.HTMLLinks();links.feed(self.output.read_text())
        self.assertIn('sample.csv',links.links)
        self.assertTrue((self.output.parent/'sample.csv').is_file())
        with self.assertRaises(ValueError):self.render()
        self.render(replace=True)

    def test_invalid_period_cannot_be_misrepresented_as_a_checked_week(self):
        self.meta['period_end']='2026-10-29'
        with self.assertRaises(ValueError):self.render()

    def install_v2_schema(self):
        self.template.write_text('''---
template_id: test-weekly-v2
template_version: 2
required_sections: [判断, AI 应用产物, 本期实物与验证]
required_metadata: [coverage, source_channels]
legacy_templates:
  test-weekly:1:
    required_sections: [判断, 本期实物与验证]
---
''')

    def test_current_template_honors_legacy_schema_and_rejects_unknown_version(self):
        self.install_v2_schema()
        self.assertEqual(self.render()['template'], 'test-weekly')
        self.meta['template_version']=2
        with self.assertRaisesRegex(ValueError, 'Unsupported report template'):
            self.render(replace=True)

    def test_v2_requires_coverage_and_new_sections_keeps_external_showcase_research(self):
        self.install_v2_schema()
        self.meta.update(template_id='test-weekly-v2', template_version=2)
        with self.assertRaisesRegex(ValueError, 'coverage'):
            self.render()
        self.meta.update(coverage='已读作者示例，未访问 GitLab', source_channels='official')
        with self.assertRaisesRegex(ValueError, 'source_channels'):
            self.render()
        self.meta['source_channels']=['official']
        with self.assertRaisesRegex(ValueError, 'section order'):
            self.render()
        self.body=self.body.replace('## 本期实物与验证',
            '## AI 应用产物\n\n[作者示例](https://example.com/demo)，本期仅核验来源。\n\n## 本期实物与验证')
        self.meta['edition']='standard'
        with self.assertRaisesRegex(ValueError, 'requires a tested deliverable'):
            self.render()
        self.meta['edition']='research'
        self.assertEqual(self.render()['template'], 'test-weekly-v2')
        self.assertIn('本期尚未完成应用实测', self.output.read_text())

    def test_public_output_cannot_include_its_separate_verification_record(self):
        (self.root/'sample.csv').write_text('name,total\ntest,2')
        (self.root/'test-log.md').write_text('Verification record')
        self.meta.update(edition='standard', proof_status='tested', proof_asset='sample.csv',
                         proof_record='test-log.md', public_assets=['sample.csv', 'test-log.md'])
        with self.assertRaisesRegex(ValueError, 'verification records'):
            self.render()


if __name__=='__main__':unittest.main()
