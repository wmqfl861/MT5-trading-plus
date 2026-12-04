# S1 后续小提交（`opp:` 命名空间前导识别扩到 Cc／Cf）独立评审（D62）——分支 `s1-followup`，被审提交 `80ba2b7`（提交链 `c6fad94` → `5c2549c` → `80ba2b7`，直接父 main `f8f8dc1`）

- **评审人**：D62 独立评审（只读代码；在 `%TEMP%` 自建目录里的 `git archive` 副本与一份顶提交的独立克隆上复测、变异与探针；本记录是本评审对工作树的唯一写入）。
- **评审模型与思考等级**：GLM-5.4（运行环境标识 `account:bigmodel-individual-coding-plan/GLM-5.4`）；思考等级 max（运行环境声明的项目规则 D129 固定档位；会话内无法独立读取档位设置，此处如实转述）。
- **时间**：评审自 2026-12-04 01:10 UTC 起（系统时钟 `date -u` 取得；记录写定约 01:52 UTC，入库时刻见最终报告；文件名日期按任务书，各读数的 UTC 时刻见第五节）。
- **基线与被审提交**：被审 `80ba2b74ddcc7c017a14217cd6bb032ae928d120`（分支 `s1-followup`，9 文件 +344／−31，提交身份 `zcode-main`）；提交链 `c6fad94`（红，只加测试、预期表与父红档）→ `5c2549c`（绿，两端源码）→ `80ba2b7`（文档）；实际直接父 = merge-base = main `f8f8dc1abe30aef6ee79e4cc482c60e5567c8d29`。评审工作树 `<工作树>`：开始时 `git rev-parse HEAD` = `80ba2b7`、`git status --porcelain` 空。main 此后前移到 `e06573c`（13 文件，含 `src/mt5quant/prob/model_v2.py` 的 `_validate_d61`），与本分支改动无重叠文件。
- **未参与该实现**：是。实现由主会话完成；本评审只读 `80ba2b7` 及其祖先的代码、文档与测试，未改任何既有文件。
- **脱敏会话标识**：子代理 `agent_06156830…e5fb2`（随机标识，不含本机信息）。
- **范围说明**：被审顶的分支 CI 结果不在评审范围内，本记录不据以下结论。

## 结论

**通过，无阻断：Spec 相符（codex 合并裁决 Q3 六项全部落实），Quality 通过；绑定提交 `80ba2b7`。** 两端按 Q3 落实——识别命名空间时的前导跳过集合恰为「`str.isspace()` 为真或 Unicode 类别 Cc／Cf」（全码点刻画与分类函数码点级穷举均零不符），所有接受都在原串上（返回的 legacy 值与入参是同一对象），带这些前缀的仿冒串在分类、建桥、读入口三处全拒，缺的零微秒向量已补并由「往返只解析」变异检出，未知 `tk-` 版本与拒因措辞已钉；没有发现本次引入的新缺陷。非阻断七项（第七节），最值得处理的是一处测试缺口：裁决点名的组合标记 `Me` 没有向量，「多跳 `Me`」的变异在四文件 375 条下全绿。

| 栏 | 结论 |
| --- | --- |
| **Spec**（逐条对裁决 Q3） | **相符**（6／6）：前导字符集合只扩到「`isspace()` 或 Cc／Cf」、NFKC 与小写只用于识别；接受都在原串上精确匹配，清洗后接受的变异全被杀；`tk-` 版本段保留、未知版本借旧模板形也拒；共用表 63 → 99 且两端同表同结果；零微秒六位小数节向量在两端检出往返变异；读入口、两端分类与建桥入口对带前缀的仿冒串全拒，拒因头一句两端逐字相同，`legacy_opp_template` 零改动。见第一节。 |
| **Quality** | **通过**：两端改动最小且对称（`_skip_leading` 两端同文）；签名与返回形状不变，无新增 import；父红 92 条全部可归因（88 条行为红＋4 条措辞红），失败用例集合与实现者父红档逐条相同；修后 375 过；评审 26 个变异中 24 个被预期表杀，2 个（两端「多跳 `Me`」）只被评审探针杀——同一处缺口；两端在 99 条向量、165 条探针、120000 条固定种子随机串、全码点穷举上零差异；旧卡、严格层、T217 无回退。 |
| **阻断项及所阻依赖** | **无。** |

## 一、Spec 对照表（逐条对裁决 Q3）

