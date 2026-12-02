# T237-5 第一段：P 线专用 v2 指纹与合成红测——实现说明（2026-12-02）

- **性质**：实现说明（第一段交付物之一）。只写本分支实际新增的三个文件（测试追加段、
  v2 指纹模块、本文档）与既有父档；不改 `scripts/live_runner.py` 与任何既有文件的既有行。
  全部输入为隔离合成夹具；没有读真实行情、锁箱、留出段或生产台账；没有联网、没有连终端、
  没有 `import MetaTrader5`；没有改 `src/mt5quant/prob/`、T217 钉死五文件、蓝图与 STATUS。
- **依据**：codex 12-02 并行开工裁决 `docs/reviews/2026-12-02-pline-parallel-codex-ruling.md`
  （T237-5 分段开工与三项验收）；12-01 开放问题裁决
  `docs/reviews/2026-12-01-t237-open-questions-codex-ruling.md` 第 9、10 项（v2 代码身份的
  版本化推导与 `opportunity_id` 统一的前置）；T237-7 独审
  `docs/reviews/2026-12-01-t237-7-review.md`；T237 规格
  `docs/research/t237-p2-offline-engineering-spec-2026-12-01.md` §2.2/§7（T237-5 行）。
- **分支与起点**：分支 `t237-5-v2-fingerprint`，起点 main 顶 `90829ea`（裁决基线 `b742ef1`
  之后的 main 顶；主工作区在开工时对被跟踪文件是干净的，另有一个并行 T234 线的未跟踪
  目录，本分支未触碰）。工作树为独立 `git worktree`。
- **提交清单**：
  1. `80a2403` —— tests/test_t78_model_loading.py 追加 T237-5 用例段（既有 703 行零改动，
     纯追加 641 行）+ 父版红档 `docs/reviews/probes/2026-12-02-t237-5-seg1-parent-red.txt`；
  2. `45df477` —— `src/mt5quant/strategies/library/prob/fingerprint_v2.py`
     （新模块，T237-4 策略 v2 同包）；
  3. 本文档（本提交）。
- **落点说明（D45/D62）**：任务书要求新模块放在 T237-3/4 的 v2 模型 schema / 策略 v2 代码
  所在的包里。T237-3 的 `model_v2.py` 在 `src/mt5quant/prob/`（D45 主会话独占，本段禁入），
  T237-4 的 `level_decision_v2.py` 在 `src/mt5quant/strategies/library/prob/`（D45 明文
  "研究角色可写、计入代码指纹"）——唯一同时满足"T237-3/4 所在包"与禁区约束的落点是
  后者，新模块为 `src/mt5quant/strategies/library/prob/fingerprint_v2.py`。新增该文件
  **不改变**任何既有策略闭包（无既有模块 import 它，`cards.strategy_files` 只沿 import
  收集），既有卡的 `strategy_sha` 与 T217 验收快照源集不受影响（测试回归证实，见 §4）。

## 1. v2 指纹算法规范（逐字可复算）

模块：`src/mt5quant/strategies/library/prob/fingerprint_v2.py`（推导版本标记
`FILES_VERSION_V2 = "v2-utf8-lf-text-1"`，进被哈希字节——推导规则变更即换指纹）。

**步骤**（对 `strategy_ref`（形如 `module:Class`）与六个实验上下文组件）：

1. **闭包收集**：`mt5quant.research.cards.strategy_files(strategy_ref)`（v1 同一函数，
   零改动复用）——策略类所在模块 + 传递 import 的项目内模块（真库外依赖如 pandas 不进）。
   `code_files_v2()` 返回空集即 `ValueError`（fail-closed，不静默退化为不含代码的身份）。
2. **逐文件 v2 文本哈希** `normalized_text_sha256(path)`：读原始字节 → **UTF-8 严格解码**
   （解码失败 `ValueError`，不静默退回字节哈希）→ `text.replace("\r\n", "\n").replace("\r", "\n")`
   → UTF-8 编码 → SHA-256（12-01 裁决第 10 项逐字规则）。
3. **文件键**：仓库相对 POSIX 路径——仓库根 = `mt5quant.__file__` 向上两级（`src` 的
   上一级）；`Path.resolve().relative_to(root).as_posix()`；越出仓库根的文件如实记绝对
   POSIX 路径（与 `gate._rel_key` 兜底口径一致）。同键去重（dict）。
