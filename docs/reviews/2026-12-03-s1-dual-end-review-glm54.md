# S1（机会串分类双端同步收紧）独立评审（D62）——分支 `s1-dual-end`，被审提交 `69193ba`（父 `596bd48`）

- **评审人**：D62 独立评审（只读代码 + 在 `%TEMP%` 自建目录里的 `git archive` 副本上独立复测、变异与探针；本记录是本评审唯一写入）。
- **评审模型与思考等级**：GLM-5.4（运行环境标识 `account:bigmodel-individual-coding-plan/GLM-5.4`）；思考等级 max（运行环境声明；会话内无法独立读取档位设置，此处仅如实转述）。
- **时间**：2026-12-03，评审全程 05:03–06:26 UTC（系统时钟 `date -u` 取得；各读数的 UTC 时刻见第九、十节）。
- **基线与被审提交**：被审 `69193ba`（分支 `s1-dual-end`，自 `596bd48` 开出的单提交，8 文件 +472／−28，提交身份 `zcode-main`）；父 = `596bd48`。评审工作树 `<工作树>`（分支 `s1-rev`，自 `69193ba` 开出）：开始时 `git rev-parse --short HEAD` = `69193ba`、`git status --porcelain` 空；四组测试跑毕后再核一次仍空。
- **未参与该实现**：是。实现由主会话完成；本评审只读 `69193ba` 与 `596bd48` 的代码、文档与测试，未改任何既有文件。
- **脱敏会话标识**：子代理 `agent_996237bf-846b-41a2-a517-2d9054505637`（随机标识，不含本机信息）。
- **合入提示**：评审时 `main` 顶已前进到 `05e105a`（`596bd48` 之后一个纯文档提交，只改 `docs/research/t236-c-interfaces.md` 第 63 行一行；被审提交在同一文件第 122 行加一行）。`git merge-tree --write-tree 05e105a 69193ba` 退出码 0、无冲突行——两处改动相隔 59 行，可干净合并。

## 结论

**通过，无阻断：Spec 八项全部相符，Quality 通过；绑定提交 `69193ba`。** 两端对共用预期表 63 条在修后零不符、在 597 条对拍（63 共用向量 + 134 条评审探针 + 400 条固定种子随机串）上行为完全一致；基线 29 条不符、父红 46 败／82 过、四组测试 953 过 3 跳均独立复现且与自报逐条一致。非阻断八项，其中第 1 项（不可见格式字符前缀的 `opp:` 串两端落 legacy，读入口实证可连完整键造成 `LegacyOpportunity` 并建桥）请主会话与 codex 裁定是否并入本提交。

| 栏 | 结论 |
| --- | --- |
| **Spec**（逐条对裁决 Q5 ①） | **相符**（8／8）：共用同一预期表、规范新串接受、五类仿冒均拒且分类处与桥上都拒、真实旧模板与合法非 ASCII 旧串原值保留、桥与联结函数零改动、每个被改动的行为都对应实测不符向量且无夹带、生产端提交身份与自述一致、单列小提交。见第一节。 |
| **Quality** | **通过**：父红复核一致（46／82／89 deselect）；变异 37 个（评审新加 30 个：预期表杀 22、仅探针杀 1、存活 7——存活者均为可论证的等价变异；独立复现主会话 12 个逐条一致）；对抗探针 134 条两端一致；代码质量无缺陷（F401 以 AST 自核，因本机未装 ruff）；文档数字全部实算一致；入库卫生通过。非阻断八项见第八节。 |

**阻断清单：无。**

## 一、Spec 对照表（逐条对裁决 Q5 ①）