| 裁决项 | 结论 | 证据 |
| --- | --- | --- |
| 1. 只扩大识别命名空间时的前导字符集合 | **相符** | 两端 `_skip_leading` 同文：`value[i].isspace() or unicodedata.category(value[i]) in ("Cc", "Cf")`，只被 `_in_opp_namespace` 与空判调用。全码点刻画（Python 3.12.10、Unicode 15.0.0）：被跳过的恰 254 个码点（Cc 65、Cf 170、Zs 17、Zl 1、Zp 1），与规则零偏差、两端零差异；比父版 `lstrip()` 多跳 225 个（Cc 55、Cf 170）。`Zl`／`Zp`／`Cc` 里的空白经 `isspace()` 跳，与父版相同。`Mn`／`Me`／`Mc`／`Cn`／`Lo`／`Co`、孤立代理项与串中间的字符都不跳（探针 D 组与 C 组实测）。任务书点名的两个字符自己核过：**U+180E 与 U+FEFF 在本机都是 `Cf`**（U+180E 不是 `Cn`），都跳、都被拒；U+0085 是 `Cc` 且 `isspace()` 为真。 |
| 1. 随后沿用 NFKC 与大小写归一，且只用于识别 | **相符** | `head = NFKC(_skip_leading(value)[:4]).lower()`，只参与比较。窗口判定与整串前缀判定只差一个码点：穷举全部码点，NFKC＋小写后展开成多字符且以 `o`／`p`／`:` 起头的只有 15 个，除能一对一折到 `o`／`p`／`:` 的字符外没有 2 字符或 3 字符的头折成 `opp:`；其中只有 U+2A74（`∷=`，折叠成 `::=`）造成差别——余串恰为 `opp` 接 U+2A74 时整串折叠以 `opp:` 起头而窗口折叠为 `opp::=`。实测 `opp⩴tk-v1:<哈希>` 两端与父版一样保留为 legacy 原串，它不可能是任何已知格式（见第七节第 2 项 (d)）。另以含这些字符的池随机拼 60000 条，窗口与前缀判定零差异。 |
| 1. 所有接受都在原串上精确匹配，不能靠清洗变成合法 ID | **相符** | 严格分支的实参是原串（`_match_real_legacy(value)`、`parse_legacy_opportunity_id(value)`）；两端对 11 条 legacy 向量与全部保留型探针返回的值与入参是同一对象（`is`）。「清洗后接受」的六个变异（P3a／P3b／P3c、R3a／R3b／R3c）全被表杀（逃逸 9／9／24 条）。 |
| 1. 命名空间外的合法非空白旧串原样保留 | **相符** | `legacy-padded-non-opp`、`legacy-leading-format-outside-namespace`、`legacy-leading-zwsp-opaque` 与探针 `\u200dlegacy-x`、`\u202aopp-0001`、`\u2061S1:A3:2026-12-01T13Z`、`\u200d  legacy-x  ` 等两端原样保留且可建桥；码点级穷举里每个码点接 `opp-0001` 都保留。 |
| 2. `tk-` 版本段保留，唯一已知新格式是原串 `opp:tk-v1:<64 位小写十六进制>`，未知版本借旧模板形也拒，空串纯空白拒 | **相符** | 保留门零改动；六条未知版本借旧模板形的向量（原表 2、本轮 4）两端拒；坏哈希形 10 条拒；空串／纯空白 3 条拒。删保留门的变异两端都由这六条向量检出。 |
| 3. 共用表 | **相符** | 63 → 99 条，source 为 codex 77／real-writer 8／derived 14（原 63 条 44／8／11 不变）。五个 Cf 及 NUL × 规范 v1／真实旧模板／其他 `opp:` 串 18 条；混合与重复前导、空白／全角组合、另一 Cc 共 7 条；只有格式或控制字符 3 条；未知版本 4 条；零微秒六位 1 条；正对照 3 条。原样 v1、真实旧模板、合法非 ASCII 旧串的正对照原 63 条里已有。两端测试都经 `from tests.opp_id_vectors import …` 取同一份表；装载器为两端解析出的输入串逐条相同，评审自写的占位符解析与装载器逐条相同；逐字符核返回值（legacy 断言 `(kind, kept) == ("legacy", value)`，v1 断言哈希段等于规范值）。 |
| 4. 补零微秒向量并配正例，往返变异须在两端检出 | **相符** | `legacy-fraction-zero-6-digit` 预期拒；无小数节零微秒 `real-legacy-template`、非零六位 `real-legacy-template-6digit-fraction` 为正例。「往返只解析、不比较原串」变异两端都只由这一条向量检出（真 pytest 四文件各 2 败＝该向量＋整表）。 |
| 5. 读入口与两端分类／建桥入口；拒因措辞；不扩大生成器改动面 | **相符** | `opportunity_from_report` 对六种前导 × 三种形状共 18 条连完整 15 字段键拒（`ModelSchemaError`）；评审另核 `LegacyOpportunity.from_dict`、缺键记录、JSON 报告读入 `\u0000`／`\ufeff`／`\u200d` 转义（文本、UTF-8 字节、原始 UTF-8 字节）全拒；两端 `bridge_legacy_to_v1` 对 87 条拒向量全拒，研究端三元桥同样拒。拒因头一句「该字符串属于 opp: 命名空间，原串不符合已知格式」两端逐字相同。`legacy_opp_template` 与桥、联结函数零改动。 |
| 6. 逐行对照；D125 四文件；另核旧卡、严格层、两端同表、T217 | **相符** | 见第三、五节。 |

## 二、直接父红与修后绿

副本都在 `%TEMP%\s1fu-rev-glm54-20261204`：父红副本 = `git archive f8f8dc1` 加红提交的四个测试侧文件（与 `c6fad94` 的 blob 逐字节相同；与纯父版副本逐文件比对差异恰为这四个；两端源码为父版 blob）；修后副本 = `git archive 5c2549c`（`git diff 5c2549c 80ba2b7` 只动两份文档）。

| 读数 | 评审实测 | 自报 | 一致 |
| --- | ---: | ---: | --- |
| 直接父红（四文件） | **92 败／283 过**（`test_prob_opportunity_id.py` 37、`test_prob_opportunity_report.py` 18、`test_t236_sparse.py` 37；`test_opp_id_writer_switch.py` 全过） | 92 败／283 过 | 是 |
| 父红失败用例集合 | 与 `docs/reviews/probes/2026-12-03-s1-followup-parent-red.txt` 的 92 条逐条相同 | — | 是 |
| 父红败因 | 向量断言 `'legacy' == 'reject'` 54 条（每端 27）、整表 2 条、`DID NOT RAISE` 32 条（读入口 18、两端分类各 7）、措辞正则不符 4 条（两端各 2：带前导空格的两串父版已拒但写的是旧措辞） | — | — |
| 修后（`5c2549c` 副本四文件） | **375 过** | 375 过 | 是 |
| 顶提交克隆四文件小计 | 375 过（与上同） | — | 是 |

## 三、双端逐行对照表（99 条）

记号：生 = 生产端 `src/mt5quant/prob/opportunity_id.py`，研 = 研究端 `scripts/research/t236/sparse.py`；分类 L = legacy 原串、R = 拒、v1 = 规范 v1；桥 = `bridge_legacy_to_v1([(串, 完整 15 字段)])`，ok = 建成；读入口 = `opportunity_from_report`（记录带完整键）→ `bridge_legacy_opportunities`：Opp = 严格 `Opportunity`，LO→ok = `LegacyOpportunity` 且可建桥，LO→R = `LegacyOpportunity` 但原样重建核对不过，R = 读入口拒。原 63 条父版与修后三处（纯父版副本、父红副本、修后副本）结果相同，故只写一列。第 3、4 行读入口为 R，是因为探针记录的键是 `P001-v1` @ `2026-12-01T13:00:00Z`，与这两条向量的时点或卡版本不一致，`LegacyOpportunity` 构造时的原样重建核对不过、读入口抛 `ModelSchemaError`——D127 第一批的既有规则，父版与修后相同。

