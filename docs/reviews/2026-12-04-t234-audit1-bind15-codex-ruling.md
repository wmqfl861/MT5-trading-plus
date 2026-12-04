# 2026-12-04 · 裁决：T234 审核点① 第十五次——签准 `t234-impl` 固定顶 `453c98f`（代码与测试顶 `41ade323`）；第十四次三项阻断闭合、N1 通过；八项争议的裁定与「恢复路径核后重读」的下一轮修复任务书；真实合入 M1／M2 的做法、N9 任务书、D64 固定三批运行任务书（codex，`gpt-6.2-astra`，reasoning max，只读）

- **裁决者**：codex CLI，实际请求模型 `gpt-6.2-astra`、推理档位 max（`codex exec` 头部自报）；脱敏会话标识 `01a23ee4…a508`；请求时段 2026-12-04 02:31:17 – 2026-12-04 02:45:00 UTC（主会话系统时钟）。
- **对象**：`t234-impl` @ `453c98f815888ad5101c4aa7f45559485c061a33`；分支 CI #736（`bb0154d4`）、#738（`453c98f`）成功，#737 因 pytest 分片 3 达 40 分钟作业上限取消。codex 未参与任何实现与评审，未接触生产根、终端、计划任务。
- **签收留痕（D129）**：第二十轮实现者（执行子代理）与第二十轮独立复核人（另一执行子代理）的实际请求在用量表中均记为 `GLM-5.4`／`max`——实现者 156 次请求 2026-12-03 20:28:15–22:04:52 UTC，复核人 135 次请求 2026-12-03 23:09:20–2026-12-04 01:09:12 UTC（主会话核）。
- **入库**：2026-12-04 03:10 UTC（主会话；原文未改）。日志 §93、STATUS 同步。

## 裁决原文

**第十五次绑定签准 `453c98f815888ad5101c4aa7f45559485c061a33`。** 代码与测试顶为 `41ade323a6ac1b1da3f9a6aa1a380e6240e0c401`。第十四次的三项阻断均已按当时写明的判别条件闭合，N1 通过。D64 可以进入第一次真实合入。**固定第一批仍待 M1、M2 回归、M2 绿色 CI、真实 N9 签收和 N3 实体字节核齐备。**

## Q1　第十五次绑定

| 项目 | 裁定依据 |
|---|---|
| **B1　闭合** | 两个恢复入口共用原值整数列表核验和已声明归属核验。独审的 47 行中，30 行区分了父版与修后行为。第十四次点名的四例从两入口接受、正式恢复 `2→3→3`，变为两入口受控拒、`2→2→2`、检查点逐字节相同。合法登记对象、真缺 `shards` 时正式恢复首次 `+1` 重试 `+0`、五个负对照均保留。落点为 `runner.py` L781、L804、L820，正式对账在 `run_fixed.py` L1326。 |
| **B2　闭合** | `_load_d2_rows` 在 L1112 取得已核检查点行，库存、外条件归属、逐条件登记在 L1113、L1120、L1205 消费同一份行。完整批在 L1615 接门的返回值，子集在 L1617 走缺省自验。独审 B9 在门内和完整批均按原视图拒“应列 2 片”。诚实子集经 `main()` 实走，`N2-400-b3` 为 `False / PASS / allowed`，全域 `False`、rc=2、`batch_complete=False`，D2 账本字节相同。交错子集受控拒，返回对象和日志均未给出翻转的 claim。 |
| **B3　闭合** | `check_manifest_protocol` 恒核顶层五字段，嵌套 `protocol` 存在时再核其对象形态和内容。顶层缺驱动键、缺整表、登记 CRLF 哈希三例，即使带正确嵌套表示，两入口也都拒、零追加。诚实七键和两份一致的表示放行。旧六键材料仍可读取、合片，续算按身份漂移拒绝。落点为 `runner.py` L1892。 |
| **N1　通过** | 新用例逐行核实际 intent、attest、release、D2 的规范 UTF-8 字节、显式 LF、全文零 CR，并分别核 `prev` 和 D2 行内摘要。只回退 attest 写法时，M7 在 CR 断言红，M7b 在行体字节断言红。此处的真实 `write/check` 走工具 Python API。正式 `write --repo` 的合并态证据由 N9 交付。 |

