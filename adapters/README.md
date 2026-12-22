# J V2M model adapters

[English home](../README.md) · [中文首页](../README.zh-CN.md) · [Example inputs](../examples/README.md)

The `infer` command uses the local chat adapter. Start your own server on `127.0.0.1:11434` with a locally installed model supporting structured JSON via `/api/chat`. Use `--port` to choose another loopback port. The server receives the case, earlier artifacts, signals and supplied snapshots. Choose a trusted server and a local model with cloud forwarding disabled. [Implementation](../jv2m_agent/local_model.py)

From a new case run `infer CASE_ID diagnose --model MODEL`, then repeat with `discover` and `land`. Check proposed participant history against your records before continuing.

## Weekly research

At `landing_ready`, the weekly step uses a snapshot file. Use one record per source and supply dated technical and commercial findings. Save this fictional example as `../snapshots.json` for the command below.

```json
{"sources": [
  {"url":"https://example.org/releases/demo","source_type":"release","event_date":"2026-06-07","checked_on":"2026-06-07","finding":"Demo build adds CSV import."},
  {"url":"https://example.org/plans","source_type":"pricing","event_date":"2026-06-07","checked_on":"2026-06-07","finding":"Seller lists $49 per clip. Order volume unknown.","query":"demo clip pricing"}
]}
```

```sh
python3 -m jv2m_agent infer CASE_ID weekly-brief --model MODEL --sources ../snapshots.json
python3 -m jv2m_agent trace CASE_ID
```

Open the trace to inspect review findings, repair attempts and accepted artifacts. Use `infer CASE_ID pilot --model MODEL` to design a trial, then record observed feedback. [CLI guide](../使用文档.md)

## Custom host

Implement `complete(*, prompt, skill, context)` and return a JSON object matching the assigned step. For weekly review use the candidate and the independent commercial findings. A correction request includes the previous output and specific issues in `context['repair']`. [Host protocol](../PROTOCOL.md)
