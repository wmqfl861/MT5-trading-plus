# 2026-12-01 · 独立保管方签收回执：B2 留出段领取表初锚——**签收**（绑定冻结提交 `d9d6ff5`；初锚 `seq=0`、`anchor_hash ff6c370e…`；交付时领取 0、发放 0）（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：主会话按 codex 设计裁决 §5 步骤 5 把送签件冻结在 main `d9d6ff5`（`docs/research/b2-claims-custodian-signing-2026-12-01.md`），请 codex 作为独立保管方复核签收。前两次送签因主会话简报误带"零进程"限制、codex 无法运行只读 git 命令而拒签（证据未取得，非哈希冲突；两次拒签原文记录在本文件末尾的"拒签视图"）。
- **方式**：`codex exec`，只读（只读 git / PowerShell / Python 命令；SQLite 以 `mode=ro&immutable=1` 只读打开建表前镜像与封存快照）。下面是签收回执原文（本机路径已去掉），之后是主会话按裁决做的事。
- **关系**：续 `docs/reviews/2026-12-01-t243-claims-anchor-codex-ruling.md`、`docs/reviews/2026-12-01-delegated-decisions-codex-ruling.md`。

## 裁决原文

**签收** `d9d6ff5` 冻结的 B2 留出段领取表初锚，领取锚、台账锚和封存快照相符，受控 B2 入口在交付时领取 0、发放 0。

## 复核表

### 冻结提交与双锚

| 复核项 | 申报值 | 独立复算值 | 是否一致 |
|---|---|---|---|
| 冻结提交 | `main` 上的 `d9d6ff5` | `d9d6ff5288d838b332ff6e500bbf420484172ad9`，已核为当前 `main` 的祖先 | 是 |
| 送签件 Git 原始字节 | `docs/research/b2-claims-custodian-signing-2026-12-01.md`，未列文件 SHA-256 | 5,534 字节，`26e8f80b607ace36e9b31d7e6ba95ad398b5a156ff5a1123dc7fad821fc4ab1f` | 本回执首录 |
| 领取初锚文件 Git 原始字节 | `docs/ops/b2-holdout-claims.md`，未列文件 SHA-256 | 2,376 字节，`7398d281a0231a27ace43c557435870ee9ccbbea347c688b35735262d36dd04b` | 本回执首录 |
| 台账锚文件 Git 原始字节，含反向注记 | `docs/ops/ledger-anchors.md`，未列文件 SHA-256 | 8,679 字节，`db7532df6d0c27add34866809beaffc8942f3acaf02875771d54077fc64a359b` | 本回执首录 |
| 领取初锚 `anchor_hash` | `ff6c370e…0adf5d6e` | `ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e` | 是，全长相等 |
| 创世状态 | `seq=0`，前驱 64 个零，`records=[]`，`row_count=0`，`allow_stale=false` | 文件恰有一条锚。上述五项逐项相等，`evidence.action=genesis` | 是 |
| 空行集 `rows_sha256` | `e3b0c442…b855` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 是，全长相等 |
| 23:21 组 `runs` 行的 `anchor_hash` | `4da91f0a…9592859` | `4da91f0ae979d9e3789ee3d4d62129ddd71043d0008496dbeea0d0b319592859` | 是 |
| 23:21 组 `gates` 行的 `anchor_hash` | `27d867f8…6292320f` | `27d867f82937bbfd5c54f46e1d0fec2d72d0a58bde3e20c5ee26c4536292320f` | 是 |
| 23:21 组 `lockbox_uses` 行的 `anchor_hash`，即组尾 | `54990519…e88d1010` | `54990519aa48f3501095629c9f992de19752ce042cc288a2632164cae88d1010` | 是 |
| 双向引用 | 初锚引用台账组尾，台账末行反引初锚 | `ledger_anchor_ref.last_anchor_hash` 等于上述组尾。末行 `> b2-claims-anchor:` 的路径、`seq=0`、初锚头、UTC 和台账组尾均逐项匹配 | 是 |
| 迁移重锚顺序 | 23:19 锚至当前，23:21 重封，随后追加领取锚反向注记 | `a17bcc2` 追加 23:19 三行。`60e4188` 追加 `23:21:12.841927Z` 三行及 `> rechain accepted:`。注记中的旧头对上 23:19 组，新增列为 `verdict_code_sha`、`verdict_commit`。`6d49f88` 再追加反向注记 | 是 |

