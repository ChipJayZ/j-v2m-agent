"""Explicit local recall over private notes and existing J V2M cases."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .contracts import day, require
from .core import Jv2mAgent, Jv2mError, _atomic_write, _clean_list, _clean_text


def _folder(agent: Jv2mAgent) -> Path:
    folder = agent.state_dir / 'private'
    require(not folder.is_symlink(), 'private 必须是本地目录')
    return folder


def remember(agent: Jv2mAgent, raw: dict) -> dict:
    """Repeat imports of the same observation share one local identity."""
    record = {k: _clean_text(raw.get(k), k, required=True)
              for k in ('industry', 'task', 'source', 'date', 'finding')}
    record['date'] = day(record['date'], 'date').isoformat()
    record['tags'] = sorted(set(_clean_list(raw.get('tags'), 'tags')))
    record['kind'] = raw.get('kind', 'knowledge')
    require(record['kind'] in ('knowledge', 'case'), 'kind 应为 knowledge 或 case')
    record['outcome'] = raw.get('outcome', 'unknown')
    require(record['outcome'] in ('positive', 'negative', 'mixed', 'unknown'), 'outcome 无效')
    digest = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
    record['id'] = 'note-' + digest
    folder = _folder(agent)
    folder.mkdir(mode=0o700, exist_ok=True)
    _atomic_write(folder / (record['id'] + '.json'), record)
    return {'id': record['id'], 'kind': record['kind']}


def _case_record(state: dict) -> dict:
    case = state['case']
    feedback = state.get('signals', [])
    signals = [entry['signal'] for entry in feedback]
    decision = state.get('decision') or {}
    caution = any(s in ('rejected', 'no_need', 'existing_solution') for s in signals)
    return dict(id=state['case_id'], kind='local_case', task=case['task'],
                industry=case.get('industry', ''), tags=[case.get('actor', ''), case['idea']],
                date=state['updated_at'][:10], source=case.get('source') or state['case_id'],
                finding=decision.get('reason') or case.get('current_solution', ''),
                observations=[entry['observed'] for entry in feedback], signals=signals,
                decision=decision.get('recommendation'), outcome='caution' if caution else 'unknown')


def records(agent: Jv2mAgent, exclude_case=None) -> list[dict]:
    result = []
    for folder, pattern in ((_folder(agent), 'note-*.json'), (agent.state_dir, 'jv2m-*.json')):
        for path in sorted(folder.glob(pattern)):
            if path.is_symlink() or path.stem == exclude_case:
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                if pattern.startswith('note'):
                    require(isinstance(data, dict) and data.get('id') == path.stem, '无效记录')
                    require(all(isinstance(data.get(key), str) for key in
                                ('task', 'source', 'industry', 'finding', 'date', 'outcome')), '记录字段错误')
                    _clean_list(data['tags'], 'tags')
                    result.append(data)
                elif isinstance(data, dict) and data.get('case_id') == path.stem:
                    result.append(_case_record(data))
            except (KeyError, TypeError, ValueError) as error:
                raise Jv2mError(f'请检查本地记录 {path.name}') from error
    return result


def _terms(value: str) -> set[str]:
    words = set(re.findall(r'[a-z0-9]+', value.casefold()))
    for run in re.findall(r'[\u3400-\u9fff]+', value):
        words.update(run[i:i + 2] for i in range(len(run) - 1))
    return words


def recall(entries: list[dict], query: str, industry='', limit=5) -> list[dict]:
    """Prefer exact task matches, then shared words and Chinese character pairs."""
    query = _clean_text(query, 'query', required=True).casefold()
    require(1 <= limit <= 100, 'limit 范围为 1 到 100')
    terms = _terms(query)
    matches = []
    for entry in entries:
        task = entry['task'].casefold()
        parts = [task, entry['industry'], entry['finding'], *entry['tags'],
                 *entry.get('observations', []), *entry.get('signals', [])]
        body = ' '.join(parts).casefold()
        if industry:
            target = industry.strip().casefold()
            if entry['industry']:
                if target != entry['industry'].casefold():
                    continue
            elif target not in body:
                continue
        shared = terms & _terms(body)
        exact = query in body and (not terms or bool(shared))
        coverage = len(shared) / max(1, len(terms))
        if not exact and coverage < 0.35:
            continue
        relevance = 2 * (query in task) + exact + coverage
        matches.append(dict(entry, matched=sorted(shared) or [query], relevance=round(relevance, 3)))
    matches.sort(key=lambda item: (item['relevance'], item['date'], item['id']), reverse=True)
    return matches[:limit]
