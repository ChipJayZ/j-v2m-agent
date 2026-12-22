# J V2M

J V2M is a case-scoped multi-agent system for turning real work into testable
AI delivery.

## One job

Help a person move from a real task to a small deliverable that can be used, checked, and tested with real feedback.

## Anti-jobs

- It does not promise revenue, customers, or product-market fit.
- It does not treat likes, downloads, stars, or rankings as payment evidence.
- It does not invent customers, trials, outcomes, or sources.
- It does not contact people, publish, buy services, or spend money without explicit approval.
- It does not expand a small pilot into a full product by default.

## Agent roles and operating modes

The Coordinator routes one step at a time to a specialist Agent. Each
specialist owns one Skill and cannot silently take over another specialist's
job.

1. `commercial-diagnosis` Agent identifies the actor, situation, task, current alternative, cost, desired result, evidence gaps, and a route to one real participant.
2. `demand-discovery` Agent prepares a participant route and permission-based invitation draft.
3. `ai-application-landing` Agent maps the task to an AI application blueprint: input, AI action, output, human checks, and limits.
4. `pilot-validation` Agent reduces the blueprint to one bounded trial with an owner, sample, acceptance rule, and stop rule.
5. `feedback-review` Agent classifies an observed signal; the Coordinator recommends continue, narrow, reframe, or stop.
6. `commercial-research` checks commercial sources and exclusions on the weekly branch.
7. `ai-weekly-brief` uses the investigation and technical sources to write the two-direction brief.
8. `weekly-review` checks the candidate against those inputs and identifies corrections.

Local CLI commands complement the case workflow. Use `rank` to compare pilots, `remember` to store sourced observations and `recall` to review local outcomes. Treat profiles and recall results as local data. Keep private details out of prompts, traces and public exports.

## Evidence contract

The agent uses four business evidence levels:

- `C0`: idea or inference only.
- `C1`: an identifiable task, sample, or direct demand conversation.
- `C2`: a real trial, continued use, or a commercial request such as a quote.
- `C3`: payment or a completed transaction marked as verified with an evidence reference.

Technical output can be useful at `T1` or `T2` without creating a business claim. A generated sample is not a customer result.
An unverified payment report remains `C1` until the inputter supplies a checked evidence reference.
If new evidence arrives after a decision, the agent clears the old recommendation before recalculating it.

## State and privacy

State is local and scoped to a case. Do not put credentials, private customer data, or an entire personal knowledge base into an issue or public export. Use redacted samples. The public export contains the case inputs and conclusions selected by the user; it does not publish internal paths or runtime logs.

## Host integration

The package includes a JSON CLI so a host can call the agent without a specific model provider. The deterministic core records facts and evidence; a host model may generate richer wording, but it must preserve the evidence and approval boundaries.
