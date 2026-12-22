![J V2M · Value to Market](examples/jv2m.svg)

# J V2M · AI 商业机会分析与试点验证

**从一周的技术线索里选出值得做的项目，给出第一轮试点方案，并追踪每次判断如何改变。**

**v0.4.0** · 作者 **jayzhao720** · 微信 **`jayzhao720`** · [English](README.md) · [使用手册](使用文档.md) · [MIT 许可](LICENSE)

J V2M 是一套开源多 Agent 系统，由 8 个专业 Agent 分工调查、设计和复核。开发者可以从一份候选清单开始，产品团队也可以直接交给它一项客户任务。结果保存在本机，包含试点计划、验收条件和下一步建议。

[机会排序](#机会排序) · [商业分析与 Trace](#商业分析) · [工程架构](#工程架构) · [自己的任务](#用你自己的任务跑一次) · [开发接入](adapters/README.md)

## 一条命令查看 Agent 协作

在工程根目录用 Python 3.10+ 运行。演示用虚构资料和预设模型回复，实际执行调度、校验、退回和重新审查。

```sh
python3 -m jv2m_agent demo
```

![J V2M 离线演示，展开审查失败的节点，查看修改理由和复核结果](examples/trace-demo.gif)

**8 个专业角色 · 1 次返工 · 2 轮审查**　打开终端打印的 `trace.html`，筛选「有返工」查看判断是在哪一步被改写的。`decision.md` 记录了模拟试用达到 C2 后，为什么建议再做一次试点。[静态截图](examples/trace.png) · [演示源码](jv2m_agent/demo.py)

## 用 J V2M 做一次项目评估

- **从技术线索开始。** 提供最近七天带日期的发布记录、产品资料和商业来源。周报分别分析 Git 项目与前沿技术、AI 软件与商业落地。保存后可用 `rank --case-id CASE_ID` 排序。[周报输入](skills/ai-weekly-brief/SKILL.md)
- **从客户任务开始。** 写清谁在做、现有办法和希望交付的结果。商业诊断区分使用者与潜在买方，应用设计给出 AI 处理步骤、人工检查、试点范围和停止条件。[任务示例](examples/product-demo-case.json)
- **从已有反馈继续。** 用 `feedback` 记录行为，再用 `decide` 更新决策。用 `remember` 保存行业经验，`recall` 查同类案例，`rank --history` 提醒你复查过去的失败原因。[反馈与本地案例](examples/README.md)

## 机会排序

同一组项目，同样只有 **8 小时、100 元**。两份团队画像跑出的优先顺序如下。分数由可配置规则计算，代表本轮试点的相对优先级。

| 候选项目 | 零售团队 · 熟悉 SQL | 视频团队 · 擅长剪辑 |
| --- | --- | --- |
| 库存差异核对 | **66 分 · 首选** | 40 分 |
| 产品演示短片 | 40 分 | **66 分 · 首选** |
| 货架空位识别 | 暂缓 · 超时超预算 | 暂缓 · 超时超预算 |

在工程根目录用 Python 3.10+ 复现这次排序。命令只使用标准库。

```sh
python3 -m jv2m_agent rank --input examples/opportunities.json --profile examples/profile-retail.json
python3 -m jv2m_agent rank --input examples/opportunities.json --profile examples/profile-media.json
```

打开 `points` 看技能、渠道和行业的分项得分，用 `first_test` 找到第一步。零售团队可以先抽查 10 条库存记录，视频团队可以先做一条 15 秒样片。将视频团队画像复制到仓库外，把 `max_hours` 改成 4 再运行，观察原来的首选项目为什么被移入 `deferred`。[画像与评分](使用文档.md#商业机会筛选与本地案例检索)

## 案例 · 每条 49 美元的产品演示视频

演示中的协调器调度商业调查、周报生成和独立审查。审查回复由演示脚本提供，执行器根据审查意见触发返工。

### 商业分析

一家库存软件团队想把三行库存数据做成 15 秒演示片，让潜在客户一眼看懂缺货提醒。团队要判断这项服务是否值得按条收费。

| 要判断的问题 | 案例里的证据与下一步 |
| --- | --- |
| 谁会为它付费？ | 产品团队可能采购演示片。先找一位近期做过客户演示的负责人，确认当前制作耗时和预算由谁审批。 |
| 49 美元能说明什么？ | 价格页只能证明卖家的公开标价。订单量、实际成交价和复购情况仍待核验。 |
| 能否按这个价格交付？ | 换一份库存表再试一次，逐镜核对数字，记录制作、人工复核和返工耗时，用实际成本评估报价空间。 |

演示里，模拟用户试用了一次，系统判为 **C2**，建议进行第二次试点。价格页和本次试用各自对应不同的证据，付款仍待核验。

### Trace 追踪

在追踪页筛选 **有返工**，展开 `weekly-brief`。这次执行包含一次商业调查、两轮独立审查和一次返工。

| 节点 | 在 Trace 中可以核对的内容 |
| --- | --- |
| `commercial-research` | 商业调查记录了每条 49 美元的标价和未知的订单量。 |
| `execute → validate` | 初稿写成“已有客户支付 49 美元”。结构校验通过。 |
| `review · failed` | 预设审查意见指出，价格页只支持标价，成交声明缺少凭证。 |
| `repair → revalidate → review` | 写作 Agent 改为“卖家标价每条 49 美元，付款待核验”。复审通过后，系统保存修订稿。 |

结构校验检查字段和等级范围。审查 Agent 负责比对来源与正文，判断措辞是否有依据。`rank` 只对候选评分，缺少核验的周报 C3 声明按 C1 计分。

## 工程架构

**1 个协调器管理案例状态，8 个专业 Agent 分工执行。** 每个 Agent 通过独立的 Skill 定义任务和输出要求，所有角色可以共用一个模型。宿主指定下一步，协调器将任务分派给对应角色，运行时校验结构化输出，并将通过检查的产物保存到本地。

```mermaid
flowchart TD
    A[业务任务] --> B[商业诊断] --> C[需求发现] --> D[AI 应用设计]
    D --> E[试点设计] --> F[用户反馈] --> G[反馈复核] --> H[协调器决策]
    D -->|可选周报分支| I[商业调查]
    S[带日期的来源快照] --> I
    I --> J[周报生成] --> K[独立审查]
    K -->|列出问题| J
    K -->|通过| L[保存周报] --> M[本地机会排序]
```

- **执行与返工**　周报审查覆盖技术、商业、实践和报告四项。出现问题时，运行时把具体意见和上一版输出交回对应 Agent，默认最多返工两次。[工作流定义](agent.json) · [执行器](jv2m_agent/execution.py)
- **证据与决策**　技术成熟度用 T0–T4 表示。商业证据从 C0 的关注或假设、C1 的任务确认、C2 的试用或询价，到 C3 的已核验付款。C3 需要录入者确认并提供凭证引用。补录反馈会重新打开决策。[角色与证据规则](AGENT.md)
- **本地运行与扩展**　项目提供命令行、Python API 和本地模型适配器。案例以 JSON 保存，`remember` 和 `recall` 用于积累、检索行业经验，`rank --history` 可在排序时引用相似案例。[接入协议](PROTOCOL.md) · [数据说明](SECURITY.md)

## 用你自己的任务跑一次

<details>
<summary><strong>运行规则流程与导出报告</strong></summary>

把案例示例复制到仓库外，换成你有权使用的材料。将下面的文件名换成实际路径，运行 `init` 后，把返回的 `case_id` 填到 `CASE_ID` 的位置。[案例示例](examples/product-demo-case.json)

```sh
python3 -m jv2m_agent init --input ../my-case.json
python3 -m jv2m_agent run CASE_ID
python3 -m jv2m_agent report CASE_ID
```

`run` 使用本地规则生成试点计划。若返回 `needs_input`，用 `update CASE_ID --input ../missing-facts.json` 补齐缺失字段后重新执行 `run`。进入 `awaiting_feedback` 后，完成一次试用，把观察到的行为写入反馈文件，再生成决策报告。[反馈格式](examples/trial-feedback.json)

```sh
python3 -m jv2m_agent feedback CASE_ID --input ../my-feedback.json
python3 -m jv2m_agent decide CASE_ID
python3 -m jv2m_agent export CASE_ID --output ../decision.md
```

</details>

### 接入本地模型

<details>
<summary><strong>按步骤运行模型、生成周报与 Trace</strong></summary>

用 `init` 新建案例，启动支持 `POST /api/chat` 和结构化 JSON 的本地服务。将 `MODEL` 换成已安装的模型名称。以下步骤逐个调用专业角色并生成 Trace。

```sh
python3 -m jv2m_agent infer CASE_ID diagnose --model MODEL
python3 -m jv2m_agent infer CASE_ID discover --model MODEL
python3 -m jv2m_agent infer CASE_ID land --model MODEL
```

在 `landing_ready` 可选做周报。把技术和商业来源整理为 `../snapshots.json`，在 `pilot` 前执行下面两条命令。[快照格式与命令](adapters/README.md) · [接入协议](PROTOCOL.md)

```sh
python3 -m jv2m_agent infer CASE_ID weekly-brief --model MODEL --sources ../snapshots.json
python3 -m jv2m_agent rank --case-id CASE_ID
```

继续生成试点方案并打开终端返回的追踪页。

```sh
python3 -m jv2m_agent infer CASE_ID pilot --model MODEL
python3 -m jv2m_agent trace CASE_ID
```

联系试用者前，先核对参与者信息和验收标准。案例默认保存在 `~/.j-v2m/cases`，可用 `JV2M_STATE_DIR` 指定独立目录。模型服务会接收案例上下文，请将个人画像、跟踪记录和行业笔记保存在仓库外。[数据使用说明](SECURITY.md)

</details>

<details>
<summary><strong>安装命令行工具与运行测试</strong></summary>

执行 `python3 -m pip install .` 后，可以直接使用 `jv2m` 命令。完整周报导出与第二组测试需要安装周报扩展。

```sh
python3 -m pip install '.[weekly]'
python3 -m unittest discover -s tests
python3 -m unittest discover -s skills/ai-weekly-brief/evals
```

</details>

## 作者与交流

**jayzhao720** · 微信 **`jayzhao720`** · 添加时请备注 **J V2M**

欢迎分享你用 J V2M 验证的业务任务。提交测试案例时，可以附上虚构输入、希望审查 Agent 追问的结论，以及能支持该结论的证据。如果项目对你有帮助，欢迎点一颗 **Star**。