4. **入口键** `strategy_entry_key(strategy_ref)`：`importlib.util.find_spec(module)` 定位
   策略类定义模块文件（不执行模块代码），同一第 3 步规则换算仓库相对 POSIX 键；找不到
   即 `ValueError`。
5. **六维组件**（语义与 v1 相同；任何组件变化 → 整体 sha256 变）：
   ```text
   components = {
     "code": {files_version, strategy_ref, card, entry_file, files, closure_note},
     "data": dict(bars_meta),
     "params": {"params": params, "model": model_dict},
     "features": sorted(features),
     "cost": {"cost_version", "sessions_sha"},
     "evaluator": {"sha": evaluator_sha|null, "bound": bool, ...},
   }
   ```
   `files` 可显式传入（`experiment_fingerprint_v2(..., code_files=...)`，供临时根/重放侧
   复算），缺省经第 1–3 步活算；闭包为空或缺 `entry_file` 即 `ValueError`。
   必填组件校验与 v1 同口径：`strategy_ref`/`card`/`cost_version`/`sessions_sha` 非空
   字符串，`bars_meta`/`params`/`model_dict` 非空 dict，`features` 非空字符串列表；
   `evaluator_sha=None` 记显式未绑定（不冒充覆盖）。
6. **整体指纹**：`sha256 = SHA-256(规范化 JSON(components))`，规范化 JSON = 键排序、
   紧凑分隔符、`ensure_ascii=False`、`default=str`（与 v1 `gate._canonical` 同规则）；
   返回 `{"run_id": sha256[:16], "sha256": sha256, "components": components}`。

**strategy_sha 三处核对** `verify_strategy_sha_v2(model=, strategy_ref=, fit_params=,
code_files=)`（装载/重放侧用）：

1. 闭包入口项 = `files[strategy_entry_key(strategy_ref)]`（即对策略类定义模块文件的
   v2 文本哈希复算；`code_files` 显式传入时以传入集为准）；
2. `model["strategy_sha"]` 必须等于入口项（不符 → `ValueError`，消息含 `strategy_sha`）；
3. `fit_params["__fit__"]["strategy_sha"]` 显式传入（非 None）时复算核对（不符 →
   `ValueError`，消息含 `__fit__`）；
4. 附带核对：`model["strategy_ref"]`（给了且不符 → 拒）；闭包为空或缺入口模块 →
   `ValueError`（消息含 `闭包`）。返回 `{"entry_file", "strategy_sha", "files",
   "files_version"}`。
5. 便捷函数 `strategy_sha_v2(strategy_ref)` = 入口文件 v2 文本哈希——与
   `LevelDecisionV2._default_strategy_sha()`（fit 缺省）同算法同源（测试钉住相等）。

**与 v1 六维指纹的关系**（`mt5quant.research.gate.experiment_fingerprint`，零改动）：

| 维度 | v1（原算法，不动） | v2（本模块） |
| --- | --- | --- |
| 文件哈希 | 原始字节 SHA-256（`read_bytes`） | UTF-8 文本、CRLF/CR→LF 后 SHA-256 |
| 文件键 | 绝对 POSIX 路径（`p.as_posix()`，根敏感） | 仓库相对 POSIX 路径（根无关） |
| 行尾 | 字节敏感（CRLF/LF 差异即变） | 规范化（LF/CRLF/CR 同一哈希） |
| 入口绑定 | 无单独入口项 | `entry_file` + 三处核对 |
| 推导版本 | 无标记 | `files_version = v2-utf8-lf-text-1` 进哈希 |
| 传递依赖 | 收齐 | 收齐（同一 `strategy_files`）；仅依赖漂移 → 整体变、入口项可不变 |
| 六维形状 | code/data/params/features/cost/evaluator | 相同（code 维内部结构 v2） |

