---
name: demand-discovery
description: Turn a diagnosed task into a bounded route for finding one real participant, asking about a recent instance, and drafting a permission-based invitation without contacting anyone.
version: "0.1.0"
---

# Demand Discovery

## Input

- A target actor and a recent task situation.
- The task, current alternative, and desired result when known.
- Any existing relationship or public route that may reach one participant.

## Output

- A target participant profile based on recent task behavior.
- Two or three ethical reach paths, ordered by priority.
- Questions about the most recent concrete instance, current workaround, cost, and acceptance rule.
- A first invitation draft that asks for a short conversation or an authorized redacted sample.
- A contact log schema and the next evidence to collect.

## Rules

- Find people who recently did the task, not people who merely like AI.
- Prefer an existing relationship or a permission-based referral before cold outreach.
- Generate outreach drafts only; never send messages, scrape contacts, or store personal contact details by default.
- Ask about behavior and a recent instance before presenting a solution.
- A conversation, download, or positive reply is not payment evidence.
