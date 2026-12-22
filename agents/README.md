# J V2M Multi-Agent Architecture

One coordinator routes a case through eight specialist roles. Each role owns one Skill.

[English home](../README.md) · [中文首页](../README.zh-CN.md) · [Model adapters](../adapters/README.md)

```text
Coordinator Agent
  └─ commercial-diagnosis Agent → demand-discovery Agent
       → ai-application-landing Agent → pilot-validation Agent
            → feedback-review Agent → Coordinator decision

Optional at landing_ready
  commercial-research → ai-weekly-brief → weekly-review → Coordinator
```

## Four layers

- **Coordinator Agent** owns routing, case state, handoff contracts, and stop
  conditions.
- **Specialist Agents** own one job, one anti-job boundary, input/output
  contract, evidence rules, and handoff targets.
- **Skills** are reusable Markdown instructions under `skills/*/SKILL.md`; they
  explain how a specialist performs one stage.
- **Runtime** loads manifests, passes structured context, and persists only
  JSON object outputs from the adapter.

Every workflow step in the root `agent.json` declares both `agent` and `skill`.
`MultiAgentCoordinator` checks that the specialist owns that Skill before the
adapter is called.

## Add a specialist Agent

1. Create `agents/<agent-id>/agent.json` and `AGENT.md`.
2. Give it one job, anti-jobs, inputs, outputs, permissions, and explicit
   `handoff_to` targets.
3. Add or reuse a `skills/<skill-id>/SKILL.md`; its frontmatter `name` must
   match the Skill ID.
4. Add the Agent to `agents/catalog.json` and declare it in root `agent.json`
   and `agent.yaml`.
5. Add a workflow step with `agent`, `skill`, status transition, and artifact.
6. Add a handoff edge and update `schemas/agent-handoff.schema.json` only if
   the contract shape changes.
7. Add tests for routing, missing input, evidence boundaries, and permissions.

Do not create a new top-level package for a stage that belongs to the same J
V2M case lifecycle. Create a separate package only when the new capability has
a different job, lifecycle, evidence contract, or external-action boundary.

At `landing_ready` the host can request `weekly-brief` with dated source snapshots. The runtime dispatches research, writing and review. An objection sends the prior draft and issues to the writer for repair. Successful review saves all three artifacts and keeps the case at `landing_ready` for `pilot`. The local commands `rank`, `remember` and `recall` operate outside the specialist workflow.

## Host integration

```python
from jv2m_agent import MultiAgentCoordinator

run = MultiAgentCoordinator().execute("discover", context, adapter)
print(run.agent.agent_id, run.skill_run.output)
```

For persistence, supply a `case_input` dictionary and an `adapter`. The case runtime advances one step at a time after validation.

```python
from jv2m_agent import Jv2mAgent

case_agent = Jv2mAgent()
case_id = case_agent.init(case_input)["case_id"]
for step_id in ("diagnose", "discover", "land", "pilot"):
    case_agent.execute_skill(case_id, step_id, adapter)
```

After a user records feedback, run `review-feedback`, then call `decide` on the
case. A failed handoff or missing prerequisite stops before the next Agent.

The adapter may call a model, but the runtime does not contact people, publish,
spend money, scrape contacts, or execute model-generated code.