| # | id | 预期 | 父版分类 生/研 | 修后分类 生/研 | 桥 父版→修后 生/研 | 读入口→建桥 父版→修后 | 归类 |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | `canonical-v1` | v1 | v1/v1 | v1/v1 | R/R | Opp | 原表；三处相同 |
| 2 | `real-legacy-template` | legacy | L/L | L/L | ok/ok | LO→ok | 原表；三处相同 |
| 3 | `real-legacy-template-6digit-fraction` | legacy | L/L | L/L | ok/ok | R | 原表；三处相同 |
| 4 | `real-legacy-template-nonascii-card` | legacy | L/L | L/L | ok/ok | R | 原表；三处相同 |
| 5 | `legacy-readable-non-opp` | legacy | L/L | L/L | ok/ok | LO→ok | 原表；三处相同 |
| 6 | `legacy-readable-nonascii` | legacy | L/L | L/L | ok/ok | LO→ok | 原表；三处相同 |
| 7 | `legacy-readable-with-colons` | legacy | L/L | L/L | ok/ok | LO→ok | 原表；三处相同 |
| 8 | `legacy-near-prefix-word` | legacy | L/L | L/L | ok/ok | LO→ok | 原表；三处相同 |
| 9 | `legacy-padded-non-opp` | legacy | L/L | L/L | ok/ok | LO→ok | 原表；三处相同 |
| 10 | `imit-leading-space` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 11 | `imit-leading-tab` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 12 | `imit-leading-nbsp` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 13 | `imit-leading-space-upper-digest` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 14 | `imit-leading-space-bad-digest` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 15 | `imit-fullwidth-colon-after-opp` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 16 | `imit-fullwidth-colon-mid` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 17 | `imit-fullwidth-colon-both` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 18 | `imit-fullwidth-colon-leading-space` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 19 | `bad-digest-empty` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 20 | `bad-digest-63` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 21 | `bad-digest-65` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 22 | `bad-digest-nonhex` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 23 | `bad-digest-uppercase` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 24 | `bad-digest-trailing-newline` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 25 | `bad-digest-trailing-space` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 26 | `bad-digest-trailing-tab` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 27 | `case-prefix-upper` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 28 | `case-prefix-mixed` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 29 | `case-namespace-upper` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 30 | `unknown-tk-version-v1-shape` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 31 | `unknown-tk-version-v0-shape` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 32 | `unknown-tk-version-legacy-shape` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 33 | `unknown-tk-version-legacy-shape-mixed-case` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 34 | `v1-with-time-in-digest-segment` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 35 | `v1-plus-extra-field` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 36 | `legacy-plus-trailing-newline` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 37 | `legacy-plus-trailing-tab` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 38 | `legacy-prefix-upper` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 39 | `legacy-wrong-separator-fullwidth` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 40 | `legacy-empty-card-version` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 41 | `legacy-empty-action` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 42 | `legacy-missing-action` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 43 | `legacy-four-segments` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 44 | `legacy-space-in-timepoint` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 45 | `legacy-action-lowercase` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 46 | `legacy-action-a5` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 47 | `legacy-action-catalog-name` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 48 | `legacy-fraction-1-digit` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 49 | `legacy-fraction-5-digit` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 50 | `legacy-invalid-month` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 51 | `legacy-invalid-hour` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 52 | `legacy-invalid-day` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 53 | `legacy-leading-space-template` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 54 | `legacy-leading-space-opaque` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 55 | `legacy-leading-space-fullwidth` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 56 | `fullwidth-prefix-old-template` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 57 | `fullwidth-letters-fullwidth-colon` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 58 | `fullwidth-letters-ascii-colon` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 59 | `fullwidth-letters-lower-leading-space` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 60 | `legacy-space-in-card-version` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 61 | `blank-empty` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 62 | `blank-spaces` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 63 | `blank-newline` | reject | R/R | R/R | R/R | R | 原表；三处相同 |
| 64 | `lead-nul-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 65 | `lead-nul-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 66 | `lead-nul-opp-other` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 67 | `lead-bom-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 68 | `lead-bom-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 69 | `lead-bom-opp-other` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 70 | `lead-zwsp-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 71 | `lead-zwsp-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 72 | `lead-zwsp-opp-other` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 73 | `lead-zwnj-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 74 | `lead-zwnj-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 75 | `lead-zwnj-opp-other` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 76 | `lead-wj-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 77 | `lead-wj-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 78 | `lead-wj-opp-other` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 79 | `lead-shy-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 80 | `lead-shy-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 81 | `lead-shy-opp-other` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 82 | `lead-mixed-zwsp-bom-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 83 | `lead-repeat-shy-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 84 | `lead-space-nul-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 85 | `lead-tab-bom-legacy-template` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 86 | `lead-ideographic-space-bom-fullwidth-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 87 | `lead-cc-u0001-v1` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 88 | `lead-cc-u001f-opp-other` | reject | R/R | R/R | R/R → R/R | R → R | 新增；父版已合预期 |
| 89 | `blank-only-cf-zwsp` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 90 | `blank-only-cc-nul` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 91 | `blank-only-mixed` | reject | L/L | R/R | ok/ok → R/R | LO→ok → R | 新增；**父版漏收** |
| 92 | `unknown-tk-version-legacy-shaped-original` | reject | R/R | R/R | R/R → R/R | R → R | 新增；父版已合预期 |
| 93 | `unknown-tk-version-legacy-shaped-upper-prefix` | reject | R/R | R/R | R/R → R/R | R → R | 新增；父版已合预期 |
| 94 | `unknown-tk-version-legacy-shaped-upper-version` | reject | R/R | R/R | R/R → R/R | R → R | 新增；父版已合预期 |
| 95 | `unknown-tk-version-legacy-shaped-mixed` | reject | R/R | R/R | R/R → R/R | R → R | 新增；父版已合预期 |
| 96 | `legacy-fraction-zero-6-digit` | reject | R/R | R/R | R/R → R/R | R → R | 新增；父版已合预期 |
| 97 | `legacy-leading-format-outside-namespace` | legacy | L/L | L/L | ok/ok → ok/ok | LO→ok → LO→ok | 新增；父版已合预期 |
| 98 | `legacy-leading-zwsp-opaque` | legacy | L/L | L/L | ok/ok → ok/ok | LO→ok → LO→ok | 新增；父版已合预期 |
| 99 | `legacy-leading-mark-mn-not-stripped` | legacy | L/L | L/L | ok/ok → ok/ok | LO→ok → LO→ok | 新增；父版已合预期 |

## 四、对抗探针与变异

### 4.1 探针（165 条，标准库＋副本代码，`python -I -B -X utf8`，两端对拍）

