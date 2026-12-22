# J V2M examples

Run these commands from the project root. The examples use fictional inputs and a temporary workspace. [English home](../README.md) · [中文首页](../README.zh-CN.md)

## Compare two profiles

```sh
trial_dir=$(mktemp -d)
python3 -m jv2m_agent --state-dir "$trial_dir" rank --input examples/opportunities.json --profile examples/profile-media.json
python3 -m jv2m_agent --state-dir "$trial_dir" remember --input examples/observation.json
python3 -m jv2m_agent --state-dir "$trial_dir" recall --query 库存 --industry 零售
python3 -m jv2m_agent --state-dir "$trial_dir" rank --input examples/opportunities.json --profile examples/profile-retail.json --history
```

The first profile favors a video walkthrough. The second favors inventory reconciliation. The retail note flags an existing report, so `gaps` asks the reviewer to check the alternative. `history` holds the matching reference.

## Record feedback on a fictional pilot

Use the same shell and replace `CASE_ID` with the identifier from `init`.

```sh
python3 -m jv2m_agent --state-dir "$trial_dir" init --input examples/product-demo-case.json
python3 -m jv2m_agent --state-dir "$trial_dir" run CASE_ID
python3 -m jv2m_agent --state-dir "$trial_dir" feedback CASE_ID --input examples/trial-feedback.json
python3 -m jv2m_agent --state-dir "$trial_dir" decide CASE_ID
```

Expect `C2` and `continue_with_next_pilot`. To check the payment rule, initialize a fresh case and use `examples/payment-feedback.json` as its only feedback. It contains `verified: false`. Expect `C1` and a request for verification.