**当前检出的实据**（`strategy_ref = mt5quant.strategies.library.prob.level_decision_v2:
LevelDecisionV2`，即 T237-4 策略 v2）：闭包 31 个文件（`src/mt5quant/prob/` 8 个、
`src/mt5quant/strategies/…` 13 个、`src/mt5quant/costs/` 8 个、`backtest/engine_a.py`、
`sizing.py` 等——与既有 P 策略经同一 `strategy_files` 解析的口径一致）；入口键
`src/mt5quant/strategies/library/prob/level_decision_v2.py`；入口 v2 文本哈希
`2e5dc97e317b48b781b98e7b872e2b4d108ad6afcbb8d524e91e9a45ae35db05`（= 该文件
`_default_strategy_sha()` 的值；该文件本身在本分支零改动，故此值在 main 与本分支一致）。
新增的 `fingerprint_v2.py` **不在**该闭包内（无既有模块 import 它）。

## 2. 与 T237 规格 §7 / 裁决条款的对应

| 规范要求（出处） | 落点 |
| --- | --- |
| T237-5 T78 离线装载 v2 分支、D118（规格 §7 表） | 本段不接线；红测以 xfail 钉住（§3、§4）；交接清单见 §6 |
| 逐文件文本哈希，CRLF/CR→LF（12-01 裁决第 10 项） | `normalized_text_sha256`（§1 步骤 2）；测试 `test_t237_5_seg1_v2_text_normalization_crlf_cr_to_lf` |
| 文件键 = 仓库相对 POSIX 路径（同上） | `_rel_posix_key`（§1 步骤 3）；`test_t237_5_seg1_v2_fingerprint_two_roots_and_line_endings` 断言键非绝对、无反斜杠 |
| `strategy_sha` = 闭包中策略类定义模块那一项（同上） | `verify_strategy_sha_v2` 核对 1+2（§1）；`test_t237_5_seg1_v2_strategy_sha_three_way_cross_check` |
| 显式 `__fit__.strategy_sha` 复算核对（同上） | 核对 3；同上测试 |
| 指纹继续收齐传递依赖；仅依赖漂移 → 整体变、入口不变（同上） | `code_files_v2` + `test_t237_5_seg1_v2_fingerprint_dependency_drift` |
| 不同检出根和行尾同一指纹（12-02 裁决验收二） | 同上两测试（两个临时根 + LF/CRLF 全文互换） |
| 已有 v1 六维指纹仍按原算法复算（同上） | `gate.py` 零改动；`test_t237_5_seg1_v1_six_dim_fingerprint_original_algorithm`（原始字节哈希、绝对路径键、行尾字节敏感、根敏感——钉既有行为） |
| T78 验闭包缺失（同上） | 拒载红测 `test_t237_5_seg2_missing_closure_rejected`（xfail 钉住）+ `verify_strategy_sha_v2` 的空/缺入口拒绝（研究侧已绿） |
| 未支持的 `v2a` 显式拒绝装成可决策策略（12-01 裁决第 3 项） | 拒载红测 `test_t237_5_seg2_unsupported_v2a_estimator_rejected`（xfail 钉住） |
| 预热声明不符拒载（12-01 裁决第 11 项；T237-7 已合入装载核对） | 拒载红测 `test_t237_5_seg2_warmup_declaration_mismatch_rejected`（xfail 钉住） |
| 装载期禁 `fit`、`with_model_v2` 新实例、逐字节一致（12-02 裁决验收一） | 红测 `…_v2_model_paper_offline_end_to_end`、`…_with_model_v2_new_instance_and_fit_free`、`…_paper_records_byte_identical_with_research_replay`（xfail 钉住） |

## 3. 测试清单与现状（tests/test_t78_model_loading.py 追加段）

命名前缀 `test_t237_5_`；夹具：`LevelDecisionV2T78`（V2 子类，常量与 T237-4 验收夹具
`LevelDecisionV2P2V2` 同形、strategy_ref 指向本测试文件）、`frozen_model_v2`（手写冻结
schema v2 模型，`build_model_v2` 构造即全量校验、全程无 `fit`）、`P978-v2` 合成卡、
T237-1 基准样例合成行情截至触发根 2114（bar 2113 触发 S1:A3，甲格过门）。

**第一段绿测（6 条，指纹实现提交后全绿）**：