领取锚按冻结源码对 JSON 行内的完整 `anchor` 对象执行 `canonical`，得到 2,283 个 UTF-8 字节后计算 SHA-256。文件 SHA-256 则覆盖 Git blob 的全部原始字节，包括行末 LF。台账锚从全零前驱起共复算 **24 条**，每条的前驱和哈希均相接。末组三条均按八列口径将 `events=0` 纳入哈希。

### 四份本机归档

下表路径均相对于 `<生产根>`。申报栏以首尾缩写展示 SHA-256，核对使用完整值。

| 归档 | 申报值 | 独立复算值 | 是否一致 |
|---|---|---|---|
| `archive/ledger-backup-20261201-pre-t151/ledger.sqlite` | `daab68f3…a4eea57d`，未列大小 | 2,170,880 字节，`daab68f3053d76b27125dc773cab176466cfadc4a549496f3064a406a4eea57d` | SHA 一致，大小首录 |
| `archive/claims-pre-20261201/ledger-pre.sqlite` | 2,170,880 字节，`2510eb4e…46f6260` | 2,170,880 字节，`2510eb4edb1cd7a65065264033556603166db9eb28345ab229344541d46f6260` | 是 |
| `archive/claims-pre-20261201/ledger-pre.sqlite.pre.json` | 申报了内容，未列文件大小或 SHA-256 | 1,350 字节，`88a7e5db6008ade7ed01e8058859c7fa494769b1d1cda53997c20d40aec291a8` | 大小、SHA 首录，内容见下表 |
| `custodian/b2-claims/snapshots/snap-seq0.sqlite` | 2,174,976 字节，`cf87000b…4262dc4` | 2,174,976 字节，`cf87000bff59d012f6b75c316d23899fcd13a9b93dfb6ed5c51605acf4262dc4` | 是 |

### 归档内的登记状态

| 复核项 | 申报值 | 独立查询或复算值 | 是否一致 |
|---|---|---|---|
| 建表前 `ledger-pre.sqlite` | 无 `b2_holdout_claims`，`runs` 为 23 列 | 目录无该表，`PRAGMA table_info` 返回空集。`runs` 实有 23 列，452 行中两项迁移列均为 `NULL` | 是 |
| 三链行数、链头、事件高水位 | `runs/gates/lockbox_uses` 为 `452/89/0`，高水位均为 0 | 建表前 JSON、建表前镜像、封存快照和初锚四方相等。行数为 `452/89/0`，链头依次为 `e51c834f…ff44b04`、`42b98660…1dd214e`、`null`，高水位为 `0/0/0` | 是，链头全长已比对 |
| 封存快照的表与键 | 11 列，`claim_id` 主键，`holdout_identity` 唯一键，两个自动索引 | 11 列的名称、类型、空值约束、默认值、主键位次均与内存参考相同。两个自动索引各对应所报键，该表触发器为 0。建表前后目录差集恰为该表及两个索引 | 是 |
| 源 DDL / 实际 `sqlite_schema.sql` | `487e3a96…53e7b88` / `f6a2d90c…9040839` | 源 DDL 摘要为 `487e3a9610a99f3c051d09e19567b90851c7637ae4ca24b7b32b8702353e7b88`。实际目录 SQL 摘要为 `f6a2d90c133d1ce6951861684205e6de517586d41bac51adfe0056d189040839`，原文与 SQLite 3.49.1 执行冻结版本 `_CLAIMS_DDL` 所得内存参考逐字节相同 | 是 |
| 两个 PRAGMA | `user_version=0`，`application_id=0` | 建表前镜像、建表前 JSON、封存快照和初锚均为 `0/0` | 是 |
| 生产实例凭据 | 受控标签及 `st_dev/st_ino` 记在初锚 | 初锚与建表前 JSON 的四项值逐项一致，完整值列于回执正文 | 是，凭据文件间一致 |
| 交付时领取与发放 | 领取 0、发放 0 | 快照中领取表存在，`COUNT(*)=0`。按发放时间或已发放及后续状态计数亦为 0 | 是 |