| 项 | 结论 | 证据位置 |
| --- | --- | --- |
| 共用同一预期表 | **相符** | 两端测试都经 `from tests.opp_id_vectors import check_vectors, load_vectors, outcome` 取同一份 `tests/fixtures/opp_id_classify_vectors.json`（`tests/test_prob_opportunity_id.py:16`、`tests/test_t236_sparse.py:27`），无各自的副本。装载器 `TABLE` 取自 `tests/fixtures/`（`tests/opp_id_vectors.py:13`）。独立核对：以生产端 `opportunity_id_v1(VEC1)` 与研究端 `opportunity_id_v1(BASE_FIELDS)` 分别调 `load_vectors`，63 条解析后的输入串逐条相同；与评审自写的占位符解析逐条相同；两端 `check_vectors` 均返回 `[]`；负对照（恒返回 legacy 的分类函数）报 55 条不符（54 条 reject 预期 + 1 条 v1 预期），装载器能报不符。规范向量另以独立 SHA-256 复算 = `118fb15c…`，两端一致。 |
| 规范新串接受 | **相符** | `canonical-v1`：两端 `("v1", 哈希段)`，哈希段原样（`check_vectors` 对 v1 只核 kind；逐条用例另核 `kept` 等于规范哈希段，`tests/test_prob_opportunity_id.py:200`）。评审探针 `v1-all-zero`、`v1-all-f` 两端 v1。 |
| 仿冒新命名空间均拒、禁止降级 | **相符** | 裁决明列五类在表里都有向量且两端都拒：前导空白（`imit-leading-space`／`-tab`／`-nbsp`／`-space-upper-digest`／`-space-bad-digest`）、全角冒号（`imit-fullwidth-colon-after-opp`／`-mid`／`-both`／`-leading-space`）、坏摘要（`bad-digest-empty`／`-63`／`-65`／`-nonhex`、尾随换行／空格／制表）、大小写（`bad-digest-uppercase`、`case-prefix-upper`／`-mixed`、`case-namespace-upper`）、未知 `tk` 版本（`unknown-tk-version-v1-shape`／`-v0-shape`／`-legacy-shape`／`-legacy-shape-mixed-case`）。分类处：两端一致拒（第二节修后读数）。桥上：逐条用例对每条 reject 向量另核 `bridge_legacy_to_v1([(value, 键)])` 抛错（`tests/test_prob_opportunity_id.py:203-206`、`tests/test_t236_sparse.py:1012-1015`）；桥先调 `classify_opportunity_id`（`src/mt5quant/prob/opportunity_id.py:236`、`scripts/research/t236/sparse.py:784`），命名空间内的串不可能落到 legacy。评审实测读入口 `opportunity_from_report`：前导空格的 v1 串连完整键被拒（`ModelSchemaError`）。 |
| 真实旧模板与合法非 ASCII 旧串保留原值 | **相符** | `("legacy", 原串)` 逐字符保留：`real-legacy-template`、`-6digit-fraction`、`-nonascii-card`、`legacy-readable-non-opp`、`-nonascii`、`-with-colons`、`legacy-near-prefix-word`、`legacy-padded-non-opp` 八条两端均原值。评审按真实写端形状自生成一批旧串（动作 A1–A4、时点带／不带 6 位亚秒、卡版本含非 ASCII）两端均接受为 legacy 原值：动作 `A2`／`A3`／`A4`；时点 `…T13:00:00.500000Z`、`…T13:00:00.100000Z`、`…T23:59:59.999999Z`、`0001-01-01T00:00:00Z`、`0001-01-01T00:00:00.000001Z`、`0999-12-31T23:59:59Z`、`0100-01-01T00:00:00Z`、`9999-12-31T23:59:59Z`、`2024-02-29T13:00:00Z`；卡版本 `卡-P002`、`tk`（不以 `tk-` 开头）、`x-tk-v1`、`P001：`（全角冒号，非 ASCII 卡版本）、`Ｐ００１-ｖ１`、含组合字符、含 emoji、含 NUL。 |
| 跨版桥接仍需完整 15 字段 | **相符** | `git show 69193ba` 的 diff 里生产端 `bridge_legacy_to_v1`、`join_by_full_key`、`legacy_ids_for`、`full_key_tuple`、`canonical_trade_key`、`opportunity_id_v1`、`verify_opportunity_id` 零改动（hunk 只落在模块 docstring、import、常量、两个新函数、`classify_opportunity_id` 与 `parse_legacy_opp` 一行）；研究端 hunk 只落在 import、`LEGACY_OPP_ID_RE` 与注释、新 `_in_opp_namespace`、`classify_opportunity_id`。既有用例 `test_bridge_and_join_require_the_complete_key`、`test_cross_version_join_requires_complete_key` 等在 S1 组内绿。 |
| 只修实测有差异的一端或两端 | **相符** | 基线独立复测 29 条不符（第二节），与自报逐条一致。被改动的每个行为都对应实测不符向量：生产端正则动作段收紧 ↔ `legacy-action-lowercase`／`-a5`／`-catalog-name`；亚秒收紧 ↔ `legacy-fraction-1-digit`／`-5-digit`（与时点往返核对重叠，见争议 3）；卡版本不进 `tk-` ↔ `unknown-tk-version-legacy-shape`／`-mixed-case`；时点往返 ↔ `legacy-invalid-month`／`-hour`／`-day`；命名空间判定 ↔ 15 条两端都不符的前缀变体。研究端卡版本段 ↔ `legacy-space-in-card-version`；命名空间判定 ↔ 同 15 条；空串／纯空白 ↔ `blank-empty`／`-spaces`／`-newline`。无放宽方向的改动；基线上相符的 34 条修后仍相符。 |
| 生产端由主会话写 | **相符** | 提交作者 `zcode-main <zcode-main@local>`，`git shortlog -sn 596bd48..69193ba` = 1 个提交、同一身份；实现说明自述「主会话（ZCode 主会话，模型 GLM-5.4、思考等级 max）」，一致。 |
| 单列小提交 | **相符** | `git log --oneline 596bd48..s1-dual-end` 恰为 `69193ba` 一条；`git show --stat` 恰为任务书所列 8 个文件 +472／−28；`git archive` 两版逐文件比对差异文件恰为这 8 个。 |

## 二、基线独立复测

测量脚本为评审自写（标准库；自写占位符解析；生产端经 `src` 路径导入、研究端按文件路径装载），在 `git archive 596bd48` 的副本上跑被审提交的预期表。UTC 05:09:58。

| 读数 | 评审实测 | 自报 | 一致 |
| --- | ---: | ---: | --- |
| 向量数 | 63 | 63 | 是 |
| source 计数 | codex 44／real-writer 8／derived 11 | 44／8／11 | 是 |
| 预期分布 | v1 1／legacy 8／reject 54 | （表） | — |
| 与预期不符 | **29** | 29 | 是 |
| 其中两端都不符 | 15 | 15 | 是 |
| 生产端独不符 | 10 | 10 | 是 |
| 研究端独不符 | 4 | 4 | 是 |
| 基线上两端结果相同（按行为归一：都拒即一致，不比异常类名） | 49／63 | （未报） | — |

逐向量读数（生产端／研究端）与实现说明 §2 的表逐条一致，不符向量清单：

- 两端都不符 15 条：`imit-leading-space`、`imit-leading-tab`、`imit-leading-nbsp`、`imit-leading-space-upper-digest`、`imit-leading-space-bad-digest`、`imit-fullwidth-colon-after-opp`、`imit-fullwidth-colon-both`、`imit-fullwidth-colon-leading-space`、`legacy-leading-space-template`、`legacy-leading-space-opaque`、`legacy-leading-space-fullwidth`、`fullwidth-prefix-old-template`、`fullwidth-letters-fullwidth-colon`、`fullwidth-letters-ascii-colon`、`fullwidth-letters-lower-leading-space`（两端都判 legacy）。
- 生产端独不符 10 条：`unknown-tk-version-legacy-shape`、`-mixed-case`、`legacy-action-lowercase`、`-a5`、`-catalog-name`、`legacy-fraction-1-digit`、`-5-digit`、`legacy-invalid-month`、`-hour`、`-day`（生产端 legacy，研究端 reject）。
- 研究端独不符 4 条：`legacy-space-in-card-version`、`blank-empty`、`blank-spaces`、`blank-newline`（研究端 legacy，生产端 reject）。

被审提交副本上的同一测量（UTC 05:10:06）：**不符 0 条**，两端结果相同 63／63（按行为归一，见第六节）。

## 三、父红复核

