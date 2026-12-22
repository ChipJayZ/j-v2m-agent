---
name: commercial-diagnosis
description: Identify the real user task, current alternative, cost, desired result, payer, and evidence gap behind an ability or AI idea. Stop at a hypothesis when direct task evidence is missing.
version: "0.1.0"
---

# Commercial Diagnosis

## Input

- A concrete idea or repeated task.
- The person or team that may use it.
- A recent situation in which the task occurred.
- Current workaround, cost, and desired result when available.

## Output

Produce a concise diagnosis containing:

1. A task statement in the form `When ... I want to ... so that ...`.
2. The current alternative and what it costs or fails to do.
3. The user, beneficiary, and payer as separate roles when they differ.
4. A falsifiable demand hypothesis.
5. Missing facts and the next smallest evidence-gathering action.
6. A C0/C1/C2/C3 evidence level.

## Rules

- A tool, feature, or model is not a demand statement.
- “People like it” is not a payment signal.
- Mark AI inferences as hypotheses.
- Ask for the most recent concrete instance instead of a broad “pain point”.
- If actor, situation, current alternative, or desired result is missing, stop before designing a full product.
