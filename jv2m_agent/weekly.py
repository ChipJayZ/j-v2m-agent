"""Inspect the rendered Markdown, excluding code, headings and link labels."""
from html.parser import HTMLParser
import re

import markdown
import yaml

from .contracts import InvalidOutput, require


class Section(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()
        self.words = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == 'a' and not self.skip:
            self.links.add(dict(attrs).get('href'))
        if tag in ('a', 'pre', 'code', 'h3', 'h4', 'h5', 'h6'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('a', 'pre', 'code', 'h3', 'h4', 'h5', 'h6'):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.words.append(data)


def check_markdown(data, selected, meta=None):
    raw = data['report_markdown']
    match = re.match(r'\A---\n(.*?)\n---\n', raw, re.S)
    require(match, '正文缺少 YAML 元数据')
    try:
        header = yaml.safe_load(match[1])
    except yaml.YAMLError as error:
        raise InvalidOutput('周报 YAML 格式错误') from error
    require(isinstance(header, dict) and (meta is None or header == meta), '周报元数据不一致')
    period = data['period']
    expected = dict(template_id=data['template_id'], template_version=3, edition=data['edition'],
                    period_start=period['start'], period_end=period['end'], checked_on=period['checked_on'])
    for key, value in expected.items():
        require(str(header.get(key)) == str(value), f'正文与案例 {key} 不一致')
    if data['edition'] == 'standard' or header.get('proof_status') == 'tested':
        require(data['artifacts'] and header.get('proof_status') == 'tested' and header.get('proof_asset')
                and header.get('proof_record'), '实测缺少实际产物或核验记录')
    body = raw[match.end():]
    require(not re.search(r'<\s*/?\s*[A-Za-z][^>]*>', body), '正文不支持原始 HTML')
    html = markdown.markdown(body, extensions=['tables', 'fenced_code'])
    parts = re.split(r'<h2>(.*?)</h2>', html)
    headings = parts[1::2]
    expected_sections = ['本期判断', '本期雷达与任务选型', '新兴技术与应用落地', '重点应用深拆',
                         'AI 应用产物', '本期实物与验证', '商业案例与收入核验', '补充线索',
                         '本周先做什么', '来源与采集范围', '上期跟进与下期验证']
    require(headings == expected_sections and html.count('<h1>') == 1, '周报标题或十一栏结构不完整')
    for name, section in zip(headings, parts[2::2]):
        parsed = Section()
        parsed.feed(section)
        content = ''.join(parsed.words).strip()
        require(content and content not in ('待补充', '暂无', '待定', 'TODO'), f'{name} 缺少正文或具体缺口')
        if name == '商业案例与收入核验':
            require(selected <= parsed.links, '商业栏须逐项引用入选来源')
            if not selected:
                require(data['edition'] == 'research' and '本期未核到' in content,
                        '仅有排除记录时，按研究版披露本期未核到及检索限制')