副本 = `git archive 596bd48`，只覆盖 `69193ba` 的四个测试侧文件（两份测试、`tests/opp_id_vectors.py`、预期表；与纯 `596bd48` 副本逐文件比对差异恰为这四个，换行归一后与被审提交逐字节相同；代码为父版——`_in_opp_namespace`、`_match_real_legacy`、`import unicodedata` 在两端代码里零命中）。命令：互斥包装 + `tests/test_prob_opportunity_id.py tests/test_t236_sparse.py -k shared -p no:cacheprovider`。

| 读数 | 评审实测 |
| --- | --- |
| 结果 | **46 failed, 82 passed, 89 deselected in 1.50s**（自报 46 败／82 过，一致；89 条 deselect 是 `-k shared` 未选中的既有用例） |
| 生产端 | 整表红 1 + 向量红 25（`imit-leading-space`、`-tab`、`-nbsp`、`-space-upper-digest`、`-space-bad-digest`、`imit-fullwidth-colon-after-opp`、`-both`、`-leading-space`、`unknown-tk-version-legacy-shape`、`-mixed-case`、`legacy-action-lowercase`、`-a5`、`-catalog-name`、`legacy-fraction-1-digit`、`-5-digit`、`legacy-invalid-month`、`-hour`、`-day`、`legacy-leading-space-template`、`-opaque`、`-fullwidth`、`fullwidth-prefix-old-template`、`fullwidth-letters-fullwidth-colon`、`-ascii-colon`、`-lower-leading-space`） |
| 研究端 | 整表红 1 + 向量红 19（`imit-leading-space`、`-tab`、`-nbsp`、`-space-upper-digest`、`-space-bad-digest`、`imit-fullwidth-colon-after-opp`、`-both`、`-leading-space`、`legacy-leading-space-template`、`-opaque`、`-fullwidth`、`fullwidth-prefix-old-template`、`fullwidth-letters-fullwidth-colon`、`-ascii-colon`、`-lower-leading-space`、`legacy-space-in-card-version`、`blank-empty`、`-spaces`、`-newline`） |
| 首败用例 | `tests/test_prob_opportunity_id.py::test_shared_expectation_table_holds_for_production_end`；首条不符向量 `imit-leading-space：预期拒绝，生产端 得 legacy ' opp:tk-v1:118fb15c…'` |
| 红因 | 逐条用例全部是 `assert 'legacy' == 'reject'`（`test_prob_opportunity_id.py:203`、`test_t236_sparse.py:1012`）；无一条因异常类型或其它原因红 |

新增用例对父版有判别力：25 + 19 条向量红与第二节的实测不符向量（生产端 15 + 10、研究端 15 + 4）逐一对应。

## 四、变异表

判定口径（评审自写测量，不用 pytest）：对变异副本跑共用预期表 63 条——有逃逸向量 = **杀（表）**；预期表零逃逸但 134 条评审探针的结果与被审提交不同 = **仅探针杀**（预期表缺口）；两者皆无 = **存活**。未变异对照：两端零逃逸、零探针差异。每个变异的原文片段在 LF 归一后的源文件里断言恰好出现一次。UTC 05:54:56–05:56:05（主表）、06:09:42（组合与原型）。

### 4.1 评审新加 30 个（主会话 P1–P7、R1–R5 之外）