| 组 | 条数 | 父版 生/研（分类） | 修后 生/研（分类） | 父版桥 生/研 | 修后桥 生/研 | 父版读入口→建桥 | 修后读入口→建桥 | 结果变化的条数 |
| --- | ---: | --- | --- | --- | --- | --- | --- | ---: |
| A：其它 Cf 前导 + 规范 v1（含表内 5 个 Cf 作参照） | 33 | 33 条 legacy/legacy | 33 条 reject/reject | 33 条 ok/ok | 33 条 R/R | 33 条 LO→ok | 33 条 R | 33 |
| B：全部 65 个 Cc 前导 + 规范 v1（穷举） | 65 | 55 条 legacy/legacy；10 条 reject/reject | 65 条 reject/reject | 55 条 ok/ok；10 条 R/R | 65 条 R/R | 55 条 LO→ok；10 条 R | 65 条 R | 55 |
| C：形状与位置（全角冒号、串中间、双 NUL+BOM、命名空间外等） | 29 | 26 条 legacy/legacy；3 条 reject/reject | 19 条 reject/reject；10 条 legacy/legacy | 26 条 ok/ok；3 条 R/R | 19 条 R/R；10 条 ok/ok | 26 条 LO→ok；3 条 R | 19 条 R；10 条 LO→ok | 16 |
| K：只有控制／格式字符或空白 | 14 | 10 条 legacy/legacy；4 条 reject/reject | 14 条 reject/reject | 10 条 ok/ok；4 条 R/R | 14 条 R/R | 10 条 LO→ok；4 条 R | 14 条 R | 10 |
| D：不跳的类别（Mn／Me／Cn／Lo／Mc／Co 等） | 19 | 19 条 legacy/legacy | 18 条 legacy/legacy；1 条 reject/reject | 19 条 ok/ok | 18 条 ok/ok；1 条 R/R | 19 条 LO→ok | 18 条 LO→ok；1 条 R | 1 |
| E：NFKC 可折叠的前缀变体（含带 Cf 前导） | 5 | 3 条 reject/reject；2 条 legacy/legacy | 5 条 reject/reject | 3 条 R/R；2 条 ok/ok | 5 条 R/R | 3 条 R；2 条 LO→ok | 5 条 R | 2 |

要点（父版 → 修后）：

- **其它 Cf**：U+200D、U+200E、U+200F、U+202A–U+202E、U+2061–U+2064、U+2066–U+206F、U+061C、U+FFF9–U+FFFB、U+E0001、U+E0020、U+FEFF（另含表内的 U+200B、U+200C、U+2060、U+00AD）接规范 v1，共 33 条，父版两端 legacy、桥建成、读入口 `LegacyOpportunity` 并建桥成功；修后两端拒、桥拒、读入口拒。
- **其它 Cc（穷举 65 个）**：55 个非空白 Cc（含 U+0008、U+007F、U+0080–U+009F）父版漏收 → 修后拒；10 个本身是 `isspace()` 的 Cc（U+0009–U+000D、U+001C–U+001F、U+0085）父版已拒。
- **形状与位置**：前导字符之后才是全角冒号（`\ufeffopp：tk-v1:<哈希>`、`\ufeffＯＰＰ：tk-v1：<哈希>`）、`opp:` 之前两个 NUL 加一个 BOM、Cf 后接空白或全角空格、Cf 重复、前导 Cf 接旧模板形（含六位亚秒、非 ASCII 卡版本、动作 A3/A4）、前导 Cf 接未知版本或坏哈希——修后全拒。
- **命名空间外必须保留**：`\ufefflegacy-x`、`\u200dlegacy-x`、`\u202aopp-0001`、`\ufeffopp-0001`、`\u2061S1:A3:2026-12-01T13Z`、`\u200d  legacy-x  `、尾部带 Cf 的非 `opp:` 串——父版与修后都保留为 legacy 原串并可建桥（P3c／R3c「整体先清洗」变异正是被 `legacy-padded-non-opp` 与两条带格式字符的正对照杀掉）。
- **串中间不剥**（裁决明文）：`opp\ufeff:tk-v1:<哈希>`、`o\ufeffpp:tk-v1:<哈希>`、`\u200dopp`（无冒号）两端保留为 legacy 原串——父版相同，见第七节第 2 项。
- **`LegacyOpportunity.from_dict`、缺键记录、JSON 报告**：BOM／NUL／ZWSP 仿冒串连完整键，父版造成 `LegacyOpportunity`、`bridge_legacy_opportunities` 建成、缺键时返回展示副本、`opportunities_from_run_report` 返回列表；修后一律 `ModelSchemaError`。JSON 里 `\u0000` 是合法转义，实测同样拒。
- **严格层**（父版与修后相同）：`Opportunity.from_dict`、`validate_opportunity`、`opportunity_from_json`、`verify_opportunity_id`、`parse_legacy_opp`、`verify_legacy_opp` 对上述全部仿冒串拒；真实旧串、规范 v1 的读回、建桥、联结照常。
- **两端一致**：165 条探针两端分类零差异、桥零差异；另以固定种子随机拼串 3 组共 120000 条（字符池含 48 个 Cf、全部 Cc 与空白、Mn／Me／Cn 抽样、全角与数学字母、旧模板分量等）两端零差异。

### 4.2 变异（两端各 13 个）

判定口径：在修后副本上就地施加变异（每个锚点在 LF 归一后的源文件里恰好出现一次），先由评审的隔离测量脚本对 99 条向量与 247 条分类相关用例的模拟断言取读数，再把同一变异施加到变异副本上，经互斥包装对 D125 四文件（375 条）跑真 pytest。26 个变异里，模拟红用例都不超过真 pytest 红用例，差出的部分全落在既有用例（`test_malformed_opp_prefixed_strings_are_rejected_not_downgraded` 3 条、`test_bridge_and_join_require_the_complete_key` 2 条、`test_real_legacy_template_recognized_and_bad_variants_rejected` 1 条）。