## 独立保管方签收回执正文

本人以 B2 留出段领取表独立保管方身份，签收冻结提交 `d9d6ff5288d838b332ff6e500bbf420484172ad9` 所载初锚。初锚时刻为 `2026-12-01T23:22:20.499733Z`。本回执绑定以下凭据。

| 签收绑定项 | 完整值 |
|---|---|
| `<仓库>/docs/research/b2-claims-custodian-signing-2026-12-01.md` 原始字节 SHA-256 | `26e8f80b607ace36e9b31d7e6ba95ad398b5a156ff5a1123dc7fad821fc4ab1f` |
| `<仓库>/docs/ops/b2-holdout-claims.md` 原始字节 SHA-256 | `7398d281a0231a27ace43c557435870ee9ccbbea347c688b35735262d36dd04b` |
| `<仓库>/docs/ops/ledger-anchors.md` 原始字节 SHA-256，含反向注记 | `db7532df6d0c27add34866809beaffc8942f3acaf02875771d54077fc64a359b` |
| **保管方留存的最新序号与领取锚头** | **`seq=0`**，`ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e` |
| 被引用的台账锚组尾 | `54990519aa48f3501095629c9f992de19752ce042cc288a2632164cae88d1010` |
| 生产库实例凭据 | `host_label=prod-main`，`path_label=data/research/ledger.sqlite`，`st_dev=8396448018373329034`，`st_ino=5066549581240872` |
| 封存快照 `snap-seq0.sqlite` | 2,174,976 字节，备份镜像 SHA-256 `cf87000bff59d012f6b75c316d23899fcd13a9b93dfb6ed5c51605acf4262dc4` |

**交付时领取 0、发放 0。** 此项签认以指定实例凭据、受控 B2 领取表、封存快照及双锚为范围。保管方将上述序号和锚头登记在本次独立审核会话的回执原文中。真实领取仍依原裁决办理 A1 批准、正式开轮与合资格胜者冻结，真实发放仍须针对具体 `claim_id` 和 `content_sha256` 取得书面放行。

**未核事项**

- 未打开生产库本体实测当下的文件 ID、主文件字节、权限或保管入口的现场封闭状态。实例凭据取自初锚，并与建表前 JSON 交叉核对。签收范围截至所绑定的交付快照。
- 未旁证 D64 在停写窗口内的进程状态和工作树洁净状态，未重演迁移、逐行旧列保真或生产 `--verify`、`--accept-rechain`、`--verify --expected-tip` 的现场执行及退出码。
- 未核历史研究样本暴露、G5 个案、PaperSoak/Demo 执行链或交易侧身份。独立留存以本会话回执为载体，未另写保管文件，未验证会话平台的长期留存策略。

## 实际命令与边界

- Git 均带 `--no-optional-locks`。实际使用了 `rev-parse --verify`、`merge-base --is-ancestor`、`ls-tree -r`、`log --ancestry-path`、`log --name-only`、`cat-file -p` 和 `cat-file blob <提交>:<路径>`。三个文件的 SHA-256 由 Python 直接散列 `git cat-file blob` 的标准输出原始字节。
- PowerShell 使用了 `Get-Item -LiteralPath`、`Get-FileHash -Algorithm SHA256 -LiteralPath`、`Get-Content -Raw -Encoding UTF8`，以及用于取路径、筛行和显示结果的 `Join-Path`、`Select-Object`、`Select-String`、`ConvertTo-Json`。
- `python -I -B -c` 仅使用标准库。SQLite 以 `mode=ro&immutable=1` 打开指定的建表前镜像和封存快照，在显式 `BEGIN` 中执行 `SELECT` 与 `PRAGMA`。参考 DDL 仅在 `:memory:` 中执行，临时存储设为内存。