| 变异 | 端 | 改动 | 预期表逃逸 | 结果 | 逃逸向量／探针 |
| --- | --- | --- | ---: | --- | --- |
| GP1 | 生产 | 命名空间判定只看前 3 个字符（`head == "opp"`） | 1 | 杀 | `legacy-near-prefix-word` |
| GP2 | 生产 | `lstrip` 换成 `strip` | 0 | **存活（等价）** | 尾随空白只可能出现在长度 ≤ 4 的串末，而这样的串前 4 字符要等于 `opp:` 就不能含空白——`strip` 与 `lstrip` 对判定等价；134 条探针亦零差异 |
| GP3 | 生产 | NFKC 换成 NFC | 8 | 杀 | `imit-fullwidth-colon-after-opp`、`-both`、`-leading-space`、`legacy-leading-space-fullwidth`、`fullwidth-prefix-old-template`、`fullwidth-letters-fullwidth-colon`、`-ascii-colon`、`-lower-leading-space` |
| GP4 | 生产 | 卡版本段放宽回 `[^:\n]+` | 1 | 杀 | `legacy-space-in-card-version` |
| GP5 | 生产 | `tk-` 核对改成大小写敏感 | 1 | 杀 | `unknown-tk-version-legacy-shape-mixed-case` |
| GP6 | 生产 | 时点往返核对改为只查不抛异常（不比较是否同串） | 0 | **仅探针杀** | 探针 `tpl-tp-zero-frac`（`…T13:00:00.000000Z`：reject → legacy）。预期表缺口，见非阻断第 2 项 |
| GP7 | 生产 | `parse_legacy_opp` 绕过 `_match_real_legacy`，改回裸正则 | 0 | **存活（等价）** | `parse_legacy_opp` 先调 `classify_opportunity_id`，命名空间内的 legacy 串已过 `_match_real_legacy`；非命名空间的串裸正则必不匹配 |
| GP8 | 生产 | 命名空间判定不做小写折叠 | 5 | 杀 | `case-prefix-upper`、`-mixed`、`legacy-prefix-upper`、`fullwidth-letters-fullwidth-colon`、`fullwidth-letters-ascii-colon` |
| GP9 | 生产 | 动作段 `A[1-4]` 放宽为 `A[0-9]` | 1 | 杀 | `legacy-action-a5` |
| GP10 | 生产 | 命名空间判定取前 5 个字符（判定恒假） | 41 | 杀 | 全部命名空间内的 reject 向量 |
| GP11 | 生产 | v1 哈希段 `fullmatch` 改为 `match` | 5 | 杀 | `bad-digest-65`、`bad-digest-trailing-newline`／`-space`／`-tab`、`v1-plus-extra-field` |
| GP12 | 生产 | 分类处去掉空串／纯空白拒绝 | 3 | 杀 | `blank-empty`、`-spaces`、`-newline` |
| GP13 | 生产 | 命名空间判定先对整串 NFKC 再取前 4 字符 | 0 | **存活（等价）** | NFKC 逐字符作用且不删除字符，先切后折与先折后切在 134 条探针上无差异 |
| GP14 | 生产 | 时点往返核对改为只看正则（删整个 `try` 块） | 3 | 杀 | `legacy-invalid-month`、`-hour`、`-day` |
| GP15 | 生产 | `tk-` 命名空间核对改为精确等于 `tk-v1` | 1 | 杀 | `unknown-tk-version-legacy-shape` |
| GP16 | 生产 | 亚秒放宽回 1–6 位（往返核对仍在；即主会话 P4） | 0 | **存活（等价）** | 往返核对已拒 1–5 位亚秒 |
| GR1 | 研究 | 命名空间判定只看前 3 个字符 | 1 | 杀 | `legacy-near-prefix-word` |
| GR2 | 研究 | `lstrip` 换成 `strip` | 0 | **存活（等价）** | 同 GP2 |
| GR3 | 研究 | NFKC 换成 NFC | 8 | 杀 | 同 GP3 的 8 条 |
| GR4 | 研究 | 卡版本段放宽为 `[^:]+`（可含换行） | 1 | 杀 | `legacy-space-in-card-version`（探针另检出卡版本含换行／制表／NBSP 等 7 条） |
| GR5 | 研究 | `tk-` 核对改成大小写敏感 | 1 | 杀 | `unknown-tk-version-legacy-shape-mixed-case` |
| GR6 | 研究 | 时点往返核对改为只看正则（删整个 `try` 块） | 3 | 杀 | `legacy-invalid-month`、`-hour`、`-day` |
| GR7 | 研究 | 删掉桥上的空白闸（只留分类处的拒绝） | 0 | **存活（等价）** | 分类处已拒空串／纯空白，桥上闸不可达——争议 4 的实证 |
| GR8 | 研究 | 分类处绕过 `parse_legacy_opportunity_id`，改用裸正则 | 5 | 杀 | `unknown-tk-version-legacy-shape`、`-mixed-case`、`legacy-invalid-month`、`-hour`、`-day` |
| GR9 | 研究 | 命名空间判定不做小写折叠 | 5 | 杀 | 同 GP8 的 5 条 |
| GR10 | 研究 | 动作段 `A[1-4]` 放宽为 `A[0-9]` | 1 | 杀 | `legacy-action-a5` |
| GR11 | 研究 | v1 哈希段 `fullmatch` 改为 `match` | 1 | 杀 | `bad-digest-trailing-newline`（研究端 `_HEX64_RE` 自带行首行尾锚，只有尾换行能逃） |
| GR12 | 研究 | 命名空间判定取前 5 个字符（判定恒假） | 41 | 杀 | 同 GP10 |
| GR13 | 研究 | `tk-` 命名空间核对改为精确等于 `tk-v1` | 1 | 杀 | `unknown-tk-version-legacy-shape` |
| GR14 | 研究 | 亚秒放宽回 1–6 位（往返核对仍在） | 0 | **存活（等价）** | 同 GP16 |

合计：新加 30 个，杀（表）22、仅探针杀 1（GP6）、存活 7（GP2、GP7、GP13、GP16、GR2、GR7、GR14）。存活的 7 个都可论证为等价变异（理由见各行），其中 GP16／GR14 与主会话对 P4 的论断一致。

### 4.2 独立复现主会话 12 个（P1–P7、R1–R5）

| 变异 | 评审：预期表逃逸数／结果 | 自报 | 一致 |
| --- | --- | --- | --- |
| P1 不去前导空白 | 10／杀 | 10／杀 | 是 |
| P2 不做 NFKC | 8／杀 | 8／杀 | 是 |
| P3 动作放宽回任意无冒号无空白串 | 3／杀 | 3／杀 | 是 |
| P4 亚秒放宽回 1–6 位（= GP16） | 0／存活 | 0／存活 | 是 |
| P5 去掉 `tk-` 核对 | 2／杀 | 2／杀 | 是 |
| P6 去掉时点往返核对 | 3／杀 | 3／杀 | 是 |
| P7 旧模板在去前导空白后的串上匹配 | 1／杀 | 1／杀 | 是 |
| R1 不去前导空白 | 10／杀 | 10／杀 | 是 |
| R2 不做 NFKC | 8／杀 | 8／杀 | 是 |
| R3 卡版本放宽回可含空白 | 1／杀 | 1／杀 | 是 |
| R4 去掉空串／纯空白拒绝 | 3／杀 | 3／杀 | 是 |
| R5 旧模板在去前导空白后的串上匹配 | 1／杀 | 1／杀 | 是 |

逃逸向量 id 与实现说明 §6 逐条相同。

### 4.3 组合变异

| 变异 | 预期表逃逸 | 说明 |
| --- | ---: | --- |
| GP16 + GP14（亚秒放宽 + 删时点往返核对，生产端） | 5 | `legacy-fraction-1-digit`、`legacy-fraction-5-digit`（自报的两条）、`legacy-invalid-month`、`-hour`、`-day`（删往返核对本身的 3 条） |
| GR14 + GR6（同上，研究端） | 5 | 同上 5 条 |

自报「P4 与 P6 同时去掉时 `legacy-fraction-1-digit`、`legacy-fraction-5-digit` 两条逃逸」成立。

### 4.4 修复原型（只在评审副本里试，供主会话参考；不是本评审对被审提交的改动）

在两端 `_in_opp_namespace` 的去前导步骤里，除空白外一并剥离六个 Cf 格式字符（U+FEFF、U+200B、U+200C、U+200D、U+2060、U+00AD）：预期表零逃逸；134 条探针里恰有 10 条由 legacy 翻为 reject（`lead-bom`、`lead-zwsp`、`lead-zwnj`、`lead-word-joiner`、`lead-soft-hyphen`、`lead-200b-then-space`、`lead-space-bom`、`lead-bom-legacy-template`、`lead-bom-fullwidth`、`imit-whatever-bom`），其余 124 条不变，两端一致。即该修法只翻转非阻断第 1 项所指的串，不触动任何共用向量与其它探针。

