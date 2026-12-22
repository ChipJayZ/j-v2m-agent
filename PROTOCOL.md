# J V2M Host Protocol

The package is usable without a model provider. A host that wants richer
natural-language output can call the coordinator, which combines one
specialist Agent contract with its Markdown Skill and preserves the JSON case
state. `demand-discovery` is its own specialist stage: it creates a participant
profile, reach paths, interview questions, and an invitation draft without
sending anything.

## Case lifecycle

```text
init → diagnose_ready → awaiting_feedback → feedback_recorded → feedback_reviewed → decided
             ↓
        needs_input → update → diagnose_ready

Optional branch: `landing_ready → commercial-research → weekly-brief → weekly-review → landing_ready`.

New evidence may reopen `decided` to `feedback_recorded`; the prior decision is cleared before the new decision is calculated. A model-driven feedback review may use the intermediate `feedback_reviewed` status before the deterministic decision step.
```

`run` is deterministic. It creates four artifacts: `diagnose`, `discover`,
`land`, and `pilot`. The optional `weekly-brief` step creates a
`weekly_brief` artifact and leaves the case at `landing_ready`. The selected adapter handles model calls. The optional infer command uses a loopback chat server.

## Agent and Skill dispatch

Call `execute_skill(case_id, "weekly-brief", adapter, sources=snapshots)` once for the whole branch.
The caller supplies public URL, checked_on, event date, source type and findings in each snapshot.
For a full Markdown report install the `weekly` extra. The coordinator passes
commercial_research to the writer, then candidate and commercial_research to the reviewer.
The adapter responds to each specialist separately. A repair includes previous_output, issues and attempt
under context["repair"]. The default is two repairs per step. Exhaustion leaves prior artifacts intact.
Local case traces record spans, durations, validation errors and artifact references.

`jv2m_agent.AgentRegistry` reads `agents/catalog.json`, then loads each
`agents/<id>/agent.json` and `AGENT.md`. `jv2m_agent.SkillRegistry` reads the
root `skills` list and workflow entries, then loads each matching
`skills/<id>/SKILL.md`. The registries validate IDs, ownership, frontmatter,
handoff targets, and path boundaries.

`MultiAgentCoordinator.execute(step_id, context, adapter)` routes the step to
the declared specialist, combines its role contract with the Skill prompt, and
accepts only one JSON object from the adapter. `Jv2mAgent.execute_skill` checks
the current workflow status, stores the artifact, records the Agent and Skill,
and advances the case. These methods perform no external side effects.

## Host model responsibilities

When a model is added, it may:

- rewrite the diagnosis for a specific audience;
- suggest alternative current solutions to research;
- draft a sample workflow;
- turn a pilot into a user-facing brief.

It must not:

- invent a task, customer, payment, benchmark, or result;
- silently upgrade C0/C1/C2/C3 evidence;
- treat an unverified payment report as C3;
- contact, publish, or purchase without a recorded approval;
- write private paths or credentials into a public report.

## Provider adapter boundary

An adapter receives a case snapshot and returns a JSON object for the current specialist. It is responsible for its own credentials and sandbox. The core agent accepts only validated case updates, signals, and approvals; it does not execute arbitrary model output as code.