三组直接父红为 **2／4／1**。独审修后定向组为 **9／5／1**，writer 组 3 过。全量记录为 T234 **336 过**，其中 runner 192 过含 E3，其余七文件 144 过。T217 在有历史的检出为 32 过 3 跳，hygiene 11 过。变异按实际强度登记，V8 等价存活，V8b、V8c 属拒点消息的弱判别，其中 V8c 只有官方用例读数。上述运行数来自实施与独审记录。本次审核另做了源码数据流核对、原函数内存判别和字节复算。

分支 CI 按主会话附记登记。`bb0154d4` 为 #736 绿。`453c98f` 的 #737 于 01:50 UTC 因分片 3 达到 40 分钟上限取消，同 SHA 的 #738 于 02:30 UTC 成功。T209 两文件只计隔离 CI，附记未给出逐文件通过与跳过数。

**可直接入库的绑定文字**

> T234 A4 纯合成预研审核点①第十五次签准 `t234-impl` 固定顶 `453c98f815888ad5101c4aa7f45559485c061a33`。代码与测试顶 `41ade323a6ac1b1da3f9a6aa1a380e6240e0c401`，说明顶 `bb0154d46e4ca6ebcbfbe32eed3ccbcf95f68a7b`，第二十轮独立复核规格 PASS、质量 PASS。按本裁决对象表，将签件 v2、方案 v4 及既裁附加条款绑定到六模块、固定驱动和 Holm 宿主。第十四次三项阻断闭合，N1 通过。恢复路径核后重读列下一轮修复，当前正式运行适用 D64 单写者约束。批准依序合入写端和锚工具。固定三批由 D64 在真实 M2 回归、绿色 CI、N9 签收、N3 实体字节核及同身份彩排条件齐备后启动。

## Q2　八项争议

| 项 | 裁定 |
|---|---|
| **① 已声明的归属** | **逐字段裁。** 只声明 `scenario` 就核条件，只声明 `stage` 就核阶段，两者皆缺时保留 `{sha256, keys}` 正例。显式 `null` 是一项声明，须拒。片摘要、角色及合法阶段的既有核验仍适用。 |
| **② 缺 `keys`** | **保留缺键视同 `[]`。** 它只与零成功键片相符。有成功键的片缺 `keys` 在集合比对处拒。显式 `keys: null` 在原值核验处拒。 |
| **③ 受控拒与严格类型** | **批准。** 非对象登记项给 `ProtocolMismatchError`。已声明阶段须为排除布尔值的整数，条件须为字符串。内存复核中，单独声明整数 `1` 放行，`1.0`、`true` 及 `scenario=null` 均受控拒。 |
| **④ 自验链与断言放宽** | **保留缺省自验及 `match="来源\|摘要不符"`。** 同一改片夹具仍须抛 `RuntimeError`，修后可在链核提前报“摘要不符”。恢复原始片后，同一用例还验证读回正常、同批重发幂等。`--only` 多做一次链核是这项读回保证的实际成本。 |
| **⑤ 对象同一性** | **本顶保留 `is`。** 测试 L5893 钉住 `d2_merged_rows` 就是门返回的对象，随后两行再核由它得出的 `d2_claim_ok`。V4 在这条断言上有独有判别力。以后若改为从已核内容复制，届时可以用“值一致、门后没有第二次读取”的可观测断言替换。 |
| **⑥ 嵌套形态与顶层五字段** | **批准。** 原生写端提供全部五字段。嵌套 `null`、数组和顶层缺 `rng` 均可受控拒。锚工具从顶层取驱动值，`write --repo` 再与实体比对。恢复入口还要核完整续算身份。 |
| **⑦ 协议数值相等** | **本签接受现行比较，登记协议演进事项。** 我用本顶原函数核得，`seed_base=20261201.0` 放行，顶层用该浮点、嵌套用整数也放行。当前固定种子值相同，计算使用受控代码的种子。今后新增可取 `0/1` 的整数字段，或将数值类型本身列入身份时，应在该协议版本启用前统一顶层、嵌套和片内比较，并覆盖布尔与整数边界。 |
| **⑧ 恢复路径核后重读** | **裁下一轮修。此项不阻本顶绑定、M1/M2 合入或单写者条件下的 Q5。** 独审已证实，本进程可能把对账完成键从 `[0]` 变为 `[0,1]`，也可能为未核认领追加 release。下一次链核能拒，但已经写出的发布凭据仍在。所给交错没有改变续算身份或对外十六键布尔值。 |

**⑧ 修复任务书**