## 五、对抗探针表

134 条（任务书 B3 ①–⑧ + 评审自加），在被审提交副本上两端对拍，**两端行为一致 134／134**（按行为归一；拒绝时不比异常类名）。UTC 05:51:01。下表按类汇总，`legacy` 均为原值保留。

| 类 | 探针 | 生产端 | 研究端 | 评审意见 |
| --- | --- | --- | --- | --- |
| ① 前导字符 + 规范 v1 | `\u3000`、`\u2028`、`\x85`、`\x0b`、`\x1c`、`\u1680`、`\u202f`、`\u205f`（都是 `str.strip()` 的空白） | reject | reject | 合理：与空格／制表／NBSP 同类，命名空间内原串不匹配即拒 |
| ① | `_`（非空白可见字符） | legacy | legacy | 契约内：不属于 `opp:` 命名空间的非空白串按现行处置保留原值（同 `legacy-near-prefix-word`） |
| ① | **`\ufeff` BOM** | **legacy** | **legacy** | **不合理，应拒**——见非阻断第 1 项 |
| 评审自加 | `\u200b` 零宽空格、`\u200c` 零宽不连字、`\u2060` 词连接符、`\u00ad` 软连字符 | legacy | legacy | 同上：不可见格式字符（Unicode 类别 Cf），与 BOM 同类，应拒 |
| 评审自加 | 空格 + `\u200b` + v1；空格 + BOM + v1；BOM + 真实旧模板形；BOM + 全角冒号 v1 形 | legacy | legacy | 同上（`lstrip` 只去空白，零宽字符留在前面使前 4 字符不等于 `opp:`） |
| 评审自加 | `\x01` SOH（非空白控制字符） | legacy | legacy | 可见性存疑但属 Cc 类非空白；与下划线同类，契约内 |
| ② 无哈希段短串 | `opp`、`op`、`ＯＰＰ`、`oppx`、`opp-tk-v1`、`opp :` | legacy | legacy | 合理：不以 `opp:` 开头（前 4 字符 NFKC＋小写后不等于 `opp:`），与 `legacy-near-prefix-word` 一致 |
| ② | `opp:`、`opp：`、`ＯＰＰ：`、`opp: `、`opp:\n` | reject | reject | 合理：属命名空间但不合任何已知格式 |
| ③ 哈希段含全角 | `ａｂ`×32、首位 `ａ`、末位 `ｆ`、全角 `０`×64、阿拉伯-印度 `٠`×64、dotless `ı`、开尔文符号 | reject | reject | 合理：`_HEX64_RE` 用字面量 `[0-9a-f]`，不受 NFKC 或 `\d` 的 Unicode 语义影响 |
| ④ 无尾冒号 | `opp:tk-v1`、`opp:TK-V1` | reject | reject | 合理 |
| ⑤ NFKC 改变长度的前 4 字符 | `oﬀ:`、`o\u0301pp:` | legacy | legacy | 合理：折叠后前缀不是 `opp:`，不属命名空间 |
| ⑤ | 数学粗体 `𝐨𝐩𝐩:`（＋全角冒号）、带圈 `ⓞpp:`、方块 `🄾🄿🄿:`、上标 `ᵒᵖᵖ:` | reject | reject | 合理：NFKC 折成 `opp:`，进严格分支后在原串上不匹配即拒（上标 U+1D52／U+1D56 实测被 NFKC 折为 `o`／`p`） |
| 评审自加 | 小型大写 `ᴏᴘᴘ:`、西里尔 `оpp:`、带括号 `⒪ⓟⓟ:` | legacy | legacy | 契约内：NFKC 不折叠的同形字属 homoglyph，不是机器可判定的命名空间变体（`xopp:` 同样是 legacy）；不在本裁决范围 |
| ⑥ 真实旧模板边界 | 卡版本 `tk`、`x-tk-v1` | legacy | legacy | 合理：不以 `tk-` 开头 |
| ⑥ | 卡版本 `TK-V1`、`Tk-v1`、`tk-` | reject | reject | 合理：`tk-` 命名空间（大小写不敏感） |
| ⑥ | 四段串 `opp:a:b:…:A1`、卡版本含冒号 | reject | reject | 合理 |
| ⑥ | 时点 `0001-01-01T00:00:00Z`（及带亚秒）、`0999-…`、`0100-…`、`9999-…` | legacy | legacy | 合理：本机 Python 3.12.10 的 `strftime("%Y")` 对 < 1000 年零填充，往返一致 |
| ⑥ | 闰秒 `…T23:59:60Z`、`24:00:00`、非闰年 `2026-02-29` | reject | reject | 合理：`datetime.fromisoformat` 拒 |
| ⑥ | `…T23:59:59.999999Z`、`…T13:00:00.100000Z` | legacy | legacy | 合理：恰 6 位非零亚秒是真实写端形状 |
| 评审自加 | `…T13:00:00.000000Z`（零微秒却带小数节） | reject | reject | 合理：真实写端零微秒不写小数节，规范化往返不一致即拒；但预期表没有这条向量（GP6 仅探针杀） |
| 评审自加 | 时点全角数字、阿拉伯-印度数字（`re` 的 `\d` 匹配 Nd 类） | reject | reject | 合理：正则放行、时点往返核对拦下；预期表没有这类向量，去掉往返核对的变异 GR6／GP14 仍被三条非法月日时向量杀 |
| 评审自加 | 全角 `Ｚ`、小写 `t`／`z`、带偏移 `+00:00`、7 位亚秒、小数节含空格 | reject | reject | 合理 |
| ⑥／评审自加 | 动作 `A2`／`A3`／`A4` | legacy | legacy | 合理 |
| ⑥ | 动作 `A0`、`A9`、全角 `Ａ１`、`A١`、尾随空格 | reject | reject | 合理 |
| 评审自加 | 卡版本含换行、制表、NBSP、首空格、尾空格 | reject | reject | 合理：三个分量都不含空白 |
| 评审自加 | 卡版本含全角冒号 `Ｐ００１：`、非 ASCII、全角形、组合字符、emoji、NUL | legacy | legacy | 合理：合法非 ASCII 旧串原值保留 |
| ⑦ 卡版本含空格 | `opp:P001 v1:…:A1`、含全角空格 | reject | reject | **应拒，成立**（见第七节） |
| ⑧ 空串／纯空白 | `""`、空格、换行、混合空白、NBSP | reject | reject | 合理（见第七节争议 1） |
| 评审自加 | 只有 BOM、只有零宽空格 | legacy | legacy | 契约内（非空白、非命名空间）；与第 1 项同源，但串里没有 `opp:`，危害面更小 |
| 非 opp 旧串 | `  legacy-x  `、`\u3000legacy-x`、`\ufefflegacy-x`、`S1:A3:2026-12-01T13Z`、`oppx:tk-v1:…`、`opp\n:tk-v1:…`、`xopp:tk-v1:…` | legacy | legacy | 契约内：非空白的带空白旧串原值保留（现行处置不变） |
| v1 细节 | 尾 CR／CRLF、哈希中间换行、`opp:tk-v1::`、前导空格、尾冒号、`:A1`、`tk-v01`、`tk-v1x`、`tk-V1` | reject | reject | 合理 |
| v1 细节 | 全 `0`、全 `f` 哈希 | v1 | v1 | 合理 |
| 仿冒旧模板形 | 大写、制表、NBSP、全角、小写全角、数学粗体前缀 + 旧模板 | reject | reject | 合理：命名空间内原串不匹配 |
| 仿冒旧模板形 | `opp::P001:…`、`opp:whatever`、` opp:whatever` | reject | reject | 合理 |
| 仿冒旧模板形 | BOM + `opp:whatever` | legacy | legacy | 同第 1 项 |