| 用例 | 断言要点 | 现状 |
| --- | --- | --- |
| `test_t237_5_seg1_v2_text_normalization_crlf_cr_to_lf` | 同一文本 LF/CRLF/混合行尾同一哈希；非 UTF-8 拒绝 | 绿 |
| `test_t237_5_seg1_v2_fingerprint_two_roots_and_line_endings` | 两个临时检出根 + 全文 CRLF 化 → 同一整体指纹；文件键全为仓库相对 POSIX | 绿 |
| `test_t237_5_seg1_v2_fingerprint_dependency_drift` | 传递依赖（`prob/model_v2.py`）漂移 → 整体变、入口项不变；入口漂移 → 都变；闭包对真实检出逐文件复算一致 | 绿 |
| `test_t237_5_seg1_v2_strategy_sha_three_way_cross_check` | 入口项 == `model.strategy_sha` == 显式 `__fit__.strategy_sha` == `strategy_sha_v2` == 类缺省 `_default_strategy_sha`；错 sha/错 ref/空闭包/缺入口全拒 | 绿 |
| `test_t237_5_seg1_v1_six_dim_fingerprint_original_algorithm` | v1 原算法回归（见 §2 表）；父版即绿（钉既有行为） | 绿（父版即绿） |
| `test_t237_5_seg1_v2_online_fittable_refusal_precedes_artifact_reads` | v2 配置在线 fittable → 先于任何卡/模型读取返回 2，`release` 可见，无任何状态目录；父版即绿（main() 的拒绝与策略族无关，D118 首版行为，接线不得回退） | 绿（父版即绿） |

**第二段红测（10 条，全部 `@pytest.mark.xfail(strict=True, reason="T237-5 第二段：
live_runner 接线待机会 ID 统一后由主会话完成")`）**：

| 用例 | 期望行为（第二段落地后的断言） | 现状失败点 |
| --- | --- | --- |
| `test_t237_5_seg2_v2_model_paper_offline_end_to_end` | 临时根 + 合成 bars + 冻结 wald-v1 外层 v2 模型走 `--paper --dry-run --offline`：rc==0、触发根信号 −1、paper 卖单落账、装载期禁 `fit` | 现状 `模型策略预检失败：T78 冻结模型装载仅支持 LevelDecisionV1 策略族` → rc==2 |
| `test_t237_5_seg2_with_model_v2_new_instance_and_fit_free` | 装载经 `with_model_v2` 返回同类型新实例，SignalRunner 消费该实例，全程不触 `fit` | 同上（rc==2） |
| `test_t237_5_seg2_paper_records_byte_identical_with_research_replay` | 同一输入：paper 记录的 `last_decision.signal` == 研究侧重放触发根信号；记录的 `v2_run_sha256` == `run_to_jsonable` 规范 JSON 的 SHA-256 | 同上（rc==2） |
| `test_t237_5_seg2_wrong_card_rejected` | 错卡拒载，原因含 `card`，无副作用 | 同上（输出无该标记） |
| `test_t237_5_seg2_wrong_model_bytes_rejected` | 错模型字节拒载，原因含 `哈希`，无副作用 | 同上 |
| `test_t237_5_seg2_wrong_experiment_fingerprint_rejected` | 错实验指纹拒载，原因含 `experiment_sha256`，无副作用 | 同上 |
| `test_t237_5_seg2_missing_closure_rejected` | 闭包缺失拒载（rehash 也不行），原因含 `闭包`，无副作用 | 同上 |
| `test_t237_5_seg2_cross_schema_rejected` | v1 工件装 V2 策略拒载、不静默回退，原因含 `schema`，无副作用 | 同上 |
| `test_t237_5_seg2_warmup_declaration_mismatch_rejected` | `features.warmup_bars` ≠ 卡常量拒载，原因含 `预热`，无副作用 | 同上 |
| `test_t237_5_seg2_unsupported_v2a_estimator_rejected` | `estimator.name="v2a"` 拒装可决策策略，原因含 `v2a`，无副作用 | 同上 |

父版红档（`docs/reviews/probes/2026-12-02-t237-5-seg1-parent-red.txt`，本机路径已按既有
约定脱敏）：运行 1（标记生效）= 4 failed（全为 `ModuleNotFoundError: …fingerprint_v2`）
+ 2 passed（两条父版即绿）+ 10 xfailed；运行 2（`--runxfail`）= 10 failed，逐条核验
失败点均为「仅支持 LevelDecisionV1 策略族」的策略族检查（即接线尚未存在的点），
无收集错误、无夹具错误。

## 4. 三项验收的现状读数

