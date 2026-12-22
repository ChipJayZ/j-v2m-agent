"""Local, explainable pilot selection across both weekly directions."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import re

from .contracts import check_brief, day, fields, period_of, require, strings, text, url
from .core import VALID_SIGNALS, _signal_level
from .memory import recall, records

DEFAULT_WEIGHTS = {'technical': 20, 'demand': 30, 'route': 12, 'advantage': 8,
                   'skills': 12, 'industry': 5, 'channel': 6, 'goal': 3, 'interest': 4}
DETAILS = {'skills', 'industry', 'channel', 'goal', 'hours', 'cost', 'payer', 'advantage'}
DIRECTIONS = ('git_frontier', 'ai_application_commercial')


def _number(value, key):
    require(type(value) in (float, int) and 0 <= value <= 1e12 and math.isfinite(value),
            f'{key} 应为有限非负数（最大 10^12）')
    return value


def _preferences(profile):
    allowed = {'skills', 'industries', 'channels', 'goals', 'interests', 'max_hours', 'budget', 'details', 'weights'}
    require(isinstance(profile, dict) and profile.keys() <= allowed, '画像含未知字段')
    for key in ('skills', 'industries', 'channels', 'goals', 'interests'):
        if key in profile:
            strings(profile, key, allow_empty=True)
    for key in ('max_hours', 'budget'):
        if key in profile:
            _number(profile[key], key)
    weights = profile.get('weights', {})
    require(isinstance(weights, dict) and weights.keys() <= DEFAULT_WEIGHTS.keys(), '评分权重字段错误')
    for key, weight in weights.items():
        _number(weight, key)
    details = profile.get('details', {})
    require(isinstance(details, dict), 'details 应按来源链接提供对象')
    for link, extra in details.items():
        url(link)
        require(isinstance(extra, dict) and extra.keys() <= DETAILS, '仅可补充试点条件')
    combined = DEFAULT_WEIGHTS | weights
    require(any(combined[key] for key in ('technical', 'demand', 'route', 'advantage')),
            '技术、需求、渠道或替代优势至少保留一个正权重')
    return combined


def _evidence(item, gaps, hold):
    stage = item['commercial_stage']
    signal = item.get('signal')
    if signal is None:
        if stage == 'C3':
            gaps.append('核验付款声明及凭证')
            return 'C1'
        return stage
    require(text(signal) and signal in VALID_SIGNALS, '未知反馈类型')
    if signal in ('rejected', 'no_need'):
        hold.append('目标用户已拒绝或明确无需求')
    if signal == 'existing_solution' and not _specified(item.get('advantage')):
        hold.append('用户已有方案，需验证替代优势')
    level = _signal_level(signal, verified=item.get('verified') is True,
                          evidence_ref=text(item.get('evidence_ref')))
    if signal == 'payment' and level != 'C3':
        gaps.append('核验付款声明及凭证')
    return level


def _labels(values):
    return {value.strip().casefold() for value in values}


def _fit(item, profile, gaps, hold):
    fit = {}
    if profile.get('interests'):
        context = ' '.join(item[key] for key in ('who', 'task', 'change', 'input_action_output')
                           if text(item.get(key))).casefold()
        fit['interest'] = int(any(term in context for term in _labels(profile['interests'])))
    for key, target in [('cost', 'budget'), ('hours', 'max_hours')]:
        if key in item:
            value = _number(item[key], key)
            if target in profile and value > profile[target]:
                hold.append(f'{key} 超过 {target}')
        elif target in profile:
            hold.append(f'补齐 {key} 后核对 {target}')
        else:
            gaps.append(key)
    for key, target in [('industry', 'industries'), ('channel', 'channels'), ('goal', 'goals')]:
        if profile.get(target):
            if _specified(item.get(key)):
                fit[key] = int(item[key].strip().casefold() in _labels(profile[target]))
            else:
                gaps.append(key)
    if 'skills' in item:
        strings(item, 'skills', allow_empty=True)
    if 'skills' in profile:
        if 'skills' not in item:
            gaps.append('skills')
        else:
            needed = _labels(item['skills'])
            missing = needed - _labels(profile['skills'])
            fit['skills'] = 1 - len(missing) / max(1, len(needed))
            if missing:
                gaps.append('补齐技能 ' + ', '.join(sorted(missing)))
    return fit


def _specified(value):
    if not text(value):
        return False
    value = value.strip().casefold()
    placeholders = ('unknown', 'unclear', 'n/a', '待核', '未核', '不详', '未知', '待确认', '暂无')
    return not value.startswith(placeholders)


def _assess(item, window, profile, weights, history):
    fields(item, 'who task source_url event_date checked_on technical_stage commercial_stage first_test', '候选')
    url(item['source_url'])
    require(re.fullmatch('T[0-4]', item['technical_stage']) and re.fullmatch('C[0-3]', item['commercial_stage']),
            '候选等级错误')
    start, end, checked = window
    event = day(item['event_date'], 'event_date')
    require(start <= event <= end and event <= day(item['checked_on'], 'checked_on') <= checked,
            '事件或核验日期超出本期范围')
    item = item | profile.get('details', {}).get(item['source_url'], {})
    for key in ('industry', 'channel', 'goal', 'advantage', 'payer', 'unverified'):
        if key in item:
            fields(item, key, '候选')
    gaps = [item['unverified']] if 'unverified' in item else []
    hold = []
    level = _evidence(item, gaps, hold)
    available = {key for key in ('payer', 'channel', 'advantage') if _specified(item.get(key))}
    factors = dict(technical=int(item['technical_stage'][1]) / 4, demand=int(level[1]) / 3,
                   route=len({'payer', 'channel'} & available) / 2, advantage=int('advantage' in available))
    gaps.extend(key for key in ('payer', 'channel', 'advantage') if key not in available)
    factors.update(_fit(item, profile, gaps, hold))
    points = {key: round(value * weights[key], 2) for key, value in factors.items()}
    result = {key: item[key] for key in ('task', 'who', 'technical_stage', 'commercial_stage',
              'source_url', 'event_date', 'checked_on', 'first_test')}
    if text(item.get('change')):
        result['change'] = item['change']
    if 'signal' in item:
        result['signal'] = item['signal']
    if history is not None:
        hits = recall(history, item['task'], limit=3)
        result['history'] = [{k: hit[k] for k in ('id', 'date', 'matched', 'outcome')} for hit in hits]
        if any(hit['outcome'] in ('mixed', 'negative', 'caution') for hit in hits):
            gaps.append('先复核相似案例中的拒绝原因、替代方案或失败条件')
    if not any(points[key] for key in ('technical', 'demand', 'route', 'advantage')):
        hold.append('缺少当前策略下的有效评分依据')
    result.update(score=round(sum(points.values()), 2), points=points, scored_stage=level,
                  gaps=list(dict.fromkeys(gaps)), hold=hold)
    return result


def _candidates(data):
    if 'directions' in data or 'template_id' in data:
        try:
            check_brief(data)
        except ImportError as error:
            raise ValueError('正文校验需要安装 weekly 扩展依赖') from error
        deals = {record['url']: record for record in data['commercial_evidence'] if record['status'] == 'case'}
        for direction in DIRECTIONS:
            for entry in data['directions'][direction]:
                # A generated brief may describe market evidence. Only direct
                # input can attest to a payment and supply its reference.
                item = {key: value for key, value in entry.items()
                        if key not in ('verified', 'evidence_ref', 'signal')}
                deal = deals.get(item['source_url'])
                if deal and direction == 'ai_application_commercial':
                    item.setdefault('payer', deal['buyer'])
                    item.setdefault('channel', deal['channel'])
                yield direction, item
    else:
        items = data.get('candidates')
        require(isinstance(items, list), '请提供 candidates 或 v3 周报')
        for item in items:
            yield 'list', item


def rank(agent, *, data=None, case_id=None, profile=None, history=False):
    require((data is None) != (case_id is None), '请指定一个周报案例或候选清单')
    if case_id is not None:
        data = agent.report(case_id)['weekly_brief']
    require(isinstance(data, dict), '缺少周报或候选清单')
    window = period_of(data)
    today = datetime.now(timezone(timedelta(hours=8))).date()
    require(window[2] <= today, '核验日期晚于今天')
    profile = {} if profile is None else profile
    weights = _preferences(profile)
    entries = records(agent, exclude_case=case_id) if history else None
    ranked, deferred, seen = [], [], set()
    for index, (direction, item) in enumerate(_candidates(data), 1):
        try:
            row = _assess(item, window, profile, weights, entries)
            identity = (row['source_url'], row['task'].strip().casefold(), row['who'].strip().casefold())
            require(identity not in seen, '同一来源重复候选')
            seen.add(identity)
            row['direction'] = direction
            if row['hold']:
                deferred.append(row)
            else:
                ranked.append(row)
        except ValueError as error:
            skipped = dict(index=index, direction=direction, hold=[str(error)])
            if isinstance(item, dict) and text(item.get('task')):
                skipped['task'] = item['task']
            deferred.append(skipped)
    ranked.sort(key=lambda row: (-row['score'], row['source_url'], row['task']))
    return dict(period={k: data['period'][k] for k in ('start', 'end', 'checked_on')},
                weights=weights, ranked=ranked, deferred=deferred,
                recommendation=ranked[0]['task'] if ranked else None,
                scope='按所选期次评估试点优先级，商业等级沿用来源口径，历史仅作验证提示。')