1. 以本次固定顶作行为基线，另线交 GLM-5.4／max 实现。有清单路径须把 L1299 的已核内容贯穿候选登记 L1319 → L585、待发布选择 L1334 → L566 → L539。无清单路径也要贯通 L1292 的扫描与 L1295 的补发布，覆盖空目录和首批中断两态。
2. 同时处理追加端 L568 → **L678**。待发布集合来自已核视图，追加的 `prev` 也必须接在与本次核验相符的前缀上。写前发现前缀变化时，受控退出或重新从验链、对账开始。对已经失效的前缀，本进程追加量须为零。保留合法多条待发布的连续 `prev` 和重试幂等性。
3. 用独审 §8 既有 V0、V2、V1、V3、V5 作直接父版与修后对照，分别记录候选片、完成键、外部变化后的字节、本进程净追加及下一次链核。诚实待发布首次 `+1`、重试 `+0`。非法输入不得增加完成键或取得发布凭据。补无清单恢复对照，保留原键失败后成功、B1/B2/B3 和逐行规范字节回归。
4. 交 D125 引用文件全跑、runner 全文件含 E3、固定 SHA 的独立 D62 双栏复核及 CI。该修复若要用于正式运行，按改变后的驱动哈希另行绑定。当前三批继续使用本次签表及其真实合并态。

## Q3　真实合入

**确认第十四次 Q4 的顺序。** 所给 `e06573cd95249d8fd0e02bad2fe9790ed5b1a6e2` 本身就是 D127 批② B-1 的双亲合入。当前已核 `9ef6f1aa5c453774c6e2b6348bff9372d0e63912` 可从签出顶到达，尚不可从所给 main 到达。写端顶和工具顶也均尚未进入该 main。

1. **D64 建 M1。** 按 D129 将实现者与独审各自任务时段的实际模型、max 档及固定顶 CI 关联到签收记录。从执行时的 main 运行 `git merge --no-ff 453c98f815888ad5101c4aa7f45559485c061a33`。记实际 M1 完整 SHA 和两亲，第一亲为当时 main，第二亲精确等于本次签出顶。`git merge-base --is-ancestor 9ef6f1aa5c453774c6e2b6348bff9372d0e63912 M1` 须返回 0。两次合入均禁止 squash、rebase、cherry-pick 替代。
2. **M1 回归。** 在有真实历史的受控检出逐项核签表，跑 T234 八文件，含完整 runner 和 E3，以及 D125 在合并态新触及的全部完整测试文件、T217、hygiene。共享宿主 pytest 经互斥包装前台串行。T209 的 `test_t209_terminal_guard.py`、`test_t209_terminal_keeper.py` 在独立 Windows CI 交该 SHA 的实际收集、通过和跳过数。
3. **D64 建 M2。** 取得 **M1 本身**的绿色 CI，并核工具顶分支 CI 后，运行 `git merge --no-ff 1e8a68e0d7c74b1fefeb1d0e5c6547fc12cb568c`。记录实际 M2 两亲及两支可达性，依序应为 M1、工具顶。工具签出实现顶为 `87a337d9f0a9b859cc7315d6b404429fb8de7dba`，独审记录顶为 `81ab9e862cdb07cb14aa33145892139c08c9c328`。任一步有合并冲突、受控对象偏离或行为差异，先作差异复审，再推进。

## Q4　N9 任务书

**N9 的隔离集成取证由 GLM-5.4／max 执行。D64 负责派工、核实际模型、核真实 M2 与 CI、签收证据和启用工具。** `write --repo` 在 N9 中使用 M2 的真实写端和工具，输出落在独立沙箱。正式三批的运行权归 D64。