- **验收一（合成冻结模型走真入口、v1 回归）**：v1 真入口既有 175 项用例在本分支全文件
  回归零失败（tests/test_t78_model_loading.py 全文件 181 passed + 10 xfailed，见 §5）；
  v1 六维指纹原算法回归绿
  （`…_v1_six_dim_fingerprint_original_algorithm`）。v2 走真入口的三条用例 xfail 钉住
  （§3 表）。
- **验收二（v2 逐文件绑定、根/行尾无关、依赖漂移变整体、三处核对）**：已绿——四条指纹
  用例（§3 表）在指纹实现提交后全部通过；`gate.py`/`cards.py` 零改动，T217 验收快照
  与钉死文件不受影响（守卫三件 49 passed + 3 skipped，见 §5）。
- **验收三（错卡/错字节/错指纹/闭包缺失/交叉 schema/预热不符/v2a 拒载；在线 fittable
  先于读卡与模型返回 2 且无副作用）**：在线 fittable 一条**现在就绿**
  （`…_v2_online_fittable_refusal_precedes_artifact_reads`，v1 修复已覆盖 v2 配置）；
  七条拒载 + 三条正路径 xfail 钉住（§3 表），等第二段接线后转绿。

## 5. 测试运行与读数（D125 互斥包装前台，一次一份）

| # | 命令（`pytest_one.py` 参数） | 阶段 | 读数 | 用时 | 等锁 |
| --- | --- | --- | --- | --- | --- |
| 1 | `tests/test_t78_model_loading.py -k t237_5 -v -ra --tb=short` | 父版红（标记生效） | 4 failed（全为 `ModuleNotFoundError: …fingerprint_v2`）+ 2 passed（两条父版即绿）+ 10 xfailed | 19.22s | 0s |
| 2 | `tests/test_t78_model_loading.py -k t237_5_seg2 --runxfail --tb=short -q` | 父版红（失败点举证） | 10 failed，全部失败在「仅支持 LevelDecisionV1 策略族」族检查点 | 17.64s | 0s |
| 3 | 同 #1 | 实现后绿 | **6 passed + 10 xfailed** | 23.24s | 约 14 分钟（T234 正式批、T236-b+守卫等并行线轮转持锁，未绕过） |
| 4 | `tests/test_t78_model_loading.py -q --tb=short` | 全文件回归 | **181 passed + 10 xfailed**（既有 175 条零回归） | 127.91s | 0s |
| 5 | `tests/test_t209_terminal_guard.py tests/test_t217_static_gate.py tests/test_repo_hygiene.py -q` | 守卫三件 | **49 passed + 3 skipped**，0 failed | 19.36s | 0s |
| 6 | `tests/test_research_gate.py tests/test_t237_4_acceptance.py -q` | v1 六维指纹回归文件 | **87 passed**，0 failed | 20.74s | 45s |

运行 1、2 的完整输出存父档 `docs/reviews/probes/2026-12-02-t237-5-seg1-parent-red.txt`
（本机路径按既有约定脱敏）。D125 grep：新增六个函数（`normalized_text_sha256`、
`code_files_v2`、`strategy_entry_key`、`strategy_sha_v2`、`verify_strategy_sha_v2`、
`experiment_fingerprint_v2`）在 `tests/` 的引用仅 `tests/test_t78_model_loading.py`
（已跑，#3/#4）；v1 指纹函数名 `experiment_fingerprint` 命中 `tests/p2v2_synthetic.py`
（夹具模块，非测试文件）、`tests/test_t237_4_acceptance.py`、`tests/test_t78_model_loading.py`
、`tests/test_research_gate.py`（均已跑，#4/#6；两个文件合计 20.74s，体量小）。

## 6. 哈希表（blob = `git rev-parse <提交>:<路径>`；原始字节 = `git show <提交>:<路径>` 的 SHA-256）