## 六、两端一致性对拍

| 组 | 条数 | 被审提交两端一致 | 基线 `596bd48` 两端一致 |
| --- | ---: | ---: | ---: |
| 共用预期表 | 63 | 63 | 49 |
| 评审探针 | 134 | 134 | 110 |
| 固定种子随机串（字符池含 `opp:`／全角／大小写变体、`tk-v1:`／`tk-v2:`、规范哈希及其大小写／截短／加长、旧模板分量、各类空白与格式字符、冒号等，长度 1–6 段随机拼接） | 400 | 400 | 383 |
| **合计** | **597** | **597（差异 0）** | 542（差异 55） |

归一规则：两端都拒即视为一致（生产端抛 `OpportunityIdError`、研究端抛裸 `ValueError`，前者是后者的子类——这是 D127 第一批以来的既有差异，非本提交引入，不按类名比较）；v1／legacy 比较 kind 与保留值。非字符串输入两端都抛 `TypeError`。UTC 05:52:49（被审）、05:53:02（基线）。

## 七、争议裁定表

| # | 自报争议 | 裁定 | 理由 |
| --- | --- | --- | --- |
| 1 | derived 类 11 条向量的预期由主会话定，不在裁决明列之内 | **非阻断；四类预期全部成立**，其中「空串改拒」属契约变更，建议 codex 在蓝图条文里补一句 | (a) 带前导空白的 `opp:` 串（含真实模板形，3 条）拒：真实写端的 f-string 以精确 `opp:` 开头，带前导空白的串不是任何真实产出；裁决「禁止降级成 legacy」的理由（看起来像已知记录、键却不同）对旧模板形同样成立。(b) 全角冒号作用于旧模板形（1 条）拒：同 (a)。(c) 全角字母前缀（3 条）拒：见第 2 项。(d) 旧模板卡版本不含空白（1 条）拒：**应拒**——生产端自 D127 第一批起就是 `[^:\s]+`，且既有测试 `test_legacy_template_rebuild_check` 已钉死 `legacy_opp_template(card_version="P 1")` 即拒；两端不一致须择一，拒是与生产端既有契约自洽的一边。评审实测 `verify_legacy_opp` 对键的卡版本含空格也拒——若分类处接受，只会把拒绝点后移到 `LegacyOpportunity` 构造，不产生可用的 legacy 记录。代价：若历史上有含空白卡版本的旧记录将读不回，但那种记录在基线生产端本来就读不回，本提交没有回退任何既有的生产端可读性。仓内限定目录（`src/`、`scripts/`、`config/`、`demo-configs/`、`mql5/`）扫描未见含空白／冒号／`tk-` 前缀的卡版本字面值。(e) 空串／纯空白在分类处拒（3 条）：**应拒**——空串不是任何真实旧串；桥上早已拒；`LegacyOpportunity.__post_init__` 的 `_require_str(opportunity_id)` 也拒；基线研究端判 legacy 只是闸的位置不同。它确实改变了研究端分类处「非 `opp:` 串一律 legacy」的字面契约（接口文档 §3.3 勘误③已写明），仓内研究端的调用方只有桥与测试，无受影响者。 |
| 2 | NFKC 折叠把 `ＯＰＰ：`、`ＯＰＰ:` 一并判入 `opp:` 命名空间——全角字母是裁决未明列的延伸 | **非阻断；不越出裁决，延伸成立** | 裁决明列「全角冒号」，而判定全角冒号的机制就是 NFKC（或逐一列举码点）；一旦用 NFKC，全角字母与数学字母自然一并折入，是同一机制的结果而非另一条规则。方向只收紧不放宽；合法旧串由真实写端产出、以精确 `opp:` 开头，不可能以全角 opp 起头，无误伤。评审实测数学粗体、带圈、方块大写、上标等 NFKC 可折叠变体两端都拒。延伸的缺口：NFKC 不折叠、`str.strip()` 也不去除的不可见格式字符（Cf 类）前缀——见非阻断第 1 项。 |
| 3 | 生产端正则收紧与往返核对有重叠（P4 存活） | **非阻断；接受** | 评审独立复现：P4 存活（GP16），与 P6 同时去掉时恰有 `legacy-fraction-1-digit`、`legacy-fraction-5-digit` 两条逃逸（第 4.3 节）。两层冗余是纵深防御，成本可忽略；研究端正则本来就与生产端同形，保留两层使两端形状一致。 |
| 4 | 研究端桥上的空白闸与分类处的新拒绝重复，未删 | **非阻断；接受** | 变异 GR7（删桥上闸）存活、134 条探针零差异，证明两道闸在此提交后等价。既有测试 `test_bridge_rejects_empty_or_blank_legacy_ids`（`tests/test_t236_sparse.py:570-580`）与生产端 `test_bridge_and_join_require_the_complete_key` 的空白段（`tests/test_prob_opportunity_id.py:177-179`）都只断言 `pytest.raises(ValueError)`，不区分是哪道闸抛的，所以分类处改拒后仍绿，也所以它们对 GR7 没有判别力。保留是最小改动。 |
| 5 | 未改 `legacy_opp_template` 的校验 | **非阻断；接受，登记为跟进项** | 实测 `legacy_opp_template` 仍接受 1 位亚秒、零微秒带小数节、非法月、目录外动作、`tk-` 前缀卡版本，能产出读端拒收的串（5 例，`classify_opportunity_id` 对它们全部 reject）。但该函数在 `src/`、`scripts/` 里只被 `verify_legacy_opp` 调用（`opportunity_id.py:216`），入参已过 `parse_legacy_opp`，无生产影响。它属 D127 第一批已签的范围，按「只修有差异的」不在本提交动是对的；`_Z_TIME`（`\d{1,6}`）与 `_LEGACY_OPP_RE` 内联的时点形状（`\d{6}`）从此分成两处，建议后续统一。 |

