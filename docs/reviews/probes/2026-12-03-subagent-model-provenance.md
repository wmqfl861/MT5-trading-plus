# 2026-12-03 · 子代理模型逐支对照表（codex 裁决 Q7；项目规则 D129 的历史归属）

- **目的**：codex 2026-12-03 裁决（`docs/reviews/2026-12-03-d129-plan-codex-ruling.md` Q7）要求主会话据实际请求或模型用量建「分支／实现提交／实现者／评审提交／评审者／合入提交／处置」的对照表，按角色对账，缺凭据者写「未核」。本表由主会话（GLM-5.4／max）编制。
- **数据来源**：ZCode 本机会话库的模型用量表（每个子代理会话一行：实际 `model_id`、思考档位、请求数、首次与末次请求的 UTC 时刻）与各子代理的派发登记（派发标题、派发词里的工作树与分支名）。会话标识脱敏为 `agent_xxxxxxxx…`。时间一律 UTC。
- **事实**：ZCode 4.1.2 的内置子代理类型不继承主会话模型——父模型是 GLM-5.4／GLM-5.3、provider 是编码套餐时默认落到 GLM-5.3-Flash（程序包内函数 `resolveSubagentDefaultFlashSelection`），思考档位沿用父会话的 max。主会话此前不知道这条规则：12-01 两种模型并存（GLM-5.4 子会话 10 个，最晚一个始于 08:44 UTC；Flash 40 个），**12-01 08:44 UTC 之后派出的子代理全部是 GLM-5.3-Flash／max**，直到 D129 生效。主会话自身是 GLM-5.4／max；主会话发出的 `codex exec` 全部是 `gpt-6.2-astra`／reasoning max（会话档逐条核对）。
- **规则生效**：固定定义 `glm-max`（GLM-5.4、思考档位 max）自 12-03 01:57 UTC 起可用；首批子代理的档案为 `GLM-5.4`、`reasoningLevel: max`，模型请求存档为 `GLM-5.4`、`effort: max`（主会话逐条核对）。
- **口径**：本表只回答「谁在哪个模型上做了哪一步」，不改任何评审记录原文；「未核」表示会话库里找不到对应角色的子代理会话或无法把会话对应到该步（那一批早于 08:44 UTC 的切换、或由主会话亲手完成且没有派发记录可对账）。主会话亲写的代码与文档（D45、D64）都是 GLM-5.4／max。

## 一、按日统计（子代理会话数，按首次请求日）

| 日（UTC） | GLM-5.4／max | GLM-5.3-Flash／max | 备注 |
| --- | ---: | ---: | --- |
| 11-27 至 11-30 | 4、2、0、15 | 0 | 全部 GLM-5.4 |
| 12-01 | 10 | 40 | 两种模型并存；最晚的 GLM-5.4 子会话始于 08:44 UTC；其后只派 Flash |
| 12-02 | 0 | 55 | |
| 12-03 | 6（全部 `glm-max`，01:57 UTC 起） | 4（规则生效前派出；其中 T236-d 的 Flash 独审 01:44 UTC 被主会话停掉） | |

自 12-01 08:44 UTC 起有记录的子代理会话共 101 个：Flash／max 95 个，GLM-5.4／max（`glm-max`）6 个（快照时刻见文末）。这是**子会话数**，不等于分支数——一个分支常有两到三个子会话（实现、修复、评审）。

## 二、逐支对照（自 12-01 08:44 UTC 起合入 main 的代码与测试改动；纯文档合入另列）

「Flash／max」= GLM-5.3-Flash／思考档位 max 的子代理；「GLM-5.4／max」= 主会话或 `glm-max` 子代理；「未核」= 无可对账的子代理会话。