| 提交 | 路径 | blob | 原始字节 SHA-256 | 字节 |
| --- | --- | --- | --- | --- |
| `80a2403` | `tests/test_t78_model_loading.py` | `517976ab4864ec44f0048f4168f7ed9e3b282491` | `8dce44b0cb486439936bf1801456c37b2d216e59f42d3a2d540ee8cba67bcb66` | 61,355 |
| `80a2403` | `docs/reviews/probes/2026-12-02-t237-5-seg1-parent-red.txt` | `f3645e88508608c65c44039a5fd639280685de47` | `2556c4702f688d2199de8ece89dd1bf056bcb6ead4117b4473556b7ce7598952` | 19,796 |
| `45df477` | `src/mt5quant/strategies/library/prob/fingerprint_v2.py` | `e82432dc604fa2de1056b1e5585bd659cbf95337` | `b2d49cdbb3155db8b75a14afdfcad3bbf58de41e53df3b2e543727334f141294` | 14,492 |

参照（既有钉点，零改动）：`level_decision_v2.py` 的 v2 文本哈希（= `_default_strategy_sha()`
= 闭包入口项）`2e5dc97e317b48b781b98e7b872e2b4d108ad6afcbb8d524e91e9a45ae35db05`，
main 与本分支一致。

## 7. 第二段交接清单（主会话；机会 ID 统一后执行，单走 D118）

要改的函数：`scripts/live_runner.py::load_live_strategy`（现有 v1 分支零改动，新增
`schema_version == 2` 分流）与 `main`（无需改——fittable 在线拒绝已是策略族无关的前置）。
期望行为与对应 xfail 用例（用例名 → 要实现的行为）：

1. **分流**：模型字节哈希校验通过、`load_model_v2` 读出后按 `model["schema_version"]`
   分流：1 → 现有 v1 代码（零改动）；2 → 新 v2 分支。交叉 schema 两条都要拒：
   v1 工件到 V2 策略、v2 工件到 V1 策略（后者现有 v1 校验已拒，原因含 `schema_version`）。
   → `test_t237_5_seg2_cross_schema_rejected`（V2+schema1 方向，标记 `schema`）。
2. **族检查放行 v2**：v2 分支不再走「仅支持 LevelDecisionV1 策略族」，改走：
   `with_model_v2`（研究侧已实现的新实例协议）→ `validate_live_strategy` →
   `_check_exit_rules_consistency`（对齐 V1 出场一致性检查）。
   → `…_v2_model_paper_offline_end_to_end`、`…_with_model_v2_new_instance_and_fit_free`。
3. **逐文件绑定**：v2 分支装配指纹改用 `experiment_fingerprint_v2`（本分支模块）+
   `verify_strategy_sha_v2`（模型 `strategy_sha`、闭包入口项、显式 `__fit__.strategy_sha`
   三处核对）；`experiment_sha256` 的装配绑定同步换 v2 指纹（测试夹具
   `v2_experiment_sha` 现为 v1 算法占位值，转绿时改为 v2 复算）。
   → `…_wrong_experiment_fingerprint_rejected`（标记 `experiment_sha256`）；
   闭包缺失 → `…_missing_closure_rejected`（标记 `闭包`）。
4. **拒载语义**：错卡（卡↔模型/策略交叉核对，标记 `card`）、错模型字节（标记 `哈希`）、
   预热声明不符（`features.warmup_bars` == `FEATURE_WARMUP_BARS`，标记 `预热`）、
   `estimator.name != "wald-v1"` 显式拒绝装成可决策策略（标记 `v2a`）——全部
   `print("模型策略预检失败：…")` + 返回 2 + 无锁/心跳/意图/paper 状态（复用现有
   `assert_rejected_without_effects` 断言）。→ 对应四条 `…_rejected` 用例。
5. **记录一致**：paper 路径须把 v2 决策运行记录落在心跳 `last_decision` 里：
   `signal`（整数）与 `v2_run_sha256`（`run_to_jsonable(run)` 规范 JSON 的 SHA-256，
   规范化参数 `sort_keys=True, ensure_ascii=False, separators=(",", ":")`）。
   → `…_paper_records_byte_identical_with_research_replay`。
6. **不得回退**：在线 fittable 拒绝先于读卡与模型（`…_v2_online_fittable_refusal_
   precedes_artifact_reads`，现绿）与 v1 全部既有行为（全文件回归）。
7. **机会 ID 前置**（裁决放行边界）：接线开工前 T236-c 须已把 15 个 `trade_key` 字段
   统一写成 `opp:tk-v1:<SHA-256>`（生产端与读端一致）；本段测试与指纹不依赖该改动。

## 8. 可能仍有争议

