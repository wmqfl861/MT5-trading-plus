# 2026-12-01 · 裁决：T234 审核点 ① 的绑定（第三次）——对 `24a8635` **仍不签**（正常分片会被错误拒绝进入第二段、原生 manifest 无法用于续算、跨档停止重复封存已完成的 rep；另：跨调用重跑、清单漏停止键、schema 分支未实现、完整 Holm 结果仍可伪造、真值泄漏视图与日历日期唯一性无停止校验、基类 `SealedStop` 与 Holm blob 读取的 `RuntimeError` 落入通用 except、抽样向量全 NaN）（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：实现者按第二次绑定裁决做完第五轮（方案 §5.4 停止路径系统扫 A–E），主会话请 codex 把签出绑定到 `24a8635`。
- **审核基线**：分支 `t234-impl` 的 `24a8635da6c42cde8dcfbe248b57c68852412930`；签件 v2 `0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af`（blob `9c951724…`）。
- **方式**：`codex exec`，只读。下面是裁决原文（本机路径已去掉），之后是主会话按裁决做的事。
- **关系**：续 `docs/reviews/2026-12-01-t234-audit1-bind2-codex-ruling.md`。

## 裁决原文

A4 审核点①对提交 `24a8635da6c42cde8dcfbe248b57c68852412930` 与签件 v2（Git blob 原始字节 SHA-256 `0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af`）的统计定义绑定**仍不签**，固定运行暂缓：正常分片会被错误拒绝进入第二段，原生 manifest 无法用于续算，跨档停止还会重复封存已完成的 rep。

| 上轮七项 | 裁定 | `24a8635` 上的核对结果 |
|---|---|---|
| ① 写片归一碰撞、`fill_missing` 输入重跑 | **上轮两个反例闭合，跨调用重跑仍须改** | `write_shard` 在赋值前拒绝 `0` 与 `"0"` 碰撞。`fill_missing([7,7])` 在首个 rep 前抛 `ValueError`。但同一阶段先后两次传 `[7]` 时，第二次不查磁盘上的已完成键，会重算并追加另一片，到阶段核账才发现重复。见 `runner.py:442`、`:645`、`:703`。 |
| ② 阶段清单认定有效分片 | **原列检查大部闭合，全部尝试键仍须改** | 两种清单都核片头条件、阶段和协议。`stage_inventory` 拒绝跨片重复完成键，也能抓住上一轮的首段 `failed_reps=[500]`。但它只取 `records ∪ failed_reps`，遗漏 `stop_records` 和资源里的停止键。首段完成 `0…499`、另有停止键 `500` 时仍可报 `missing=[]`。它也不核记录内的 `scenario/rep` 和片头区间。现有测试就把内部 `rep=0` 的记录写在键 `2`、`10` 下，声明区间还是 `[0,3)`。见 `runner.py:796`、`:855`、`:868`，`test_t234_runner.py:520`。 |
| ③ 整数资源键、空资源表 | **整数键往返闭合，schema 分支未实现** | `{2,10}` 先转字符串再自哈希，读回一致。`resources_schema=1` 只在写端出现，读端仍是 `if resources:`。新片即使有成功记录，传 `resources={}` 仍跳过索引核对。另有 `2` 与 `"2"` 两条资源会在字典推导中静默覆盖。须在转换前查碰撞，按 schema 核齐成功、失败、停止三类尝试。见 `runner.py:448`、`:466`、`:812`。 |
| ④ 固定名覆盖、并发排他 | **同名不覆盖闭合** | 固定名和补片最终都走 `open(path, "x")`。两个写者即使同时选中同一名字，也只有一个能创建文件。竞争失败者收到 `FileExistsError`，当前没有自动重选名字。见 `runner.py:477`、`:691`。 |
| ⑤ 方案 §5.4 停止路径 | **未闭合，阻断** | 已修复非有限月和的旧反例。仍有确定性错误落入普通 `failed`、一次跨档停止写两片、续算凭据不能往返，以及合法升级被拒。逐条结果见下表。 |
| ⑥ `positive_reps_from_run` 缺损输入 | **上轮两个显例闭合，完整 Holm 结果仍须改** | 原始记录数和唯一假设 ID 全集已按注册表核验。P5 只剩 h1 会拒，缺 `family.rejected_ids` 也会拒。H=1 正确取唯一记录的 `rejected`。但 H=4 的四条记录齐全时，仅给 `family={"rejected_ids":["h1"]}` 就会计检出，即使没有任何调整后 p 值。若误存为字符串 `"h10"`，成员测试同样会把 h1 计为检出。须核调整值覆盖原 H、值有限且在概率范围内、拒绝 ID 为合法集合并与调整值一致。见 `runner.py:364`、`:379`、`:383`。 |
| ⑦ A-2 整张配对表的占用 | **闭合** | `match_a2` 先把每对加入 `res.pairs`，再分别归入 `removed/retained`，返回前对完整 `res.pairs` 逐端检查 `(日期索引, 小时)`。所以被剔除的跨月对也受检。同一日期 13 时作对照、17 时作触发合法，复用同一时槽会抛错。实现时序是分类后、统计前检查，覆盖的是剔除前全集。见 `matcher.py:65`、`:243`、`:268`。 |

