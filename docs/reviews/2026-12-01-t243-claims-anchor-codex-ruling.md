# 2026-12-01 · 裁决：T243（B2 留出段生产领取表与库外锚）的设计——**有条件通过**（建表位置与 DDL 同意、改建表与复核方式；库外锚脚本、模块与 `docs/ops/b2-holdout-claims.md` 同意、改验锚与中断协议；刷新台账锚限于同一停写窗口；送签须有独立留存；发放改为独立裁决、经唯一保管入口执行；恢复演练六类补足并发与中断）（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：主会话按 A1 预审 B 节第 4 步与 C 节 T243 行提交了设计提案（六点），请 codex 逐点裁决。
- **审核基线**：main `8659b47`（只读代码与文档；未打开正式台账与行情）。
- **方式**：`codex exec`，只读。下面是裁决原文（本机路径已去掉），之后是主会话按裁决做的事。
- **关系**：续 `docs/reviews/2026-12-01-b2-a1-prereview-codex-ruling.md` B 节第 4 步。

## 裁决原文

**T243 设计有条件通过。** 主会话可按下列裁决做沙盒演练、建生产空表并送签。生产初锚回执和针对具体 `claim_id` 的一次放行分别签发，本次只签设计裁决。

## 1．逐点裁决

| 项 | 裁决 | 主会话应落实的条件 |
|---|---|---|
| 1．建表 | **同意位置和 DDL，改建表与复核方式。** | 在登记的唯一生产主树中，以 SQLite URI `mode=rw` 打开**已存在**的 `data/research/ledger.sqlite`，一致备份后，在一个 `BEGIN IMMEDIATE` 事务内执行原 `_CLAIMS_DDL`。用独立 `mode=ro` 连接验空表。SQLite 会去掉 `IF NOT EXISTS`，应与同版本 SQLite 在 `:memory:` 执行原 DDL 得到的 `sqlite_schema.sql` 比对。`Ledger(create=False)` 仍执行 schema 和迁移，`OfficialTrialLedger._claims()` 会懒建表，两者都不适合作为建表或查验入口。生产领取入口遇到缺表必须停止。 [原 DDL](src/mt5quant/research/iterate/official.py:61) · [同库懒建表](src/mt5quant/research/iterate/official.py:262) · [Ledger 构造行为](src/mt5quant/research/ledger.py:445) |
| 2．领取表库外锚 | **同意新增所提脚本、模块和 `docs/ops/b2-holdout-claims.md`，改验锚与中断协议。** | 空表写初锚，领取、发放、结算各写一条完整状态锚。当前 B2 的固定身份终生只准 **0 或 1 行**，失败也保留原行。每次动作前先在独立保管域持久登记操作，动作后固化新锚头。普通 `--verify` 要求当前领取表与最新已确认锚完全相符。同一行出现过、但状态比锚多走了一步，也应报“未锚定”。现有代码已明确直接删行可以重新领取。 [已声明的缺口](src/mt5quant/research/iterate/official.py:25) · [A1 预审第 4 步](docs/reviews/2026-12-01-b2-a1-prereview-codex-ruling.md:46) |
| 3．刷新原台账锚 | **同意，改“同刻”为“同一停写窗口、同一逻辑状态”。** | 刷新前后各跑一次原 `--verify`。新锚须记录三表各自的 `rows/head/events≤`。原脚本从取链头到取事件高水位分多条 SQL 执行，写锚路径没有显式 `BEGIN`。两份文件各记真实 UTC，以状态和锚哈希对接。普通前缀核验失败就停，T243 不自动走 `--accept-rechain`。T151、T188 均有加列后重算 `runs` 链的代码，不能预判生产必过。 [取链头](scripts/ledger_anchor.py:521) · [写锚与事件高水位](scripts/ledger_anchor.py:568) · [迁移与重封依据](src/mt5quant/research/ledger.py:549) |
| 4．独立凭据 | **同意送签，增加独立留存。** | 主会话登记并提交送签件，独立回执绑定指定提交、送签件 Git 原始字节 SHA-256、双锚头、生产文件身份及封存快照。保管方在生产库和工作树不能一并回退的位置留存最新序号和锚头。初锚、台账和签件若只存在同一可回退工作树，自链无法发现三者一起退回旧版本。D50 的先例也是由另一份裁决钉住提交和附件 SHA。 [送签模板](docs/research/pline-d50-split-custodian-signing-2026-12-01.md:3) · [D50 实际签出栏](docs/reviews/2026-12-01-pline-round4-codex-ruling.md:119) |
| 5．发放协议 | **改为独立裁决、主会话经唯一保管入口执行。** | 真实领取须同时具备初锚签收、A1 批准、已开启的正式轮次和一个合资格的冻结胜者。研究代码可作为该入口调用的库，普通开发命令不获得领取或读数权限。逐笔放行绑定 `claim_id`、`content_sha256`、固定身份、`round_id`、冻结卡版本与规格、保管方及领取锚头。**只调用一次受控的 `load_holdout()`**。它内部已调用 `release_holdout()`，生产适配器须在该方法提交 `released` 后、返回给读行情的下一行之前，完成发放锚和持久回执。先手工 release 再调 loader 会被拒，等 loader 返回再锚则已经读过数据。 [领取 `official.py:311`](src/mt5quant/research/iterate/official.py:311) · [发放 `:341`、结算 `:355`](src/mt5quant/research/iterate/official.py:341) · [读前转换 `data.py:296`](src/mt5quant/research/iterate/data.py:296) · [冻结胜者前置](docs/reviews/2026-11-30-b2-prereg2-codex-ruling.md:66) |
| 6．恢复演练 | **同意六类，补足并发发放和发放前中断。** | ① 两个独立进程同步抢同一身份，再持同一凭证抢读，健康路径恰一行、恰一次进入合成行情读取。② 删除已锚行，及整表缺失，均拒绝。③ 已发放后退回空表副本，再验同一行从 `released` 退回 `claimed`，两者均拒绝。④ 在同一路径分别换入异前缀库、同前缀克隆，按第 3 节分别验出。⑤ 在 `claimed` 未发放、数据库已提交但尚未写锚、`released` 已提交但尚未读数三处中断，重启后核实际读数次数和未决回执。⑥ 发放后读失败并结算 `failed`，重领、重读、改终态均拒绝。已有第 132 行用例是两连接**依次**调用，第 277 行覆盖 loader 衔接，真正同时争用仍须演练。 [双连接用例](tests/test_iterate_official.py:132) · [读数用例](tests/test_iterate_official.py:277) |

