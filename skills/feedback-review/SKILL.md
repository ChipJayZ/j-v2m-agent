---
name: feedback-review
description: Classify observed task and commercial feedback into the strongest evidence it supports, preserve the source and uncertainty, and recommend the next bounded decision.
version: "0.1.0"
---

# Feedback Review

## Input

- A recorded signal and its observed wording or behavior.
- The pilot acceptance rule.
- Existing evidence and known alternatives.

## Output

- Signal classification.
- C0/C1/C2/C3 evidence level.
- What the signal supports.
- What it does not support.
- Continue, narrow, reframe, or stop recommendation.

## Rules

| Signal | Highest supported level |
|---|---|
| Idea, praise, download | C0 |
| Confirmed task, sample, no-need, existing alternative, rejection | C1 |
| Trial used, continued use, quote requested | C2 |
| Verified payment or completed transaction with an evidence reference | C3 |

An unverified payment report stays at `C1` and should trigger a verification step before it is used as transaction evidence.

Never upgrade a signal because it sounds enthusiastic. Preserve the reported source and date. One transaction does not prove a market.