### 方案 §5.4 停止路径

| 方案列明的原因 | 实际路径与裁定 |
|---|---|
| 输入越界、缺条件、重复 rep | 未知条件和非空合法阶段内的越界整数键在开跑前抛 `SealedStop`，同批重复键在开跑前抛 `ValueError`。这些预检位于 `seal()` 之外，不产生持久停止凭据。另有 `int(-0.5) == 0`，越界的非整数输入可变成合法 rep。`fill_missing` 也不查该次调用前已经封存的停止或成功键。全批缺条件仍须核**实际交付的条件集合**，`manifest.conditions` 自动列出 73 个预期条件不能证明交付齐全。见 `runner.py:639`、`:647`、`:978`。 |
| 真值泄漏、日 ID 冲突 | 正常 A-1 调用只传 `flags/band`，A-2 只传 `flags`。但匹配器入口接到夹带真值的视图会继续，现有测试甚至直接传入 `truth_latents` 并期待成功返回。正常日历生成器产生递增工作日，但 `Calendar` 不验日期唯一，按索引占用也发现不了两个索引对应同一 UTC 日期的冲突。这两条仍缺异常输入的停止校验。见 `generator.py:380`，`matcher.py:93`、`:195`，`calendar.py:69`，`test_t234_matcher.py:245`。 |
| 跨档、对照复用、角色占用 | A-1 跨档计数大于零会抛 `InvalidStop`。两种匹配器都对全表核占用，A-1 助手仍漏掉单对内 `t_idx == c_idx`，因为两端检查完才加入集合。跨档封存还有实际控制流错误：若 rep 1 成功、rep 2 跨档，内层先 `seal(stop_records=…)`，上抛后外层 `except InvalidStop` 再 `seal()`，于是两片都有成功键 1，第二片没有停止记录。rep 3 确实不执行，但阶段清单随后报重复。停止 rep 的实测峰值也被丢弃，正常生成的停止资源只有 `status/reason`，缺墙钟、峰值和输出字节数。见 `matcher.py:55`，`runner.py:237`、`:592`、`:710`、`:724`。 |
| 非有限结果、输入或核算异常 | `[NaN,1,1,1,1]` 现在在比较前抛 `ValueError`。Holm 的非有限 p、容斥失衡等 `ValueError` 会转成 `SealedStop`，封存一次并中止。**仍会被通用 `except` 吃掉的包括下层直接抛出的基类 `SealedStop`，以及 Holm 路径读取受控 Git blob 失败时抛出的 `RuntimeError`**，它们会记普通 `failed` 后尝试下一 rep。数值检查也只覆盖输入月和。抽样向量仅验形状，若 14 个正月和配上形状正确、元素全为 NaN 的向量，比较全假，仍会给出 `p=1/10001`。单 rep 的输出序列化仍允许 NaN，片末严格 JSON 对其他非有限输出也可能发现过晚。见 `stats.py:90`、`:112`、`:157`、`:189`，`runner.py:592`、`:611`、`:621`。 |
| 哈希不符、中断续算、受控版本变化 | `load_shard` 会验分片自哈希，已有且同键的错误 rep 指纹会被抓到，所扫描分片内有 `stop_records` 也会阻断。**原生 manifest 往返必败**：`build_manifest` 将种子、版本、RNG、软件和代码哈希平铺，`resume_plan` 却要求顶层 `manifest["protocol"]` 等于协议字典。测试手造了带该键的 `good`。省略 manifest 又会跳过方案与 Holm 对账。即使手补该键，续算也不比原 manifest 的分片名、SHA、已完成集合及运行身份。删除一个指纹会因 `if rep_str in fps` 跳过，丢掉原清单已登记的片会变成待补项，同时改记录、指纹和自哈希也缺少原摘要对照。`completed.update` 还会吞掉重复键，停止检查仅限本次选中的片。**现接口不足以判定续算无漂移。** 见 `runner.py:542`、`:552`、`:564`、`:572`、`:960`，`test_t234_runner.py:666`。 |
| 容量不足、固定样本、两段升级 | 容量不足已有独立记账，正端主分母固定 200，S-3、S-4 的第二段范围为空。对这两项传非空追加键，当前会先在 `min(expected_keys)` 对空集求值，测试仅要求任意 `ValueError`。更严重的是，正常可追加条件也无法升级。`merge_shards` 返回每个 rep 的外层包，`fill_missing` 原样送负端门，门函数却在顶层查 `m_nz/rejected/not_testable_struct`。正常包的这些字段在内层，因此全部被读为结构不可检。以首段 **20/500** 为例，点估计 **4%**、单侧 CP95 上界 **5.759556%**，应为 `extend`。实际接线得到 `n_testable=0`、`stage1_decision="na"`、`NA_struct`、`stage=1`，继而拒绝追加。须由受控接口把单假设结果或完整负族 Holm 结果转换为每 rep 一条的门输入，首段与终局共用，并显式核 `stage1_decision == "extend"`。见 `runner.py:262`、`:652`、`:668`，`gates.py:322`、`:344`、`:370`。 |