**没有越出限制。** 全程未写文件或临时文件，未打开生产台账本体或行情，未连接 MT5 终端，未操作计划任务或启停业务进程，未提交、切换分支或改动工作树。

## 附：拒签视图——第一次（简报误带"不启动任何进程"限制，codex 未运行任何命令）

**拒签。** 本次未取得 `d9d6ff5` 的冻结 Git 对象，无法独立复算两份文件的 SHA-256，也无法验证领取初锚与台账锚的双向引用。拒签原因为签收所需证据尚未取得，本次未发现哈希冲突。

### 复核表

| 复核项 | D64 送签摘要所列值 | 独立复核结果 |
|---|---|---|
| 冻结提交与送签件 | `d9d6ff5`，`docs/research/b2-claims-custodian-signing-2026-12-01.md` | 未取得提交对象及送签件 blob，提交归属未核，**送签件 Git 原始字节 SHA-256 未取得** |
| 初锚文件 | `docs/ops/b2-holdout-claims.md` | 未取得 blob，**初锚文件 Git 原始字节 SHA-256 未取得** |
| 领取初锚 | `seq=0`，前驱全零，`row_count=0`，`allow_stale=false`，`anchor_hash=ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e` | 未取得规范化对象，未能复算 `anchor_hash` |
| 台账锚及反向注记 | 领取初锚引用的台账锚组尾为 `54990519aa48f3501095629c9f992de19752ce042cc288a2632164cae88d1010` | 未复算 `docs/ops/ledger-anchors.md` 末组链式哈希，未读取 `> b2-claims-anchor:` 原文，两向引用均未核 |
| 生产库实例凭据 | `host_label`、`path_label`、`st_dev`、`st_ino` | 四项原值均未取得，无法绑定生产库实例 |
| 空摘要与交付计数 | 空摘要 `e3b0c442…b855`；交付时领取 0、发放 0 | 独立复算了空字节串的 SHA-256，得到 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。表内行数和发放数仅有 D64 陈述 |
| 封存快照 | `snap-seq0.sqlite`，2,174,976 字节，SHA-256 `cf87000bff59d012f6b75c316d23899fcd13a9b93dfb6ed5c51605acf4262dc4` | 未读取快照，大小及 SHA-256 均未独立核验 |

### 独立保管方回执正文

本保管方收到 D64 关于 B2 留出段领取表初锚的送签摘要。**本回执留存的送签序号为 `0`，送签锚头为 `ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e`。** D64 声明“交付时领取 0、发放 0”。上述序号、锚头及计数按送签方陈述登记。本次签收决定为**拒签**，保管方未据此建立已签收的初锚基线。

当前环境列出的只读资源为空，取得仓库对象所需的命令会新建短时 PowerShell 和 Git 进程。按本次“不启动任何进程”的限制，未执行这些命令。两份裁决原文、①至③的执行记录、452 行旧列保真补证、建表前后三链与 PRAGMA、领取表结构及 `--verify --expected-tip` 的结果，均未独立核对。

保持零进程限制时，可通过本对话转交冻结提交、对应目录树及相关 blob 的原始字节，例如使用 Base64 保留换行。需要补核的本机文件限于送签方指定的四项，本次均未读取。

- `<生产根>\archive\ledger-backup-20261201-pre-t151\ledger.sqlite`
- `<生产根>\archive\claims-pre-20261201\ledger-pre.sqlite`
- `<生产根>\archive\claims-pre-20261201\ledger-pre.sqlite.pre.json`
- `<生产根>\custodian\b2-claims\snapshots\snap-seq0.sqlite`