| 变异 | 端 | 改动 | 预期表逃逸 | 杀它的向量 id | 真 pytest（D125 四文件 375 条） | 判定 |
| --- | --- | --- | ---: | --- | --- | --- |
| P1 | P | _skip_leading 只跳 isspace()（回到父版行为） | 27 | 第三节父版漏收清单 27 条（24 条 `lead-*`＋3 条 `blank-only-*`） | 53 failed, 322 passed | 杀 |
| P2 | P | _skip_leading 多跳 Mn | 1 | `legacy-leading-mark-mn-not-stripped` | 3 failed, 372 passed | 杀 |
| P2b | P | _skip_leading 多跳 Me | 0 | — | 375 passed | **存活（仅评审探针杀）** |
| P3a | P | 严格分支拿跳过后的余串去匹配、仍返回原串（清洗后接受） | 9 | `legacy-leading-space-template`、`lead-nul-legacy-template`、`lead-bom-legacy-template`、`lead-zwsp-legacy-template`、`lead-zwnj-legacy-template`、`lead-wj-legacy-template`、`lead-shy-legacy-template`、`lead-repeat-shy-legacy-template`、`lead-tab-bom-legacy-template` | 18 failed, 357 passed | 杀 |
| P3b | P | 严格分支拿余串匹配并返回余串（清洗后接受并返回清洗值） | 9 | `legacy-leading-space-template`、`lead-nul-legacy-template`、`lead-bom-legacy-template`、`lead-zwsp-legacy-template`、`lead-zwnj-legacy-template`、`lead-wj-legacy-template`、`lead-shy-legacy-template`、`lead-repeat-shy-legacy-template`、`lead-tab-bom-legacy-template` | 18 failed, 357 passed | 杀 |
| P3c | P | 分类入口整体先清洗（value = _skip_leading(value)）再分类（清洗后接受） | 24 | `legacy-padded-non-opp`、`imit-leading-space`／`-tab`／`-nbsp`、`legacy-leading-space-template`、17 条 `lead-*`（v1 形 9、旧模板形 8）、`legacy-leading-format-outside-namespace`、`legacy-leading-zwsp-opaque` | 41 failed, 334 passed | 杀 |
| P4 | P | 空判回到 value.strip() | 3 | `blank-only-cf-zwsp`、`blank-only-cc-nul`、`blank-only-mixed` | 7 failed, 368 passed | 杀 |
| P5 | P | 删 tk- 保留门 | 6 | `unknown-tk-version-legacy-shape`、`unknown-tk-version-legacy-shape-mixed-case`、`unknown-tk-version-legacy-shaped-original`、`unknown-tk-version-legacy-shaped-upper-prefix`、`unknown-tk-version-legacy-shaped-upper-version`、`unknown-tk-version-legacy-shaped-mixed` | 7 failed, 368 passed | 杀 |
| P6 | P | 往返只解析、不比较原串 | 1 | `legacy-fraction-zero-6-digit` | 2 failed, 373 passed | 杀 |
| P7 | P | 空判只拒空串 | 5 | `blank-spaces`、`blank-newline`、`blank-only-cf-zwsp`、`blank-only-cc-nul`、`blank-only-mixed` | 14 failed, 361 passed | 杀 |
| P8 | P | 只跳 Cc／Cf、不跳空白 | 13 | `imit-leading-space`、`imit-leading-nbsp`、`imit-leading-space-upper-digest`、`imit-leading-space-bad-digest`、`imit-fullwidth-colon-leading-space`、`legacy-leading-space-template`、`legacy-leading-space-opaque`、`legacy-leading-space-fullwidth`、`fullwidth-letters-lower-leading-space`、`blank-spaces`、`lead-space-nul-v1`、`lead-ideographic-space-bom-fullwidth-v1`、`blank-only-mixed` | 20 failed, 355 passed | 杀 |
| P10 | P | 命名空间判定用父版的 lstrip()（空判仍用 _skip_leading） | 24 | 父版漏收清单里的 24 条 `lead-*`（去掉 3 条 `blank-only-*`） | 47 failed, 328 passed | 杀 |
| P11 | P | 命名空间判定不做 NFKC（只小写） | 9 | `imit-fullwidth-colon-after-opp`、`imit-fullwidth-colon-both`、`imit-fullwidth-colon-leading-space`、`legacy-leading-space-fullwidth`、`fullwidth-prefix-old-template`、`fullwidth-letters-fullwidth-colon`、`fullwidth-letters-ascii-colon`、`fullwidth-letters-lower-leading-space`、`lead-ideographic-space-bom-fullwidth-v1` | 10 failed, 365 passed | 杀 |
| R1 | R | _skip_leading 只跳 isspace()（回到父版行为） | 27 | 第三节父版漏收清单 27 条（24 条 `lead-*`＋3 条 `blank-only-*`） | 35 failed, 340 passed | 杀 |
| R2 | R | _skip_leading 多跳 Mn | 1 | `legacy-leading-mark-mn-not-stripped` | 3 failed, 372 passed | 杀 |
| R2b | R | _skip_leading 多跳 Me | 0 | — | 375 passed | **存活（仅评审探针杀）** |
| R3a | R | 严格分支拿跳过后的余串去匹配、仍返回原串（清洗后接受） | 9 | `legacy-leading-space-template`、`lead-nul-legacy-template`、`lead-bom-legacy-template`、`lead-zwsp-legacy-template`、`lead-zwnj-legacy-template`、`lead-wj-legacy-template`、`lead-shy-legacy-template`、`lead-repeat-shy-legacy-template`、`lead-tab-bom-legacy-template` | 12 failed, 363 passed | 杀 |
| R3b | R | 严格分支拿余串匹配并返回余串（清洗后接受并返回清洗值） | 9 | `legacy-leading-space-template`、`lead-nul-legacy-template`、`lead-bom-legacy-template`、`lead-zwsp-legacy-template`、`lead-zwnj-legacy-template`、`lead-wj-legacy-template`、`lead-shy-legacy-template`、`lead-repeat-shy-legacy-template`、`lead-tab-bom-legacy-template` | 12 failed, 363 passed | 杀 |
| R3c | R | 分类入口整体先清洗（value = _skip_leading(value)）再分类（清洗后接受） | 24 | `legacy-padded-non-opp`、`imit-leading-space`／`-tab`／`-nbsp`、`legacy-leading-space-template`、17 条 `lead-*`（v1 形 9、旧模板形 8）、`legacy-leading-format-outside-namespace`、`legacy-leading-zwsp-opaque` | 29 failed, 346 passed | 杀 |
| R4 | R | 空判回到 value.strip() | 3 | `blank-only-cf-zwsp`、`blank-only-cc-nul`、`blank-only-mixed` | 7 failed, 368 passed | 杀 |
| R5 | R | 删 tk- 保留门 | 6 | `unknown-tk-version-legacy-shape`、`unknown-tk-version-legacy-shape-mixed-case`、`unknown-tk-version-legacy-shaped-original`、`unknown-tk-version-legacy-shaped-upper-prefix`、`unknown-tk-version-legacy-shaped-upper-version`、`unknown-tk-version-legacy-shaped-mixed` | 8 failed, 367 passed | 杀 |
| R6 | R | 往返只解析、不比较原串 | 1 | `legacy-fraction-zero-6-digit` | 2 failed, 373 passed | 杀 |
| R7 | R | 空判只拒空串 | 5 | `blank-spaces`、`blank-newline`、`blank-only-cf-zwsp`、`blank-only-cc-nul`、`blank-only-mixed` | 11 failed, 364 passed | 杀 |
| R8 | R | 只跳 Cc／Cf、不跳空白 | 13 | `imit-leading-space`、`imit-leading-nbsp`、`imit-leading-space-upper-digest`、`imit-leading-space-bad-digest`、`imit-fullwidth-colon-leading-space`、`legacy-leading-space-template`、`legacy-leading-space-opaque`、`legacy-leading-space-fullwidth`、`fullwidth-letters-lower-leading-space`、`blank-spaces`、`lead-space-nul-v1`、`lead-ideographic-space-bom-fullwidth-v1`、`blank-only-mixed` | 18 failed, 357 passed | 杀 |
| R10 | R | 命名空间判定用父版的 lstrip()（空判仍用 _skip_leading） | 24 | 父版漏收清单里的 24 条 `lead-*`（去掉 3 条 `blank-only-*`） | 29 failed, 346 passed | 杀 |
| R11 | R | 命名空间判定不做 NFKC（只小写） | 9 | `imit-fullwidth-colon-after-opp`、`imit-fullwidth-colon-both`、`imit-fullwidth-colon-leading-space`、`legacy-leading-space-fullwidth`、`fullwidth-prefix-old-template`、`fullwidth-letters-fullwidth-colon`、`fullwidth-letters-ascii-colon`、`fullwidth-letters-lower-leading-space`、`lead-ideographic-space-bom-fullwidth-v1` | 10 failed, 365 passed | 杀 |

