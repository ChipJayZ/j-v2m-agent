"""Case-scoped model execution. Commit accepted artifacts only after all gates pass."""
from contextlib import contextmanager
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from .contracts import InvalidOutput, review_issues
from .coordinator import MultiAgentCoordinator


def now():
    return datetime.now(timezone.utc).isoformat()


class Execution:
    def __init__(self, state, adapter, max_repairs, sources):
        self.coordinator = MultiAgentCoordinator()
        self.adapter = adapter
        self.max_repairs = max_repairs
        self.context = {key: state[key] for key in ('case', 'status', 'artifacts', 'signals')}
        if sources is not None:
            self.context['sources'] = sources
        self.trace = dict(trace_id=uuid4().hex, case_id=state['case_id'],
                          input_revision=state['revision'], spans=[])
        self.pending = []
        self.parent = None

    @contextmanager
    def span(self, step, phase, attempt=0):
        start = perf_counter()
        previous = self.parent
        span = dict(span_id=uuid4().hex, parent_span_id=previous, step=step.step_id,
                    agent=step.agent_id, skill=step.skill_id, phase=phase, attempt=attempt,
                    started_at=now(), status='ok')
        self.trace['spans'].append(span)
        self.parent = span['span_id']
        try:
            yield span
        except Exception as error:
            span.update(status='failed', error=str(error), error_type=type(error).__name__)
            raise
        finally:
            span.update(ended_at=now(), duration_ms=round((perf_counter() - start) * 1000, 3))
            self.parent = previous

    def call(self, step_id, **inputs):
        step = self.coordinator.skills.registry.step(step_id)
        context = dict(self.context, **inputs)
        with self.span(step, 'skill') as node:
            for attempt in range(self.max_repairs + 1):
                phases = ('repair', 'revalidate') if attempt else ('execute', 'validate')

                def observe(name):
                    return self.span(step, phases[0 if name == 'execute' else 1], attempt)

                first = len(self.trace['spans'])
                output = None
                try:
                    run = self.coordinator.execute(step_id, context, self.adapter, observe=observe)
                    output = run.skill_run.output
                    if step_id == 'weekly-brief':
                        review = self.call('weekly-review', candidate=output, **inputs)
                        with self.span(step, 'review', attempt):
                            issues = review_issues(review)
                            if issues:
                                self.pending.pop()  # Keep the rejected review only in its trace span.
                                raise InvalidOutput('；'.join(issues), output)
                    node['output'] = output
                    self.pending.append((step, node, output))
                    return output
                except InvalidOutput as error:
                    # A malformed reviewer response belongs to that reviewer, never to the writer.
                    if output is not None and error.output is not output:
                        raise
                    if len(self.trace['spans']) > first:
                        self.trace['spans'][first]['rejected_output'] = error.output
                    if attempt == self.max_repairs:
                        raise
                    if step_id == 'weekly-brief' and isinstance(error.output, dict) and 'report_markdown' in error.output:
                        context['require_markdown'] = True
                    context['repair'] = dict(attempt=attempt + 1, issues=[str(error)],
                                             previous_output=error.output,
                                             instruction='仅修正指出的问题，返回完整对象，保留已核对的事实。')

    def run(self, step_id):
        step = self.coordinator.skills.registry.step(step_id)
        with self.span(step, 'workflow') as root:
            root['agent'] = 'coordinator'
            root['skill'] = ''
            if step_id == 'weekly-brief':
                research = self.call('commercial-research')
                self.call(step_id, commercial_research=research)
            else:
                self.call(step_id)
