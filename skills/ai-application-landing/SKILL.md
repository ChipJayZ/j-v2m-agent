---
name: ai-application-landing
description: Turn a diagnosed real task into a bounded AI application blueprint with explicit input, AI action, deliverable, human checks, failure handling, cost, and limits.
version: "0.1.0"
---

# AI Application Landing

## Input

- A commercial diagnosis with one task.
- An authorized sample or a clearly marked fictional sample.
- The desired result and its acceptance conditions.

## Output

Write an implementation-neutral blueprint:

```text
input → AI action → deliverable → human checks → fallback
```

Also state dependencies, manual work, cost questions, technical status, and what the sample does not prove.

## Rules

- Preserve the task; do not substitute a tool because it is interesting.
- Keep the first version to one user, one situation, one job, and one result.
- Separate technical evidence from business evidence.
- A generated sample proves only that the sample path ran.
- Do not claim time saved or revenue gained without a measured comparison.
