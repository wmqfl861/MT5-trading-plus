# B2 物理开发视图：正式构建与冻结记录（2026-12-01 UTC）

- **执行者**：主会话（数据维护方，D64）；**规格**：codex 的 A1 预审 B 节第 2 行与口径裁决 `docs/reviews/2026-12-01-b2-t241-t242-codex-ruling.md`（A-0 至 A-8）；**工具**：main `126511a72510c1b07dd31915cbadb223efba76f8`（工作树干净；T241 合入 `7bbc8d1` 之后的提交只改文档）。
- **视图目录**：`<生产根>\research\views\b2-dev-2017-20231024\`（工作区之外；原件不入库，入库的是本记录与两份 JSON）。
- **流程**：`build --source-root <研究库>` → `grid --calendar-signing <真实签认件>` → `diff` → `folds` → `attach-reconciliation --payload <独立复核附件>` → `freeze --calendar-signing <真实签认件>`（**不带** `--allow-unsigned-draft`）→ `verify_freeze(view_dir=)` 通过。冻结时刻 `2026-12-01T23:17:15Z`。
- **签认件**：`docs/research/b2/XAUUSD-H1-calendar-signing-20261201.json`（9 条 signings、3 条 reclassifications、身份核认、未证实项处置；数据维护方 2026-12-01T21:17:40Z 签认；独立复核映射通过——`docs/reviews/2026-12-01-t241-review.md` B 部分）。证据原件（研究券商公开帮助条目与官网 FAQ 的存档快照，15 份，文件名含券商公司名）留在本机 `<生产根>\research\evidence\calendar-signing-20261201\`，SHA-256 见签认件各条 `source_artifact_sha256`。
- **冻结件**：`docs/research/b2/freeze-dev-view-20261201.json`（freeze.json 原样，不含本机路径）。

## 指纹

| 项 | 值 |
|---|---|
| 视图内容 sha256（parquet 字节） | `0ca3517a387a2520f72ea58e5b09ea17031cd1fb5196848fe777c0eefdfe78f2` |
| 视图行数 / 首根 / 末根 | 39,378 / `2017-01-03T00:00:00` / `2023-10-23T23:00:00` |
| 物理窗 / 有效 H1 起点 / 过渡起点（A-0） | `[2017-01-01, 2023-10-24)` / `2017-03-01` / `2017-02-27` |
| 规范化缺口清单 sha256（进 `trial_identity`） | `8809d1d645225b180ef14083840f6cd044855aef497728cec53ecf04c6c99c8d`（62 段 / 233 根） |
| 缺口工件 sha256 | `91c31f82e069f98379d2900cad29694f289c213648d4ebc1704b2bcebd566046` |
| 日历工件 sha256 | `6ce0da81a68de2b1deb51edc2722b7fa0575152dea6725ed715638eaa91fb6d2`（签认条目 9，`unsigned_draft=false`） |
| 签认件载荷 sha256 | `ca43131fe3a573d4b07ab987df8f2b5117cc6019ecefb9722f33918ce186da70` |
| 逐折表 sha256 | `341742c18bd83d2ae07fa6abdacc5d0e1633004414cfa9d067d70ee95fa7934e`（9 折，样本外 4.495551 日历年） |
| 复核附件 sha256 | `b3a947285ae0feda14a6a176120f2e8511a2768a56702f72761b8b569b9656ec`（2,075 日逐日签名、22 小时分歧） |
| 来源身份 | 内容指纹（源 meta 键 `data_sha256`）`923047ef463328ec054ac813b37d92562f0bb6503ccf284ff3ca9fea34cab013`；源 meta 字节 `be64d5fb58ecb841c5b6af502b7a2a139360d297c267b775924fa02a297984fb`；导出 `2026-10-28T21:02:35.956811Z`；`generation` 缺失 |
| 常量 | `view_start 2017-01-01`、`view_end 2023-10-24`、`expected_cutoff 2025-10-24`、24/6/6、预热 200 |

## 核差与折覆盖（改列后）

网格 39,583 / 实际 39,378；缺 bar 233（62 段：unexpected 41 / micro_gap 21）、多出 28、重复 0、正常休市 20,057 根（含公告关闭段 2 条、节假日 17 天、提前收盘 25 天）；9 折全部有效、全部含缺口分段（正式 G3 逐位对账不适用），残段 `[2023-07-01, 2023-10-24)` 1,860 根。与独立复核（不同方法）一致；分歧 22 小时全在 2017 时制过渡区与换制边界。

## 开轮时的使用

`b2_iterate.py --mode real --data-root <视图目录> --frozen-view <视图目录>\freeze.json …`：正式入口在读行情、占位之前核视图内容 sha256、meta 缺口端点 sha256、A-0 四字段与全部工件哈希；冻结件必须位于 `--data-root` 内。