### Git 对象与实现说明

九项均从 `git show t234-impl:<路径>` 的二进制标准输出计算 SHA-256，并用原始字节重算 Git blob 对象 ID，与完整目标提交的树逐项比对。

| 受控对象 | 字节数 | 原始字节 SHA-256 | Git blob 对象 ID |
|---|---:|---|---|
| `calendar.py` | 8,346 | `8fe871a205451a7fd39f8f0a2c6bf35e4b3e5258369800eccb909f2e867f8a26` | `1a0de716ccc594c34dcafa3d72ea820bdf6db3f7` |
| `generator.py` | 23,382 | `d7b95d209fdd74358e845ca6f7c259c9315efbc6d6e0c4bf2610c757e802873d` | `84c6ec62624797c5512d420068fdfa3332c20da6` |
| `matcher.py` | 12,866 | `114f3066a739ac663b5e0864f0a5f19099f58d145136f2c3310c8e00b0795363` | `df7c5f62ce2d274925c11f10c03cf5ded215429f` |
| `stats.py` | 19,572 | `fd971506f5293f87d963c512dfaf98b7f0b73bd9e4059a3eae085dbb8af40a18` | `6d67a573458836cfdcbaab08ead173d18d144784` |
| `gates.py` | 20,162 | `61c6c40dfabdcfdefdfac3145aeb991441dc63c501b7d69dac4a92d038a227f9` | `d9c252cdd5dfc007abbfad02bf6cb4bc9d154efb` |
| `runner.py` | 51,968 | `c13600a908f46c75297ba4dded0c57ca3db0ef160b407edc380cfea31693c7e2` | `dda260c200d27b31abdea3b3cfa2a229aaaf52bc` |
| Holm 宿主 `prob_mode.py` | 25,211 | `30da71bda3281fad0aa281a16c826cca0964e52dd69d4d301a6e28b1bd0e7719` | `49520a8e635d753c3663dd008fb80fa1323e46b7` |
| 方案 v4 | 104,905 | `5fce6fad39b06f037a8703f0c6c6f14851b1103c01fc30f72d222073cc319f44` | `1faea242be580efa84cc725e0ac3ef7dabb5334e` |
| 签件 v2 | 12,715 | `0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af` | `9c95172456dcf0c7bdf693cbc6b1fe7b6a04900d` |

