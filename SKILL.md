---
name: j-v2m
description: J V2M 用于商业诊断、需求发现、AI 应用落地、试点和反馈决策。制作或更新 AI 应用周报、研究 AI 增收机会、核对商业案例、分析情报产品受众、按个人条件筛选机会或检索行业经验时使用。
version: "0.4.0"
---

# J V2M Multi-Agent Entry

J V2M is the public host entry for a coordinator plus specialist Agents. The
coordinator owns a case through this collaboration:

```text
Coordinator → diagnosis → discovery → landing → pilot → feedback → Coordinator decision
```

Run python -m jv2m_agent demo for a fictional rehearsal of all eight specialists,
a rejected draft, its repair, a trace dashboard and a decision. Use the following
commands to work with a case through the deterministic CLI.

```bash
python -m jv2m_agent init --input examples/product-demo-case.json
python -m jv2m_agent run CASE_ID
python -m jv2m_agent feedback CASE_ID --input examples/trial-feedback.json
python -m jv2m_agent decide CASE_ID
```

The output is a structured case report, including a route for finding one real participant and a permission-based invitation draft. Keep C0/C1/C2/C3 evidence separate. Never turn a plan, generated sample, positive comment, or unverified payment report into a C3 claim.

The eight Markdown files under `skills/` are specialist instructions, not
independent Agents. `agents/*/agent.json` assigns one Skill to one specialist,
and the root `agent.json` workflow assigns each step to that specialist. A host
can call `MultiAgentCoordinator.execute(step_id, context, adapter)` or use
`Jv2mAgent.execute_skill(case_id, step_id, adapter)` to persist the handoff.

## 商业机会排序和行业经验

用户询问本周哪个机会适合优先试点时，使用 `python3 -m jv2m_agent rank --case-id CASE_ID` 读取已保存的周报，独立清单用 `rank --input FILE`。按需通过 `--profile FILE` 使用用户提供的本地条件，缺失条件标为待核。优先回答首选任务、得分依据、暂缓原因和首次验证。全部暂缓时说明需要补充的依据。

用户要求记住行业经验时，用 `remember --input FILE` 保存有日期和来源的观察。要求查找同类经验时用 `recall --query KEYWORD`，结合历史排序时加 `--history`。私有检索与画像处理限于本地命令。模型上下文、周报正文和公开导出只使用获准公开的材料。详见[使用文档](使用文档.md)。

## AI 应用周报

宿主按周报 Skill 采集两方向快照，调用 `agent.execute_skill(case_id, "weekly-brief", adapter, sources=snapshots)`。每条公开快照带 url、checked_on、事件日期、来源类型和事实摘录。适配器按实际收到的 skill_id 作答。运行器依次派发 commercial-research、ai-weekly-brief、weekly-review，校验失败时根据 context.repair 返回修正后的完整对象，最多返工两次。独立审查收到 candidate 和 commercial_research，每一项填写 basis 和 issues。缺乏证据时写明缺口。

用 `python3 -m jv2m_agent trace` 生成本机全局调用页，附加案例 ID 导出单个案例。全局页首次生成后随案例执行更新。案例文件中的 traces 保留失败原因、调用时间与产物索引。对外周报不包含内部追踪。

整期周报从 J V2M 案例开始。先创建或恢复案例，宿主通过 `Jv2mAgent.execute_skill` 依次完成需要的 diagnose、discover、land。在 landing_ready 使用 weekly-brief，保存 weekly_brief 后仍可继续 pilot。直接运行 run 会进入试点阶段。周报的宿主采集、商业调查、分项审查与阅读版导出见 [周报 Skill](skills/ai-weekly-brief/SKILL.md)。

单独研究商业机会或情报受众，按任务读取 [受众与产品](skills/ai-weekly-brief/references/audience-and-offers.md)、[收入核验](skills/ai-weekly-brief/references/evidence.md) 和 [交付约定](skills/ai-weekly-brief/references/delivery.md)，只交付请求范围。

## Host model contract

A host may use the eight files under `skills/` as model instructions. The host must preserve:

- the single-task scope;
- the generated participant route and no-contact boundary;
- missing-input and stop conditions;
- evidence level and source labels;
- `verified` plus `evidence_ref` before treating payment as C3;
- a new post-decision signal clears the prior recommendation before reconsideration;
- the distinction between a user report and a verified transaction;
- approval before external contact, publishing, or spending.

The included runtime is deliberately provider-neutral. It does not call a network, install tools, or contact a user on its own.
