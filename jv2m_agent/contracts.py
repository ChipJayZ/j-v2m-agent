"""Output contracts shared by dispatch, case persistence and weekly export."""
from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlsplit


class InvalidOutput(ValueError):
    def __init__(self, message, output=None):
        super().__init__(message)
        self.output = output


def require(condition, message):
    if not condition:
        raise InvalidOutput(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def fields(data, keys, label):
    require(isinstance(data, dict), f'{label} 必须为对象')
    missing = [key for key in keys.split() if not text(data.get(key))]
    require(not missing, f'{label} 缺少非空文本字段 {", ".join(missing)}')


def strings(data, key, *, allow_empty=False):
    items = data.get(key)
    require(isinstance(items, list) and (items or allow_empty) and all(map(text, items)),
            f'{key} 必须为字符串数组')


def url(value):
    try:
        parsed = urlsplit(value)
        require(parsed.scheme in ('https', 'http') and parsed.hostname and not re.search(r'\s', value),
                '需要有效的 http(s) 来源链接')
    except ValueError as error:
        raise InvalidOutput('来源 URL 无效') from error


def day(value, name):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise InvalidOutput(f'{name} 日期格式应为 YYYY-MM-DD') from error


def period_of(data):
    period = data.get('period')
    fields(period, 'start end checked_on', 'period')
    start, end, checked = (day(period[k], k) for k in ('start', 'end', 'checked_on'))
    require(0 <= (end - start).days < 7 and end <= checked, '报告窗口须在七天内且不晚于核验日')
    return start, end, checked


def check_research(data, sources=None):
    start, end, checked = period_of(data)
    records = data.get('commercial_evidence')
    require(isinstance(records, list) and records, '商业调查缺少来源或排除记录')
    selected = set()
    for record in records:
        fields(record, 'url query checked_on finding status', '商业调查')
        url(record['url'])
        if sources is not None:
            require(any(item.get('url') == record['url'] and item.get('checked_on') == record['checked_on']
                        for item in sources), '商业来源或核验日期与宿主快照不符')
        require(start <= day(record['checked_on'], '商业核验') <= checked, '商业核验日期超出本期范围')
        if record['status'] == 'case':
            fields(record, 'buyer deliverable pricing channel evidence', '商业案例')
            selected.add(record['url'])
        else:
            require(record['status'] == 'excluded', '商业记录须标明 case 或 excluded')
            fields(record, 'reason', '商业排除记录')
    return selected


REVIEW_AREAS = ('technology', 'commercial', 'practice', 'report')


def review_issues(review):
    problems = []
    for area in REVIEW_AREAS:
        result = review.get(area)
        fields(result, 'basis', area)
        strings(result, 'issues', allow_empty=True)
        problems.extend(f'{area}: {item}' for item in result['issues'])
    return problems


def check_brief(data, research=None, meta=None):
    require(data.get('template_id') == 'ai-weekly-v3' and data.get('edition') in ('research', 'standard'),
            '周报须使用 ai-weekly-v3 和有效版本')
    fields(data, 'judgment', '周报')
    strings(data, 'source_gaps', allow_empty=True)
    strings(data, 'next_validation')
    require(isinstance(data.get('artifacts'), list), 'artifacts 必须为数组')
    selected = check_research(data)
    if research is not None:
        for key in ('period', 'commercial_evidence'):
            require(data[key] == research.get(key), f'周报 {key} 与独立商业调查不一致')
    start, end, checked = period_of(data)
    directions = data.get('directions')
    require(isinstance(directions, dict), '缺少 directions')
    for name in ('git_frontier', 'ai_application_commercial'):
        items = directions.get(name)
        require(isinstance(items, list), f'缺少 {name} 候选数组')
        if name == 'ai_application_commercial' and selected:
            require(items, '已有商业案例但商业候选为空')
        if not items:
            require(data['edition'] == 'research' and data['source_gaps'], f'{name} 缺少调查缺口')
        for item in items:
            fields(item, 'who task change input_action_output technical_stage commercial_stage '
                         'source_url event_date checked_on unverified first_test', name)
            url(item['source_url'])
            require(re.fullmatch('T[0-4]', item['technical_stage']) and re.fullmatch('C[0-3]', item['commercial_stage']),
                    f'{name} 的技术或商业等级错误')
            event = day(item['event_date'], '候选事件')
            require(start <= event <= end and event <= day(item['checked_on'], '候选核验') <= checked,
                    f'{name} 事件或核验日期超出范围')
    application_urls = {item['source_url'] for item in directions['ai_application_commercial']}
    require(selected <= application_urls, '商业候选须覆盖各入选来源')
    if 'report_markdown' not in data and meta is None:
        require(data['edition'] == 'research' and 'reviews' not in data, '正式周报缺少 report_markdown')
        return
    fields(data, 'report_markdown', '周报')
    reviews = data.get('reviews')
    require(isinstance(reviews, dict) and all(reviews.get(k) is True for k in REVIEW_AREAS),
            '技术、商业、实践和汇总均需审查通过')
    from .weekly import check_markdown
    check_markdown(data, selected, meta)


TEXT_FIELDS = {
    'diagnose': 'task_statement hypothesis payer evidence_level',
    'discover': 'target_profile why_this_person participant_route first_invitation approval_boundary',
    'land': 'input ai_action deliverable failure_handling',
    'pilot': 'scope participant action sample',
    'review-feedback': 'classification evidence_level supports limits recommendation',
}
ARRAY_FIELDS = {
    'diagnose': ['unknowns'], 'discover': ['interview_questions', 'contact_log'],
    'land': ['human_checks'], 'pilot': ['acceptance', 'stop_rules', 'approval_required'],
}


def validate(step, output, context):
    try:
        json.dumps(output, allow_nan=False)
    except (ValueError, TypeError) as error:
        raise InvalidOutput('输出必须可以序列化为 JSON') from error
    try:
        require(isinstance(output, dict), 'non-object output')
        if step == 'commercial-research':
            check_research(output, context.get('sources'))
        elif step == 'weekly-brief':
            if context.get('require_markdown'):
                fields(output, 'report_markdown', '正式周报返工')
            check_brief(output, context.get('commercial_research'))
            sources = context.get('sources')
            if sources is not None:
                for direction in ('git_frontier', 'ai_application_commercial'):
                    for item in output['directions'][direction]:
                        require(any(snapshot.get('url') == item['source_url']
                                    and snapshot.get('checked_on') == item['checked_on']
                                    and snapshot.get('event_date', item['event_date']) == item['event_date']
                                    for snapshot in sources), f'{direction} 来源或日期与宿主快照不符')
        elif step == 'weekly-review':
            review_issues(output)
        else:
            fields(output, TEXT_FIELDS.get(step, ''), step)
            for key in ARRAY_FIELDS.get(step, []):
                strings(output, key, allow_empty=key == 'unknowns')
        if step == 'discover':
            paths = output.get('reach_paths')
            require(isinstance(paths, list) and 2 <= len(paths) <= 3, 'reach_paths 需要两到三条路径')
            for path in paths:
                fields(path, 'route action', 'reach_paths')
                require(text(path.get('priority')) or type(path.get('priority')) is int, '路径需要 priority')
        if 'evidence_level' in output:
            level = output['evidence_level']
            require(level in ('C0', 'C1', 'C2', 'C3'), 'evidence_level 仅填 C0 至 C3，说明另填 evidence_note')
            if level in ('C2', 'C3'):
                require(any(s.get('level') in ('C2', 'C3') and s['level'] >= level and
                            (level != 'C3' or (s.get('verified') is True and s.get('evidence_ref')))
                            for s in context.get('signals', [])), '案例证据等级缺少相应的已记录信号')
    except InvalidOutput as error:
        error.output = output
        raise