## 2．规范化摘要、schema 和核验规则

**定为 v1 规范化 JSON Lines。** 显式选 DDL 的全部 11 列，按 `claim_id COLLATE BINARY` 升序。每行字段集合和类型须吻合，SQL `NULL` 写 JSON `null`，空字符串、大小写、Unicode 码点、时间戳原文和内容指纹前缀原样保留。每条非空记录后放一个 LF，UTF-8 无 BOM。摘要输入精确定为：

```python
def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")

rows_sha256 = hashlib.sha256(
    b"".join(canonical(row) + b"\n" for row in ordered_rows)
).hexdigest()
```

因此初锚必须同时给出 `row_count=0`、`records=[]`、`rows_sha256=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。`holdout_identity` 由 B2、品种、周期和区间端点计算。`content_sha256` 取自导出元数据 `meta.data_sha256`，签件应标明这个来源。建空表无需打开行情或生成一张试用凭证。 [固定身份](src/mt5quant/research/iterate/data.py:163) · [元数据来源](src/mt5quant/research/iterate/data.py:149) · [领取绑定](src/mt5quant/research/iterate/data.py:178)

**schema、`user_version`、`application_id` 均入锚。** 分别保存源 DDL 及其 SHA、实际 `sqlite_schema.sql` 及其 SHA，并核列名、类型、空值约束、默认值、`claim_id` 主键、`holdout_identity` 全列唯一索引和意外触发器。两个 PRAGMA 只读取实值，零也如实登记。本版出现差异即停，获批迁移另立有回执的版本边界。这两个整数不能充当生产库唯一编号。本次用 SQLite 3.49.1 在内存实核，目录 SQL 首行是 `CREATE TABLE b2_holdout_claims(`，共 11 列，两个键分别落在预期列上。

每条锚把格式版本、连续序号、UTC、库身份、三个 `rows/head/events≤`、schema 凭据、`row_count`、`rows_sha256`、完整 `records`、快照 SHA 及 `prev_anchor` 放入同一个规范化对象。`anchor_hash = SHA256(canonical(该对象))`，自身哈希不入对象，`prev_anchor` 只入一次，首条取 64 个 `0`。原台账锚也是将 `prev_anchor` 作为字段参与哈希。 [现有算法](scripts/ledger_anchor.py:140)

`--verify` 和追加锚各有明确判据。

- **核历史。** 从可信初锚逐条复算到独立留存的最新锚头，核序号、前驱、原文、行数和摘要。相邻锚中，题列八个不可变字段逐字节相同。`claimed` 的两个后续时间均为 `NULL`，`released` 只新增 `released_utc`，`revealed` 或 `failed` 再新增 `finished_utc`。时间须为有效 UTC，按时刻非递减，已填值原文永久固定。跳步、删行、终态互换、残缺记录或锚尾截短均拒绝。
- **核现状。** 在单个 `mode=ro`、显式 `BEGIN` 的快照中读取表、schema、链头与事件高水位。当前领取表须逐字段等于最新状态锚。新增行和合法但尚未锚定的状态转换都返回非零。表不存在单独报错，不能调用会在缺表时返回 `[]` 的 `claims()` 来证明空表。 [缺表行为](src/mt5quant/research/iterate/official.py:292)
- **核提交与写锚之间的空档。** 唯一入口在操作前，以前一锚头和唯一操作号在独立保管域原子登记“待办”。领取时用固定身份登记，提交后绑定库生成的 `claim_id`。发放时一次性核销书面放行。数据库提交后，追加命令只接纳这笔待办规定的一次状态差异，串行落锚并持久确认新头。遇到中断，普通核验报未决，恢复只对账和补证。有独立证据证明尚未发放时，可续办原凭证。已经 `released` 或交付结果不明时，禁止再次读数。否则，提交后、写锚前退回旧副本，会与“从未执行”产生完全相同的库和锚文件。

## 3．换库判据与文件 SHA-256

**仅凭三条链的行数和链头，不能识别所有内容不同的台账。** 对已锚位置，须用当时各表的 `events≤` 重放历史前缀，检查当前行数、高水位没有倒退，并只读校验当前链及新增后缀的完整性。原脚本对每表取最近一条锚重放，普通 `--verify` 没有替你证明整个未锚后缀的逐行完整性。两份库可以共享三个合法前缀，却有不同的未锚后缀，或只有 `rounds` 不同。正式凭证中的 `ledger_uid="official-sqlite"` 也是种类常量。 [前缀重放](scripts/ledger_anchor.py:255) · [最近锚选择](scripts/ledger_anchor.py:316) · [台账逐行核验逻辑](src/mt5quant/research/ledger.py:854) · [正式 UID](src/mt5quant/research/iterate/official.py:90)

**生产绑定增加实例凭据。** 首签登记受控主机、规范绝对路径及 Windows 卷标识和文件 ID。生产入口核实际打开对象的身份，研究账户无权替换该文件、直接读取完整留出视图或回退保管回执。同路径换成新的文件对象，即使逐字节相同，也应由实例检查拒绝。原文件被就地覆盖时，由最新独立回执、领取状态及历史前缀发现倒退。若就地覆盖后所有受核状态都完全相同，仅据应用快照无法证明曾发生覆写。正式恢复更换文件对象，要对账到最近独立回执，再登记新旧实例映射。

**文件 SHA 要记。** 建表前保存一致备份 SHA，每次锚定保存对应封存 SQLite 快照的 SHA、字节数、UTC 和取样方式。可以用只读源连接的 SQLite backup API 生成独立镜像，关闭目标后散列，并标为“备份镜像 SHA”。如需签“生产主文件原字节 SHA”，须在停写、文件稳定、已提交内容全部反映在主文件时单列采集。活跃 WAL 下只散列 `.sqlite` 会漏掉已提交页。等值检查仅用于复验**那份封存物**。日常 `--verify` 用实例、逻辑状态与独立回执，允许正常写入改变文件字节。

## 4．两份锚互相引用

**要求互引，按顺序写，避免哈希循环。** 先取得已验证的台账锚组，B2 初锚在自己的哈希载荷内引用台账路径标签、三表记录及该组最后一条的完整 `anchor_hash`。B2 初锚生成后，在 `docs/ops/ledger-anchors.md` 追加一行 `>` 审计注记，写领取锚路径、初锚序号及完整哈希。原解析器忽略这种注记，独立送签回执再绑定两份文件的 Git 原始字节 SHA。这样既能双向找到证据，也写清了反向注记的认证来源。 [原锚注记格式](scripts/ledger_anchor.py:89)

本次从文档复算了 **18 条**台账锚记录，自链相接。末组为 `2026-10-27T18:56:25.730962+00:00`，`runs=446`、`gates=76`、`lockbox_uses=0`，组末锚哈希为 `8f6e0699ed714f927ea2a7f2abc716cb7b8115c77cd0caf37ce9c627625973aa`。后续运维记录写有 run #452 和 gate 84–89。当前生产行数、事件高水位及能否通过旧前缀重放，留给主会话实际取证。 [末组与 T80 注记](docs/ops/ledger-anchors.md:28) · [后续运行记录](docs/ops/phase-f-log.md:265)

## 5．主会话操作顺序与签字边界

下表是**主会话后续执行形态**。`$py` 指生产主树的 Python，`$db` 指已核身份的生产库绝对路径，`$la`、`$ba` 分别指两份 `docs/ops` 锚文件，`$pre` 是尚不存在的受控备份目标。`$b2` 指拟新增的 `scripts/research/b2_claims_anchor.py`，其选项是本裁决给实现者的接口约定。

| 顺序 | 命令形态 | 放行到下一步的断言 |
|---|---|---|
| 0．沙盒与生产前检 | 沙盒完成上述六组演练，写 `docs/research/b2-claims-anchor-drill-<日期>.md`。主会话进入生产停写窗口，执行 `& $py -B scripts/ledger_anchor.py --ledger $db --anchor $la --verify` | 沙盒记录每个故障点、退出码、领取行数和实际读数次数。生产旧锚校验通过，路径、实例、权限与可信台账基线相符。若旧前缀失败，保留失败证据，按已有迁移保真程序另行核清。 |
| 1．备份、建表 | `& $py -B $b2 --ledger $db --create-empty --backup $pre` | 先做可读的一致备份并记 SHA，再以 `mode=rw` 在事务内执行原 DDL。仅新增领取表及其预期自动索引。若已存在非空表、异构表或旧回执，停止初始化。已建空表的中断续办须对上同一操作和原备份。 |
| 2．独立连接复核 | `& $py -B $b2 --ledger $db --check-empty` | `mode=ro` 查明表存在、`COUNT(*)=0`、11 列和两个键正确、schema 与内存参考匹配、空摘要正确。三链行数、链头、事件高水位及两个 PRAGMA 与建表前相同。全程零试领、零 G5 增量。 |
| 3．刷新并验证台账锚 | `& $py -B scripts/ledger_anchor.py --ledger $db --anchor $la`，随后以同样参数加 `--verify` | 两次均退出 0。若原脚本因幂等返回“未重复写”，核对**该生产库标签的最近一组**确实匹配当前三表状态，再引用已有组。旧格式缺 `events≤` 时保留其历史口径，B2 初锚另记本次实测高水位。 |
| 4．写领取初锚 | `& $py -B $b2 --ledger $db --ledger-anchor $la --anchor $ba --init`，追加反向注记，再以 `--verify --expected-tip <初锚头>` 复核 | 仅允许首次登记。`seq=0`、前驱全零、空行集和空摘要正确，台账引用可解析，封存快照可按 SHA 复验。再次初始化不得产生第二个创世锚。签前此验证属于送审自验。 |
| 5．送签、交付 | 主会话冻结 `docs/research/b2-claims-custodian-signing-<日期>.md`，独立方按 `git cat-file blob <提交>:<路径>` 的原始字节复算附件 SHA | 送签件附执行人、UTC、代码提交、库实例与权限证据、备份及建后快照 SHA、DDL、PRAGMA、双锚头、验证输出和演练记录。列出拒签视图及未核项目。独立回执另行绑定提交与附件 SHA。交付时再核领取数、发放数均为零，保管入口仍封闭。 |

**签字边界。** 步骤 0–5 的制备和送签均可在初锚签字前完成。真实 `claim_holdout` 等初锚独立签收、A1 批准、正式开轮及冻结胜者齐备。真实 `load_holdout` 再等针对该笔凭证的书面放行。`finish_holdout` 按实际结果结算并锚定，读失败或发放后中断均耗用本次资格。初锚能签的是“指定实例、指定快照、受控 B2 入口截至交付没有登记领取或发放”，历史上其他研究的样本暴露沿用原披露。G5 继续按用户逐次授权。 [A1 与 G5 边界](docs/reviews/2026-12-01-b2-a1-prereview-codex-ruling.md:51) · [D64 唯一执行方](docs/blueprint.md:359)

**本次实际执行的命令与边界。** 按同类调用合并列示：

- `Get-ChildItem -LiteralPath . -Force -Name`、`rg --files`、`rg --files --hidden -g …`，用于定位代码和文档。
- `rg -n` 配合 `-g`、`-m`、`-A/-B/-C`、`-i` 读取或定位源码、测试文本、裁决、送签件及运维文档。部分输出经 `Select-Object -First …` 限行。
- `@'…'@ | python -I -B -S -`，仅用标准库从 `official.py` 的 AST 取 DDL，在 SQLite `:memory:` 验目录 SQL、列、键和空行数，计算空摘要，并从 `docs/ops/ledger-anchors.md` 文本复算 18 条自链记录。

**没有越出限制。** 未改任何仓库文件、工作树、分支或提交，未打开正式台账或任何行情数据，未联网、下载、连接 MT5 或交互终端，未操作计划任务，未运行项目脚本、测试、演练或回测。
