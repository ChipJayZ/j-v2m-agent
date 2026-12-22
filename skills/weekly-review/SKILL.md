---
name: weekly-review
description: 核对周报正文、候选和来源，分别给出审查依据与待修问题。
---

# weekly-review

对照 sources、commercial_research 和 candidate，独立检查四项，返回 JSON。每项必须包含 basis 字符串和 issues 字符串数组。指出核对的具体对象与依据，确实通过时 issues 为空。缺资料时写明缺口。

- technology 核对技术事件、日期、来源和运行条件。
- commercial 按每条收入来源核对购买者、交付、金额口径、获客与证据边界。仅有链接或未解释排除原因时指出问题。
- practice 核对应用输入、操作、验收，区分演算、外部证据和本期实测。
- report 比对两方向、结论、正文和报告期是否一致。

如需返工，写明具体修正要求。禁止自行补齐事实。