| 合入提交（UTC） | 项 | 实现者 | 独立评审 | codex Q2 处置 |
| --- | --- | --- | --- | --- |
| `793c891` 12-01 12:40 | T239 假角色寿命改主人进程（测试） | Flash／max（`agent_233c8751…`） | 未核 | 测试类：接受 |
| `828de47` 12-01 13:49 | T237-2 决策适配器（`decision_v2.py`） | Flash／max（`agent_7c633325…`） | Flash／max（`agent_8a5e78f9…`） | 其余研究侧：接受既有合入，下游实际依赖时定点核验 |
| `6ed8a08` 12-01 14:22 | T237-1 合成样例与夹具 | Flash／max（`agent_35492490…`） | Flash／max（`agent_1e3bc634…`） | 同上 |
| `7c3ccef` 12-01 15:12 | T240-B `bt` 的 G0 传卡号 | Flash／max（`agent_1609c453…`） | Flash／max（`agent_ed013294…`） | 同上 |
| `de05edb` 12-01 15:37 | T237-3 模型 schema v2 | Flash／max（`agent_308e9974…`） | Flash／max（`agent_b3422b32…`） | 同上 |
| `cf061b4` 12-01 16:49 | T237-4 策略 v2 与验收 | Flash／max（`agent_bd94fad5…`） | Flash／max（`agent_4269f567…`） | 同上 |
| `3300118` 12-01 17:34 | H 线 B2 迭代基础设施 | 未核 | 未核（B2 第六轮评审在 08:44 前后，未对账） | 同上 |
| `e36dbe2` 12-01 18:31 | T239b 假角色原子写重试（测试） | Flash／max（`agent_60b5ea09…`） | Flash／max（`agent_3b80ad56…`） | 测试类：接受 |
| `f6dec7b` 12-01 19:55 | T242-a 历史身份逐项对账 | Flash／max（`agent_fab345fc…`） | Flash／max（`agent_d3cab111…`） | 同上 |
| `dcdb0d1` 12-01 22:36 | T242-b 主检验 N 组成 | Flash／max（`agent_fab345fc…`，同分支） | 未核（T242-b 评审记录的会话未对账） | 同上 |
| `fdafd5b` 12-01 19:04 | T237-7 研究侧五处 | Flash／max（`agent_a29fb392…`） | Flash／max（`agent_36a6ece9…`） | 同上 |
| `ba2c162` 12-01 22:45 | T243-a 领取表库外锚 | Flash／max（`agent_30ee7abe…`） | Flash／max（`agent_d73b9dd3…`） | 同上 |
| `7bbc8d1` 12-01 23:02 | T241 物理开发视图 | Flash／max（`agent_5339e94e…`） | Flash／max（`agent_c5d379ca…`） | 同上 |
| `c6ce181` 12-02 00:40 | **T245 PaperSoak 受支持恢复路径（运行链，D118）** | T245-a：未核；T245-b：Flash／max（`agent_dc7eaacf…`） | Flash／max（`agent_f531db6d…`；记录 `2026-12-01-t245-review.md`） | **运行链定点补审（优先）；T245 补签是候选 `adf87c8` 正式放行的前置** |
| `7710722` 12-02 01:54 | T244 七张 H 卡 | Flash／max（`agent_06a2d148…`） | Flash／max（`agent_1e22afc2…`）＋codex 口径裁决 | 研究侧：接受 |
| `c0f157c` 12-02 07:23 | T247 B2 第 5 步两项跨入口验收 | Flash／max（`agent_bb6bfbae…`） | Flash／max（`agent_90f36f34…`） | 研究侧：接受（codex 限定签认照旧） |
| `5b246ae` 12-02 09:08 | **T251 supervisor 三角色同死端到端用例（运行链测试）** | Flash／max（`agent_8c046d99…`） | 未核（记录 `2026-12-02-t251-supervisor-all-dead-e2e.md` 无可对账的独立评审会话） | **运行链定点补审；在被引用作完整周期证明前补签** |
| `819cc2c` 12-02 16:02 | T259＋T260＋T259-b（B2 成本装配） | Flash／max（`agent_5b95c81c…`、`agent_3900fd37…`） | Flash／max（`agent_5c956088…`） | 研究侧：接受 |
| `61de4f3` 12-02 17:17 | T217 F401 本地回退守卫（测试） | Flash／max（`agent_769e8796…`） | 未核 | 测试类：接受 |
| `af2452c` 12-02 18:31 | T236-b 合成生成器 | Flash／max（`agent_c8d78fca…`） | Flash／max（`agent_f590c998…`） | 研究侧：接受 |
| `9008da3` 12-02 19:14 | T237-5 第一段 v2 指纹 | Flash／max（`agent_1bcfd4e2…`） | Flash／max（`agent_bc752899…`） | 研究侧：接受 |
| `bf3330e` 12-02 22:58 | **D127 生产端第一批 ①＋⑤（`src/mt5quant/prob/`）** | GLM-5.4／max（主会话） | Flash／max（`agent_6504cec0…`） | **生产端定点补审（与第二、三批合成一份报告、三个结论）** |
| `c74ad13` 12-02 22:58 | T236-c 稀疏接口参考实现 | Flash／max（`agent_006ca759…`、`agent_b5bc6198…`、`agent_e801cfdc…`） | Flash／max（`agent_4da03fcd…`，规格审） | 研究侧：接受 |
| `a3c7bda` 12-02 22:58 | T261＋T262 成本身份与复用帧口径 | Flash／max（`agent_27d10c87…`） | Flash／max（`agent_72e6dd4b…`） | 研究侧：接受 |
| `9a8493f` 12-02 22:58 | T234 跨批外部锚与资源表工具 | Flash／max（`agent_73a59505…`） | Flash／max（`agent_3ab4448d…`） | 接受；已知资源表缺口走 (d) 专门补修 |
| `1e56dd5` 12-02 23:40 | **D127 生产端第二批 ②＋D-1** | GLM-5.4／max（主会话） | Flash／max（`agent_5768b101…`） | **生产端定点补审** |
| `41728b9` 12-03 00:40 | **D127 生产端第三批 ③** | GLM-5.4／max（主会话） | Flash／max（`agent_fde82310…`） | **生产端定点补审** |
| `e203a95` 12-03 00:54 | **T237-5 第二段（运行链，D118；只签离线装载）** | GLM-5.4／max（主会话，D126） | Flash／max（`agent_bb69c2ad…`） | **运行链定点补审；只可签离线装载** |
| `bf39977`、`5d3e8a0`、`bb41c26`、`55a9128`、`52fb2b1`、`4a270f5`（12-01） | 方案、规格与手册的文档合入 | Flash／max 各一名（见明细）或主会话 | — | 纯文档：接受 |
| `b4da5c8`、`7cd88d8`、`95e61cd`、`7650e4c`、`0ea8d88`、`5103804`、`08c5527`、`9a49c29`、`fd18ca1`、`cb14a69`、`b2e42ca` | H 线与 P 线的文档、模板、对照说明（T252–T258、T264＋T263-a、T263-b、三份草稿） | Flash／max 各一名（见明细） | Flash／max（T263-b：`agent_68e16462…`） | 纯文档：接受 |

