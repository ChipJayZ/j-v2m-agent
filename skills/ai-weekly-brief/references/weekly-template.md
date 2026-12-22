---
template_id: ai-weekly-v3
template_version: 3
product_label: J V2M · AI 应用周报
required_sections:
  - 本期判断
  - 本期雷达与任务选型
  - 新兴技术与应用落地
  - 重点应用深拆
  - AI 应用产物
  - 本期实物与验证
  - 商业案例与收入核验
  - 补充线索
  - 本周先做什么
  - 来源与采集范围
  - 上期跟进与下期验证
required_metadata: [issue, edition, period_start, period_end, checked_on, audience, coverage, source_channels, proof_status, source_record, internal_file]
---

# J V2M · AI 应用周报 v3

在本文件顶部读取栏目顺序和元数据。用户版正文使用一个一级标题，依次用二级标题写完十一栏。默认一个重点案例、最多两个补充线索。说明缺口对应的检查范围与下一步。

- **Git 与前沿技术**。核对最近七天的事件。给出来源、输入、模块、输出、运行条件、技术边界和首次验收方法。
- **AI 使用、AI 软件与 AI 落地商业**。从购买任务出发，写清旧流程、变化、交付结果、复核、成本和商业证据。区分第三方产物与本期实测。商业栏逐项引用入选记录的 URL。调查仅有排除项时用研究版，写明“本期未核到”和排除依据。

## 导出

安装 weekly 依赖后，在工程根目录执行下列命令。将报告路径换成实际文件。正文取自最近通过审查的 weekly_brief.report_markdown。

    python3 skills/ai-weekly-brief/scripts/render_weekly.py reports/issue.md --template skills/ai-weekly-brief/references/weekly-template.md --vault-root . --output reports/issue.html --case-id CASE_ID

使用外部报告目录时将此模板复制到该目录，指定对应的 --template 和 --vault-root。使用 --state-dir 选择案例目录。source_record 和 internal_file 为相对用户稿的内部文件路径。source_channels 使用字符串数组。研究版使用 research，注明 not_tested 或 failed。标准版使用 standard，需设置 proof_status 为 tested，提供 proof_asset 和 proof_record，将成果列入 public_assets。内部记录仅用于核对。按[证据规则](evidence.md)逐项回查事实。
