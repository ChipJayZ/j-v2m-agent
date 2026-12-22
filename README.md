![J V2M · Value to Market](examples/jv2m.svg)

# J V2M · AI opportunity research and pilot planning

**Choose an AI project, design its first pilot, and trace the evidence behind each decision.**

**v0.4.0** · Created by **jayzhao720** · WeChat **`jayzhao720`** · [简体中文](README.zh-CN.md) · [MIT license](LICENSE)

J V2M is an open-source system where eight specialist agents work on one case. Start with a list of opportunities or a customer task. J V2M saves the pilot plan, acceptance criteria and next decision locally.

[Rank projects](#opportunity-ranking) · [Review a claim](#commercial-analysis) · [Architecture](#architecture) · [Run your own case](#run-your-own-case) · [Integrations](adapters/README.md)

## Watch the agents review a draft

Run this from the project root with Python 3.10+. Fictional sources and scripted responses drive the actual coordinator, validators and review loop.

```sh
python3 -m jv2m_agent demo
```

![Recorded J V2M demo showing the failed review, the reason for revision and the accepted result](examples/trace-demo.gif)

**8 specialists · 1 revision · 2 review passes**. Open the printed `trace.html` path and filter by **有返工** (revisions). Then open `decision.md` to see why the simulated trial reached C2 and led to a second pilot. [Still image](examples/trace.png) · [Demo source](jv2m_agent/demo.py)

## Three ways to start

- **Research a market.** Supply dated releases, product information and commercial sources from the past week. The brief covers emerging technology and code releases alongside AI products and commercial use cases. Run `rank --case-id CASE_ID` on the saved brief. [Weekly inputs](skills/ai-weekly-brief/SKILL.md)
- **Scope a customer project.** Describe the user, the current process and the result they need. The agents identify a potential buyer, specify AI and human tasks, and set acceptance criteria and stop conditions. [Example case](examples/product-demo-case.json)
- **Revisit a decision.** Record observed behavior with `feedback` and rerun `decide`. Save local notes with `remember`, search with `recall` and add `--history` to `rank` to surface risks from similar cases. [Examples](examples/README.md)

## Opportunity ranking

Two teams start with the same three projects, **eight hours and ¥100**. The scores below come from the configurable ranking rules applied to the example profiles.

| Project | Retail team with SQL skills | Video editing team |
| --- | --- | --- |
| Reconcile inventory | **66 · First pick** | 40 |
| Create a product video | 40 | **66 · First pick** |
| Detect empty shelves | Over time and budget | Over time and budget |

Reproduce the ranking in the project root with Python 3.10+ and its standard library.

```sh
python3 -m jv2m_agent rank --input examples/opportunities.json --profile examples/profile-retail.json
python3 -m jv2m_agent rank --input examples/opportunities.json --profile examples/profile-media.json
```

Inspect `points` for the contribution of skills, channels and industry. The `first_test` field suggests checking ten stock records or reviewing a 15-second clip. Copy the media profile outside the repository and reduce `max_hours` to 4. Run it again with the new profile and check `deferred` to see why the original winner moved. The sample tasks are in Chinese. [Scoring logic](jv2m_agent/opportunities.py)

## Case study · A $49 product video

The demo scripts the reviewer’s response. The coordinator runs the research, writing and review steps, and the runtime uses the feedback to request a revision.

### Commercial analysis

An inventory software team wants to turn three rows of stock data into a 15-second walkthrough of a low-stock alert. Could a provider sell these clips at a fixed price?

| Business question | Evidence and next test |
| --- | --- |
| Who might pay? | Product teams are plausible buyers. Ask someone who recently gave a customer demo how long it took to prepare and who approves the budget. |
| What does $49 establish? | A seller lists the service at $49 per clip. Order volume, realized prices and repeat purchases remain unknown. |
| Can the provider deliver at that price? | Repeat the pilot with a different inventory sheet. Check every quantity and time production, human review and corrections to estimate the cost per clip. |

The simulated user tried the clip once. J V2M records **C2** and recommends a second pilot. Payment remains unverified.

### Execution trace

Select **有返工** (revisions) in the trace viewer and expand `weekly-brief`. This run includes one commercial investigation, two independent review passes and one repair.

| Trace node | What happened |
| --- | --- |
| `commercial-research` | The research agent recorded the listed price and flagged order volume as unknown. |
| `execute → validate` | The draft stated “A customer paid $49.” It passed structural validation. |
| `review · failed` | The scripted reviewer flags the missing transaction evidence. |
| `repair → revalidate → review` | The writer revised the claim to “The seller lists $49 per clip. Payment remains unverified.” The second review passed and the runtime saved the revision. |

Structural validation checks required fields and level ranges. The reviewer evaluates claims against the sources. Ranking scores an unverified C3 claim from a weekly brief as C1 and preserves the original text.

## Architecture

**One coordinator manages case state and delegates work to eight specialists.** Each specialist has a Skill that defines its task and output requirements. A single model can serve all eight roles. The runtime checks the case state, validates structured responses and saves accepted artifacts locally.

```mermaid
flowchart TD
    A[Business task] --> B[Commercial diagnosis] --> C[Demand discovery] --> D[AI workflow design]
    D --> E[Pilot design] --> F[User feedback] --> G[Feedback review] --> H[Coordinator decision]
    D -->|Optional weekly branch| I[Commercial research]
    S[Dated source snapshots] --> I
    I --> J[Weekly brief] --> K[Independent review]
    K -->|Specific issues| J
    K -->|Accepted| L[Saved brief] --> M[Local opportunity ranking]
```

- **Validation and repair.** The weekly reviewer checks technical claims, commercial evidence, practical tests and the report as a whole. The runtime sends the previous draft and specific findings back to the responsible agent. Each step allows two repair attempts by default. [Workflow](agent.json) · [Execution engine](jv2m_agent/execution.py)
- **Evidence and decisions.** Technical maturity runs from T0 to T4. Commercial evidence progresses from interest or a hypothesis (C0) to a confirmed task or sample (C1), a trial or quote request (C2), and verified payment (C3). The person recording a transaction must confirm verification and supply a reference. New feedback reopens the decision. [Roles and evidence rules](AGENT.md)
- **Local storage and integration.** Use the CLI, Python API or local model adapter. Cases live in JSON files. Store observations with `remember`, search them with `recall` and include related cases in rankings with `rank --history`. [Host protocol](PROTOCOL.md) · [Data handling](SECURITY.md)

## Run your own case

<details>
<summary><strong>Prepare a pilot and export a decision with the rules engine</strong></summary>

Copy the sample file outside the repository and replace the fictional details with a task you can test. Substitute your file paths below. Run `init` and use the returned `case_id` in place of `CASE_ID`. [Example input](examples/product-demo-case.json)

```sh
python3 -m jv2m_agent init --input ../my-case.json
python3 -m jv2m_agent run CASE_ID
python3 -m jv2m_agent report CASE_ID
```

The rules-based `run` command prepares a pilot. If it returns `needs_input`, supply the missing fields with `update CASE_ID --input ../missing-facts.json` and repeat `run`. Once the case reaches `awaiting_feedback`, run the pilot and record one observed signal. [Feedback format](examples/trial-feedback.json)

```sh
python3 -m jv2m_agent feedback CASE_ID --input ../my-feedback.json
python3 -m jv2m_agent decide CASE_ID
python3 -m jv2m_agent export CASE_ID --output ../decision.md
```

</details>

### Use a local model

<details>
<summary><strong>Run the model, weekly review and trace viewer</strong></summary>

Start a fresh case with `init`. Connect a trusted local server supporting structured JSON over `POST /api/chat`. Replace `MODEL` with the installed model name. These steps invoke the specialists and record traces.

```sh
python3 -m jv2m_agent infer CASE_ID diagnose --model MODEL
python3 -m jv2m_agent infer CASE_ID discover --model MODEL
python3 -m jv2m_agent infer CASE_ID land --model MODEL
```

At `landing_ready`, optionally save your dated technical and commercial sources to `../snapshots.json`. Run these two commands before `pilot` to review the brief and rank its candidates. [Snapshot format and commands](adapters/README.md) · [Host protocol](PROTOCOL.md)

```sh
python3 -m jv2m_agent infer CASE_ID weekly-brief --model MODEL --sources ../snapshots.json
python3 -m jv2m_agent rank --case-id CASE_ID
```

Generate the pilot plan and open the trace path printed by the CLI.

```sh
python3 -m jv2m_agent infer CASE_ID pilot --model MODEL
python3 -m jv2m_agent trace CASE_ID
```

Check participant details and acceptance criteria before contacting anyone. Cases default to `~/.j-v2m/cases`. Set `JV2M_STATE_DIR` for a separate workspace. The model server receives case context. Keep private profiles, traces and notes outside the repository. [Data handling](SECURITY.md)

</details>

<details>
<summary><strong>Install the CLI and run both test suites</strong></summary>

Install with `python3 -m pip install .` to use `jv2m` as the command. The weekly extra supports full reports and the second test suite.

```sh
python3 -m pip install '.[weekly]'
python3 -m unittest discover -s tests
python3 -m unittest discover -s skills/ai-weekly-brief/evals
```

</details>

## Author and contributions

**jayzhao720** · WeChat **`jayzhao720`** · Mention **J V2M** when you add me.

I welcome examples of business tasks you tested with J V2M. To contribute a test, include a fictional input, the claim you expect the reviewer to challenge and the evidence that would support it. A **Star** helps other builders find the project.
