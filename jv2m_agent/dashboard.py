"""Local, self-contained trace viewer. Case values are always escaped text."""
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import tempfile

from .core import Jv2mError


PAGE = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>J V2M · 调用追踪</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1190px;padding:26px 4%;background:white;color:#19333b;
font:14px/1.55 system-ui;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
header,nav,summary{display:flex;gap:14px;align-items:center}header{border-bottom:2px solid #19333b;justify-content:space-between}
h1{font-size:20px}nav{margin:22px 0;flex-wrap:wrap}input,select{border:1px solid #b6c7ca;border-radius:5px;
background:white;color:inherit;padding:9px 12px;font:inherit;min-width:0}input{flex:1}small,code,time{font-size:12px;color:#556972}
summary{padding:11px 9px;cursor:pointer;border-bottom:1px solid #dfe9e8}summary:hover{background:#f4f8f9}
summary:before{content:'▸';color:#17645e}details[open]>summary:before{content:'▾'}summary::-webkit-details-marker{display:none}
section>details>summary{background:#eef5f4}strong{flex:1}code{display:block}section{margin:16px 0 28px}
.run{margin:10px 0}.run>summary{padding-left:20px}.row{margin-left:calc(16px * var(--depth))}
.name{width:220px;font-family:monospace}.bar{flex:1;height:10px;background:#edf2f5;overflow:hidden}
i{display:block;height:100%;background:#197973;min-width:2px}.repair i{background:#a76216}.failed i{background:#c74937}
b{min-width:92px;text-align:right}em{font-style:normal;color:#076758}.failed>summary em,.error{color:#af321e}
pre{background:#f4f7f8;white-space:pre-wrap;max-height:395px;overflow:auto;padding:14px;font:13px/1.65 monospace}
p{margin:10px 20px}.warn{color:#99530a}
@media(max-width:680px){summary{gap:6px;flex-wrap:wrap}.name{width:auto;flex:1;min-width:90px}strong{min-width:65%}
.bar{flex-basis:100%;order:5}.row{margin-left:calc(5px * var(--depth))}time{flex-basis:100%}header{flex-wrap:wrap;gap:0}
nav{gap:7px}input{min-width:100%}b{min-width:68px}body{padding:12px 3%}}
.review-note{background:#102d37;color:#eaf8fa;border-radius:12px;padding:24px 26px;margin:18px 0}
.review-note h2{font-size:20px;margin:0 0 18px;font-weight:550}
.review-note small{color:#94dee2;font:13px monospace;display:block;margin-bottom:10px}
.review-note .changes{display:grid;grid-template-columns:1fr 1fr;gap:22px}
.review-note article{border-left:3px solid #69d8b6;padding-left:16px;font-size:16px}
.review-note article:first-child{border-color:#efac70}.review-note article:first-child small{color:#efbc8c}
@media(max-width:680px){.review-note .changes{grid-template-columns:1fr}.review-note{padding:18px}}
</style><header><h1>J V2M · 调用追踪</h1><small>北京时间 · 节点耗时包含子调用</small></header>
<nav><input type="search" placeholder="搜索任务、Trace ID 或 Skill" aria-label="搜索调用">
<select aria-label="调用状态"><option value="">全部状态</option><option value="ok">已通过</option>
<option value="failed">失败</option><option value="retry">有返工</option><option value="legacy">历史记录</option></select><span id="total"></span></nav>'''

FILTER = '''<script>
const query = document.querySelector('input'), statusFilter = document.querySelector('select');
function filter() {
  let count = 0;
  for (const section of document.querySelectorAll('section')) {
    const matchesCase = section.dataset.case.includes(query.value.trim().toLowerCase());
    let visible = false;
    for (const run of section.querySelectorAll('.run')) {
      const match = matchesCase || run.dataset.keys.includes(query.value.trim().toLowerCase());
      run.hidden = !match || (statusFilter.value && !run.classList.contains(statusFilter.value));
      if (!run.hidden) { visible = true; count++; }
    }
    section.hidden = !visible;
  }
  document.querySelector('#total').textContent = count + ' 条记录';
}
query.oninput = statusFilter.onchange = filter;
filter();
</script></html>'''


def stamp(value):
    return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=8))).strftime('%m-%d %H:%M:%S')


def dump(value):
    return '<pre>' + escape(json.dumps(value, ensure_ascii=False, indent=2)) + '</pre>'


def revision_summary(state, spans):
    writer = next((s for s in spans if s['phase'] == 'skill' and s['step'] == 'weekly-brief'
                   and 'artifact_index' in s), None)
    if not writer:
        return ''
    previous = [span['rejected_output'] for span in spans
                if span['parent_span_id'] == writer['span_id'] and isinstance(span.get('rejected_output'), dict)]
    if not previous or not isinstance(previous[-1].get('judgment'), str):
        return ''
    old = previous[-1]['judgment']
    new = state['artifacts'][writer['artifact_index']]['content'].get('judgment')
    if not isinstance(new, str) or old == new:
        return ''
    return f"""<div class="review-note"><small>J V2M &nbsp;/&nbsp; WEEKLY BRIEF</small>
    <h2>本期判断 · Revision history</h2><div class="changes">
    <article><small>退回 · Returned</small>{escape(old)}</article>
    <article><small>通过审查 · Accepted</small>{escape(new)}</article></div></div>"""


def render_trace(state, trace):
    spans = trace['spans']
    root = spans[0]
    start = datetime.fromisoformat(root['started_at'])
    duration = max(root['duration_ms'], 0.001)
    retries = sum(span['phase'] == 'repair' for span in spans)
    keys = trace['trace_id'] + ' ' + ' '.join(s['skill'] + ' ' + s['step'] for s in spans)
    status = root['status']
    label = '失败' if status == 'failed' else '通过'
    retry = 'retry' if retries else ''
    rows = [f'''<details open class="run {status} {retry}" data-keys="{escape(keys.lower())}">
        <summary><strong>{escape(root['step'])}<code>{escape(trace['trace_id'])}</code></strong>
        <time>{stamp(root['started_at'])}</time><span class="warn">返工 {retries}</span>
        <em>{label}</em><b>{duration:.2f} ms</b></summary>''']
    rows.append(revision_summary(state, spans))
    depths = {root['span_id']: 0}
    parents = {s['span_id']: s for s in spans}
    for span in spans[1:]:
        depth = depths[span['parent_span_id']] + 1
        depths[span['span_id']] = depth
        elapsed = (datetime.fromisoformat(span['started_at']) - start).total_seconds() * 1000
        left = min(99.6, max(0, elapsed * 100 / duration))
        width = span['duration_ms'] * 100 / duration
        info = dict(span)
        if 'artifact_index' in span:
            info['output'] = state['artifacts'][span['artifact_index']]['content']
        if span['phase'] in ('execute', 'repair') and 'rejected_output' not in span:
            parent = parents[span['parent_span_id']]
            if 'artifact_index' in parent:
                info['output'] = state['artifacts'][parent['artifact_index']]['content']
        phase = escape(span['phase'])
        error = escape(span.get('error', ''))
        name = escape(span['skill']) if phase == 'skill' else phase
        rows.append(f'''<details class="row {escape(span['status'])} {phase}" style="--depth:{depth}">
            <summary><span class="name">{name}</span><span class="bar"><i style="margin-left:{left}%;width:{width}%"></i></span>
            <em>{'失败' if error else ''}</em><b>{span['duration_ms']:.3f} ms</b></summary>
            <p class="error">{error}</p>{dump(info)}</details>''')
    return ''.join(rows) + '</details>'


def render_case(state):
    case_id = escape(state['case_id'])
    title = escape(state['case']['idea'])
    runs = [render_trace(state, trace) for trace in reversed(state.get('traces', []))]
    for event in state['events']:
        if event['type'] == 'skill_executed' and 'trace_id' not in event:
            name = escape(event['skill'])
            runs.append(f'<details class="run legacy" data-keys="{name}"><summary><strong>{name}</strong>'
                        f'<time>{stamp(event["at"])}</time>历史 · 未计时</summary>{dump(event)}</details>')
    if not runs:
        return ''
    return f'''<section data-case="{case_id} {title.lower()}"><details open><summary><strong>{title}
        <code>{case_id}</code></strong>{escape(state['status'])}</summary>{''.join(runs)}</details></section>'''


def dashboard(agent, case_id=None, output=None):
    target = Path(output) if output else agent.state_dir / ((case_id or 'traces') + '.html')
    if target.suffix.lower() != '.html':
        raise Jv2mError('trace output must be HTML')
    paths = [agent._path(case_id)] if case_id else agent.state_dir.glob('jv2m-*.json')
    states = sorted((agent.get(p.stem) for p in paths), key=lambda s: s['updated_at'], reverse=True)
    page = PAGE + ''.join(render_case(state) for state in states) + FILTER
    target.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile('w', dir=target.parent, encoding='utf-8', delete=False)
    try:
        with stream:
            stream.write(page)
        os.replace(stream.name, target)
    finally:
        Path(stream.name).unlink(missing_ok=True)
    return dict(output=str(target.resolve()), cases=len(states))
