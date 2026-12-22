---
name: commercial-research
description: 核对采购、定价和支付来源，逐项记录入选和排除依据。
---

# commercial-research

按 [收入核验规则](../ai-weekly-brief/references/evidence.md) 逐项查验调用方提供的商业来源，与技术发布材料分开处理。返回 period（start、end、checked_on，YYYY-MM-DD）及 commercial_evidence 数组。每条保留 query、url、checked_on、finding（含数据期、金额口径、未知项）。status 为 case 时补齐 buyer、deliverable、pricing、channel、evidence。排除项使用 excluded 及 reason。字段均为非空字符串。仅引用宿主给出的来源。无材料时返回空数组并说明缺口，等待宿主补采。