1. 在干净、带历史的真实 M2 检出上，用隔离运行目录和锚根。为同一情景原定 `rep=0` 产生一次可重试的首败，由现行写端认领、发布并生成原生材料。实际运行 `write --repo <M2检出> --run-commit <完整M2>` 留第一锚及两份快照。随后用新意图按原键成功发布。全程零测试侧协议转换。
2. 核第一锚身份后，实际 `check --run-dir <N9运行目录> --anchor <第一锚>`，取 `old_chain_prefix=true`、`d2_prefix=true`、`verdict=pass`。再实际 `write --repo` 留第二锚，最后以 `resource-table --anchors <该M2与run_id的锚子目录>` 出表。保留钉住 `9ef6f1aa5c453774c6e2b6348bff9372d0e63912` 的旧写端用例，不可达时保留失败。
3. 报告列两次尝试的原键、序号、状态、片名、摘要、墙钟秒数、各假设 `m_nz`、峰值内存、输出字节和来源锚。首败可在第一锚独立核回，第二锚保全两次尝试。工具按后锚补记同键，成表的 `row_source_anchor` 据实登记。工期只计唯一 `ok` 行一次。沿用 `S-3` 时，首段与最坏估算均为 `500 × 成功行实测秒数`。
4. 跑锚工具全文件和三守卫（hygiene、T217、T209，题定 T209 两文件只在隔离 CI）。在**同一 pytest 会话**依次跑锚工具、模块来源探针、原定 runner 13 例，与这 13 例单跑逐例对照，包含 `test_bind13_writer_canonical_lines_pass_anchor_write_and_check`。记录 `t234*` 模块来源和对象复原、`sys.path`、临时提取树及 `tracemalloc` 状态。交 M1/M2、两支可达性、两锚及快照、命令退出码、`check` 输出、资源表与表摘要、模块对照及 **M2 独立完整回归绿灯**。历史合成合并态 57 过仅列对照栏。

## Q5　D64 固定三批运行任务书

**启动时点沿用第十四次 Q5。** 本裁决完成“新顶重绑”一项。D64 在两次真实合入回归、M2 绿色 CI、真实 N9 签收、N3 实体字节核齐备后，使用**已验的干净 M2 检出**。即使 main 随后增加报告提交，正式运行身份仍取已验的完整 M2。

启动记录填完整 M2、新正式 `run_id`、Python／NumPy／pandas 版本、七键代码 SHA-256、签件 v2 SHA-256、种子基 `20261201`、实际检出和运行目录。三批共用同一身份，D64 单进程写入。核该检出的合成彩排记录，缺档时用独立彩排 ID 运行 `python $driver --rehearsal --run-id $rehearsalId`，取 `S-3`、`P1`、`A2-1000` 各 3 rep 的耗时、诊断、临时清单往返和续算接缝，小样本 `INCOMPLETE` 按预期登记。D67 的安慰剂端到端报告归真实开轮 A1。本次限 D122 的 A4 纯合成预研，锁箱与 G5 次数均不动用。

**N3 启动检查。** 以下为 D64 后续命令。`$M2` 取合并记录中的 40 位值，`$runId` 取新正式 ID，`python` 为本次受控解释器。示例从该检出根运行，`git show | python` 使用保留原生字节的管道，例如 PowerShell 7.4 及以上。

```powershell
$repo = (git rev-parse --show-toplevel).Trim()
$rel = 'scripts/research/t234/run_fixed.py'
$driver = Join-Path $repo $rel
$tool = Join-Path $repo 'scripts/ops/t234_review_anchor.py'
$sig = '0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af'
$signedDriver = 'b4d33c3ddee1fe0823c16d02c8de1204b86ea43cf8df5108e5b5a0c62c29d3d2'

if ($M2 -cnotmatch '^[0-9a-f]{40}$' -or (git rev-parse HEAD).Trim() -cne $M2) {
    throw '运行检出与签收的 M2 不符'
}
$eol = git ls-files --eol -- $rel
$blobId = (git rev-parse "${M2}:$rel").Trim()
$blobSha = (git show "${M2}:$rel" |
    python -I -B -X utf8 -c "import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())").Trim()
$workSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $driver).Hash.ToLowerInvariant()

$eol
$blobId
$blobSha
$workSha
if ($eol -notmatch 'i/lf\s+w/lf\s+attr/text eol=lf' -or
    $blobId -cne '46d1a6f08a2120aaa23799114843814a1dda221c' -or
    $blobSha -cne $signedDriver -or $workSha -cne $signedDriver) {
    throw 'N3 实体字节核未通过'
}
```

把四项实际输出填入运行记录。驱动应为 123,403 字节，CR=0、LF=2,130。若有物化漂移，换按属性全新物化的受控检出重核。当批 manifest 生成后，再将顶层 `code_hashes["run_fixed.py"]` 与 `$signedDriver` 对上。

**逐批执行与留锚。** `$n` 按 1、2、3 分别执行，批间完成独立只读副本移交。第一批 44 个负条件加 P1，共 45 条。第二批 27 条，P28 先行。第三批单列 A2-1000。片长 50，全批命令不带 `--only`。`$previousAnchor` 取独立结果审保存的、上一批实际 `write` 回执所对应的只读锚。