**实际命令与边界。** 操作系统命令共 **0 条**。工具层仅枚举能力、调用 `list_mcp_resources({})` 和 `list_mcp_resource_templates({})`、在内存中计算 SHA-256 并用 `abc` 自检，以及读取时钟和等待答复。未运行 Git、PowerShell 或 SQLite 命令，未读写本机文件，未打开生产台账，未连接终端，未操作计划任务，未启动或结束任何本机进程。**没有越出限制。**

## 附：拒签视图——第二次（简报改写未生效，限制同上）

**拒签。本次未取得冻结提交 `d9d6ff5` 的 Git 原始对象，无法独立复算送签件和初锚文件的 SHA-256，也无法核实初锚与台账锚的双向引用。**

### 复核表

| 复核项 | 独立复核结果 |
| --- | --- |
| 送签件 `docs/research/b2-claims-custodian-signing-2026-12-01.md` | 未取得 `d9d6ff5` 下的原始 blob。送签件 Git 原始字节 SHA-256 待核。 |
| 初锚文件 `docs/ops/b2-holdout-claims.md` | 未取得原始 blob。文件 SHA-256 待核。未能从原文提取规范化对象、核对全零前驱并复算 `anchor_hash`。 |
| 台账锚文件 `docs/ops/ledger-anchors.md` | 未复算最后一组的链式哈希。初锚引用的组尾、台账 `> b2-claims-anchor:` 注记回指的初锚头均待核。 |
| 生产库实例凭据 | 初锚中的 `host_label`、`path_label`、`st_dev`、`st_ino` 四项原值均未取得。 |
| 空表与交付状态 | 在会话内存中独立算得空字节串的 SHA-256 为 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。表结构、实际行数、领取数和发放数均待证据核对。 |
| 裁决与执行记录 | 未读取两份裁决原文。停写窗口内的迁移保真、三链与 PRAGMA 前后一致性、各次 `--verify` 结果均仅有 D64 摘要陈述。 |
| 指定归档 | 以下四件均未读取：`archive\ledger-backup-20261201-pre-t151\ledger.sqlite`、`archive\claims-pre-20261201\ledger-pre.sqlite`、`archive\claims-pre-20261201\ledger-pre.sqlite.pre.json`、`custodian\b2-claims\snapshots\snap-seq0.sqlite`。两份备份和封存快照的实际文件摘要均待核。 |

### 独立保管方回执正文

独立保管方收到 D64 就提交 `d9d6ff5` 提出的 B2 留出段领取表初锚签收申请。D64 申报“**交付时领取 0、发放 0**”，本回执登记以下送审值：

| 送审字段 | D64 申报值 |
| --- | --- |
| 初锚序号 | `0` |
| 初锚头 | `ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e` |
| 引用的台账锚组尾 | `54990519aa48f3501095629c9f992de19752ce042cc288a2632164cae88d1010` |
| 封存快照 `snap-seq0.sqlite` 的 SHA-256 | `cf87000bff59d012f6b75c316d23899fcd13a9b93dfb6ed5c51605acf4262dc4` |

本会话没有可直接读取 Git 对象的只读接口。执行指定的 `git show` 或 `git cat-file` 需要启动临时本机进程，超出本次明示的零进程限制。**保管方将序号 `0` 及上列锚头登记为待核送审值，本次未建立已签收的最新序号与锚头。** 在维持该限制的情况下，可由主会话在对话中提供冻结提交、对应目录树和三份文件的原始 Git 对象，以及两份裁决的相关段落，供独立复算。

**实际命令与边界。** 本机命令执行数为 **0 条**。实际操作仅包括查询会话可用接口、在会话内存中校验哈希测试向量及计算空字节串摘要。未读取或改动本机文件，未打开生产台账，未连接终端，未操作计划任务，未启动或结束本机进程。未越出限制。
