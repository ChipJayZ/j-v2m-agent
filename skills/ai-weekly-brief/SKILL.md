---
name: ai-weekly-brief
description: 制作 AI 应用周报时使用，将案例、Git 项目来源和应用证据整理成 ai-weekly-v3 两方向草案，区分热点、技术验证和商业证据。
version: "0.1.0"
---

# AI Weekly Brief v3

## 固定方向

只输出以下两条方向。

- **Git 与前沿技术**：GitHub 是主要项目来源，GitLab 是辅助来源。记录项目本周的创建、Commit、Release、Issue／MR、README 变化、Stars、Forks、许可证、运行入口和依赖。
- **AI 使用、AI 软件与 AI 落地商业**：说明谁使用、解决什么任务、AI 改变哪一步、交付什么结果、人工检查、成本、商业路径和证据等级。AI 应用产物属于这一方向的子栏目。

## 输入

按 commercial_research 的 period 和 commercial_evidence 原样保留调查记录。每条入选来源在 ai_application_commercial 中有对应的 source_url，并在商业案例与收入核验栏中写明购买任务、交付、价格或收入边界，逐一给出直接链接。只有排除记录时注明“本期未核到”与限制。空方向在 source_gaps 中说明。next_validation 至少写一项。若有 repair，按 issues 定向修订 previous_output，返回完整 JSON。独立的 weekly-review 会再次比对候选、来源与正文。

接收 J V2M 的案例状态和已记录的 `diagnose`、`discover`、`land`、`pilot`、`signals`，以及调用方传入的公开来源快照。每条来源至少保留 URL、发布或事件日期、读取日期、来源类型和支持范围。没有来源就输出缺口，不自行补搜。

## 近 7 天门槛

整期周报由宿主按 [发现规则](references/discovery-and-tracks.md) 分别采集技术、商业材料，按 [收入核验](references/evidence.md) 从购买任务、采购公告、产品定价和支付披露独立找案例。宿主将快照与案例一起提供给适配器。Skill 只分析传入材料。按 [受众与产品](references/audience-and-offers.md)、[分层](references/public-internal.md)、[交付](references/delivery.md) 和 [模板](references/weekly-template.md) 汇总并逐项检查。未查商业来源时先由宿主补查，实际查无结果时列出排除依据。

- 按报告的 `period_start`、`period_end` 和 Asia/Shanghai 时区判断热点窗口。
- 没有窗口内可核实事件的旧项目、MCP、A2A、KV Cache 等长期知识只能标为历史背景或排除。
- Stars、Forks、点赞、下载量和榜单位置只作为关注信号，不得写成广泛采用、需求成立或已经赚钱。
- 开源插件只有在有可安装入口、近期维护、明确任务、依赖和许可证时，才进入候选。

## 输出

返回一个 JSON 对象，至少包含：

```json
{
  "template_id": "ai-weekly-v3",
  "edition": "research",
  "period": {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD", "checked_on": "YYYY-MM-DD"},
  "judgment": "本期判断，注明证据边界",
  "directions": {
    "git_frontier": [],
    "ai_application_commercial": []
  },
  "artifacts": [],
  "commercial_evidence": [],
  "source_gaps": [],
  "next_validation": []
}
```

每个候选至少说明 `who`、`task`、`change`、`input_action_output`、`technical_stage`、
`commercial_stage`、`source_url`、`event_date`、`checked_on`、`unverified` 和 `first_test`。
技术成熟度使用 T0–T4，商业证据使用 C0–C3，不能互相替代。

公开材料明确给出时，可在候选上补充 industry、skills（数组）、channel、payer、goal、advantage、hours 和 cost（数值）。未知项留空缺。用户要求推荐试点时，宿主在周报保存后运行 `rank --case-id CASE_ID`。个人条件和历史复核通过本地 `--profile` 和 `--history` 处理。

## 规则

正式 HTML 导出时，宿主通过 weekly-brief 保存完整用户版 Markdown 到 report_markdown，另存 reviews 对象。技术、商业、实践、汇总按 technology、commercial、practice、report 逐项核对，只有通过的项设为 true。缺项时由宿主修正受影响内容并再次提交，保留前次产物。默认研究草案可只返回上面的 JSON。

commercial_evidence 数组每项包含实际查询 query、直接来源 url、核验日期 checked_on、包含事件和数据期的 finding。status 为 case 的条目另列 buyer、deliverable、pricing、channel、evidence（证据等级与边界），未知处说明缺口。status 为 excluded 的条目写明 reason。字段均为非空字符串。第三方收入不升级案例本身的付款证据。

- 研究版是默认输出。只有调用方提供本期真实运行产物、输入、动作、检查记录和附件，才可标记标准版或 `tested`。
- 不把计划写成实测，不把第三方演示写成我们的产物，不把报价写成收款。
- 报告结构遵循 `ai-weekly-v3` 的 11 个栏目。没有材料的栏目保留并写明缺口。
- 不修改 J V2M 原始案例、反馈和证据，不越过 Coordinator 的权限边界。