```powershell
$runDir = Join-Path (Join-Path $env:LOCALAPPDATA 'T234\runs') "${M2}-${runId}"
$anchorRoot = Join-Path $env:LOCALAPPDATA 'T234\review-anchors'
$anchorDir = Join-Path $anchorRoot "${M2}-${runId}"

if ($n -gt 1) {
    $old = Get-Content -LiteralPath $previousAnchor -Raw -Encoding utf8 | ConvertFrom-Json
    if ($old.batch -ne ($n - 1) -or $old.run_commit -cne $M2 -or
        $old.run_id -cne $runId -or $old.signature_sha256 -cne $sig -or
        $old.driver_sha256 -cne $signedDriver) {
        throw '上一批只读锚身份不符'
    }
    python $tool check --run-dir $runDir --anchor $previousAnchor
    if ($LASTEXITCODE -ne 0) { throw '上一锚的前缀核未通过' }
}

python $driver --batch $n --run-id $runId --signature-sha256 $sig
if ($LASTEXITCODE -ne 0) { throw '本批未完成，保留现场' }

python $tool write --run-dir $runDir --batch $n --run-commit $M2 --repo $repo --anchor-root $anchorRoot
if ($LASTEXITCODE -ne 0) { throw '本批留锚未完成' }
```

每批保存实际 `write` 回执、锚 SHA-256、manifest 与 D2 快照，交独立结果审另存只读副本。重复留证用新序号。第三批留锚后执行 `python $tool resource-table --anchors $anchorDir`，交表及其 SHA-256，核 `n_expected=73`、`missing_scenarios=[]`。恢复产生的多次尝试逐行保留，行数可大于 73。E3、N9 和彩排各用自己的运行材料。

## 绑定对象与哈希表

SHA-256 均指 Git blob 原始字节。两份 Python 实现、runner 测试、属性文件、父红档、说明、矩阵、独审记录和两个版本的锚工具均由本次审核复算。其余五模块、Holm、签件与方案的全值取自具名审核记录 §25.4，本轮逐提交改动统计及独审 §11 确认这些对象沿用。

| 对象 | 字节 | Git blob | SHA-256 |
|---|---:|---|---|
| `run_fixed.py` | 123,403 | `46d1a6f08a2120aaa23799114843814a1dda221c` | `b4d33c3ddee1fe0823c16d02c8de1204b86ea43cf8df5108e5b5a0c62c29d3d2` |
| `runner.py` | 106,882 | `ae75adfb64efb22d7792a47569dd5e86cc04dc83` | `917bc630afacd61e41c8839f506016c954acb49c934bdc68b4d03c3caa7baf5c` |
| `calendar.py` | 8,715 | `f0d1d047d21ea654e41f9047a25883f3381f370f` | `61fcfe20f510f79e6fc5dd629b2ced8aabe9810189d8861d14508de9a6978b02` |
| `generator.py` | 23,382 | `84c6ec62624797c5512d420068fdfa3332c20da6` | `d7b95d209fdd74358e845ca6f7c259c9315efbc6d6e0c4bf2610c757e802873d` |
| `matcher.py` | 13,874 | `b699d01d0bb7a21911c04f24c17af9b1094e0f18` | `b18a48181dac4f27dcc7be07941caba525a095742db105bfd762ed644b0bb30c` |
| `stats.py` | 20,827 | `afb8481d7fbe8ef6fee7564be48b4ae4f655e66e` | `fbf85325d7b1e1d4cf3e985e7a0d13eb1850190c71becabaa4b3eb31fca65e1f` |
| `gates.py` | 20,162 | `d9c252cdd5dfc007abbfad02bf6cb4bc9d154efb` | `61c6c40dfabdcfdefdfac3145aeb991441dc63c501b7d69dac4a92d038a227f9` |
| Holm 宿主 `prob_mode.py` | 25,211 | `49520a8e635d753c3663dd008fb80fa1323e46b7` | `30da71bda3281fad0aa281a16c826cca0964e52dd69d4d301a6e28b1bd0e7719` |
| 统计定义签件 v2 | 12,715 | `9c95172456dcf0c7bdf693cbc6b1fe7b6a04900d` | `0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af` |
| 纯合成方案 v4 | 104,905 | `1faea242be580efa84cc725e0ac3ef7dabb5334e` | `5fce6fad39b06f037a8703f0c6c6f14851b1103c01fc30f72d222073cc319f44` |
| `tests/test_t234_runner.py` | 307,822 | `724ebeb5f4ee537f15f3aae5dbaaf761185b7f27` | `6536a0e0057a6f9bb81ab14b31970e7afc3da75970837dcae5807058eb5131c5` |
| `.gitattributes` | 1,839 | `ae3bcbdf1ab13a42b6a38939a52526e812e773e8` | `11798f6cc30493983f5a8309475590585efff6db91cfa2ab8b21b2e66a8a2502` |
| 第十四次父红档 | 7,966 | `8f7216d8122b48f69d87fb32a2fd54ee951252ee` | `c4c3a6731b783034297df1c1683f9a31927ebd2a2132103b0b722d04675223c0` |
| 实现说明，含 §17 | 133,270 | `e69d131b7a72395bcb71573dedefcf95d3474685` | `5ebd3df408f6ebeb6cb27fc85a3d88505a5926b9acce033870f3393ce2e5a078` |
| 闭合矩阵 | 78,024 | `1488b8e2d53d062efe01698c3b1c54027ee70ac5` | `de07adfe2ea8f17481be3317f017717dc86e50bb67612b87c8eb66db4f54f527` |
| 第二十轮独审记录 | 45,716 | `c42b82df4fb20cd109afa6b906e72126b07e54c1` | `b4759fb2b5e28a7fa8f0604fcf441206d68cebf60007c1ac85b16eefc19722bb` |
| 锚工具，写端顶 `453c98f` | 41,049 | `90b9c8aa132b9242e6ff7b22efda8000a482369c` | `9f86f15924687b02cec8d1682b8229c8b9702d0b95df40765d602f1ab0f663b9` |
| 锚工具，待合工具顶 `1e8a68e` | 45,237 | `b8013b24e6b6a2e187f1bb5b7824a7d132c864fa` | `5021c8456dd581ffd4cb206299909574f73f4fa0b125990ca542dcb165e64e3b` |