- **杀它的向量**：P1／R1 的 27 条与第三节「父版漏收清单」逐条相同；P10／R10 是其中 24 条 `lead-*`（纯格式或控制的 3 条因空判仍用 `_skip_leading` 而不逃逸）。
- **存活 2 个（P2b、R2b「多跳 `Me`」）**：预期表逃逸 0、四文件 375 过；只被评审探针 `\u0488${V1}`、`\u20dd${V1}`（U+0488、U+20DD 都是 `Me`）检出。即裁决点名的 `Me` 只由实现合规、没有测试钉住。
- **实现者 4 个变异的复现**：「删 `tk-` 保留门」按 `-k shared` 两端都是 **7 败／93 过**，失败用例 = 整表＋六条未知版本借旧模板形向量（含本轮四条），与 §9.3 一致。「往返只解析、不比较原串」两端都只败 `legacy-fraction-zero-6-digit`；§9.3 写「1 败／6 过」但没记选择式，评审用 `-k "invalid or fraction or timepoint"`（选中 8 条）得 1 败／7 过——杀它的向量一致，分母无法从文档复现。

## 五、测试读数、D125、旧卡与 T217

全部经唯一互斥包装前台串行，一次一份，评审的全部 36 次调用（变异 26、实现者变异 4、其余 6）**等锁均为 0**（每次启动前另查过锁目录，输出里没有等待行）；`-p no:cacheprovider` 与 `PYTHONDONTWRITEBYTECODE=1` 均带，`--basetemp` 指向各副本内。解释器 `<venv>`（Python 3.12.10）。未跑全量套件。

| 组 | 范围 | 读数 | pytest 用时 | 起止（UTC，2026-12-04） |
| --- | --- | --- | ---: | --- |
| 父红 | `%TEMP%` 副本（`f8f8dc1`＋红提交四个测试侧文件）四文件，`--tb=no` | **92 败／283 过** | 5.55 秒 | 01:17:02–01:17:09 |
| 父红败因 | 同上，`--tb=line` | 92 败／283 过 | 5.24 秒 | 01:17:29–01:17:35 |
| 修后 | `%TEMP%` 副本（`5c2549c`）四文件 | **375 过** | 4.94 秒 | 01:17:36–01:17:42 |
| 顶整组 | 顶提交克隆：D125 四文件＋`test_prob_model_v2.py`、`test_prob_decision_v2.py`、`test_t237_4_acceptance.py`、`test_t237_1_p2v2_fixtures.py`＋守卫三件 | **678 过 3 跳** | 51.76 秒 | 01:26:41–01:27:34 |
| 间接两文件 | 顶提交克隆：`test_prob_day_cost.py`、`test_prob_label_end_of_data.py` | 216 过 | 1.55 秒 | 01:28:41–01:28:43 |
| 实现者变异 | 变异副本（`5c2549c`＋就地变异，跑完复原），4 次 | 见 4.2 | 各 < 1 秒 | 01:32:50–01:32:59 |
| 评审变异 | 同上，四文件，26 次 | 见 4.2 | 各约 5 秒 | 01:33:35–01:36:45 |
| 选择式核对 | `--collect-only`，1 次 | 16 条 | — | 01:33:23–01:33:25 |

顶整组逐文件：`test_opp_id_writer_switch.py` 10、`test_prob_decision_v2.py` 36、`test_prob_model_v2.py` 110、`test_prob_opportunity_id.py` 158、`test_prob_opportunity_report.py` 50、`test_repo_hygiene.py` 11、`test_t209_terminal_guard.py` 37、`test_t217_static_gate.py` 32 过 3 跳、`test_t236_sparse.py` 157、`test_t237_1_p2v2_fixtures.py` 29、`test_t237_4_acceptance.py` 48。D125 四文件小计 375，守卫三件 80 过 3 跳，与自报相同。3 跳都是 T217 的 ruff 用例（共享 venv 未装 ruff；标准库回退的 F401 守卫与 `git show` 钉死样例都真跑并通过）。

**D125 表**（`git grep -l -F -- '<名字>' tests/`，于顶 `80ba2b7`；并补查导入别名、模块限定调用与测试替身——两端测试都以裸名或 `sp.` 前缀调用，无 monkeypatch）：