## 三、尚未合入的各支

| 分支（顶） | 项 | 实现者 | Flash 评审 | GLM-5.4／max 评审 |
| --- | --- | --- | --- | --- |
| `d127-batch4-rows`（`a3a5934`） | D127 生产端第四批 ④ | GLM-5.4／max（主会话）＋勘误提交 | Flash／max（`agent_ae5c012e…`，`3d5a7b6`；保留为 Flash 评审记录） | GLM-5.4／max（`agent_1d89d666…`，复审） |
| `d127-followups`（`a50d5b9`） | D127 跟进批 | GLM-5.4／max（主会话）＋勘误提交 | Flash／max（`agent_4cbd674c…`，`e0e92d2`；保留） | GLM-5.4／max（`agent_108fc73b…`，复审） |
| `t236-d-adapter-judge`（`b6590d1`） | T236-d 决策适配器与计量 | Flash／max（`agent_13ea9a4a…`） | Flash／max（`agent_ce6cab50…`，01:27–01:44 UTC，未产出即被主会话停掉） | GLM-5.4／max（`agent_ebfd3167…`） |
| `t234-anchor-d`（`ddf0ac8`） | 锚工具 (d) 资源表补修 | Flash／max（`agent_bf835827…`） | — | GLM-5.4／max（`agent_965230ac…`） |
| `t234-impl`（`f771b33`，未推送） | T234 第十至十九轮（含绑定十三的两项阻断与写端 (i)(ii)） | Flash／max（`agent_077bc533…`、`agent_4c9b3398…`、`agent_77c34801…`、`agent_1bbc5e6c…`、`agent_30f41f26…`、`agent_7a437049…`、`agent_ac467a20…`、`agent_b5028160…`；夹具清理 `agent_27c7ac7a…`） | 审核②：Flash／max（`agent_98ce6341…`、`agent_5890fa9b…`、`agent_b6e1369b…`、`agent_108ce22f…`、`agent_273c1ea2…`、`agent_caa63a35…`、`agent_9452b18e…`） | 第十九轮审核②待派（codex Q4） |

## 四、运行事故的归属（供参考）

12-01 20:01、21:16、22:12 与 12-02 02:34 UTC 四次运行中止的发起者，按 codex 12-02 归因裁决是 T234 实现者子代理清理自认为残留的 pytest 时按 PID 误杀交易角色。按本表，12-01 12:57 UTC 起的 T234 实现者会话 `agent_077bc533…` 与 12-02 01:42 UTC 起的第十轮 `agent_4c9b3398…` 都是 Flash／max（归因以 codex 裁决为准，本表只补模型归属）。D124 的禁令继续有效。

## 五、无法核实或未对账的事项

- 12-01 08:44 UTC 之前派出的子代理会话（含 B2 第六轮评审、T238 的实现者、B2 迭代基础设施的实现者）未逐一对账——11-27 至 11-30 的子会话全部是 GLM-5.4／max，12-01 当日两种模型并存。
- T245-a 的三笔提交（`4356b23`、`32fddf2`、`9d066d8`）由谁实现，会话库里没有对应的子代理会话；T251 与 T217 F401 守卫没有可对账的独立评审会话。均记「未核」。
- 合入提交的时间不等于评审时间；本表的评审者一律取评审记录提交所在的子会话，而不是合入时间。

## 六、子代理会话明细（自 12-01 08:44 UTC 起）

「报告里出现的提交」取自该子代理最终报告的前 6,000 字符里反引号内的 7 位十六进制串，只作定位线索。