- **§1、§9 的八个数值已同步。** 六模块、Holm、方案均吻合。方案完整哈希尾部是 `cc319f44`，题述缩写 `…f9f44` 有一字误。签件 v2 与 `b1e2b38` 是同一 blob。§9 第 466 行仍沿用上轮“stats 未变”的说明。§1 第 12 行称 `__init__.py` 也入 manifest，实际 `MODULE_NAMES` 只含表中六模块。
- **§5b 仅部分同步。** `FAILURE_CONVENTION` 和说明都已改用 `stage_inventory.missing/n_missing` 及各片 `failed_reps_sealed`。前者是当前阶段缺口，含尚未尝试的键，后者是该片确实发生过的失败。§5b 第 419 行所称的 schema 分支没有读端实现，第 415 行所列四项资源在封存停止路径也不齐。

### 提交、红档与 CI 取证

- `b1e2b38` 后先有仅改审核②记录的 `9eaf446`。`4a79b32` 实改三个测试文件，新增 19 个测试函数。`adc9b37` 落红档、`runner.py` 和测试变更。`e4db21b` 改匹配器、统计模块、说明及测试，该提交没有改 `runner.py`。`2bc752e` 将测试里的未用解包变量改为 `_`。`24a8635` 只刷新 §1 的 stats 哈希行。中心化协方差代码已在父基线中，本增量对 `stats.py` 的修改是非有限月和检查与 Holm 哈希路径。
- 六个测试文件的 AST 静态计数确为 **146 → 165**。红档末行确为 **18 failed / 147 passed**。19 个新增测试中，逐 rep 指纹测试没有出现在实际 `FAILED` 清单里。红测版重算分片自哈希时把旧 `sha256` 也算进去了，外层 `load_shard` 就能抛出测试期待的 `ShardHashError`。`adc9b37` 才修正这个构造。目标版已有“指纹值错误”的判别用例，仍欠“指纹键缺失”和“与原 manifest 登记的摘要不同”。
- 工作流确实向仓库根写 `pytest-output.txt`。六个相关测试已接入临时干净检出，子进程从该检出导入，脏树反例也在临时检出内做。`run_identity()` 与 `b1e2b38` 的函数 AST 相同。原未用的 matcher 导入已删，但目标树 `test_t234_runner.py:636` 还有一条函数内未使用的 `t234stats` 导入，仓库启用了 F401 且该文件没有豁免。这是静态发现，本轮没有查询 CI 状态，也没有把实现者报告的六条通过计作独立复跑。

**复送时，最有判别力的证据是三条正常入口链。** 第一条用实际分片的嵌套结构，让应追加的负端首段走通到第二段，并让应通过、应失败的首段各自停在首段。第二条把 `build_manifest` 的原样落盘读回值交给 `resume_plan`，同身份可续，已登记片丢失、摘要变化、指纹缺项或已有停止凭据均被识别。第三条在已有成功 rep 后触发跨档，核出恰一份含完整资源的停止片、此前成功键各一份、下一 rep 无尝试。上一轮五点固定运行指令须待重新绑定后启用，编排脚本手拼 `protocol`、省略原 manifest 或另写统计门都不能消除本次阻断。

### 实际命令与限制

- 本地非交互执行了 `git rev-parse --show-toplevel`、`git rev-parse --verify refs/heads/t234-impl`、`git for-each-ref`、`git ls-tree`、`git ls-tree -r --name-only`，以及对路径输出的 `rg -i` 筛选。
- 执行了 `git log --oneline --no-decorate b1e2b38..t234-impl`、`git log --reverse --format=… --name-status b1e2b38..t234-impl`、`git log --all --format=… -- <裁决路径>`、`git diff --no-ext-diff --no-textconv`，核对提交范围、文件清单和指定文件差异。
- 正文读取用 `git show t234-impl:<路径>`。两份历史裁决不在目标树中，分别以 `git show 58ed18f8…:<路径>`、`git show ade963c8…:<路径>` 读取。父版源码和红测版测试用 `git show b1e2b38:<路径>`、`git show 4a79b32:<路径>` 比对。
- 执行了 `python -I -B -X utf8 -`，只用标准库在内存中复算哈希、Git 对象 ID、AST、CP 上界及表中小型反例。脚本内 Git 调用带 `--no-optional-locks`。结束时复核分支顶仍为 `24a8635da6c42cde8dcfbe248b57c68852412930`。

**未越出限制。** 未改任何文件、索引、工作树或分支，未提交或检出。未下载、联网、连接 MT5 或交互终端、操作计划任务、打开行情数据。未运行项目模块、pytest、lint、任何 rep 或矩阵负载。