1. **测试文件不是新建而是追加**：任务书写 `tests/test_t78_model_loading.py`（新），但该
   文件在 main 上已存在（703 行 v1 装载测试；规格 §2.2 明文把 v2 用例"延后至 T237-5"
   到该文件，12-02 裁决表也把它列为 T237-5 范围）。按裁决落点在文件末尾**纯追加**
   （diff 641 insertions / 0 deletions），既有行零改动；曾向用户求证未获回复后按推荐
   方案执行。若主会话认为应为独立新文件，迁移是机械的（追加段自包含）。
2. **v2 指纹闭包含整个策略库包**：`cards.strategy_files` 对 V2 引用解析出 31 个文件
   （含 `strategies/library/` 的 b1–b6/buy_hold——经包 `__init__` 链与 X-05 项目内
   绝对 import 规则收录）。这是 v1 同一解析器的既有行为（本模块零改动复用）；
   若日后要求 v2 闭包更窄（只收 prob 链），是 `cards.strategy_files` 的行为变更，
   归主会话/独立裁决，不在本段范围。
3. **`__fit__.strategy_sha` 核对的语义**：fit 对显式值只校验"非空字符串"，可能携带
   任意串；本核对在**装载侧**复算拒绝不符值（裁决第 10 项的"复算核对"按装载侧理解）。
   若要求 fit 侧也当场复算（拟合期拒绝），那是 `level_decision_v2.py` 的行为变更
   （D45 研究角色可写、但属既有文件改动），本段未做。
4. **`v2_run_sha256` 记录字段名**：`…_paper_records_byte_identical_with_research_replay`
   对心跳 `last_decision` 的字段名（`signal`、`v2_run_sha256`）是本段给出的具体契约；
   第二段实现若选择别的落盘形态，改测试断言即可（用例此时已由 xfail 转正）。
5. **占位装配指纹**：v2 夹具的 `experiment_sha256` 现用 v1 六维算法复算（占位）；这是
   红相下让配置合法可装载的最小选择，第二段按 §7.3 换 v2 绑定。

## 9. 未做

- `scripts/live_runner.py` 与一切 D118 路径零改动（第二段，主会话）。
- 未实现 v2 装载分支本体、未实现机会 ID 生产/读取统一（T236-c 前置）。
- 未改 `src/mt5quant/prob/`、`level_decision_v2.py`、`gate.py`、`cards.py`、蓝图、STATUS、
  T217 钉死文件与任何既有文件的既有行。
- 未跑全仓回归（D125 只跑点名清单）；未推送、未合并、未改 git 配置。
- 未读真实行情/台账；未联网；未连终端。

## 10. 执行过的命令与越界声明

命令清单（同类合并；全部只读或本分支工作树内写入）：

- `git -C <主工作区> status --porcelain`、`git rev-parse HEAD`、
  `git worktree add ../t237-5-v2-fingerprint -b t237-5-v2-fingerprint main`（起点核对后建树）。
- `git show --stat cf061b4`、`git log`（main/t237 提交定位）、`git show <ref>:<路径>`
  （读规格、裁决、`gate.py`、`cards.py`、`model_v2.py`、`level_decision_v2.py`、
  `live_runner.py`、既有测试与夹具——`live_runner.py` 只读理解 T78 入口）。
- `pytest_one.py` 六次（§5 表；互斥包装前台，一次一份；#3 等锁约 14 分钟未绕过）。
- stdlib AST 检查两次（本分支改动的 .py：测试文件与指纹模块；E9/F401/F821 近似全 CLEAN）。
- 脱敏脚本一次（父档采集输出按既有父档约定替换本机路径后入库）。
- `git add`/`git commit` 三次（三个交付提交）；`git rev-parse`/`git show | sha256sum`
  （§6 哈希表）；`grep`（D125 引用清单）。
- 临时文件：父档采集与脱敏脚本均在 `%TEMP%` 自建，按确切路径删除（已清）。

本段没有越界：pytest 全部经互斥包装前台串行（一次一份），未结束任何非自身启动的进程
（锁持有者只读查询，未干预），未使用 D124 禁止的任何终止手段；文件层收尾只清本段
自建的 `%TEMP%` 路径；未推送、未合并、未改 git 配置；主工作区零写入。