| `agent_643af413…` | T236-a NO_GO registration and plan revision | p-line-d61／ | GLM-5.3-Flash／max（37 次请求） | 12-01 11:12–11:31 | fd00069 023f25f |
| `agent_bfadf6a0…` | T234 plan finalization (A4 frozen draft) | p-line-restart／ | GLM-5.3-Flash／max（27 次请求） | 12-01 11:12–11:30 | 5fec4de 03ab286 367f6bf |
| `agent_80e35d18…` | Independent review of T238 | t238-probe-sampler／t238-probe-sampler | GLM-5.3-Flash／max（31 次请求） | 12-01 11:35–11:53 | 20753ad |
| `agent_233c8751…` | T239 deterministic T226 test | t239-t226-test／t239-t226-test | GLM-5.3-Flash／max（71 次请求） | 12-01 11:55–12:25 | d229c5b |
| `agent_def7e722…` | T234 plan v3 per A4 errata | p-line-restart／ | GLM-5.3-Flash／max（74 次请求） | 12-01 12:09–12:31 | 12b63bc 6d1bbd8 |
| `agent_a81692c5…` | T237 spec sync with rulings | p-line-t237／ | GLM-5.3-Flash／max（60 次请求） | 12-01 12:09–12:20 | ba6d929 9cdea8e 4d9e22e |
| `agent_bff58b1c…` | T236-a errata handover | p-line-d61／ | GLM-5.3-Flash／max（55 次请求） | 12-01 12:09–12:21 | 0b40416 65b0a41 |
| `agent_35492490…` | T237-1 fixtures and synthetic samples | ／ | GLM-5.3-Flash／max（156 次请求） | 12-01 12:24–14:01 | b822c07 12558ae 19e20a2 828de47 |
| `agent_7c633325…` | T237-2 decision adapter module | ／ | GLM-5.3-Flash／max（123 次请求） | 12-01 12:26–13:33 | 316416c 165ae05 7973e60 |
| `agent_8a5e78f9…` | Independent review of T237-2 | ／ | GLM-5.3-Flash／max（78 次请求） | 12-01 12:49–13:19 | 165ae05 7973e60 |
| `agent_077bc533…` | T234 synthetic pre-study implementation | ／ | GLM-5.3-Flash／max（1203 次请求） | 12-01 12:57–12-02 00:22 | 4bc0dfc |
| `agent_1e3bc634…` | Independent review of T237-1 | t237-1-fixtures／t237-1-fixtures | GLM-5.3-Flash／max（49 次请求） | 12-01 13:36–13:51 | 61b97a2 12558ae 55a9128 |
| `agent_308e9974…` | T237-3 model schema v2 | ／t237-3-schema | GLM-5.3-Flash／max（114 次请求） | 12-01 13:49–14:48 | fda2010 |
| `agent_98ce6341…` | T234 audit point ② code review | ／ | GLM-5.3-Flash／max（525 次请求） | 12-01 14:05–12-02 00:56 | cab4c04 68e920f |
| `agent_1609c453…` | T240-B bt G0 card_id wiring | t240-bt-g0-seed／t240-bt-g0-seed | GLM-5.3-Flash／max（117 次请求） | 12-01 14:19–14:46 | 7f5a251 d2a0077 |
| `agent_b3422b32…` | Independent review of T237-3 | ／ | GLM-5.3-Flash／max（88 次请求） | 12-01 14:20–14:53 | 16a797e fda2010 |
| `agent_ed013294…` | Independent review of T240-B | t240-bt-g0-seed／t240-bt-g0-seed | GLM-5.3-Flash／max（55 次请求） | 12-01 14:47–14:59 | 7f5a251 ee8d87d |
| `agent_bd94fad5…` | T237-4 strategy v2 + acceptance | t237-4-strategy／t237-4-strategy | GLM-5.3-Flash／max（96 次请求） | 12-01 15:38–16:26 | 9bda4fb de05edb |
| `agent_4269f567…` | Independent review of T237-4 | t237-4-strategy／t237-4-strategy | GLM-5.3-Flash／max（91 次请求） | 12-01 16:27–16:49 | cd0f8eb |
| `agent_60b5ea09…` | T239b fake role write retry | t239b-fake-role-retry／t239b-fake-role-retry | GLM-5.3-Flash／max（71 次请求） | 12-01 17:45–18:07 | 9260bbd 3300118 |
| `agent_a32ac763…` | Map inputs for B2 T241–T244 | <主工作区>／ | GLM-5.3-Flash／max（23 次请求） | 12-01 17:46–17:49 | 3300118 |
| `agent_5339e94e…` | T241 dev view builder | ／ | GLM-5.3-Flash／max（663 次请求） | 12-01 17:53–22:35 | 24eaf11 |
| `agent_fab345fc…` | T242-a identity reconciliation | ／ | GLM-5.3-Flash／max（389 次请求） | 12-01 17:53–21:49 | 48f4743 1e34ffe |
| `agent_3b80ad56…` | Review T239b fake role fix | t239b-fake-role-retry／t239b-fake-role-retry | GLM-5.3-Flash／max（34 次请求） | 12-01 18:08–18:29 | 9260bbd |
| `agent_a29fb392…` | T237-7 ruling fixes | t237-7-fixes／ | GLM-5.3-Flash／max（115 次请求） | 12-01 18:09–18:41 | 8125fb3 52cd9b3 2394bbe 173e49c |
| `agent_30ee7abe…` | T243-a claims anchor tool | ／ | GLM-5.3-Flash／max（289 次请求） | 12-01 18:12–21:38 | bc4b400 |
| `agent_36a6ece9…` | Review T237-7 ruling fixes | t237-7-fixes／t237-7-fixes | GLM-5.3-Flash／max（68 次请求） | 12-01 18:42–18:55 | 173e49c |
| `agent_3f8dda06…` | T241 independent gap reconciliation | <主工作区>／t241-dev-view | GLM-5.3-Flash／max（54 次请求） | 12-01 18:45–19:21 |  |
| `agent_d3cab111…` | Review T242-a dual lineage | ／ | GLM-5.3-Flash／max（165 次请求） | 12-01 18:46–22:09 | 1e34ffe |
| `agent_d73b9dd3…` | Review T243-a claims anchor | ／ | GLM-5.3-Flash／max（120 次请求） | 12-01 19:34–21:31 |  |
| `agent_063abee3…` | Calendar signing evidence collection | <主工作区>／ | GLM-5.3-Flash／max（55 次请求） | 12-01 19:40–20:16 |  |
| `agent_dc7eaacf…` | T245 PaperSoak recovery path | <主工作区>／ | GLM-5.3-Flash／max（566 次请求） | 12-01 20:38–23:49 | 4031b84 f27da01 f1d02f1 |
| `agent_87cdf68c…` | Supervisor equivalence analysis | <主工作区>／ | GLM-5.3-Flash／max（69 次请求） | 12-01 20:38–20:46 |  |
| `agent_c5d379ca…` | Review T241 tool and signing mapping | ／ | GLM-5.3-Flash／max（71 次请求） | 12-01 21:18–22:09 |  |
| `agent_f531db6d…` | Review T245 launcher change (D118) | ／ | GLM-5.3-Flash／max（176 次请求） | 12-01 21:19–12-02 00:38 |  |
| `agent_06a2d148…` | T244 seven H cards | t244-h-cards／t244-h-cards | GLM-5.3-Flash／max（470 次请求） | 12-01 23:15–12-02 00:55 | 64f3137 |
| `agent_1e22afc2…` | Review T244 H cards | t244-h-cards／t244-h-cards | GLM-5.3-Flash／max（100 次请求） | 12-02 00:51–01:19 | 0d34335 |
| `agent_4c9b3398…` | T234 implementer round 10 | t234-impl／t234-impl | GLM-5.3-Flash／max（241 次请求） | 12-02 01:42–03:09 | 4692e51 81c8e23 52cf3f7 c60fc20 2e56628 cab4c04 |
| `agent_f5b3e8e7…` | U8 worktree verification (read-only) | <主工作区>／ | GLM-5.3-Flash／max（7 次请求） | 12-02 01:50–01:54 |  |
| `agent_5890fa9b…` | T234 review round 13 | t234-impl／t234-impl | GLM-5.3-Flash／max（246 次请求） | 12-02 03:11–03:53 | 68e920f 2e56628 4692e51 81c8e23 52cf3f7 |
| `agent_bb6bfbae…` | T247 B2 wiring implementer | t247-b2-wiring／ | GLM-5.3-Flash／max（206 次请求） | 12-02 03:54–07:03 | f26f2ad 8d79958 895f5d8 |
| `agent_27c7ac7a…` | T234 fixture cleanup narrow task | t234-impl／ | GLM-5.3-Flash／max（103 次请求） | 12-02 04:33–06:06 | a7a13ea |
| `agent_77c34801…` | T234 implementer round 11 | t234-impl／ | GLM-5.3-Flash／max（180 次请求） | 12-02 05:21–07:32 | a7a13ea 816ace2 aecba3f c484369 a4442a9 ef9e7ed |
| `agent_90f36f34…` | T247 independent review | t247-b2-wiring／t247-b2-wiring | GLM-5.3-Flash／max（82 次请求） | 12-02 05:30–06:27 | dc082e5 |
| `agent_b6e1369b…` | T234 review round 14 | t234-impl／t234-impl | GLM-5.3-Flash／max（143 次请求） | 12-02 07:33–08:45 | 01a1aa0 a7a13ea c484369 |
| `agent_8c046d99…` | T251 supervisor e2e test | ／ | GLM-5.3-Flash／max（66 次请求） | 12-02 08:01–08:42 | bda5d46 |
| `agent_1bbc5e6c…` | T234 round-12 implementer | <主工作区>／t234-impl | GLM-5.3-Flash／max（126 次请求） | 12-02 09:18–10:41 | d07938f 20b6153 5882cd9 e7834ea 6a2e710 |
| `agent_125a73e5…` | T252 A1 package assembly | <主工作区>／t252-a1-package | GLM-5.3-Flash／max（50 次请求） | 12-02 09:31–09:41 | a20e9c9 facf432 e93e203 efe55be 34928c6 0d34335 |
| `agent_6e0f2a64…` | T253 package errata | <主工作区>／t252-a1-package | GLM-5.3-Flash／max（32 次请求） | 12-02 10:13–10:22 | c383d45 e93e203 6670cec cee6d8f a35df04 f26f2ad |
| `agent_405e7519…` | T254 literature fact pages | <主工作区>／t254-b2-facts | GLM-5.3-Flash／max（40 次请求） | 12-02 10:13–10:32 | a9486c6 ccbe0eb |
| `agent_bcbc5f08…` | T255 power feasibility appendix | <主工作区>／t255-b2-power-feasibility | GLM-5.3-Flash／max（22 次请求） | 12-02 10:14–10:21 | a9486c6 1e060ee |
| `agent_19f31b4e…` | T258 prescreen template | <主工作区>／t258-prescreen-template | GLM-5.3-Flash／max（35 次请求） | 12-02 10:14–10:22 | a9486c6 7652c60 |
| `agent_befc3c22…` | T256 U15 import drill | <主工作区>／t256-u15-import-drill | GLM-5.3-Flash／max（58 次请求） | 12-02 10:35–10:45 | 3b6a61e 22a7004 |
| `agent_e482f49f…` | T257 cost assembly check | <主工作区>／t257-cost-assembly | GLM-5.3-Flash／max（110 次请求） | 12-02 10:35–11:32 | 3b6a61e 2df32fc |
| `agent_108ce22f…` | T234 review-2 round 15 | t234-impl／t234-impl | GLM-5.3-Flash／max（119 次请求） | 12-02 10:42–11:24 | e7834ea 20b6153 d07938f 5882cd9 |
| `agent_30f41f26…` | T234 round-13 implementer | <主工作区>／t234-impl | GLM-5.3-Flash／max（135 次请求） | 12-02 11:58–13:32 | 8460439 a9ba1db 016cba5 a946adf ff149d9 4ba3651 |
| `agent_67b89164…` | T264+T263-a citation errata | <主工作区>／t264-t263-citation-errata | GLM-5.3-Flash／max（209 次请求） | 12-02 12:16–13:19 | 2a79eaf b1f20d6 dfd0a98 c7bd085 3c3d8d2 3211042 |
| `agent_5b95c81c…` | T259+T260 cost gates | <主工作区>／t259-b2-cost-gates | GLM-5.3-Flash／max（338 次请求） | 12-02 12:17–14:38 | bf9291f |
| `agent_273c1ea2…` | T234 review② round 16 | t234-impl／t234-impl | GLM-5.3-Flash／max（73 次请求） | 12-02 13:34–14:28 | 016cba5 a946adf ff149d9 a9ba1db 8460439 6ec76ee |
| `agent_5c956088…` | T259+T260 independent review | <主工作区>／t259-b2-cost-gates-m | GLM-5.3-Flash／max（112 次请求） | 12-02 14:20–15:06 | 0beacf9 2a79eaf |
| `agent_7a437049…` | T234 round-14 implementer | <主工作区>／t234-impl | GLM-5.3-Flash／max（77 次请求） | 12-02 14:58–16:17 | 92b8843 6ec76ee 0bc1da5 66f63a8 53a6010 c2d4e87 |
| `agent_3900fd37…` | T259-b ops sheet G1/G4/G5 | <主工作区>／t259b-ops-sheet-g145 | GLM-5.3-Flash／max（39 次请求） | 12-02 15:31–15:54 | fee96e1 b742ef1 10945b1 b1f20d6 dfd0a98 |
| `agent_27d10c87…` | T261+T262 cost identity | <主工作区>／t261-b2-cost-identity | GLM-5.3-Flash／max（233 次请求） | 12-02 15:35–18:24 | d3408af |
| `agent_c8d78fca…` | T236-b synthetic generator | <主工作区>／t236b-generator | GLM-5.3-Flash／max（64 次请求） | 12-02 15:55–17:21 | b742ef1 6e8effb 78418e2 c9cbebf c919714 9f5c0fb |
| `agent_006ca759…` | T236-c sparse interfaces | <主工作区>／t236c-sparse | GLM-5.3-Flash／max（80 次请求） | 12-02 15:56–17:09 | 41b348e 48d9568 1a99830 425df0c dfd0a98 |
| `agent_1bcfd4e2…` | T237-5 seg1 v2 fingerprint | <主工作区>／t237-5-v2-fingerprint | GLM-5.3-Flash／max（144 次请求） | 12-02 15:57–18:09 | 90829ea 80a2403 45df477 09dcde4 |
| `agent_769e8796…` | T217 F401 local guard | <主工作区>／t217-f401-guard | GLM-5.3-Flash／max（51 次请求） | 12-02 15:58–16:55 | 649dd4b 86d1e62 b87919b |
| `agent_0e32c553…` | T237-6 acceptance draft | <主工作区>／t237-6-acceptance-draft | GLM-5.3-Flash／max（35 次请求） | 12-02 16:00–16:40 | 90829ea b742ef1 3926b16 |
| `agent_6b7e832c…` | T234 result-review inputs draft | <主工作区>／t234-result-review-inputs-draft | GLM-5.3-Flash／max（35 次请求） | 12-02 16:00–16:41 | b742ef1 13473d4 |
| `agent_4f48da7f…` | T234 power interpretation draft | <主工作区>／t234-power-interpretation-draft | GLM-5.3-Flash／max（24 次请求） | 12-02 16:01–16:42 | b742ef1 90829ea |
| `agent_caa63a35…` | T234 review② round 17 | t234-impl／t234-impl | GLM-5.3-Flash／max（126 次请求） | 12-02 16:19–17:52 | 92b8843 6ec76ee 66f63a8 0bc1da5 53a6010 |
| `agent_4da03fcd…` | T236-c independent spec review | t236c-sparse／t236c-sparse | GLM-5.3-Flash／max（114 次请求） | 12-02 17:16–21:55 | e831032 f4a1bab |
| `agent_f590c998…` | T236-b independent code review | t236b-generator／t236b-generator | GLM-5.3-Flash／max（47 次请求） | 12-02 17:24–17:54 | 704a0de e32cb4a |
| `agent_b5bc6198…` | T236-c N1/N2 red-first fix | t236c-sparse／t236c-sparse | GLM-5.3-Flash／max（61 次请求） | 12-02 17:31–17:54 | a2eb323 3c9909a 4bf2941 99e1780 dfd0a98 425df0c |
| `agent_bc752899…` | T237-5 seg1 independent review | t237-5-v2-fingerprint／t237-5-v2-fingerprint | GLM-5.3-Flash／max（36 次请求） | 12-02 18:00–18:26 | de96080 316c294 9a1ff58 |
| `agent_8a7d9be7…` | Map opportunity ID code surface | <主工作区>／ | GLM-5.3-Flash／max（40 次请求） | 12-02 18:08–18:19 |  |
| `agent_e801cfdc…` | T236-c D127 targeted supplement | ／t236c-sparse | GLM-5.3-Flash／max（136 次请求） | 12-02 18:12–21:40 | f4a1bab 49748a3 e738035 974c52c 77d06b9 c88c6d5 |
| `agent_72e6dd4b…` | T261+T262 independent review | ／t261-b2-cost-identity | GLM-5.3-Flash／max（144 次请求） | 12-02 18:14–21:56 | f815afb 8b77036 |
| `agent_ac467a20…` | T234 round 15 two blockers | ／t234-impl | GLM-5.3-Flash／max（133 次请求） | 12-02 18:18–21:40 | ec9ce81 8d5df93 5e21399 b1db2d1 974c52c |
| `agent_73a59505…` | T234 review anchor tool | <主工作区>／ | GLM-5.3-Flash／max（132 次请求） | 12-02 18:20–19:16 | 9008da3 2ffc002 84f5166 8c5a170 38e396f |
| `agent_412e0787…` | Map batch 2-4 code surface | d127-batch1／ | GLM-5.3-Flash／max（40 次请求） | 12-02 18:59–19:09 | 5824926 edfc4fd |
| `agent_3ab4448d…` | T234 anchor tool independent review | ／t234-review-anchor | GLM-5.3-Flash／max（68 次请求） | 12-02 19:18–21:40 | 266028f 38e396f |
| `agent_6504cec0…` | D127 batch-1 independent review | ／d127-batch1-opp-id | GLM-5.3-Flash／max（59 次请求） | 12-02 19:23–21:51 | 33ec92c 68d6b6e |
| `agent_9452b18e…` | T234 review 2 round 18 | t234-impl／t234-impl | GLM-5.3-Flash／max（123 次请求） | 12-02 21:43–23:08 | b1db2d1 8d5df93 de5df2c |
| `agent_5768b101…` | D127 batch-2 independent review | d127-batch2／d127-batch2-d61 | GLM-5.3-Flash／max（109 次请求） | 12-02 21:48–23:12 | 11d4ec0 f3c6152 a719555 0c7a398 |
| `agent_bb69c2ad…` | T237-5 seg2 D118 review | t237-5-seg2／t237-5-seg2 | GLM-5.3-Flash／max（106 次请求） | 12-02 23:14–12-03 00:20 | 0886610 7cbca83 b8094d8 |
| `agent_fde82310…` | D127 batch-3 independent review | d127-batch3／d127-batch3-cost | GLM-5.3-Flash／max（92 次请求） | 12-02 23:21–12-03 00:17 | 2aa7bba |
| `agent_13ea9a4a…` | T236-d adapter and judge implementation | t236-d／t236-d-adapter-judge | GLM-5.3-Flash／max（93 次请求） | 12-02 23:31–12-03 01:07 | 4a07c62 37d9647 97e5601 b6590d1 |
| `agent_18085ba4…` | T263-b D67 refresh on final code | t263-b／t263-b-d67 | GLM-5.3-Flash／max（64 次请求） | 12-02 23:34–12-03 00:22 | 4a07c62 b824a4c a151984 819cc2c a3c7bda 7652c60 |
| `agent_b5028160…` | T234 round-19 bind-13 fixes | t234-impl／t234-impl | GLM-5.3-Flash／max（411 次请求） | 12-02 23:54–12-03 02:14 | f771b33 9ef6f1a c093a7c 3c2b656 e121634 0f4c38d |
| `agent_bf835827…` | T234 anchor tool resource fix | t234-anchor-d／t234-anchor-d | GLM-5.3-Flash／max（95 次请求） | 12-02 23:54–12-03 01:13 | 93d9600 96c902c f1bc02a ddf0ac8 |
| `agent_ae5c012e…` | D127 batch-4 independent review | d127-batch4／d127-batch4-rows | GLM-5.3-Flash／max（118 次请求） | 12-03 00:19–02:10 | 3d5a7b6 |
| `agent_68e16462…` | T263-b independent review | t263-b／t263-b-d67 | GLM-5.3-Flash／max（41 次请求） | 12-03 00:23–00:38 | 4a07c62 98a2153 6b1a182 819cc2c 57b806c a227e8c |
| `agent_4cbd674c…` | D127 follow-ups independent review | d127-followups／d127-followups | GLM-5.3-Flash／max（80 次请求） | 12-03 00:43–01:30 | e0e92d2 |
| `agent_ce6cab50…` | T236-d independent D62 review | t236-d／t236-d-adapter-judge | GLM-5.3-Flash／max（51 次请求） | 12-03 01:27–01:44 |  |
| `agent_ebfd3167…` | T236-d independent D62 review | t236-d／t236-d-adapter-judge | GLM-5.4／max（34 次请求） | 12-03 01:57–02:30 |  |
| `agent_965230ac…` | T234 anchor (d) targeted review | t234-anchor-d／t234-anchor-d | GLM-5.4／max（55 次请求） | 12-03 01:57–02:32 |  |
| `agent_1d89d666…` | D127 batch-4 GLM-5.4 re-review | d127-batch4／d127-batch4-rows | GLM-5.4／max（44 次请求） | 12-03 02:00–02:32 |  |
| `agent_108fc73b…` | D127 follow-ups GLM-5.4 re-review | d127-followups／d127-followups | GLM-5.4／max（43 次请求） | 12-03 02:00–02:32 |  |
| `agent_3560b673…` | T245 supplementary review (live path) | d129-rev-t245／d129-rev-t245 | GLM-5.4／max（16 次请求） | 12-03 02:25–02:32 |  |
| `agent_61caff1f…` | D127 batches 1-3 supplementary review | d129-rev-d127b123／d129-rev-d127b123 | GLM-5.4／max（12 次请求） | 12-03 02:27–02:33 |  |

## 七、规则生效后的核实

- `glm-max` 定义：ZCode 用户级子代理定义 `<用户目录>\.zcode\agents\glm-max.md`，头部 `model` 指向 GLM-5.4、`thoughtLevel: max`。
- 核实方法：读子代理档案（`profileSnapshot.modelSelection`）与模型请求存档（每条请求的 `model` 与 `output_config.effort`）。
- 首批（12-03 01:57 UTC 起）：T236-d 独审 `agent_ebfd3167…` 与锚工具 (d) 定点独审 `agent_965230ac…`——档案 `GLM-5.4`、`reasoningLevel: max`；请求存档 `GLM-5.4`、`effort: max`。此后派出的复审与补审同法核对（见明细里模型列为 GLM-5.4／max 的各行）。

---

编制：主会话（GLM-5.4／max），2026-12-03；数据快照取自编制时刻的会话库。本文件只增不改；后续子代理在日志与各评审记录头部留痕。