| 函数 | 直接引用文件 | 间接或同名命中及理由 | 实际跑过的整文件 |
| --- | --- | --- | --- |
| `_in_opp_namespace`（两端模块私有） | 无 | — | 经调用方 `classify_opportunity_id` 的下列文件 |
| `_skip_leading`（两端新增私有） | 无 | — | 同上 |
| `classify_opportunity_id` | `tests/test_opp_id_writer_switch.py`（2 处）、`tests/test_prob_opportunity_id.py`（13）、`tests/test_prob_opportunity_report.py`（3）、`tests/test_t236_sparse.py`（20）；名字另见于装载器 `tests/opp_id_vectors.py` 与预期表 `tests/fixtures/opp_id_classify_vectors.json` 的说明文字 | `tests/test_prob_model_v2.py`（引 `opportunity_id_v1` 与读入口）、`tests/test_prob_day_cost.py` 与 `tests/test_prob_label_end_of_data.py`（只用到同名字段 `opportunity_id`）、`tests/test_t78_model_loading.py`（只 import `model_v2`，不触及机会串路径） | 前四个 375 过；`test_prob_model_v2.py` 110 过；两个同名字段文件 216 过；`test_t78_model_loading.py` 未跑 |
| `parse_legacy_opportunity_id`（研究端） | `tests/test_t236_sparse.py`（3） | — | 已跑（157 过） |
| `parse_legacy_opp`（生产端） | `tests/test_prob_opportunity_id.py`（导入 1、调用 2）；`-F` 另命中 `tests/test_t236_sparse.py` 3 行，全是 `parse_legacy_opportunity_id` 的前缀，该文件没有对本函数的调用 | — | 已跑（158 过） |

仓内没有第三份分类逻辑（`_skip_leading`、`lstrip()[:4]`、`[:4] == "opp:"` 只在这两处源码与 `model_v2.py:1580` 出现）；没有测试依赖旧拒因措辞。

**旧卡与严格层**：`tests/test_t237_1_p2v2_fixtures.py`（`tests/fixtures_p2v2/baseline_*` 等 v1 基准夹具）29 过、`tests/test_t237_4_acceptance.py` 48 过、`tests/test_opp_id_writer_switch.py`（真实写端切换与首批验收）10 过；严格 `Opportunity` 的四个入口对全部仿冒串拒（4.1）。

**T217 钉死五文件**：`src/mt5quant/validation/prob_mode.py`、`src/mt5quant/strategies/library/prob/level_decision.py`、`src/mt5quant/strategies/library/b6_vol_target_long.py`、`src/mt5quant/strategies/library/prob/situations.py`、`src/mt5quant/validation/events.py` 在顶 `80ba2b7`、main `e06573c`、直接父 `f8f8dc1` 三处 blob 全同（`49520a8e…`、`ce0b9541…`、`9130fb7b…`、`9c5c4f0b…`、`61e9e68b…`）。

## 六、文档核对

| 对象 | 结论 |
| --- | --- |
| S1 说明 §9 读数 | **属实**：直接父红 92 败／283 过、修后 375 过、守卫 80 过 3 跳均复现；基线与提交链与 git 一致；「独审（`2c767a8`）」是被审顶的祖先。 |
| §9.1 改动描述 | 属实（新 `_skip_leading`、`_in_opp_namespace` 改用它、措辞、空判；v1 路径、`_match_real_legacy`、桥与联结函数零改动）。**分类计数有误**：「18 条前导 × 形状、13 条混合／纯格式控制、4 条未知版本、1 条零微秒、3 条正对照」合计 39，而新增是 36 条；「混合／纯格式控制」实为 10 条（混合、重复、另一 Cc 共 7 条＋只有格式或控制字符 3 条）。 |
| §9.3 变异表 | **杀它的向量属实**：删 `tk-` 保留门 7 败／93 过精确复现；往返只解析的败因向量一致，但「1 败／6 过」的分母取决于未记录的 `-k` 选择式（评审的选择式下是 1 败／7 过）。 |
| §9.4 三个解释点 | **三点所述事实属实**，裁定见第七节。 |
| §9.5 D125 | 属实（`_in_opp_namespace` 无测试直接引用，调用方式未变）。 |
| `t236-c-interfaces.md` §3.3 日期勘误 | **与代码一致**：前导跳过集合、Mn／Me 与串中间不剥、原串上拒、命名空间外保留、空串与纯控制格式字符拒、`tk-` 版本段保留、时点须规范化回同一串、63 → 99、读入口对带完整键的仿冒串拒（原版把 BOM＋v1 读成 `LegacyOpportunity` 并可建桥——评审在父版副本上复现）、`legacy_opp_template` 只被 `verify_legacy_opp` 调用，逐条对上。一处用词偏满：「拒因措辞相同」只对头一句成立，破折号后两端各写各的（「既不是 `'opp:tk-v1:'<64 位小写十六进制>`，也不是已知旧记录格式 `'opp:{card_version}:…'`」对「既不是严格 v1 ID（`opp:tk-v1:<64 位小写 hex>`），也不是已知旧记录格式 `opp:{卡版本}:…`」），父版即如此，裁决要求的正是头一句。 |
| 提交说明 | `c6fad94` 写「补 35 条共用预期表向量」，实为 36 条（63 → 99）。 |

## 七、非阻断清单与三个解释点的裁定

**阻断：无。非阻断（按重要性）：**