**对三类派生向量的明确意见**：卡版本含空白——**应拒**（成立，理由见第 1 项 (d)）；全角字母——**应拒**（成立，理由见第 2 项）；空串改拒——**应拒**（成立，属契约变更，接口文档勘误已写，建议 codex 确认）。

## 八、阻断／非阻断清单

**阻断：无。**

**非阻断（按重要性排序）：**

1. **不可见格式字符前缀的 `opp:` 串两端落 legacy（建议主会话与 codex 裁定是否并入本提交）。** 以 U+FEFF（BOM）、U+200B、U+200C、U+2060、U+00AD 起头、后接规范 v1 串、真实旧模板形或任意 `opp:` 串的输入，两端都判 `("legacy", 原串)`——这些字符 `str.strip()` 不去除、NFKC 也不折叠。裁决明列的「前导空白」按 Python 语义不含它们，实现与接口文档勘误的规则自洽，所以不构成失守；但它们与前导空白在威胁模型上同类（肉眼看是 `opp:` 开头、字符串比较却不同），裁决「禁止降级成 legacy」与主会话对全角字母的延伸理由（前缀变体）同样适用。**读入口实证**：`opportunity_from_report` 把 `\ufeffopp:tk-v1:<哈希>`、`\u200bopp:tk-v1:<哈希>` 连完整键造成 `LegacyOpportunity`（id 原样保留），随后 `bridge_legacy_to_v1` 建桥成功；对照「前导空格 + v1 串」被拒（`ModelSchemaError`）。**意见：应拒。** 第 4.4 节的修复原型（去前导时一并剥离 Cf 字符）在两端都只翻转 10 条此类探针，预期表零逃逸。是否把组合标记（Mn／Me）等其它零宽字符也纳入、以及并入本提交还是另立，请 codex 定。
2. **预期表缺「零微秒却带 6 位小数节」的向量**（如 `opp:P001-v1:2026-12-01T13:00:00.000000Z:A1`）：两端现在都拒（规范化会去掉小数节，往返不一致），但变异 GP6（往返核对改为只查不抛异常）在预期表上零逃逸、只被评审探针杀。建议补 1 条 real-writer 向量。同理可补 1 条时点含全角数字的向量（现靠往返核对拦下）。
3. **`legacy_opp_template` 写／读不对称**（争议 5）：登记跟进，见第七节。
4. **分类处拒绝消息的措辞**：两端对带前导空白或全角冒号的串也说「以 opp: 开头，但既不是……」（`opportunity_id.py:170`、`sparse.py:744`），而这些串并不以 `opp:` 开头；建议改为「属于 `opp:` 命名空间」。不影响行为。
5. **预期表的 source 标签可商榷**：把全角冒号用在旧模板中间分隔符的 `legacy-wrong-separator-fullwidth`，以及 `legacy-plus-trailing-*`、`legacy-prefix-upper`、`legacy-empty-*`、`legacy-missing-action`、`legacy-four-segments`、`legacy-space-in-timepoint` 等「旧模板的坏变体」标为 `codex`，而裁决对旧模板只说了「真实旧模板……保留原值」、对全角冒号说的是「仿冒新命名空间」。这些预期都正确（D127 四的既有规则）且在基线两端都相符，归类不影响结论。
6. **合入基线提示**：`main` 顶已是 `05e105a` 而非 `596bd48`；试合并无冲突（见头部）。
7. **T217 静态门在本机跳过**（共享 venv 未装 ruff，3 条 skip）：本评审以 AST 自核五个改动／新增的 `.py` 文件，除 `from __future__ import annotations` 外无未使用的 import（`import unicodedata` 两端、`_normalize_timepoint`、`check_vectors, load_vectors, outcome` 都被用到）。CI 上 ruff 会真跑。
8. **实现说明「仓内卡版本均无空白」的依据**：仓内限定目录扫描未见反例，但也未定位到任何具体卡版本常量的定义处（`CARD_VERSION` 只有基类默认 `None`，具体常量在仓外，本评审未访问），此句属「未发现反例」而非穷尽证明。

**代码质量核对（无缺陷）**：`_match_real_legacy`（真实旧模板的整段匹配，含 `tk-` 与时点往返两条核对）与 `_in_opp_namespace`（去前导空白、NFKC、小写后等于 `opp:`）的命名、docstring 与实现一致；`parse_legacy_opp` 与 `classify_opportunity_id` 共用 `_match_real_legacy`，`_LEGACY_OPP_RE` 只在 `_match_real_legacy` 里使用，无第二套规则；`_match_real_legacy` 捕获 `ValueError` 返回 `None` 是「规范化失败即不匹配」的受控转换，调用方据此拒绝，不是吞异常；两端 `classify_opportunity_id` 的签名未变。另有一处既有的独立前缀判定 `LegacyOpportunity.__post_init__` 的 `self.opportunity_id[:4] == "opp:"`（`model_v2.py:1568`），它只在 `classify` 判 legacy 之后执行，而判 legacy 的串若前 4 字符是 `opp:` 就必属命名空间、必已过 `_match_real_legacy`，所以与命名空间判定等价，无需改动。