提交归属有一处应订正。父红档随 `b1f4242`、`50ffedc`、`cf83f99` 分别增加 47、40、19 行。`ea699c0` 只增加说明和矩阵，`bb0154d4` 只订正说明。`453c98f` 单亲接在 `bb0154d4` 后，只增独审记录 232 行。

## 实际命令、读取范围与越限

以下同型命令合列，短 SHA 对应任务书中的完整 SHA。Q3–Q5 中的合并、回归、N3、留锚和运行命令均为后续任务书。

- `git rev-parse --verify '<453c98f完整SHA>^{commit}'`，以及 `git rev-parse '<完整SHA>^{commit}' …`，核全部 15 个指定对象。
- `git log --format='%H %P %s' --reverse c608be5..453c98f`、同范围的 `--shortstat` 及限七个具名路径的 `--numstat`，核父链与改动归属。`git log -1` 核 `e06573c`。对 `1e8a68e` 用 `git log -3/-8 --first-parent` 读工具提交说明，另用 `git log -6 --first-parent … -- scripts/ops/t234_review_anchor.py` 核工具历史。
- `git ls-tree -r`、`git ls-tree -r -l` 仅列 `453c98f`、`41ade323`、`bb0154d4`、`e06573c`、`1e8a68e` 的具名路径。`git merge-base` 核 main、写端、工具顶的两两合并基，均为 `93d9600ea304dd6027d2df0428a50eb742507c8d`。`git merge-base --is-ancestor` 核 `9ef6f1a` 对写端与 main，以及写端、工具顶对 main 的可达性。
- `git diff --no-ext-diff c608be5 41ade323 -- scripts/research/t234/runner.py scripts/research/t234/run_fixed.py`。`git show <指定SHA>:<具名文件>` 直接读取，或在单条输出后用 `rg -n` 筛选。内容范围为第十四次裁决、第二十轮独审、既有实施评审、父红档、实现说明、闭合矩阵、驱动、runner、runner 测试、锚工具、属性文件。蓝图从 `e06573c` 读取，先按标题限定 §7、§8，再筛条款。
- `python -I -B -X utf8 -c` 仅对上述 `git show` 输出用标准库在内存算长度、Git blob ID、SHA-256、CR/LF，截取具名源段，核 AST 调用关系，并抽取三个纯核验函数检查 JSON 类型与协议数值语义。首次用 `cmd.exe` 承载哈希管道时，`-c` 引号解析失败，该轮没有有效读数。已在 PowerShell 对全部十个对象重算成功。
- **D126 越限为零。** 无 `git status` 调用，无写入、检出、合并、联网、pytest、研究 rep 或锚工具 CLI 执行。未接触交易终端、计划任务、生产根或数据目录。