1. **测试缺口：组合标记 `Me` 没有向量。** 裁决明文「组合标记 Mn／Me … 不加入前导剥离规则」，表里只有 Mn 一条。两端「多跳 `Me`」的变异（P2b、R2b）预期表逃逸 0、四文件 375 过；只有评审探针 `\u0488${V1}`、`\u20dd${V1}` 检出。实现本身合规。建议补 1 条 Me 向量（预期 legacy 原样保留）。
2. **裁决字面之外、非本次引入的残余面（提请 codex 知悉）。** 下列串渲染上像 `opp:` 起头，两端仍保留为 legacy 原串，连完整键可造成 `LegacyOpportunity` 并建桥；父版行为相同，返回值始终是原串，严格层对它们全拒，清洗不会产出合法 ID：(a) 起头字符不在跳过集合里——Mn（U+0301、U+034F、U+180F、U+FE0F）、Me（U+0488、U+20DD）是裁决明文排除；Mc（U+0903）、Cn（U+2065、U+FFF0）、Lo（U+3164、U+1160）、Co（U+E000）、孤立代理项（U+D800）裁决未提；(b) 被跳过的字符后面再跟一个不跳的字符——`\ufeff\u0301opp:tk-v1:<哈希>`、`\u0301\ufeffopp:x`；(c) 串中间的格式字符——`opp\u200b:tk-v1:<哈希>`、`o\u200bpp:tk-v1:<哈希>`（裁决明文「串中间的字符不加入前导剥离规则」）；(d) NFKC 窗口的角落——`opp⩴tk-v1:<哈希>`（`⩴` 是 U+2A74，渲染为 `opp::=tk-v1:…`），窗口取余串前 4 字符再折叠得 `opp::=`，判不进命名空间（裁决要求「沿用前缀的 NFKC」，父版相同）。是否另立跟进请 codex 定。
3. **§9.1 分类计数**：「13 条混合／纯格式控制」应为 10（见第六节）。
4. **提交说明**：`c6fad94` 的「35 条」应为 36（不得 amend，只登记）。
5. **§9.3 往返变异读数**未记 `-k` 选择式，分母不可复现；建议补一句。
6. **措辞表述**：「拒因措辞相同」只对头一句成立；另「命名空间内的拒绝统一写」覆盖的是严格分支的 71 条拒向量，v1 形坏哈希 10 条仍是哈希段措辞、空白类 6 条仍是空白措辞（两端一致、父版即如此，措辞各自准确）。
7. **登记与合入提示**：(a) `legacy_opp_template` 写／读不对称「另行登记」——本顶仓内只有裁决、S1 独审、§9、§3.3 四处「要登记」的提及，未见独立登记条目；(b) main 已前移到 `e06573c`，与本分支无重叠文件，`git merge-tree --write-tree e06573c 80ba2b7` 退出码 0，合并态回归未跑（归主会话）。

**三个解释点的裁定：**

| # | 自报解释点 | 裁定 | 理由 |
| --- | --- | --- | --- |
| ① | 只有格式或控制字符的串去前导后为空，按空白拒 | **成立（接受）** | 这是把父版的 `not value.strip()` 按新的跳过集合自然推广，方向只收紧；真实旧写端以精确 `opp:` 起头，不会产出这种串，而父版对单独一个零宽空格或 NUL 的处置正是「保留为 legacy、可建桥」，与本轮要关闭的漏洞同类。三条 `blank-only-*` 向量按 derived 标注、文档与 docstring 都写明，变异 P4／R4（空判回到 `strip()`）被这三条杀。它确是裁决字面「空串、纯空白继续拒绝」之外的收紧，建议 codex 在蓝图补一句（同 S1 独审对空串的建议）。 |
| ② | 组合标记 Mn 起头的串不进命名空间、原样保留为 legacy | **成立（按裁决字面）** | 裁决明文 Mn／Me 不加入前导剥离，命名空间外的非空白旧串原样保留；`legacy-leading-mark-mn-not-stripped` 钉住，变异 P2／R2（多跳 Mn）被它杀。返回的是原串，不可能变成合法 ID。残余面见上表第 2 项；Me 未被测试钉住见第 1 项。 |
| ③ | 未知版本四条在直接父上已经拒，列入回归，判别力由删保留门的变异证明 | **属实** | 纯父版副本与父红副本上这四条两端都拒（父版不符向量恰是 27 条漏收清单，不含它们）；删 `tk-` 保留门的变异两端由六条未知版本借旧模板形向量（原表 2、本轮 4）杀，真 pytest 7 败／93 过。 |

## 八、自报争议

1. **守卫的运行地点**：T217 与卫生守卫依赖 `git ls-files` 与 `git show <钉死提交>:<路径>`，纯 `git archive` 副本跑不了。为不碰工作树，评审在 `%TEMP%` 自建目录里 `git clone --no-hardlinks --no-checkout` 工作树后分离检出 `80ba2b7`，整组与间接两文件都在这份克隆上跑（克隆 `HEAD` = `80ba2b7`、porcelain 空、与顶无差异）。未建 worktree、未改任何 git 配置。
2. **一次内存试合并**：在工作树所在仓库执行过一次 `git merge-tree --write-tree e06573c 80ba2b7`（退出码 0）；它向对象库写了一个不可达的 tree 对象，不改引用、索引与工作树。
3. **记录文件名日期**按任务书取 12-03；评审实际 UTC 时段是 12-04 01:10 起。
4. **解释点 ①** 属裁决字面之外的收紧，虽判成立，仍建议 codex 确认（第七节）。
5. **未做**：未跑 `tests/test_t78_model_loading.py`（不引用被改名字，只 import `model_v2`；S1 独审单跑 149 秒）；未跑合并态；未跑 ruff（本机未装）；未访问生产根目录、终端、计划任务；未读真实行情、锁箱、留出段；未联网、未 `pip install`；未结束任何进程。
6. 本记录的卫生扫描在记录写定并暂存之后才跑，读数无法写进本文件，见最终报告。

## 九、执行过的命令与越界声明

**只读 git**（在 `<工作树>` 内）：`git rev-parse`、`git status --porcelain`、`git log`、`git show`、`git diff`（含 `--check`、`--stat`）、`git merge-base`、`git worktree list`、`git config --get`、`git grep`、`git count-objects`、`git archive`（带一次性的 `-c core.autocrlf=false`，只影响该次导出的换行，不写配置），以及第八节第 2 项的一次 `git merge-tree --write-tree`。对工作树的写入只有：新增本文件、`git add` 本文件、`git commit --only -- docs/reviews/2026-12-03-s1-followup-review-glm54.md`（提交身份用工作树现有配置）。入库前在工作树里经互斥包装跑一次 `tests/test_repo_hygiene.py`（带 `-p no:cacheprovider` 与 `PYTHONDONTWRITEBYTECODE=1`，`--basetemp` 指向 `%TEMP%` 自建目录），跑完再核 `git status --porcelain` 只有本文件的暂存行。

**临时目录**：只用了 `%TEMP%\s1fu-rev-glm54-20261204`（自建；内含纯父版副本、父红副本、修后副本、变异副本、顶提交克隆与评审脚本）。评审结束时只删除这一个目录。

**解释器**：只用 `<venv>` 的解释器；评审脚本只依赖标准库与副本代码（`mt5quant.prob.opportunity_id`、`mt5quant.prob.model_v2`、`scripts/research/t236/sparse.py`），以 `python -I -B -X utf8` 运行；pytest 只经互斥包装。

**越界：无。**