**文档一致性核对（全部一致）**：63／44／8／11、29（15／10／4）、46／82、256／426／191／80 过 3 跳均与评审实算相同；`docs/research/t236-c-interfaces.md` §3.3 的日期勘误三条（命名空间定义、卡版本段 `[^:\n]+` → `[^:\s]+`、空串／纯空白分类处拒且桥上闸保留）与两端实现逐条一致；改动与新增的 472 行里无本机绝对路径、账号、服务器名、主机名、生产根目录名（评审按卫生守卫的模式另扫一遍）。

## 九、测试读数与用时

全部经互斥包装前台串行（一次一份；两次因等锁超过工具的 10 分钟上限被自动转后台，按任务书未干预，等完成通知后读数）。`-p no:cacheprovider` 与 `PYTHONDONTWRITEBYTECODE=1` 均带。未跑全量套件。解释器 `<venv>`（Python 3.12.10）。

| 组 | 范围 | 读数 | pytest 用时 | 等锁 | 起止（UTC） |
| --- | --- | --- | ---: | --- | --- |
| 父红 | `%TEMP%` 副本（`596bd48` + 四个测试侧文件），`-k shared` | **46 败／82 过／89 deselect** | 1.50 秒 | 约 585–630 秒 | 05:11:45 – 05:22:13 |
| 1（S1） | `tests/test_prob_opportunity_id.py`、`tests/test_t236_sparse.py`、`tests/test_opp_id_writer_switch.py`、`tests/test_prob_opportunity_report.py`（`<工作树>`） | **256 过** | 4.33 秒 | 约 135–180 秒 | 05:25:52 – 05:28:27 |
| 2（邻域） | `tests/test_prob_model_v2.py`、`tests/test_prob_d61_whitelist.py`、`tests/test_prob_day_cost.py`、`tests/test_prob_label_end_of_data.py`、`tests/test_t237_4_acceptance.py` | **426 过** | 16.51 秒 | 约 90–135 秒 | 05:28:41 – 05:30:44 |
| 3（装载） | `tests/test_t78_model_loading.py` | **191 过** | 148.96 秒 | 约 765–810 秒 | 05:30:53 – 05:46:23 |
| 4（守卫） | `tests/test_t209_terminal_guard.py`、`tests/test_t217_static_gate.py`、`tests/test_repo_hygiene.py` | **80 过 3 跳** | 33.02 秒 | < 45 秒 | 05:49:13 – 05:50:28 |

等锁区间按包装脚本的等待行（每 45 秒一行）推得。3 跳都是 `tests/test_t217_static_gate.py:97` 的 ruff 检查（本机未装 ruff，CI 上跑）。合计 953 过 3 跳，与自报四组读数逐组相同。

**D125**（`git grep -l -F` 于 `tests/`，`69193ba`）：`classify_opportunity_id` → `test_opp_id_writer_switch.py`、`test_prob_opportunity_id.py`、`test_prob_opportunity_report.py`、`test_t236_sparse.py`（另命中本提交新增的装载器与预期表）；`parse_legacy_opp`／`parse_legacy_opportunity_id` → `test_prob_opportunity_id.py`、`test_t236_sparse.py`；`legacy_opp_template` → `test_opp_id_writer_switch.py`、`test_prob_opportunity_id.py`；`verify_legacy_opp` → `test_prob_opportunity_id.py`；`bridge_legacy_to_v1` → `test_prob_opportunity_id.py`、`test_t236_sparse.py`；`LEGACY_OPP_ID_RE`、`_LEGACY_OPP_RE` 在 `tests/` 里无引用。并集恰为第 1 组的四个文件，无遗漏；更广地按 `opportunity_id`、`prob.model_v2`、`t236/sparse.py` 搜到的其余六个文件都在第 2、3 组里。两端 `classify_opportunity_id` 的签名未变。

## 十、执行过的命令与越界声明

**只读 git**（在 `<工作树>` 内）：`git rev-parse`、`git status --porcelain`、`git show`、`git log`、`git shortlog`、`git diff`（含 `-U0`）、`git merge-base`、`git worktree list`、`git config user.name`／`user.email`、`git ls-tree`、`git grep`、`git archive`。另有一次 `git merge-tree --write-tree 05e105a 69193ba`（内存试合并，不改引用、索引或工作树；它向对象库写了一个不可达的 tree 对象）。写入只有：新增本文件并以 `git commit --only -- docs/reviews/2026-12-03-s1-dual-end-review-glm54.md` 提交（提交身份用工作树现有配置）。提交前用被审提交的 `tests/test_repo_hygiene.py` 的 `scan_text` 扫本文件，零命中。

**临时目录**：只用了 `%TEMP%\s1rev-glm54-20261203`（自建；内含 `git archive 596bd48`／`69193ba` 副本、父红副本、变异副本与评审脚本）。评审结束时只删除这一个目录。因评审脚本以隔离模式运行，环境变量 `PYTHONDONTWRITEBYTECODE` 在这些副本里未生效，副本内生成了 `__pycache__`，随目录一并删除。除此之外未写任何文件。

**解释器**：只用 `<venv>` 的解释器；评审脚本只依赖标准库与被审代码（`mt5quant.prob.opportunity_id`、`mt5quant.prob.model_v2`、`scripts/research/t236/sparse.py`），未 `import MetaTrader5`，未读任何真实数据。

**未做**：未访问生产根目录；未连终端；未操作计划任务；未重启整机；未联网；未 `pip install`；未改 git 配置；未推送、未合并、未建 worktree；未结束任何进程（D124）；未跑全量套件；未用 pytest 跑变异（变异判定用评审自写测量脚本）；未跑 ruff（本机未装）。生产根目录里的卡版本常量未核（不访问生产根目录）。

**越界：无。**
