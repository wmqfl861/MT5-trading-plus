"""T234 固定运行编排脚本（codex 审核①绑定四轮 §3 逐行）：**只做编排、
不含任何统计**——逐片 `fill_missing` → 每片 `stage_inventory`/
`shard_inventory` 核账（当场重算逐 rep 指纹）→ `merge_shards` 核无重
无漏无越界 → 门前**逐项**核 `rep_keys` 等于**实际获准的阶段键集**且
`len(rep_keys)==len(reps)` → 受控接口 `gate_inputs_from_records` → 门
函数（`t234gates`，两次负端门均 `must_verify=True`）→ 按整数账生成
`complete` 并保全 `signout/warns` → `d2_claim_ok` 核 D2 十六键 →
`check_delivery`（按内容）核全批实际交付 → `build_manifest`/
`write_manifest` → 读回逐位一致 → `positive_reps_from_run`。

固定运行指令（codex 前两轮 + 第四轮 §3）：
- 三批次 **45 / 27 / 1**：批 1 = 44 个负条件 + P1；批 2 = P2–P28 且
  **P28 先行**；批 3 = A2-1000 单列（A2-1000 不进第一批）。
- 片长 **50**（不可经 CLI 修改）；输出根 **`%LOCALAPPDATA%\\T234\\runs\\`**
  （不可经 CLI 修改；缺 LOCALAPPDATA 即拒绝，不退临时目录）；
  `--run-id` **必填**——三个正式命令共同使用同一 run_id，驱动不得各自
  生成。
- 恢复顺序：任何补片**之前**先读原检查点（原 `manifest.json`），经
  `resume_plan` 核完整运行目录（跨条件、跨阶段）、运行身份（commit、
  run_id、签件）与全部登记片，之后才按原键补片并推进清单；批末才写
  新 manifest（不得先补片再覆盖原检查点）。
- 签件参数须与签件 v2 blob 的**实算 SHA-256** 一致；`commit` 取
  `run_identity()`。

绑定七轮（2026-12-02 裁决）要点：
- **认领依据（矩阵 21）**：片内容确定后、发布前以 attest 行登记片名、
  自哈希与**完整尝试键**；发布只发布已认领片；恢复逐项比对，同条件
  同键异内容的自洽片必须拒绝（意图行单独不构成认领依据）。
- **改写扫描（矩阵 44）**：首批对账对**已枚举路径**（不按文件名前缀
  重新枚举）跑 `stage_inventory` 全套核（含逐 rep 指纹重算）。
- **磁盘阶段合法性（矩阵 45）**：覆盖全部角色（负端/正端/A-2）与
  带 manifest 恢复的全部登记片。
- **A-2 明细深核（矩阵 55）**：缺 `pairs_retained`/缺 `d`/日聚合重复
  漏日一律核验失败——`detail_sealed=True` 只代表可按日复核的交付。
- **D2 账本（矩阵 56/57）**：行绑来源片摘要与条件键、封行哈希；同批
  重发逐字节一致幂等接纳；读端核每批应有条件键集合（11、5、0）与
  来源条件；收官批对三批 73 条作总核——不带 `--only` 顺序三批第三批
  可合法完成；子集运行一律不写正式账本（争议④）。
- **写前隔离（矩阵 58）**：派生 ID 全部先验（零写盘即拒）；E2/E3/
  彩排输出全部先包含核/验名再建目录。

绑定八轮（2026-12-02 裁决）要点：
- **认领依据收口（矩阵 21）**：`_attest_entries` 只认领**完整尝试键 ⊆ 意图
  键**的片（成功键、失败键都不得越出意图）；失败片（无成功键、有封存
  失败）同样登记认领——重启不得把自己生成的失败片当无依据片拒；首批无
  manifest 且检查点文件整个缺失时，在盘片一律按"无认领依据"拒绝（无依
  据即拒，不因无检查点而跳过覆盖检查）。
- **带 manifest 的恢复（矩阵 44）**：首个新 rep 前对**全目录**执行与首批
  扫描同一套内层身份与资源核验（逐 (条件,阶段) 分组跑 stage_inventory
  全套核——内层身份、片头区间、资源 schema、失败索引一致性不缺席）。
- **A-2 类型严格（矩阵 55）**：逐对 `x` ∈ {−1,0,1}（布尔拒）、`t`/`day`/
  `n_pairs` 严格整数、`n_pairs` 为正整数且等于逐对计数——非整值即
  `detail_sealed=False`。
- **读端与收官（矩阵 57）**：读端以**来源片重算**核对结论并核来源覆盖获
  准键集（500/1,000 或 200）与角色终局；同一 JSON `rows` 内重名条件在解
  析层（object_pairs_hook）即拒；收官批从同身份已核片核回每个条件的获准
  键集与角色终局（合法 FAIL/NA 仍可交付）。
- **彩排目录隔离（矩阵 58）**：彩排输出收在 `runs/rehearsal/` 子根——与
  任何正式 run_id 的运行目录不相交；证据夹具的预置片同样走 intent →
  attest → release 认领链（与真实片同规）。

绑定九轮（2026-12-02 裁决）要点：
- **认领语义核验（矩阵 21a）**：恢复端按**原始整数键**核回认领对应意图行
  的条件、阶段与键集——账本键列表（意图 keys、认领 keys/failed_keys/
  attempt_keys）类型严格，0.75、布尔、字符串不经 `int()` 一律拒；attest ↔
  片名/摘要/片头条件阶段/成功∪失败∪停止完整键集逐项相等；attest 完整尝试
  键 ⊆ 前驱对应意图行键集；两张未发布片完整尝试键集相同即**拒绝歧义**
  （枚举端不列候选；恢复端只认与 attest 摘要相符的一张，另一张按无认领
  依据拒）。
- **D2 来源归属（矩阵 57-1）**：读端把每行来源片名与摘要核回当前运行的
  **已核库存**（检查点 release 登记行，与写端同一套登记片身份与摘要），
  不在库存内或摘要不符即拒——同目录未登记的普通文件名不得支撑全域
  claim；合法 FAIL/NA 行仍可交付。
- **未获准第二段完成规则两端一致（矩阵 57-2）**：读端镜像分支与写端
  `_run_neg` 同一规则——存在未经 extend 批准的第二段来源时 `complete`
  一律 False（第三批收官 73 条总核经同一函数独立核回）；合法 FAIL/NA
  交付资格不变。

绑定十轮（2026-12-02 裁决）要点：
- **认领须区分本次实际封片与重叠候选（矩阵 21a）**：同一意图行下各认领片
  的**完整尝试键两两不相交**（一次意图授权只尝试每个 rep 一次）——枚举端
  对部分重叠候选拒绝登记，链核/采纳核对同意图行下重叠的认领行拒绝；互不
  重叠的多片、只尝试意图子集的失败片、后续**新意图行**下的原键重试照常
  （旧失败片与新成功片 = 先后两条意图行各授权一次尝试）。片内数值型尝试
  索引（failed_reps、stop_records rep、records 键、资源键）**转换前核
  原值**——-0.75、" 0" 一类不经 int() 截断/别名归一（runner 读端
  `_strict_attempt_indices` 与写端 `_sealed_failed_strict` 同一口径）。
- **合法 attest → release 中断可恢复（矩阵 21a/57-1）**：恢复核验通过后
  **幂等补写**待发布的认领（`_complete_pending_releases`——attest 已登记、
  release 未登记的片补齐发布行），再决定是否补 rep；同窗口中断后的原键
  补算因此不再与旧失败片构成认领歧义。
- **release 必须有前驱认领（矩阵 57-1·G4c）**：正式写端只从已有 attest
  生成 release；链核与已核库存核对每条 release 的前驱同名、同摘要 attest
  存在且相符，孤立 release 一律拒。
- **D2 行来源必须列全（矩阵 57-1/57-2）**：读端独立取得该条件在盘的全部
  片（写端 `_d2_row_sources` 同一口径）并核「行里列全了」——漏列任一在盘
  片（含零成功键的片）即拒，省去会改变阶段批准/完成度的片并重封行哈希
  不得改变全域主张。

角色分流：负条件走负端首段门 + （仅 extend 获准时）终局门；正端
（must/report_only/power_insufficient）只走 `positive_report`（完整
保全 verdict/signout/warns，含 overdetect WARN）；A-2 单列诊断。

`--rehearsal` 为小规模管道彩排（不是正式矩阵）；`--evidence` 构造
预置分片并**直接经过正式 `run_batch`** 产出三组复送主证据。只写
%LOCALAPPDATA% 之下；一次只跑一个进程；不读真实行情、不联网、不
import MetaTrader5。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# 脚本目录（t234 包内）会被自动放到 sys.path[0]，其下的 calendar.py 会
# 遮蔽 stdlib calendar（_strptime 崩溃）——顶掉它，换成包父目录
_T234_PARENT = Path(__file__).resolve().parents[1]  # scripts/research
sys.path[0] = str(_T234_PARENT)

from t234 import gates as t234gates  # noqa: E402
from t234 import generator as gen  # noqa: E402
from t234 import runner  # noqa: E402
from t234 import stats as t234stats  # noqa: E402

SHARD_SIZE = 50  # 固定运行指令：50 rep 分片（不可经 CLI 修改）
SIGNATURE_DOC_POSIX = "docs/research/t234-statistical-definitions-2026-12-01.md"
REHEARSAL_REPS = 3


def validate_run_id(run_id: str) -> str:
    """--run-id 须为**单个目录名**（绑定五轮 §3）：字符集
    [A-Za-z0-9._-]、长度 1–64、不得为 . 或 ..、无路径分隔符——原实现
    把该值原样拼进路径，固定输出根的保证依赖调用者给合法 ID。"""
    import re
    if not isinstance(run_id, str) or not run_id:
        raise ValueError("--run-id 不得为空")
    if len(run_id) > 64:
        raise ValueError(f"--run-id 过长（{len(run_id)} > 64）")
    if run_id in (".", "..") or "/" in run_id or "\\" in run_id:
        raise ValueError(f"--run-id 不得为 . / .. 或含路径分隔符：{run_id!r}")
    if not re.fullmatch(r"[A-Za-z0-9._\-]+", run_id):
        raise ValueError(f"--run-id 含非法字符（只允许 A-Za-z0-9._-）："
                         f"{run_id!r}")
    return run_id


def fixed_out_root() -> Path:
    """输出根：`%LOCALAPPDATA%\\T234\\runs`（固定运行指令；不可修改；
    缺 LOCALAPPDATA 即拒绝——不退回临时目录）。"""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise RuntimeError("固定运行指令要求 %LOCALAPPDATA% 存在"
                           "（绑定四轮 §3：不退回临时目录）")
    return Path(base) / "T234" / "runs"


def fixed_batches() -> dict[int, list[str]]:
    """三批次 **45 / 27 / 1**（绑定四轮 §3）：批 1 = 44 个负条件 + P1；
    批 2 = P2–P28 且 P28 先行；批 3 = A2-1000 单列。"""
    neg = sorted(sid for sid, s in gen.SCENARIOS.items() if s.role == "neg")
    b1 = neg + ["P1"]
    rest = [f"P{i}" for i in range(2, 28)]  # P2..P27（P28 先行单列）
    b2 = ["P28"] + rest
    b3 = ["A2-1000"]
    assert (len(b1), len(b2), len(b3)) == (45, 27, 1)
    return {1: b1, 2: b2, 3: b3}


def _log(msg: str) -> None:
    print(f"[run_fixed {datetime.now(timezone.utc).strftime('%H:%M:%S')}] "
          f"{msg}", flush=True)


def _verify_signature(signature_sha256: str) -> str:
    """签件参数须与签件 v2 blob 的**实算**原始字节 SHA-256 一致
    （绑定四轮 §3：只验非空不算核）。"""
    actual = t234stats.git_blob_sha256(SIGNATURE_DOC_POSIX)
    if str(signature_sha256) != actual:
        raise RuntimeError(
            f"--signature-sha256 与签件 v2 blob 实算 SHA-256 不一致：参数 "
            f"{str(signature_sha256)[:16]}… vs 实算 {actual[:16]}…")
    return actual


def _verify_fingerprints(out_dir: Path, sid: str, stage: int) -> None:
    """每片核账当场**重算逐 rep 指纹**（绑定四轮 §3：核账不只查资源
    索引与完成键）。"""
    for path in runner.list_shards(out_dir, sid, stage):
        payload = runner.load_shard(path)
        fps = payload["meta"].get("rep_fingerprints") or {}
        for rep_str, rec in payload["records"].items():
            if rep_str not in fps:
                raise RuntimeError(f"{sid} stage{stage}：rep {rep_str} "
                                   f"指纹缺项：{path}")
            got = hashlib.sha256(
                runner._canonical_bytes(rec)).hexdigest()
            if got != fps[rep_str]:
                raise RuntimeError(f"{sid} stage{stage}：rep {rep_str} "
                                   f"指纹不符：{path}")


def _check_inventories(out_dir: Path, sid: str, stage: int,
                       chunk: list[int]) -> dict:
    """每片核账：分片清单（一致性核）+ 阶段清单（重复键/越界/停止键）
    + 当场重算逐 rep 指纹。"""
    runner.shard_inventory(out_dir)
    _verify_fingerprints(out_dir, sid, stage)
    si = runner.stage_inventory(out_dir, sid, stage)
    got = set(chunk) & set(si["completed_keys"])
    if len(got) != len(chunk):
        raise RuntimeError(f"{sid} stage{stage}：核账缺已完成键 "
                           f"{sorted(set(chunk) - got)[:10]}")
    if si["stopped_keys"]:
        raise RuntimeError(f"{sid} stage{stage}：存在停止键 "
                           f"{si['stopped_keys'][:5]}——须另立运行身份")
    return si


def _complete_stage(out_dir: Path, sid: str, stage: int) -> None:
    """逐片补齐一个阶段（50 rep 固定片长），每片后核账。"""
    while True:
        si = runner.stage_inventory(out_dir, sid, stage)
        missing = si["missing"]
        if not missing:
            return
        chunk = missing[:SHARD_SIZE]
        t0 = time.perf_counter()
        _log(f"{sid} stage{stage}：fill {chunk[0]}–{chunk[-1]}"
             f"（{len(chunk)} rep，缺 {si['n_missing']}）")
        # 绑定六轮（争议②）：**发布片前**留意图行（条件/阶段/确切键）；
        # 绑定七轮（矩阵 21）：fill 返回（**内容确定**）后、发布前，登记
        # 片名、自哈希与**完整尝试键**（attest 行）——发布与恢复据此逐项
        # 比对，同键异内容的片不得凭"键 ⊆ 意图"被接纳
        _append_intent(out_dir, sid, stage, chunk)
        runner.fill_missing(out_dir, sid, stage, missing=chunk)
        _append_attest(out_dir,
                       _attest_entries(out_dir, sid, stage, chunk))
        _append_checkpoint(out_dir,
                           _release_entries_for_intent(out_dir, sid,
                                                       stage, chunk))
        _check_inventories(out_dir, sid, stage, chunk)
        _log(f"{sid} stage{stage}：片完成（{time.perf_counter() - t0:.1f}s，"
             f"阶段缺 {runner.stage_inventory(out_dir, sid, stage)['n_missing']}）")


def _gate_from_merged(out_dir: Path, sid: str, spec,
                      approved_keys: list[int]) -> tuple[dict, dict]:
    """合并**实际获准的键集** → 门前逐项核 `rep_keys` 等于预期、
    `len(rep_keys)==len(reps)` → 受控接口 → 负端门（must_verify=True）。"""
    stage2_lo = spec.n_stage1 if (spec.role == "neg" and spec.appendable) \
        else spec.n_stage1
    stages = sorted({1 if k < stage2_lo else 2 for k in approved_keys})
    paths: list[Path] = []
    for st in stages:
        paths += runner.list_shards(out_dir, sid, st)
    merged = runner.merge_shards(paths, expected_reps=list(approved_keys))
    keys = sorted(merged)
    if keys != sorted(approved_keys):
        raise RuntimeError(f"{sid}：实际交付键集 {keys[:10]}… 与获准键集 "
                           f"{sorted(approved_keys)[:10]}… 不一致")
    flat = runner.gate_inputs_from_records(
        [merged[k] for k in keys], keys=keys)
    assert len(flat) == len(keys) == len(approved_keys)
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys,
                                             must_verify=True)
    return merged, report


CHECKPOINT_FILE = "checkpoint.jsonl"
D2_ROWS_FILE = "d2-rows.jsonl"


def _canonical_line(obj) -> bytes:
    import json as _json
    return _json.dumps(obj, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")


def _append_intent(out_dir: Path, sid: str, stage: int,
                   keys: list[int]) -> dict:
    """**发布片前**的意图行（绑定六轮·争议②）：为本次条件、阶段与确切
    键留下可恢复的登记（prev 链续接）——重启只接纳与意图相符的片。"""
    lines = _read_lines(out_dir, CHECKPOINT_FILE)
    prev = (hashlib.sha256(_canonical_line(lines[-1])).hexdigest()
            if lines else "genesis")
    line = {"kind": "intent", "scenario": sid, "stage": stage,
            "keys": sorted(int(k) for k in keys), "prev": prev}
    # **绑定十三次·写端(i)**：规范行体落盘（UTF-8 紧凑、排序键——与锚
    # 工具 `canonical_line_bytes` 同一口径）＋显式 LF 分行（二进制追加，
    # 不经文本层行尾翻译）；prev 链仍按前一行解析体的规范字节计算
    with open(Path(out_dir) / CHECKPOINT_FILE, "ab") as fh:
        fh.write(_canonical_line(line) + b"\n")
    return line


def _shard_attempt_keys(payload: dict) -> set:
    """一张分片的**完整尝试键**（成功 ∪ 封存失败 ∪ 停止——绑定七轮·矩阵
    21：认领依据必须覆盖全部尝试键，只看成功键不够）。**绑定十轮（矩阵
    21a）：数值数组在转换前核原值**——failed_reps 逐项与 stop_records 的
    rep 须为严格整数（布尔/浮点/字符串拒）、records 键与资源键须为规范
    整数字符串（`str(int(s)) == s`，" 0"/"+0"/"00" 别名拒）——-0.75 一类
    不经 int() 截断成别的 rep。"""
    meta = payload["meta"]
    sid = meta.get("scenario")
    stage = meta.get("stage")
    attempts: set = set()
    for k in payload["records"]:
        try:
            ik = int(k)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                f"分片（{sid!r} stage{stage!r}）记录键 {k!r} 不是整数 rep"
                "——数值键转换前核原值（绑定十轮·矩阵 21a）") from exc
        if str(ik) != k:
            raise RuntimeError(
                f"分片（{sid!r} stage{stage!r}）记录键 {k!r} 不是规范整数"
                f"字符串（应为 {str(ik)!r}）——别名键经 int() 会折算成别的"
                " rep（绑定十轮·矩阵 21a）")
        attempts.add(ik)
    for r in meta.get("failed_reps") or []:
        if isinstance(r, bool) or not isinstance(r, int):
            raise RuntimeError(
                f"分片（{sid!r} stage{stage!r}）封存失败索引 {r!r} 不是"
                "严格整数——数值数组转换前核原值，不经 int() 折算"
                "（绑定十轮·矩阵 21a）")
        attempts.add(r)
    for s in meta.get("stop_records") or []:
        rep = s.get("rep") if isinstance(s, dict) else None
        if rep is None:
            continue
        if isinstance(rep, bool) or not isinstance(rep, int):
            raise RuntimeError(
                f"分片（{sid!r} stage{stage!r}）停止记录 rep {rep!r} 不是"
                "严格整数——数值数组转换前核原值，不经 int() 折算"
                "（绑定十轮·矩阵 21a）")
        attempts.add(rep)
    for rk, rv in (meta.get("resources") or {}).items():
        if not (isinstance(rv, dict) and rv.get("status") == "sealed_stop"):
            continue
        try:
            ik = int(rk)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                f"分片（{sid!r} stage{stage!r}）资源键 {rk!r} 不是整数 rep"
                "——数值键转换前核原值（绑定十轮·矩阵 21a）") from exc
        if str(ik) != rk:
            raise RuntimeError(
                f"分片（{sid!r} stage{stage!r}）资源键 {rk!r} 不是规范整数"
                f"字符串（应为 {str(ik)!r}）——别名键经 int() 会折算成别的"
                " rep（绑定十轮·矩阵 21a）")
        attempts.add(ik)
    return attempts


def _strict_int_keys(value, what: str) -> list:
    """账本键列表的**原始整数键**严格核（绑定九轮·矩阵 21a）：每个元素必须
    是 int 且不是 bool——非整值（0.75、"0"、true 一类）**不经 int() 折算**
    一律拒绝（父版先 int() 会让登记 attempt_keys=[0.75] 的认领行与实际片键
    {0} 判为匹配）。"""
    if not isinstance(value, list):
        raise RuntimeError(
            f"{what}须为整数键列表，得到 {type(value).__name__}"
            "（绑定九轮·矩阵 21a：账本键类型严格，不经 int()）")
    for k in value:
        if isinstance(k, bool) or not isinstance(k, int):
            raise RuntimeError(
                f"{what}含非整数键 {k!r}（绑定九轮·矩阵 21a：账本键类型严格"
                "——0.75、布尔、字符串之类不经 int() 折算，一律拒绝）")
    return sorted(value)


def _attest_row_semantic_check(out_dir: Path, ln: dict, intent_keys) -> dict:
    """单条认领行的语义核验（绑定九轮·矩阵 21a 收口）：① 账本三套键列表
    类型严格（原始整数，不经 int()）；② 片在盘、自哈希与登记一致、**片头
    条件/阶段与登记一致**——复送应证明本次封片与认领记录相符；③ 成功键/
    失败键/完整尝试键（成功∪封存失败∪停止）与片内容逐项相等；④ 完整尝试
    键 ⊆ 前驱对应意图行的键集（无意图行或键集不覆盖即拒——认领必须回核
    意图的条件/阶段/键集）。返回片 payload。"""
    sid = ln.get("scenario")
    stage = ln.get("stage")
    name = ln.get("shard")
    if not isinstance(sid, str) or not sid or isinstance(stage, bool) \
            or not isinstance(stage, int) or not isinstance(name, str) \
            or not name:
        raise RuntimeError(
            f"认领行字段非法：shard={name!r} scenario={sid!r} "
            f"stage={stage!r}（绑定九轮·矩阵 21a：认领必须回核意图的条件/"
            "阶段/键集）")
    att_keys = _strict_int_keys(ln.get("keys"), f"认领行 {name} 的成功键")
    att_failed = _strict_int_keys(ln.get("failed_keys"),
                                  f"认领行 {name} 的失败键")
    att_attempts = _strict_int_keys(ln.get("attempt_keys"),
                                    f"认领行 {name} 的完整尝试键")
    path = Path(out_dir) / name
    if not path.is_file():
        raise RuntimeError(f"检查点登记的分片丢失：{name}")
    payload = runner.load_shard(path)
    if payload["sha256"] != ln.get("sha256"):
        raise RuntimeError(
            f"认领依据不符：{name} 摘要与登记不一致（同条件同键异内容的片"
            "必须拒绝，绑定七轮·矩阵 21）")
    # 绑定十轮（矩阵 21a）：片内数值尝试索引**转换前核原值**——先于任何
    # int() 比对严格拒绝（failed_reps=[-0.75]、资源键 " 0" 一类）
    _shard_attempt_keys(payload)
    meta = payload["meta"]
    meta_stage = meta.get("stage")
    if meta.get("scenario") != sid or isinstance(meta_stage, bool) \
            or not isinstance(meta_stage, int) or meta_stage != stage:
        raise RuntimeError(
            f"认领依据不符：{name} 片头条件/阶段"
            f"（{meta.get('scenario')!r}/stage{meta_stage!r}）与登记"
            f"（{sid!r}/stage{stage!r}）不一致——复送应证明本次封片与认领"
            "记录相符（绑定九轮·矩阵 21a）")
    if sorted(int(k) for k in payload["records"]) != att_keys or \
            sorted(int(r) for r in meta.get("failed_reps") or []) != \
            att_failed or \
            sorted(_shard_attempt_keys(payload)) != att_attempts:
        raise RuntimeError(
            f"认领依据不符：{name} 成功键/失败键/完整尝试键集合与片内容"
            "不一致（绑定七/八轮·矩阵 21）")
    if intent_keys is None:
        raise RuntimeError(
            f"认领依据不符：{name}（{sid} stage{stage}）之前无对应意图行"
            "——认领必须回核意图的条件/阶段/键集（绑定九轮·矩阵 21a）")
    if not set(att_attempts) <= set(intent_keys):
        raise RuntimeError(
            f"认领依据不符：{name} 完整尝试键 {att_attempts} 越出前驱意图行"
            f"键集 {sorted(intent_keys)}——attest 与 intent 的键集不符即拒"
            "（绑定九轮·矩阵 21a）")
    return payload


def _attest_entries(out_dir: Path, sid: str, stage: int,
                    keys: list[int]) -> list[dict]:
    """片内容确定后、发布前的**认领登记**（绑定七轮·矩阵 21；**绑定八轮·
    矩阵 21 收口**）：片名、自哈希与完整尝试键——只列条件/阶段相符、
    **完整尝试键（成功 ∪ 封存失败 ∪ 停止）非空且 ⊆ 意图键**的未发布片。
    只看成功键不够：请求 {0} 时成功 {0}、另含失败键 {1} 的片不得认领；
    反过来，无成功键的**失败片**（fill_missing 全失败封存）也要在此登记
    认领依据——重启不得把自己生成的片当无依据片拒。每张片的成功键集、
    失败键集与完整尝试键集在此封存（采纳端逐项比对，三个集合都相等）。"""
    lines = _read_lines(out_dir, CHECKPOINT_FILE)
    released = {ln["shard"] for ln in lines if ln.get("kind") == "release"}
    want = {int(k) for k in keys}
    out = []
    for path in sorted(Path(out_dir).glob(
            f"shard-{sid}-stage{stage}-*.json")):
        if path.name in released:
            continue
        payload = runner.load_shard(path)
        meta = payload["meta"]
        attempts = _shard_attempt_keys(payload)
        if meta.get("scenario") != sid or meta.get("stage") != stage                 or not attempts or not attempts <= want:
            continue
        failed_keys = {int(r) for r in meta.get("failed_reps") or []}
        out.append({"shard": path.name, "sha256": payload["sha256"],
                    "scenario": sid, "stage": stage,
                    "keys": sorted(int(k) for k in payload["records"]),
                    "failed_keys": sorted(failed_keys),
                    "attempt_keys": sorted(attempts)})
    # 绑定九轮（矩阵 21a）：两张未发布片的**完整尝试键集相同**（同条件同
    # 阶段）时不得都列为候选——认领行是"片名+自哈希+键集"的证据绑定，键集
    # 相同而内容不同即无法证明哪张是真实补片结果。取"拒绝歧义"（恢复端则
    # 只认与 attest 摘要相符的一张，另一张按无认领依据拒——两态行为均有
    # 用例钉住）：枚举时还没有 attest 摘要可比，唯一安全的动作是拒绝登记。
    # **绑定十轮（矩阵 21a）**：完整尝试键集**部分重叠**同样拒绝（真片
    # {150…199} 含封存失败 199、外来片只报 {199} 成功时，父版权拒"键集
    # 相等"漏过部分重叠，外来成功记录被认领）——同一意图行下一次 fill 只
    # 尝试每个 rep 一次，认领须区分本次实际封片与重叠候选；互不重叠的多片
    # 与后续新意图行的原键重试不受影响（各自用例钉住）。
    seen_attempt_sets: dict = {}
    seen_attempt_keys: set = set()
    for e in out:
        sig = tuple(e["attempt_keys"])
        twin = seen_attempt_sets.get(sig)
        if twin is not None:
            raise RuntimeError(
                f"认领歧义：{twin} 与 {e['shard']} 的完整尝试键集相同"
                f"（{list(sig)}）但内容不同——未发布片不得都列为认领候选，"
                "拒绝登记（绑定九轮·矩阵 21a；恢复端只认与 attest 摘要相符"
                "的一张）")
        overlap = set(sig) & seen_attempt_keys
        if overlap:
            raise RuntimeError(
                f"认领重叠：{e['shard']} 的完整尝试键 {sorted(overlap)} 与"
                "先行候选片重叠——同一意图行下一次 fill 只尝试每个 rep "
                "一次，部分重叠的候选片不得都列为认领对象，拒绝登记"
                "（绑定十轮·矩阵 21a：认领须区分本次实际封片与重叠候选）")
        seen_attempt_sets[sig] = e["shard"]
        seen_attempt_keys |= set(sig)
    return out


def _append_attest(out_dir: Path, entries: list[dict]) -> None:
    """认领行（绑定七轮·矩阵 21；绑定八轮收口）：内容确定后、发布前追加
    ——重启据此**逐项比对**（片名/自哈希/成功键集/失败键集/完整尝试键），
    同键异内容、成功↔失败组成互换的片不得冒领。"""
    if not entries:
        return
    lines = _read_lines(out_dir, CHECKPOINT_FILE)
    prev = (hashlib.sha256(_canonical_line(lines[-1])).hexdigest()
            if lines else "genesis")
    with open(Path(out_dir) / CHECKPOINT_FILE, "ab") as fh:
        for e in entries:
            line = {"kind": "attest", "scenario": e["scenario"],
                    "stage": e["stage"], "shard": e["shard"],
                    "sha256": e["sha256"],
                    "keys": list(e.get("keys") or []),
                    "failed_keys": list(e.get("failed_keys") or []),
                    "attempt_keys": list(e["attempt_keys"]), "prev": prev}
            prev = hashlib.sha256(_canonical_line(line)).hexdigest()
            # **绑定十三次·写端(i)**：规范行体＋显式 LF（同 `_append_intent`）
            fh.write(_canonical_line(line) + b"\n")


def _release_entries_for_intent(out_dir: Path, sid: str, stage: int,
                                keys: list[int]) -> list[dict]:
    """发布与**已认领**相符的片（绑定七轮·矩阵 21）：只发布此前 attest
    行登记过、尚未发布的片——没有内容确定后的认领登记就没有发布依据。"""
    lines = _read_lines(out_dir, CHECKPOINT_FILE)
    released = {ln["shard"] for ln in lines if ln.get("kind") == "release"}
    return [{"shard": ln["shard"], "sha256": ln["sha256"]}
            for ln in lines
            if ln.get("kind") == "attest"
            and ln.get("scenario") == sid and ln.get("stage") == stage
            and ln["shard"] not in released]


def _pending_release_entries(out_dir: Path,
                             checkpoint_lines: list | None = None) -> list:
    """**待发布的认领**（绑定十轮·矩阵 21a/57-1）：attest 已登记、release
    未登记的片（片名 → 自哈希，按链序去重）——合法 attest → release 中断
    （进程在追加发布行前中止）留下的窗口。
    **第十五次 Q2 ⑧（争议 ⑧·恢复路径核后重读）**：待发布集合只从本次
    核验的**已核视图**算——正式恢复传入验链／首批扫描返回的行；核后、读前
    追加的认领行不在视图内、不列为待发布（父版 `_read_lines` 重读：对账
    之后插入的伪造认领行取得发布凭据）。未传则现场验链、只用其返回值。"""
    lines = _verified_checkpoint_lines(out_dir, checkpoint_lines)
    released = {ln["shard"] for ln in lines if ln.get("kind") == "release"}
    out: list = []
    seen: set = set()
    for ln in lines:
        if ln.get("kind") != "attest":
            continue
        name = ln.get("shard")
        if not isinstance(name, str) or name in released or name in seen:
            continue
        seen.add(name)
        out.append({"shard": name, "sha256": ln.get("sha256")})
    return out


def _complete_pending_releases(out_dir: Path,
                               checkpoint_lines: list | None = None) -> int:
    """**幂等完成待发布的认领**（绑定十轮·矩阵 21a/57-1；**绑定十一次：
    调用点移到原 manifest 全部 resume_plan 对账通过之后**——对账拒绝的
    恢复零发布，裁决①）：在恢复核验（链核 + 全目录内层身份核 + 有
    manifest 路径的原 manifest 全部对账）通过之后调用——为 attest 已登记、
    release
    未登记的片补写发布行，再决定是否补 rep。没有这一步，最后一张真片
    （只有 attest）会让 `_complete_stage` 见 missing=[] 早退，release 永远
    不写，已核库存缺片，批末对同一条合法交付行报「D2 账本来源片不在本次
    运行已核库存」，同一身份再跑仍无发布机会；同窗口中断的旧失败片先获
    补发布后，原键补算的新片也不再与其构成认领歧义（先后两条意图行各授权
    一次尝试）。幂等：无待发布即不写任何行。
    **第十五次 Q2 ⑧（争议 ⑧·追加端）**：待发布集合与追加的 `prev` 同出
    **一份已核视图**——调用方传入本次验链／首批扫描返回的已核行
    （`checkpoint_lines`；未传则现场验链），两处都不重读文件。追加之前
    `_append_checkpoint` 先核盘上检查点与该视图逐行规范字节相等：核验之后
    盘面再变即已核前缀失效，受控退出、本进程**零追加**（须重新从验链、对账
    开始）。合法多条待发布的 `prev` 连续相接与重试幂等（首次 +1、重试 +0）
    不变；无待发布时不写任何行——交回批次之前的出口核对由调用方
    `_resume_checkpoint` 经 `_require_recovery_exit_view` 完成。"""
    verified = _verified_checkpoint_lines(out_dir, checkpoint_lines)
    entries = _pending_release_entries(out_dir, verified)
    if entries:
        _append_checkpoint(out_dir, entries, checkpoint_lines=verified)
        _log(f"恢复核验通过：幂等补写 {len(entries)} 条待发布 release"
             "（attest → release 中断的认领收尾，绑定十轮·矩阵 21a/57-1）")
    return len(entries)


def _checkpoint_adopted_shards(out_dir: Path,
                               manifest_shards: dict,
                               checkpoint_lines: list | None = None) -> dict:
    """重启接纳集合（绑定六轮·争议②；**绑定七/八轮·矩阵 21 收口**；**绑定
    九轮·矩阵 21a 语义核验**）：发布行采纳其分片；**认领行（attest）**经
    `_attest_row_semantic_check` 逐项比对与语义核验后采纳（片名、自哈希、
    片头条件/阶段、成功/失败/完整尝试键与盘上分片一致，且完整尝试键 ⊆
    前驱对应意图行键集——账本键原始整数、不经 int()）——仅"键 ⊆ 意图"的
    **意图行不再构成认领依据**，同条件、同键、内容不同但自哈希自洽的片
    一律拒绝；与登记/发布/认领均不相符的片不接纳（由 resume_plan 按"未
    登记新片"拒绝）。
    **第十五次 Q2 ⑧（争议 ⑧·恢复路径核后重读）**：接纳集合只从本次核验
    的**已核视图**算——正式恢复传入 `_verify_checkpoint_chain` 返回的行
    （`checkpoint_lines`）；核后、读前追加的行不在视图内、不获接纳（父版
    此处 `_read_lines` 重读文件：链核之后插入的伪造孤立 release 行把未
    登记的外来片补进候选清单，对账完成键随之增加）。未传则现场验链、只用
    其返回值（`_verified_checkpoint_lines`）。"""
    adopted: dict = {}
    lines = _verified_checkpoint_lines(out_dir, checkpoint_lines)
    released = {ln["shard"] for ln in lines if ln.get("kind") == "release"}
    # 按链序为每条认领行维护"其前最近一条同（条件,阶段）意图行"的严格
    # 整数键集（绑定九轮·矩阵 21a）+ 该意图行下已认领的完整尝试键
    # （绑定十轮·矩阵 21a：新意图行重置——原键重试按新一次授权放行）
    last_intent: dict = {}
    intent_claimed: dict = {}
    for ln in lines:
        if ln.get("kind") == "intent":
            sid_i = ln.get("scenario")
            st_i = ln.get("stage")
            if not isinstance(sid_i, str) or not sid_i \
                    or isinstance(st_i, bool) or not isinstance(st_i, int):
                raise RuntimeError(
                    f"意图行字段非法：scenario={sid_i!r} stage={st_i!r}"
                    "（绑定九轮·矩阵 21a）")
            last_intent[(sid_i, st_i)] = frozenset(_strict_int_keys(
                ln.get("keys"), f"意图行（{sid_i} stage{st_i}）的 keys"))
            intent_claimed[(sid_i, st_i)] = set()
            continue
        if ln.get("kind") == "release":
            if ln["shard"] not in manifest_shards:
                payload = runner.load_shard(Path(out_dir) / ln["shard"])
                adopted[ln["shard"]] = {
                    "sha256": payload["sha256"],
                    "keys": sorted(int(k) for k in payload["records"]),
                    "scenario": payload["meta"].get("scenario"),
                    "stage": payload["meta"].get("stage")}
            continue
        if ln.get("kind") != "attest":
            continue
        # 绑定十轮（矩阵 21a）：同一意图行下各认领片的**完整尝试键两两不相
        # 交**——对每条认领行（含已发布/已登记片的认领行）先核重叠；部分
        # 重叠即外来候选（一次意图授权只尝试每个 rep 一次）
        attempts = set(_strict_int_keys(
            ln.get("attempt_keys"),
            f"认领行 {ln.get('shard')!r} 的完整尝试键"))
        ck = (ln.get("scenario"), ln.get("stage"))
        claimed = intent_claimed.setdefault(ck, set())
        overlap = attempts & claimed
        if overlap:
            raise RuntimeError(
                f"认领重叠：{ln.get('shard')!r} 与同一意图行"
                f"（{ln.get('scenario')!r} stage{ln.get('stage')!r}）下先行"
                f"认领片的完整尝试键重叠 {sorted(overlap)}——一次意图授权只"
                "尝试每个 rep 一次，重叠片不得都获认领（绑定十轮·矩阵 21a："
                "认领须区分本次实际封片与重叠候选）")
        claimed |= attempts
        # 已发布/已登记/已采纳的片不再经认领行重复接纳（released 参与守卫，
        # CI #623 语义守卫保留；已发布片的认领行语义核验由
        # _verify_checkpoint_chain 全量执行）
        if ln["shard"] in manifest_shards or ln["shard"] in adopted                 or ln["shard"] in released:
            continue
        payload = _attest_row_semantic_check(
            out_dir, ln, last_intent.get((ln.get("scenario"),
                                          ln.get("stage"))))
        adopted[ln["shard"]] = {
            "sha256": payload["sha256"],
            "keys": sorted(int(k) for k in payload["records"]),
            "scenario": payload["meta"].get("scenario"),
            "stage": payload["meta"].get("stage")}
    return adopted


def _no_duplicate_json_keys(pairs):
    """object_pairs_hook：JSON 对象出现重复键即抛（绑定八轮·矩阵 57）——
    同一 `rows` 内重名条件不得被 json.loads 末值覆盖后漏过重复检查。"""
    seen: dict = {}
    for k, v in pairs:
        if k in seen:
            raise RuntimeError(
                f"JSON 对象出现重复键 {k!r}——解析层拒绝（绑定八轮·矩阵 57："
                "重名条件不得靠末值覆盖混过重复检查）")
        seen[k] = v
    return seen


def _read_lines(out_dir: Path, name: str) -> list:
    path = Path(out_dir) / name
    if not path.is_file():
        return []
    return [json.loads(ln, object_pairs_hook=_no_duplicate_json_keys)
            for ln in
            path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _require_checkpoint_prefix(out_dir: Path, verified_lines: list,
                               *, written: int = 0) -> None:
    """**写前核对**（第十五次 Q2 ⑧·争议 ⑧·追加端；codex 2026-12-04 第六批裁决
    Q1·R2 逐行规范字节）：盘上检查点须与本次核验的**已核视图逐行规范字节
    相等**——行数相同，且每行解析体的 `_canonical_line`（键排序、紧凑分隔、
    UTF-8）逐字节相同才放行；恢复补发布的 `prev` 只能接在本次验链通过的那段
    前缀上。放行判断与首个差异行的定位出自同一次逐行比较。核验之后盘面再变
    ——多出、缺少、某行起内容不同（含**数值同值的类型改写**：`1`→`1.0`／
    `true`、`[0]`→`[0.0]`／`[false]` 解析后 Python 相等、规范字节不同）、出现
    不可解析的行——即已核前缀失效：受控退出（RuntimeError——不写任何字节；
    调用方在本函数之后才打开追加句柄），须重新从验链、对账开始。只改键序、
    分隔空白、空行与 LF／CRLF 行尾的旧快照解析体不变、规范字节相同，照常可
    恢复，原字节原样保留（追加端只以二进制追加规范行；`prev` 按前一行解析体
    的规范字节计算）。`written`＝本次恢复在此之前已为已核认领补写的 release
    行数，只进消息（追加端打开句柄前的那次核对恒为 0）。"""
    clause = ("本进程零追加、不补写发布凭据" if not written
              else f"本进程此前已为已核认领补写 {written} 条 release、"
                   "此后不再追加")
    tail = ("——已核前缀失效，受控退出：" + clause
            + "，须重新从验链、对账开始（第十五次 Q2 ⑧：追加的 prev 只能接在"
              "与本次核验相符的前缀上）")
    try:
        current = _read_lines(out_dir, CHECKPOINT_FILE)
    except ValueError as exc:  # json.JSONDecodeError／UnicodeDecodeError 的基类
        raise RuntimeError(
            f"检查点在本次核验之后已变化（{CHECKPOINT_FILE} 出现不可解析的"
            f"行：{exc}）" + tail) from exc
    first_diff = next((i for i, (disk, view) in enumerate(
        zip(current, verified_lines))
        if _canonical_line(disk) != _canonical_line(view)), None)
    if first_diff is None and len(current) == len(verified_lines):
        return
    n_verified, n_current = len(verified_lines), len(current)
    if first_diff is not None:
        disk = _canonical_line(current[first_diff]).decode("utf-8")
        view = _canonical_line(verified_lines[first_diff]).decode("utf-8")
        detail = f"第 {first_diff + 1} 行起内容不同（盘上 {disk}／已核视图 {view}）"
    elif n_current > n_verified:
        detail = f"盘上多出 {n_current - n_verified} 行"
    else:
        detail = f"盘上少 {n_verified - n_current} 行"
    raise RuntimeError(
        f"检查点在本次核验之后已变化（{CHECKPOINT_FILE}：已核视图 "
        f"{n_verified} 行、盘上现有 {n_current} 行，{detail}）" + tail)


def _release_lines(checkpoint_lines: list, entries: list[dict]) -> list[dict]:
    """将要追加的 release 行（**纯计算、不读盘**）：由已核视图与发布集合算出
    ——首条的 `prev` 接在视图末行解析体的规范字节哈希上（视图为空则
    genesis），其后逐行续接。追加端 `_append_checkpoint` 据此落盘；恢复出口
    的写前核对据此得到期望的盘面（已核视图＋这些行）。"""
    prev = (hashlib.sha256(_canonical_line(checkpoint_lines[-1])).hexdigest()
            if checkpoint_lines else "genesis")
    out: list = []
    for e in entries:
        line = {"kind": "release", "shard": e["shard"],
                "sha256": e["sha256"], "prev": prev}
        prev = hashlib.sha256(_canonical_line(line)).hexdigest()
        out.append(line)
    return out


def _require_recovery_exit_view(out_dir: Path, verified: list) -> None:
    """**恢复出口的写前核对**（codex 2026-12-04 第六批裁决 Q1·R1）：两条恢复
    路径在**成功交回批次之前**核对盘上检查点＝已核视图＋本进程刚为已核认领
    补写的 release 行——**无待发布项时同样核对**（已核视图为空亦然）。此前
    写前核对只在有待发布、打开追加句柄之前到达：恢复路径无可写时返回「接
    受」，批次随即在已变化的盘面上补片（`_complete_stage` 以盘上末行取
    `prev`、把在盘未发布的认领全列为发布对象），核后出现的伪造认领因此得到
    release。有待发布项时打开追加句柄之前的那次核对不变；这里期望的盘面含
    本进程合法补写的行——不拿旧视图误拒刚写的 release。"""
    written = _release_lines(verified,
                             _pending_release_entries(out_dir, verified))
    _require_checkpoint_prefix(out_dir, list(verified) + written,
                               written=len(written))


def _append_checkpoint(out_dir: Path, entries: list[dict],
                       checkpoint_lines: list | None = None) -> None:
    """批中已封片的**登记依据**（绑定五轮 §3 后续批中断）：追加带前驱
    哈希的检查点行（prev = 上一行的规范字节 SHA-256，首行 prev=
    "genesis"）——重启据此把合法新片按原键续算，而不是按"未登记新片"
    拒绝。
    **第十五次 Q2 ⑧（争议 ⑧·追加端）**：`checkpoint_lines`＝本次核验的
    已核视图（恢复补发布传入）——`prev` 接在**已核视图的末行**上，且写前
    先经 `_require_checkpoint_prefix` 核盘上检查点与该视图逐行规范字节相等，
    不等即受控退出、不打开追加句柄（本进程零追加）。不传（`_complete_stage`
    与证据夹具的批中序列）时沿用既有口径：`prev` 取当前盘上末行。追加的行
    由 `_release_lines` 从视图与发布集合算出。"""
    if not entries:
        return
    if checkpoint_lines is None:
        checkpoint_lines = _read_lines(out_dir, CHECKPOINT_FILE)
    else:
        _require_checkpoint_prefix(out_dir, checkpoint_lines)
    with open(Path(out_dir) / CHECKPOINT_FILE, "ab") as fh:
        for line in _release_lines(checkpoint_lines, entries):
            # **绑定十三次·写端(i)**：规范行体＋显式 LF（同 `_append_intent`）
            fh.write(_canonical_line(line) + b"\n")


def _verify_checkpoint_chain(out_dir: Path) -> list:
    """核检查点链：prev 前驱哈希逐行相接、release 行分片在盘且摘要相符、
    **attest 行语义核验**（`_attest_row_semantic_check`——账本键原始整数
    不经 int()、片头条件/阶段与登记一致、成功/失败/完整尝试键与片内容
    逐项相等、完整尝试键 ⊆ 前驱对应意图行键集；绑定九轮·矩阵 21a 收口）；
    断裂/篡改/同键异内容即 RuntimeError。"""
    lines = _read_lines(out_dir, CHECKPOINT_FILE)
    prev = "genesis"
    last_intent: dict = {}
    intent_claimed: dict = {}
    attested: dict = {}
    for ln in lines:
        if ln.get("prev") != prev:
            raise RuntimeError(
                f"检查点链断裂（{CHECKPOINT_FILE}）：期望 prev={prev}，"
                f"得到 {ln.get('prev')!r}（前驱校验，绑定六轮）")
        prev = hashlib.sha256(_canonical_line(ln)).hexdigest()
        if ln.get("kind") == "intent":
            # 意图行无分片可核；键类型严格核并记录，供后续认领行回核
            # （绑定九轮·矩阵 21a）；新意图行重置该行的已认领尝试键
            # （绑定十轮·矩阵 21a：原键重试按新一次授权放行）
            sid_i = ln.get("scenario")
            st_i = ln.get("stage")
            if not isinstance(sid_i, str) or not sid_i \
                    or isinstance(st_i, bool) or not isinstance(st_i, int):
                raise RuntimeError(
                    f"意图行字段非法：scenario={sid_i!r} stage={st_i!r}"
                    "（绑定九轮·矩阵 21a）")
            last_intent[(sid_i, st_i)] = frozenset(_strict_int_keys(
                ln.get("keys"), f"意图行（{sid_i} stage{st_i}）的 keys"))
            intent_claimed[(sid_i, st_i)] = set()
            continue
        path = Path(out_dir) / ln["shard"]
        if not path.is_file():
            raise RuntimeError(f"检查点登记的分片丢失：{ln['shard']}")
        payload = runner.load_shard(path)
        if payload["sha256"] != ln["sha256"]:
            raise RuntimeError(f"检查点登记的分片摘要不符：{ln['shard']}")
        if ln.get("kind") == "attest":
            _attest_row_semantic_check(
                out_dir, ln, last_intent.get((ln.get("scenario"),
                                              ln.get("stage"))))
            # 绑定十轮（矩阵 21a）：同一意图行下各认领片的完整尝试键两两
            # 不相交；发布行据此可回核前驱认领（attested 表）
            attested[ln["shard"]] = ln["sha256"]
            attempts = set(_strict_int_keys(
                ln.get("attempt_keys"),
                f"认领行 {ln['shard']} 的完整尝试键"))
            claimed = intent_claimed.setdefault(
                (ln.get("scenario"), ln.get("stage")), set())
            overlap = attempts & claimed
            if overlap:
                raise RuntimeError(
                    f"认领重叠：{ln['shard']} 与同一意图行"
                    f"（{ln.get('scenario')!r} stage{ln.get('stage')!r}）下"
                    f"先行认领片的完整尝试键重叠 {sorted(overlap)}——一次"
                    "意图授权只尝试每个 rep 一次，重叠片不得都获认领"
                    "（绑定十轮·矩阵 21a：认领须区分本次实际封片与重叠"
                    "候选）")
            claimed |= attempts
        elif ln.get("kind") == "release":
            # 绑定十轮（矩阵 57-1·G4c）：正式写端只从已有 attest 生成
            # release——每条发布行的前驱须有同名、同摘要 attest 行且相符，
            # 孤立 release 不给副本登记身份
            if attested.get(ln["shard"]) != ln["sha256"]:
                raise RuntimeError(
                    f"孤立 release：{ln['shard']} 无前驱同名、同摘要的 "
                    "attest 认领行——正式写端只从已有 attest 生成 release，"
                    "无认领依据的发布行不得给副本登记身份（绑定十轮·"
                    "矩阵 57-1/G4c）")
    return lines


def _verified_checkpoint_lines(out_dir: Path,
                               checkpoint_lines: list | None = None) -> list:
    """读端取得检查点内容的**唯一口径**（绑定十四次·阻断 B2）：调用方已持有
    **本次门** `_verify_checkpoint_chain` 返回的已核行时原样传入——不重读
    文件，门核与读取之间盘面再变也不影响已核视图（父版门核的返回值被
    丢弃、库存/外条件归属/逐条件登记各自重读：审核② B9 在核后、读前追加
    虚假登记，16 键翻转）；未传则现场验链并**只用其返回值**。读端的任何
    路径都不得以 `_read_lines` 的重读结果充当已核内容（带外直调读端同样
    先验链）。裁决 Q2.1：「同一份」取同一份已核内容，无须引入全目录并发
    锁；传给本函数的行只能来自 `_verify_checkpoint_chain` 的返回值。"""
    if checkpoint_lines is None:
        return _verify_checkpoint_chain(out_dir)
    return checkpoint_lines


def _scan_run_directory(out_dir: Path) -> list:
    """**首批中断**的全目录对账（绑定五轮 §3；绑定六轮·矩阵 44 收口；
    **绑定七/八轮·矩阵 21/44/45 收口**）：运行级凭据消费 → 检查点链 →
    **认领覆盖核**（盘上每张片都必须有 release/attest 认领依据——检查点
    文件缺失时同样拒绝：无认领依据的片不得凭"身份/指纹/资源自洽"混入，
    绑定八轮·矩阵 21）→ 按（条件,阶段）分组对**已枚举路径**跑
    `stage_inventory` **全套核** + **角色阶段合法性** → 停止凭据阻断
    ——在首个新 rep 之前。
    **第十五次 Q2 ⑧（争议 ⑧·恢复路径核后重读）**：返回本次链核的**已核
    行**（检查点文件缺失时为空列表）——调用方把它们交给
    `_complete_pending_releases`，补发布的待发布集合与 `prev` 都不重读
    文件（父版扫描之后补发布另行重读：扫描已核之后插入的认领行取得发布
    凭据）。"""
    runner.consume_run_level_credentials(out_dir)
    disk_names = {p.name for p in Path(out_dir).glob("shard-*.json")}
    cp_exists = (out_dir / CHECKPOINT_FILE).is_file()
    lines: list = []
    if cp_exists:
        lines = _verify_checkpoint_chain(out_dir)
        claimed = {ln["shard"] for ln in lines
                   if ln.get("kind") in ("release", "attest")}
        unclaimed = sorted(disk_names - claimed)
        if unclaimed:
            raise RuntimeError(
                f"分片 {unclaimed[:3]}… 无认领依据（未登记发布/认领行，共 "
                f"{len(unclaimed)} 张）——同键异内容的片不得凭自洽混入，"
                "另立运行身份（绑定七轮·矩阵 21）")
    elif disk_names:
        raise RuntimeError(
            f"分片 {sorted(disk_names)[:3]}… 无认领依据（{CHECKPOINT_FILE} "
            "整个缺失——首批无检查点时，身份、指纹与资源自洽的预置片不得"
            "进入正式运行：无依据即拒，须另立运行身份；绑定八轮·矩阵 21）")
    _full_directory_inventory(out_dir)
    return lines


def _full_directory_inventory(out_dir: Path) -> None:
    """全目录内层身份与资源核验（绑定八轮·矩阵 44 抽出共用）：首批扫描与
    **带 manifest 的恢复**在首个新 rep 前都必须执行——按（条件,阶段）分组
    对已枚举路径跑 `stage_inventory` 全套核（自哈希/协议/逐 rep 指纹/
    schema 四字段/内外层身份严格整数/片头与阶段区间/重复完成键/资源索引
    一致性）+ 角色阶段合法性 → 停止凭据阻断（消息确指条件/阶段/rep）。"""
    groups: dict[tuple[str, int], list] = {}
    for path in sorted(Path(out_dir).glob("shard-*.json")):
        meta = runner.load_shard(path)["meta"]
        sc, st = meta.get("scenario"), meta.get("stage")
        if sc not in gen.SCENARIOS or st not in (1, 2):
            raise RuntimeError(
                f"分片 {path.name}：条件/阶段非法（{sc!r}/stage{st!r}）")
        # 绑定七轮（矩阵 45）：无 manifest 路径同样核角色的合法阶段
        if st not in {s for s in (1, 2) if runner.rep_range(sc, s)}:
            raise RuntimeError(
                f"分片 {path.name}：条件 {sc} 不允许 stage{st}"
                "（固定单段/无追加路径——角色阶段合法性核，绑定七轮）")
        groups.setdefault((sc, st), []).append(path)
    stopped: list = []
    stopped_groups: list = []
    for (sc, st) in sorted(groups, key=lambda kv: (str(kv[0]), kv[1])):
        # 全套核（异常即抛）；**显式传已枚举路径**——不得按文件名前缀
        # 重新枚举（错名片逃过身份/资源/停止记录核验，绑定七轮·矩阵 44）
        si = runner.stage_inventory(out_dir, sc, st, paths=groups[(sc, st)])
        if si["stopped_keys"]:
            stopped += [(sc, st, k) for k in si["stopped_keys"]]
            stopped_groups.append((sc, st))
    if stopped:
        # 消息与 resume_plan 同构（确指条件/阶段/rep——证据 E2 断言所需）
        detail: list = []
        for (sc, st) in stopped_groups:
            for path in groups[(sc, st)]:
                for rec in runner.load_shard(path)["meta"].get(
                        "stop_records") or []:
                    detail.append((sc, st, rec))
        head = "；".join(f"{sc}/stage{st}：{rec}"
                         for sc, st, rec in detail[:3])
        raise RuntimeError(
            f"存在封存的终止原因 {head}…（共 {len(detail)} 条）"
            "——续算不能越过它，须另立运行身份")


def _d2_expected_conditions(batch_id: int) -> list:
    """该批**应有**的 D2 条件键集合（绑定七轮·矩阵 57a）：三批新增条件数
    11、5、0——第三批无新增行是合法的，不得要求账本有批号 {3} 的行。"""
    return sorted(sid for sid in fixed_batches()[batch_id]
                  if sid in t234gates.D2_MUST_SET)


def _d2_row_sources(out_dir: Path, sid: str) -> dict:
    """一个条件行的来源片绑定（片名 → 在盘摘要；绑定七轮·矩阵 57：结果
    行必须绑定到它声称的条件名下的分片摘要）。"""
    src: dict = {}
    for stage in (1, 2):
        for path in runner.list_shards(out_dir, sid, stage):
            src[path.name] = runner.load_shard(path)["sha256"]
    return src


def _registered_shard_inventory(out_dir: Path,
                                checkpoint_lines: list | None = None) -> dict:
    """当前运行的**已核库存**（绑定九轮·矩阵 57-1）：检查点 release 登记
    行的（片名 → 摘要）。写端按本目录正式片生成 D2 source——每张正式片
    发布前都有 release 登记行（驱动 `_complete_stage` 与证据夹具
    `_claim_seeded` 同规）；读端据此把每行来源片名与摘要核回本次运行的
    已核库存：不在库存内的片名、或摘要与登记不符，一律拒绝——同目录一个
    未登记的普通文件名不得支撑全域 claim。
    **绑定十四次（阻断 B2）**：库存只从 `_verified_checkpoint_lines` 取得
    ——调用方持有本次门的已核行时传入（不重读文件）；缺省现场验链、只用
    其返回值。"""
    inv: dict = {}
    attested: dict = {}
    for ln in _verified_checkpoint_lines(out_dir, checkpoint_lines):
        if ln.get("kind") == "attest":
            name = ln.get("shard")
            sha = ln.get("sha256")
            if isinstance(name, str) and isinstance(sha, str):
                attested[name] = sha  # 前驱认领登记（语义核由链核全量执行）
            continue
        if ln.get("kind") != "release":
            continue
        name = ln.get("shard")
        sha = ln.get("sha256")
        if not isinstance(name, str) or not name or not isinstance(sha, str):
            raise RuntimeError(
                f"检查点发布行字段非法：shard={name!r}（绑定九轮·矩阵 "
                "57-1：已核库存以发布行的片名与摘要为准）")
        # 绑定十轮（矩阵 57-1·G4c）：库存只认有前驱同名、同摘要 attest 的
        # 发布行——孤立 release 不给副本登记身份
        if attested.get(name) != sha:
            raise RuntimeError(
                f"孤立 release：{name} 无前驱同名、同摘要的 attest 认领行"
                "——正式写端只从已有 attest 生成 release，已核库存同样只认"
                "有认领依据的发布行（绑定十轮·矩阵 57-1/G4c）")
        if name in inv and inv[name] != sha:
            raise RuntimeError(
                f"检查点发布行重复且摘要不符：{name}（绑定九轮·矩阵 57-1）")
        inv[name] = sha
    return inv


def _d2_registered_claims(out_dir: Path,
                          checkpoint_lines: list | None = None) -> dict:
    """全部**已核登记**的片（片名 → (登记摘要, 认领条件, 认领阶段)；绑定
    十二次·阻断2 的归属底表）：以已核库存同一口径（每条 release 行须有
    前驱同名、同摘要 attest——孤立 release 不给登记身份），按**前驱认领行
    登记的条件**归属（认领行语义核由链核全量执行——片头条件/阶段与登记
    一致），**不按文件名前缀枚举**。认领行字段（条件/阶段）类型不合法即
    拒——错登记不给归属。读端据此区分「命中本条件前缀的盘上文件」的两态：
    **全局未登记**（任何条件的认领/发布登记里都没有它）与**已核登记给
    另一条件**（其登记归属是别的条件——不是本条件的欠列片）。
    **绑定十四次（阻断 B2）**：归属底表只从 `_verified_checkpoint_lines`
    取得（同 `_registered_shard_inventory`）。"""
    claims: dict = {}
    attested: dict = {}
    for ln in _verified_checkpoint_lines(out_dir, checkpoint_lines):
        if ln.get("kind") == "attest":
            name = ln.get("shard")
            sha = ln.get("sha256")
            if isinstance(name, str) and isinstance(sha, str):
                sc, st = ln.get("scenario"), ln.get("stage")
                if not isinstance(sc, str) or not sc or \
                        isinstance(st, bool) or not isinstance(st, int):
                    # 前驱认领行字段非法——其片一旦被发布即在此点名
                    # （该行尚未被 release 引用时留给链核/库存按既有规则处理）
                    attested[name] = None
                else:
                    attested[name] = (sha, sc, st)
            continue
        if ln.get("kind") != "release":
            continue
        name = ln.get("shard")
        sha = ln.get("sha256")
        if not isinstance(name, str) or not name or not isinstance(sha, str):
            raise RuntimeError(
                f"检查点发布行字段非法：shard={name!r}（绑定九轮·矩阵 "
                "57-1：已核库存以发布行的片名与摘要为准）")
        claim = attested.get(name)
        if claim is None or claim[0] != sha:
            raise RuntimeError(
                f"孤立 release：{name} 无前驱同名、同摘要且字段合法的 "
                "attest 认领行——正式写端只从已有 attest 生成 release，"
                "按认领条件归属来源全集同样只认有认领依据的发布行"
                "（绑定十一次·裁决②）")
        claims[name] = claim
    return claims


def _d2_registered_sources(out_dir: Path, sid: str,
                           checkpoint_lines: list | None = None) -> dict:
    """一个条件的**已登记来源全集**（片名 → 登记摘要；**绑定十一次·
    裁决②**）：`_d2_registered_claims` 的按认领条件过滤——已登记、非
    前缀名的片同样必须列入其条件的 D2 行（漏列已登记片即拒；完整列出
    则由读端按全部尝试重算结论）。`checkpoint_lines`＝本次门的已核行
    （绑定十四次·阻断 B2：不重读文件）。"""
    return {name: claim[0]
            for name, claim in _d2_registered_claims(
                out_dir, checkpoint_lines).items()
            if claim[1] == sid}


def _recompute_condition_conclusion(out_dir: Path, sid: str,
                                    shard_paths: list) -> dict:
    """从**显式给定的来源片**（不按前缀重新枚举）重算该条件的结论
    （绑定八轮·矩阵 57；**绑定九轮·矩阵 57-2 完成规则两端一致**）：负端
    按获准阶段重算门结论（首段 500——首段判 extend 后 500+500；来源含
    **未经 extend 批准**的第二段时镜像 `_run_neg`：送门核出并**强制
    complete=False**——写端在统计门外强制处理未获准第二段，读端同一规则，
    无论门给不给 completion_reason）；正端 200 键重算检出结论。返回
    {complete, verdict, signout, n_keys}；来源覆盖不足（缺 rep）即
    RuntimeError——读端不得从不完整来源得到全域 claim，收官不得把不完整
    来源计作交付。"""
    spec = gen.SCENARIOS[sid]
    by_stage: dict[int, list] = {}
    for p in shard_paths:
        payload = runner.load_shard(Path(p))
        by_stage.setdefault(int(payload["meta"].get("stage") or 0),
                            []).append(Path(p))
    if spec.role == "neg":
        s1 = runner.rep_range(sid, 1)
        try:
            merged1 = runner.merge_shards(by_stage.get(1, []),
                                          expected_reps=s1)
        except runner.MergeError as exc:
            raise RuntimeError(
                f"{sid}：来源片覆盖不足（{exc}）——来源必须覆盖获准键集"
                "（500/1,000 或 200）并支撑角色终局（绑定八轮·矩阵 57）"
                ) from exc
        keys1 = sorted(merged1)
        flat1 = runner.gate_inputs_from_records(
            [merged1[k] for k in keys1], keys=keys1)
        head = t234gates.false_positive_report(flat1, m_min=spec.m_min,
                                               rep_keys=keys1,
                                               must_verify=True)
        approved_stage2 = True
        if head["stage1_decision"] == "extend" and spec.appendable:
            s2 = runner.rep_range(sid, 2)
            try:
                merged2 = runner.merge_shards(by_stage.get(2, []),
                                              expected_reps=s2)
            except runner.MergeError as exc:
                raise RuntimeError(
                    f"{sid}：来源片覆盖不足（{exc}）——首段判 extend 后来源"
                    "必须覆盖追加段全部键（绑定八轮·矩阵 57）") from exc
            keys = keys1 + sorted(merged2)
            flat = runner.gate_inputs_from_records(
                [merged1[k] for k in keys1]
                + [merged2[k] for k in sorted(merged2)], keys=keys)
            final = t234gates.false_positive_report(
                flat, m_min=spec.m_min, rep_keys=keys, must_verify=True)
        elif by_stage.get(2):
            # 未获 extend 的第二段来源——镜像 `_run_neg`：送门核出并
            # **强制 complete=False**（绑定九轮·矩阵 57-2：写端在统计门外
            # 强制处理未获准第二段，读端同一完成规则——父版只送门、门对
            # na+满二段无 completion_reason 时误得 complete=True）
            extra = sorted({int(k) for p in by_stage[2]
                            for k in runner.load_shard(p)["records"]})
            merged2 = runner.merge_shards(by_stage[2], expected_reps=extra)
            keys = keys1 + extra
            flat = runner.gate_inputs_from_records(
                [merged1[k] for k in keys1]
                + [merged2[k] for k in sorted(merged2)], keys=keys)
            final = t234gates.false_positive_report(
                flat, m_min=spec.m_min, rep_keys=keys, must_verify=True)
            approved_stage2 = False
        else:
            final = head
            keys = keys1
        return {"complete": (final["completion_reason"] is None
                             and approved_stage2),
                "verdict": final["verdict"], "signout": final["signout"],
                "n_keys": len(keys)}
    # 正端（must/report_only/power_insufficient）
    try:
        merged = runner.merge_shards(by_stage.get(1, []),
                                     expected_reps=runner.rep_range(sid, 1))
    except runner.MergeError as exc:
        raise RuntimeError(
            f"{sid}：来源片覆盖不足（{exc}）——来源必须覆盖获准键集"
            "（500/1,000 或 200）并支撑角色终局（绑定八轮·矩阵 57）") from exc
    keys = sorted(merged)
    rows = [runner.positive_reps_from_run(merged[k]) for k in keys]
    flat_rows = [x for row in rows for x in row]
    report = t234gates.positive_report(flat_rows, planned_n=spec.planned_n,
                                       role=spec.role,
                                       expected_reps=spec.n_stage1,
                                       m_min=spec.m_min)
    return {"complete": report["complete"], "verdict": report["verdict"],
            "signout": report["signout"], "n_keys": len(keys)}


def _append_d2_rows(out_dir: Path, batch_id: int, rows: dict) -> dict:
    """D2 行持久化（绑定五轮 §3；绑定六轮·矩阵 57；**绑定七轮·矩阵
    56/57 收口**）：每行绑定**来源片摘要与条件键**（source 在行内），行
    以 `line_sha256` 封口（只改账本读不回）；每批行集合须恰为该批应有的
    条件键集合；**同批原样重发幂等接纳**（重算行与账本逐字节一致——批
    中断后的原键续算，绑定七轮·矩阵 56），不一致拒绝并点名批次。"""
    existing = _read_lines(out_dir, D2_ROWS_FILE)
    rows = {sid: dict(row, source=_d2_row_sources(out_dir, sid))
            for sid, row in sorted(rows.items())}
    body = {"batch": batch_id, "rows": rows}
    line = dict(body, line_sha256=hashlib.sha256(
        _canonical_line(body)).hexdigest())
    for ln in existing:
        if ln.get("batch") == batch_id:
            if ln == line:
                _log(f"D2 批 {batch_id} 重发行与账本逐字节一致——幂等接纳"
                     "（绑定七轮·矩阵 56）")
                return line
            raise RuntimeError(
                f"D2 批 {batch_id} 重算行与账本不一致——拒绝并点名"
                f"（账本 line_sha256={str(ln.get('line_sha256'))[:16]}…，"
                f"重算 {line['line_sha256'][:16]}…；绑定七轮·矩阵 56）")
    expected = _d2_expected_conditions(batch_id)
    if sorted(rows) != expected:
        raise RuntimeError(
            f"D2 批 {batch_id} 的条件键集合 {sorted(rows)[:8]}… 与该批应"
            f"有集合（{len(expected)} 条）不符——少一条条件行必须报错"
            "（绑定七轮·矩阵 57）")
    # **绑定十三次·写端(i)**：D2 行与检查点行统一规范行体（UTF-8 紧凑、
    # 排序键）＋显式 LF；行内 `line_sha256`（无该字段的 body 规范字节）
    # 与锚工具对整份文件的原始字节锚（`d2_sha256`）是两个口径，各自成立
    with open(Path(out_dir) / D2_ROWS_FILE, "ab") as fh:
        fh.write(_canonical_line(line) + b"\n")
    return line


def _load_d2_rows(out_dir: Path, checkpoint_lines: list | None = None) -> dict:
    """读端逐行核（绑定七轮·矩阵 57 收口；**绑定九轮·矩阵 57-1 来源归
    属**）：① 行哈希（只改 verdict 不得改变 claim——改了即"账本行被篡改"
    拒绝）；② 每批**应有的条件键集合**（11、5、0——少一条条件行报错，
    不是只得到 claim=False）；③ 结果行的**来源片摘要与条件键**逐项核——
    先把片名与摘要核回**本次运行的已核库存**（`_registered_shard_inventory`
    = 检查点 release 登记行），不在库存内即拒，再核来源片在盘、摘要一致、
    片头条件与行所称条件一致——S-3 片支撑不了 N2-200-b3，同目录未登记的
    普通文件名支撑不了全域 claim；④ 重复批行/重复条件不得以 update 覆盖。
    返回跨批合并行。
    **绑定十四次（阻断 B2）**：读端只消费验链返回的行——`checkpoint_lines`
    须是本次门 `_verify_checkpoint_chain` 的返回值（已核视图，门核与读取
    之间盘面再变不影响归属）；未传则现场验链、只用其返回值（带外直调同样
    不得以重读的登记算归属）。库存、外条件归属、逐条件登记三处同出这一
    份行（父版各自 `_read_lines` 重读文件）。"""
    merged: dict = {}
    seen_batches: set = set()
    cp_lines = _verified_checkpoint_lines(out_dir, checkpoint_lines)
    registered = _registered_shard_inventory(out_dir, checkpoint_lines=cp_lines)
    # **绑定十二次（阻断2）**：完整登记决定已发布片的唯一条件归属——读端
    # 对「命中本条件规范前缀的盘上文件」区分两态：全局未登记（任何条件的
    # 认领/发布登记里都没有它）照旧进应列全集（§23 B8 fail-closed 不回退）；
    # 已核登记给另一条件（按完整认领/发布关系，其登记归属是别的条件）不是
    # 本条件的欠列片——从在盘前缀枚举中剔除（不得因它在盘而要求本条件列
    # 它，也不得把它算进「应列全集」），本条件按自己的登记片列全即读回。
    registered_claims = _d2_registered_claims(out_dir, checkpoint_lines=cp_lines)
    for line in _read_lines(out_dir, D2_ROWS_FILE):
        b = line.get("batch")
        if b not in (1, 2, 3):
            raise RuntimeError(f"D2 账本批号非法：{b!r}（绑定七轮）")
        rows = line.get("rows") or {}
        body = {"batch": b, "rows": rows}
        if hashlib.sha256(_canonical_line(body)).hexdigest() != \
                line.get("line_sha256"):
            raise RuntimeError(
                f"D2 账本行被篡改（批 {b}）：line_sha256 与内容不符——"
                "只改账本 verdict 不得改变 claim（绑定七轮·矩阵 57）")
        expected = _d2_expected_conditions(b)
        if sorted(rows) != expected:
            raise RuntimeError(
                f"D2 批 {b} 的条件键集合 {sorted(rows)[:8]}… 与该批应有"
                f"集合（{len(expected)} 条）不符——少一条条件行必须报错"
                "（绑定七轮·矩阵 57）")
        if b in seen_batches:
            raise RuntimeError(
                f"D2 账本批 {b} 出现多行——不得以 update 覆盖重复条件"
                "（绑定七轮·矩阵 57）")
        seen_batches.add(b)
        for sid, row in rows.items():
            if sid in merged:
                raise RuntimeError(
                    f"D2 条件 {sid} 在账本中重复出现——不得用 update 覆盖"
                    "（绑定七轮·矩阵 57）")
            src = row.get("source") or {}
            if not src:
                raise RuntimeError(
                    f"D2 行 {sid}（批 {b}）未绑定来源片摘要与条件键"
                    "（绑定七轮·矩阵 57）")
            for shard, sha in src.items():
                # 绑定九轮（矩阵 57-1）：来源片名与摘要先核回本次运行的
                # **已核库存**——不在库存内的片名、或摘要与 release 登记
                # 不符，一律拒绝（未登记副本不得替代正式片支撑全域 claim）
                reg = registered.get(shard)
                if reg is None:
                    raise RuntimeError(
                        f"D2 账本来源片不在本次运行已核库存：{shard}"
                        f"（行 {sid}；读端须把来源片名与摘要核回当前运行的"
                        "已核库存——检查点 release 登记行；未登记的普通文件"
                        "名不得支撑全域 claim，绑定九轮·矩阵 57-1）")
                if reg != sha:
                    raise RuntimeError(
                        f"D2 账本来源片摘要与已核库存登记不符：{shard}"
                        f"（行 {sid}；绑定九轮·矩阵 57-1）")
                path = Path(out_dir) / shard
                if not path.is_file():
                    raise RuntimeError(
                        f"D2 账本来源片丢失：{shard}（行 {sid}；账本与"
                        "登记片摘要绑定）")
                payload = runner.load_shard(path)
                if payload["sha256"] != sha:
                    raise RuntimeError(
                        f"D2 账本来源不符：{shard}（行 {sid}；账本与登记"
                        "片摘要绑定，绑定六轮）")
                if payload["meta"].get("scenario") != sid:
                    raise RuntimeError(
                        f"D2 行 {sid} 的来源片 {shard} 属条件 "
                        f"{payload['meta'].get('scenario')!r}——结果行必须"
                        "来自其声称的条件（绑定七轮·矩阵 57）")
            # 绑定十轮（矩阵 57-1/57-2）：行里的来源必须**列全**——读端
            # 独立取得该条件在盘的全部片（写端 `_d2_row_sources` 同一口径，
            # 不依赖行内列表），漏列任一在盘片（含零成功键的片）即拒；
            # 只核「行里列出的片有效」挡不住"省去会改变阶段批准/完成度的
            # 第二段片并重封行哈希"——全域主张不得靠漏列改变。
            # **绑定十一次（裁决②）**：「应列全集」不再只来自文件名前缀
            # ——已核库存中按认领行登记条件归属的**全部登记片**并入全集
            # （`_d2_registered_sources`，片名 → 登记摘要）：已登记、非
            # 前缀名的片漏列即拒，完整列出则按全部尝试重算。在盘前缀枚举
            # 保留（未登记的前缀植入片照样使行不可列全——Z4b fail-closed
            # 不回退）；同名片以登记摘要为准（行引用在盘漂移内容仍被逐项
            # 摘要核拒绝）。无关 JSON（未登记、非前缀名）照旧对全集不可见。
            # **绑定十二次（阻断2）**：命中本条件规范前缀、但已核登记给
            # 另一条件的盘上文件从在盘枚举中剔除（归属底表
            # `registered_claims`）——它不是本条件的欠列片；全局未登记的
            # 前缀文件保留（fail-closed 不回退）。两个条件各自列全自己
            # 登记片的 D2 行须能同时读回。
            foreign = {name for name, claim in registered_claims.items()
                       if claim[1] != sid}
            expected_src = {n: s for n, s in
                            _d2_row_sources(out_dir, sid).items()
                            if n not in foreign}
            expected_src.update(_d2_registered_sources(
                out_dir, sid, checkpoint_lines=cp_lines))
            if dict(src) != expected_src:
                raise RuntimeError(
                    f"D2 行 {sid}（批 {b}）来源片不完整：行列 {len(src)} 片、"
                    f"该条件应列 {len(expected_src)} 片（在盘前缀枚举剔除"
                    "已核登记给另一条件的片 ∪ 本条件已核登记）——读端须独立"
                    "取得该条件的已核来源并核「行里列全了」，漏列会影响阶段"
                    "批准/完成度的片（含零成功键的片，无论片名是否匹配条件"
                    "前缀）一律拒绝（绑定十二/十一/十轮·矩阵 57-1/57-2）")
            # 绑定八轮（矩阵 57-1）：以来源片**重算**结论并核来源覆盖获准
            # 键集与角色终局——账本三结论字段必须由来源数据支撑
            got = _recompute_condition_conclusion(
                out_dir, sid, [Path(out_dir) / shard for shard in src])
            claimed_triple = (row.get("complete"), row.get("verdict"),
                              row.get("signout"))
            got_triple = (got["complete"], got["verdict"], got["signout"])
            if claimed_triple != got_triple:
                raise RuntimeError(
                    f"D2 行 {sid}（批 {b}）结论与来源重算不符：账本"
                    f"{claimed_triple} vs 重算{got_triple}——读端必须核来源"
                    "覆盖获准键集并用来源重算核对结论，只改账本 verdict 或"
                    "用不完整来源支持的全域 claim 一律拒绝（绑定八轮·"
                    "矩阵 57）")
            merged[sid] = {"complete": row.get("complete"),
                           "verdict": row.get("verdict"),
                           "signout": row.get("signout")}
    return merged


def _require_d2_lines(out_dir: Path, required_batches: set,
                      checkpoint_lines: list | None = None) -> dict:
    """区分"十六行齐其中有失败"与"**账本缺行**"（绑定六轮·矩阵 57）：
    required_batches 中任一批无 D2 行即 RuntimeError。required 由调用方
    按 `_d2_expected_conditions` 非空的批给出（第三批不欠行）。
    **绑定十三次（阻断2）**：独立读回入口在取得归属（外条件剔除）之前，
    先对检查点做与正式入口**同一份**的链核与认领语义核验
    （`_verify_checkpoint_chain`——逐行 prev 链接、片名与摘要、前驱意图
    键集、片头条件与阶段、成功/失败/完整尝试键）——归属表只能来自**已核
    通过**的检查点：父版直接进入 `_load_d2_rows`，`_d2_registered_claims`
    以末次登记归属把未经核验的虚假外归属片当"已核登记给另一条件"剔除，
    行漏列即合法，十六键全域主张可被翻转。性能不是签出条件（第十三次
    裁决 §15⑤）——复用同一份核验，不另设快速路径。
    **绑定十四次（阻断 B2）**：门核的返回值交给读端——验链只调一次，
    读端（库存／外条件归属／逐条件登记）只消费这份已核行、不再重读文件
    （父版 L1222 丢弃返回值，核后、读前追加的虚假登记被重读采信）。
    **返回值＝读回的跨批合并行**：`run_batch` 最终计算 `d2_claim_ok`
    直接取本次门的返回，不另读一遍。`checkpoint_lines` 供已持有本次门
    已核行的调用方传入。"""
    present = {ln.get("batch") for ln in _read_lines(out_dir, D2_ROWS_FILE)}
    missing = sorted(set(required_batches) - present)
    if missing:
        raise RuntimeError(f"D2 账本缺行：{missing}（账本缺行与"
                           "十六行齐其中有失败必须区分）")
    # 绑定十三次（阻断2）：先链核 + 认领语义核验，再进入读端——外条件
    # 剔除只采信已核检查点的归属；绑定十四次（阻断 B2）：读端消费的就是
    # 这次验链返回的行
    return _load_d2_rows(
        out_dir, checkpoint_lines=_verified_checkpoint_lines(out_dir,
                                                             checkpoint_lines))


def _resume_checkpoint(out_dir: Path, sids: list[str], run_id: str,
                       signature: str) -> dict | None:
    """恢复顺序（绑定四轮 §3；绑定五轮收口；**绑定十一次·裁决①：对账
    先于补发布**）：任何补片与任何追加**之前**先核对——
    - **首批中断**（目录已有分片/停止凭据、manifest.json 未生成）：做
      **全目录对账**（逐片自洽 + 停止凭据扫描 + 重复完成键），不能直接
      返回 None；首批路径的认领覆盖核已在补发布前拒绝未认领片；
    - **后续批中断**（manifest 已存在）：先核检查点链，把链核通过的
      批中新片（含已核 attest 的待发布片）**在内存中补进候选登记副本**
      再交 resume_plan 对账——合法新片按原键续算，不按"未登记新片"拒绝；
      **绑定十二次（阻断1）**：复制原清单登记之前先核落盘原 `shards` 的
      容器；**绑定十三次（阻断1）**：容器规则抽为两入口共用的
      `runner.manifest_shards_container`（缺键可缺省、键在则值必须为
      JSON 对象——显式 null 不再与缺键合并、空假值不再被 `or {}` 吞），
      清单本体的重复对象成员由 `runner.read_manifest` 在解析层拒绝
      （同名片名的首项不再静默消失）；原 manifest 的**全部**对账（身份、
      丢片、额外片、原登记摘要）通过
      **之后**才幂等补写待发布 release——被判身份或摘要不符的恢复
      **零发布**（追加式检查点不得在对账拒绝前留下发布凭据）；
    - 对账涵盖完整运行目录（跨条件、跨阶段）、运行身份（commit、
      run_id、签件）与全部登记片；通过才允许补片。
    **第十五次 Q2 ⑧（争议 ⑧·恢复路径核后重读）**：两条路径的候选登记、
    待发布选择与追加的 `prev` 同出**一份已核视图**——有清单路径取验链的
    返回行、无清单路径取扫描的返回行，经 `checkpoint_lines` 贯穿
    `_checkpoint_adopted_shards` 与 `_complete_pending_releases`，核后、
    读前的盘面变化不进入内存决策；追加之前核对盘上检查点与该视图逐行
    相等，已核前缀失效即受控退出、本进程零追加
    （`_require_checkpoint_prefix`）。
    **codex 2026-12-04 第六批裁决 Q1·R1（恢复出口）**：两条路径都在**成功
    交回批次之前**经 `_require_recovery_exit_view` 核对盘上检查点＝已核视图
    ＋本进程刚补写的 release 行——**无待发布项时同样核对**（写前核对此前
    只在有待发布、打开追加句柄之前到达：恢复路径无可写时返回「接受」，批
    次随即在已变化的盘面上补片，核后出现的伪造认领得到 release）。有待发布
    项时打开追加句柄之前的那次核对不变；核验之后、交回之前盘面再变即受控
    退出，不进入补片。"""
    mp = out_dir / "manifest.json"
    # 绑定六轮（争议①）：两条恢复路径都先消费运行级停止凭据
    runner.consume_run_level_credentials(out_dir)
    if not mp.exists():
        verified = _scan_run_directory(out_dir)
        # 绑定十轮（矩阵 21a/57-1）：首批中断同样可能停在 attest → release
        # 窗口——核验通过后幂等补发布，再决定是否补 rep。第十五次 Q2 ⑧：
        # 补发布只消费扫描返回的已核行（不重读文件）
        _complete_pending_releases(out_dir, checkpoint_lines=verified)
        # 第六批 Q1·R1：交回批次之前核对盘上检查点（无待发布即原样相等）
        _require_recovery_exit_view(out_dir, verified)
        _log("首批中断对账：全目录全套核 + 停止凭据扫描通过（无原清单）")
        return None
    checkpoint = runner.read_manifest(mp)
    # 第十五次 Q2 ⑧：取链核的返回值——本次恢复的已核视图（父版丢弃返回
    # 值，其后候选登记、待发布选择与追加 prev 各自重读文件）
    verified = _verify_checkpoint_chain(out_dir)
    # 绑定八轮（矩阵 44）：有 manifest 的恢复在**首个新 rep 前**对全目录
    # 做与首批扫描同一套内层身份与资源核验（登记摘要/键/指纹核之外，
    # 内层身份、片头区间、资源 schema 与失败索引一致性不得缺席）
    _full_directory_inventory(out_dir)
    # **绑定十二次（阻断1）**：复制原清单登记**之前**核落盘原 `shards` 的
    # 容器；**绑定十三次（阻断1）**：规则抽为两入口共用的
    # `runner.manifest_shards_container`（缺键可缺省、键在则值必须为 JSON
    # 对象——显式 null 不再与缺键合并、空假值不再被 `or {}` 吞掉），两个
    # 恢复入口对同一份原清单同拒；重复对象成员已在 `read_manifest` 解析层
    # 拒绝。不转换、不复制登记、不做任何追加、不留下发布凭据；不引入
    # 「无损核对旧表示」的旁路。
    shards_raw = runner.manifest_shards_container(checkpoint)
    ext = dict(checkpoint)
    ext["shards"] = dict(shards_raw)
    # 绑定六轮（争议②）：接纳集合 = manifest 登记 ∪ 发布行 ∪ 认领行
    # （attest——片名/自哈希/完整尝试键逐项比对，绑定七轮·矩阵 21；
    # 仅"键 ⊆ 意图"的意图行不再构成认领依据）。**绑定十一次（裁决①）**：
    # 候选库存只在内存（ext）构造——待发布片在补发布之前就以已核 attest
    # 的身份参与对账。第十五次 Q2 ⑧：只从本次验链返回的已核视图接纳
    for name, info in _checkpoint_adopted_shards(
            out_dir, shards_raw, checkpoint_lines=verified).items():
        ext["shards"].setdefault(name, info)
    # 绑定十一次（裁决①）：原 manifest 的**全部** resume_plan 对账（身份
    # run_id/签件、丢片、额外片、原登记摘要）先于任何追加——对账拒绝的
    # 恢复**零发布**（追加式检查点不得在对账拒绝前留下发布凭据）
    for sid in sids:
        runner.resume_plan(out_dir, sid, stage=1,
                           expected_reps=runner.rep_range(sid, 1),
                           manifest=ext, run_id=run_id,
                           signature_sha256=signature)
    # 绑定十轮（矩阵 21a/57-1）：对账全部通过后**幂等完成待发布的认领**
    # （补写 release），再由调用方决定是否补 rep——否则只有 attest 的真片
    # 永远进不了已核库存，同一身份再跑仍无发布机会；同窗口中断的旧失败
    # 片先获补发布，原键补算不再被判认领歧义。第十五次 Q2 ⑧：待发布集合
    # 与追加的 prev 同出本次验链返回的已核视图；写前核盘上检查点未变
    _complete_pending_releases(out_dir, checkpoint_lines=verified)
    # 第六批 Q1·R1：交回批次之前核对盘上检查点（已核视图＋刚补写的 release）
    _require_recovery_exit_view(out_dir, verified)
    _log(f"原检查点对账通过（登记 {len(shards_raw)} 片"
         f" + 检查点补登 {len(ext['shards']) - len(shards_raw)} 片）"
         "——开始按原键补片")
    return checkpoint


def _assert_role_stages(out_dir: Path, sid: str) -> None:
    """磁盘阶段合法性核（绑定六轮·矩阵 45；**绑定七轮收口：覆盖全部角
    色**）——正端与 A-2 同为固定单段角色，盘上出现该条件不允许的阶段分
    片（pass/fail_point/na 任一）必须在补片前拒绝。"""
    allowed_stages = {s for s in (1, 2) if runner.rep_range(sid, s)}
    disk_stages = {s for s in (1, 2) if runner.list_shards(out_dir, sid, s)}
    illegal = disk_stages - allowed_stages
    if illegal:
        raise RuntimeError(
            f"{sid}：磁盘存在该条件不允许的阶段分片 stage{sorted(illegal)}"
            "（固定单段/无追加路径——磁盘阶段合法性核，绑定六/七轮）")


def _run_neg(out_dir: Path, sid: str, spec) -> dict:
    """负条件：负端首段门（must_verify=True）→ 仅 extend 获准追加 →
    终局门（must_verify=True）。终局键集按**实际获准的阶段**确定
    （pass/fail_point 后只有 0–499，不再无条件要 0–999）。
    **绑定六轮（矩阵 45）**：磁盘阶段合法性核先行（固定单段角色盘上出现
    第二段即拒）；所有**未经 extend 批准**的第二段尝试（pass/fail_point/
    na）都送门核出（complete=False），不再只认 pass/fail_point。"""
    _assert_role_stages(out_dir, sid)
    _complete_stage(out_dir, sid, 1)
    stage1_keys = runner.rep_range(sid, 1)
    _, head = _gate_from_merged(out_dir, sid, spec, stage1_keys)
    entry = {"role": spec.role,
             "stage1": {"stage1_decision": head["stage1_decision"],
                        "verdict": head["verdict"],
                        "signout": head["signout"],
                        "warns": head["warns"]}}
    approved = list(stage1_keys)
    if head["stage1_decision"] == "extend" and spec.appendable:
        _complete_stage(out_dir, sid, 2)
        approved = stage1_keys + runner.rep_range(sid, 2)
        entry["stage1"]["extend_approved"] = True
    # 绑定五/六轮（§3；矩阵 45）：**所有未经 extend 批准**的第二段尝试
    # （pass/fail_point/na）都送门核出——不得忽略后写 complete=True
    elif head["stage1_decision"] != "extend" and             runner.list_shards(out_dir, sid, 2):
        si2 = runner.stage_inventory(out_dir, sid, 2)
        extra = sorted(si2["completed_keys"])
        _, final = _gate_from_merged(out_dir, sid, spec,
                                     stage1_keys + extra)
        entry["final"] = {"n_keys": len(stage1_keys) + len(extra),
                          "approved_keys": "stage1",
                          "unapproved_stage2_keys": len(extra),
                          "completion_reason": (final["completion_reason"]
                                                or "unapproved_stage2_keys"),
                          "verdict": final["verdict"],
                          "signout": final["signout"],
                          "warns": final["warns"],
                          "rate_all": final["rate_all"],
                          "rate_testable": final["rate_testable"],
                          "complete": False}
        return {"entry": entry, "report": final, "approved": approved}
    _, final = _gate_from_merged(out_dir, sid, spec, approved)
    # 整数账 complete：实际交付键 == 获准键（_gate_from_merged 已逐项核等，
    # 此处记入 complete；批末另有 check_delivery 全批核）；摘要保留负端
    # 两套率整数账（绑定五轮）
    entry["final"] = {"n_keys": len(approved),
                      "approved_keys": ("stage1" if len(approved)
                                        == spec.n_stage1 else
                                        "stage1+stage2"),
                      "completion_reason": final["completion_reason"],
                      "verdict": final["verdict"],
                      "signout": final["signout"],
                      "warns": final["warns"],
                      "rate_all": final["rate_all"],
                      "rate_testable": final["rate_testable"],
                      "complete": True}
    return {"entry": entry, "report": final, "approved": approved}


def _run_positive(out_dir: Path, sid: str, spec) -> dict:
    """正端（must/report_only/power_insufficient）：只走
    positive_report——完整保全 verdict/signout/warns（含 overdetect
    WARN），不经过负端门。**绑定七轮（矩阵 45）**：磁盘阶段合法性核先行
    （固定单段角色盘上出现第二段即拒，补片之前）。"""
    _assert_role_stages(out_dir, sid)
    _complete_stage(out_dir, sid, 1)
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=runner.rep_range(sid, 1))
    keys = sorted(merged)
    if keys != runner.rep_range(sid, 1):
        raise RuntimeError(f"{sid}：交付键集与 200 键正端不符")
    rows = [runner.positive_reps_from_run(merged[k]) for k in keys]
    flat_rows = [x for row in rows for x in row]
    assert len(flat_rows) == len(keys)
    report = t234gates.positive_report(flat_rows, planned_n=spec.planned_n,
                                       role=spec.role,
                                       expected_reps=spec.n_stage1,
                                       m_min=spec.m_min)
    entry = {"role": spec.role,
             "positive": {"n_keys": len(keys),
                          "verdict": report["verdict"],
                          "signout": report["signout"],
                          "warns": report["warns"],
                          "detect_all": report.get("detect_all"),
                          "complete": len(keys) == spec.n_stage1}}
    return {"entry": entry, "report": report}


def _a2_detail_bad_reps(merged: dict) -> list[int]:
    """A-2 明细深核（绑定七轮·矩阵 55；**绑定八轮·矩阵 55 类型收紧**）：
    逐 rep 核逐对明细与日聚合——**类型严格**：逐对 `x` ∈ {−1,0,1}（方案
    §3.3 两个二值赢标签之差；布尔拒）、`t`/`day`/`n_pairs` 严格整数、
    `n_pairs` 为正整数且等于逐对计数——非整值（x=0.75、n_pairs=1.9 一类）
    即核验失败；缺 `pairs_retained`/缺 `d`、日聚合重复一天漏一天照旧拒绝。
    `detail_sealed=True` 只代表可按日复核的交付。"""
    bad: list[int] = []
    for k in sorted(merged):
        rec = merged[k]["records"][0]
        pairs = rec.get("a2_pairs")
        agg = rec.get("a2_day_agg")
        retained = rec.get("pairs_retained")
        ok = isinstance(pairs, list) and bool(pairs) and \
            isinstance(agg, list) and bool(agg)
        # 绑定七轮（矩阵 55）：pairs_retained **必须存在**且与逐对数一致
        # （缺字段即核验失败，不是跳过；布尔拒绝）
        if ok and (isinstance(retained, bool)
                   or not isinstance(retained, int)
                   or retained != len(pairs)):
            ok = False
        by_day: dict[int, list[int]] = {}
        if ok:
            for pr in pairs:
                # 逐对必填字段核（a2_pairs=[{}] 一类不再算已封存）
                if not isinstance(pr, dict) or                         any(f not in pr
                            for f in ("t", "c", "hour", "distance", "x")):
                    ok = False
                    break
                try:
                    # 绑定八轮（矩阵 55）：t/x 严格整数（有损转换拒绝）
                    day = runner._as_int_exact(pr["t"], "a2_pairs 的 t")
                    x = runner._as_int_exact(pr["x"], "a2_pairs 的 x")
                except (TypeError, ValueError):
                    ok = False
                    break
                # 绑定八轮（矩阵 55）：两个二值赢标签之差只可能 −1/0/1
                if x not in (-1, 0, 1):
                    ok = False
                    break
                by_day.setdefault(day, []).append(x)
        if ok:
            # 按触发日分组：日数、n_pairs 计数与日级 d（= 该日 x 均值）；
            # d/n_pairs/day 键缺一即失败（不得取默认值漏判，绑定七轮）
            agg_days: list[int] = []
            for a in agg:
                if not isinstance(a, dict) or \
                        not {"day", "n_pairs", "d"} <= set(a):
                    ok = False
                    break
                try:
                    day = runner._as_int_exact(a["day"], "a2_day_agg 的 day")
                    npair = runner._as_int_exact(a["n_pairs"],
                                                 "a2_day_agg 的 n_pairs")
                    dval = float(a["d"])
                except (TypeError, ValueError, OverflowError):
                    ok = False
                    break
                # 绑定八轮（矩阵 55）：n_pairs 为正整数且等于逐对计数
                if npair < 1:
                    ok = False
                    break
                if dval != dval or dval in (float("inf"),
                                            float("-inf")):
                    ok = False  # 缺 d 取 NaN 一类漏判不得通过（绑定七轮）
                    break
                agg_days.append(day)
                xs = by_day.get(day)
                if xs is None or npair != len(xs) or                         abs(dval - sum(xs) / len(xs)) > 1e-9:
                    ok = False
                    break
            # 绑定七轮（矩阵 55）：日集合恰等——重复一天、漏掉另一天
            #（行数相等）同样拒绝
            if ok and (len(agg_days) != len(set(agg_days))
                       or set(agg_days) != set(by_day)):
                ok = False
        if not ok:
            bad.append(k)
    return bad


def _run_diagnostic(out_dir: Path, sid: str, spec) -> dict:
    """A-2 单列诊断（绑定四轮 §3：不做负端门）。绑定五/六轮：detail_sealed
    **逐 rep** 核。**绑定七轮（矩阵 45/55）**：① 磁盘阶段合法性核先行
    （固定单段角色盘上第二段即拒）；② 明细深核见 `_a2_detail_bad_reps`
    （绑定八轮·矩阵 55 类型收紧：x ∈ {−1,0,1}、计数严格整数）。"""
    _assert_role_stages(out_dir, sid)
    _complete_stage(out_dir, sid, 1)
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=runner.rep_range(sid, 1))
    keys = sorted(merged)
    bad = _a2_detail_bad_reps(merged)
    entry = {"role": spec.role,
             "diagnostic": {"n_keys": len(keys),
                            "detail_sealed": not bad,
                            "incomplete_detail_reps": bad}}
    return {"entry": entry, "report": None}


def run_batch(batch_id: int, run_id: str, signature: str,
              only: list[str] | None = None,
              out_root: Path | None = None) -> dict:
    """正式批次编排（绑定四轮 §3；绑定五轮收口）：恢复顺序先读原检查点
    （含首批中断的全目录对账与后续批中断的检查点链）→ 角色分流 → 批末
    manifest 原子往返 + 续算接缝 + D2 行持久化合并 + 全批交付核。
    **正式入口拒绝证据运行身份**（run_id 含 "EVID"）。"""
    validate_run_id(run_id)
    commit = runner.run_identity()
    _verify_signature(signature)
    sids = [s for s in fixed_batches()[batch_id]
            if only is None or s in set(only)]
    if not sids:
        raise RuntimeError("--only 过滤后批次为空")
    # 绑定五轮（§3）：证据运行目录收在 evidence/ 子目录（与正式片隔离）；
    # 正式入口**拒绝复用证据运行身份**——同一 commit+run_id 已在证据树
    # 出现过即拒绝（out_root 仅由证据模式内部传入，CLI 不暴露）
    evidence_twin = fixed_out_root() / "evidence" / f"{commit}-{run_id}"
    if out_root is None and evidence_twin.exists():
        raise RuntimeError(
            f"拒绝复用证据运行身份：{run_id} 已在证据树使用——另立 run_id")
    out_dir = (out_root or fixed_out_root()) / f"{commit}-{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    _log(f"批次 {batch_id}（{len(sids)} 条件）→ {out_dir}")
    # 恢复顺序：任何补片之前先核原检查点（完整运行目录 + run_id + 签件）
    checkpoint = _resume_checkpoint(out_dir, sids, run_id, signature)
    results: dict = {}
    d2_rows: dict = {}
    for sid in sids:
        spec = gen.SCENARIOS[sid]
        if spec.role == "neg":
            res = _run_neg(out_dir, sid, spec)
            results[sid] = res["entry"]
            if sid in t234gates.D2_MUST_SET:
                d2_rows[sid] = {"complete": res["entry"]["final"]["complete"],
                                "verdict": res["entry"]["final"]["verdict"],
                                "signout": res["entry"]["final"]["signout"]}
        elif spec.role == "diagnostic":
            res = _run_diagnostic(out_dir, sid, spec)
            results[sid] = res["entry"]
        else:
            res = _run_positive(out_dir, sid, spec)
            results[sid] = res["entry"]
            results[sid]["positive"]["detect_testable"] =                 res["report"].get("detect_testable")  # 双分母整数账（非阻断顺手项）
            if sid in t234gates.D2_MUST_SET:
                d2_rows[sid] = {"complete": res["entry"]["positive"]
                                ["complete"],
                                "verdict": res["entry"]["positive"]
                                ["verdict"],
                                "signout": res["entry"]["positive"]
                                ["signout"]}
        _log(f"{sid}: {json.dumps(results[sid], ensure_ascii=False)}")
    # 绑定五轮（§3）：D2 行持久化到运行目录并跨批合并——三命令共用
    # run_id 即共用同一运行目录；d2_claim_ok 在合并后的键集上判定。
    # **绑定七轮（争议④）**：非空 --only 的子集运行不得先写正式 D2 账本
    # （否则随后同身份跑完整批次会遇"重复批"拒绝）——子集入口账本写入
    # 一律禁止；正式路径按行内 source 绑定来源片摘要与条件键、封行哈希、
    # 同批原样重发幂等接纳（绑定七轮·矩阵 56）
    if d2_rows:
        if only is None:
            _append_d2_rows(out_dir, batch_id, d2_rows)
        else:
            _log(f"--only 子集：{len(d2_rows)} 行不写正式 D2 账本"
                 "（争议④：子集不得先占批号）")
    # 绑定七轮（矩阵 57a）：须在账本的批 = **欠 D2 行的批**（新增条件数
    # 11、5、0）——第三批无新增行是合法的，不得要求账本有批号 {3} 的行
    owed_batches = {b for b in range(1, batch_id + 1)
                    if _d2_expected_conditions(b)}
    # **绑定十四次（阻断 B2）**：最终计算 d2_claim_ok 的读回只消费验链返回
    # 的行——完整批直接取门 `_require_d2_lines` 返回的行（门内核验＋读回
    # 一次完成，不再另读一遍）；--only 子集沿用同一归属核验（读端缺省现场
    # 验链、只用其返回值），按子集语义不强求欠批齐备——两路都不以验链后
    # **重读**的登记算 16 键布尔值（审核② B9：核后、读前追加的虚假登记
    # 曾被 L1223/L1569 重读采信，claim=True 入返回值与日志）
    if only is None and owed_batches:
        merged_d2 = _require_d2_lines(out_dir, required_batches=owed_batches)
    else:
        merged_d2 = _load_d2_rows(out_dir)
    d2_claim = (t234gates.d2_claim_ok(merged_d2)
                if set(merged_d2) == set(t234gates.D2_MUST_SET) else False)
    # 批末 manifest：build → write → 读回逐位一致 → 新 manifest 下续算接缝
    man = runner.build_manifest(out_dir, commit=commit, run_id=run_id,
                                signature_sha256=signature)
    mp = runner.write_manifest(out_dir, man)
    read_back = runner.read_manifest(mp)
    if read_back != man:
        raise RuntimeError("manifest 往返不一致（读回 != 写出）")
    for sid in sids:
        runner.resume_plan(out_dir, sid, stage=1,
                           expected_reps=runner.rep_range(sid, 1),
                           manifest=read_back, run_id=run_id,
                           signature_sha256=signature)
    # D2 十六键（受控 D2_MUST_SET）：按整数账生成 complete、保全
    # signout/warns；跨批合并后的键集恰为十六键才可 claim
    claim = d2_claim
    # 全批实际交付核（check_delivery 按内容判定）
    delivery = runner.check_delivery(out_dir, expected_conditions=sids)
    # 绑定六轮（争议③，矩阵 54/57）：批次完成须核固定批次条件全集、
    # 逐条件获准键与各角色交付断言——门已判 INCOMPLETE/complete=False、
    # A-2 detail_sealed=False 一律不算完成；合法 FAIL_point/FAIL_power/
    # NA_struct/NA_capacity 可作为完整实验结果交付
    reasons: list[str] = []
    if only is not None:
        reasons.append("only_subset（--only 子集不算批次完成）")
    for sid in sids:
        spec = gen.SCENARIOS[sid]
        e = results[sid]
        if spec.role == "neg":
            f = e["final"]
            if not f["complete"]:
                reasons.append(f"{sid}:complete=False")
            if f.get("completion_reason"):
                reasons.append(f"{sid}:{f['completion_reason']}")
            if f["verdict"] not in ("PASS", "FAIL_point", "FAIL_CP",
                                    "NA_struct", "NA_capacity"):
                reasons.append(f"{sid}:verdict={f['verdict']}")
        elif spec.role == "diagnostic":
            dg = e["diagnostic"]
            if not dg["detail_sealed"]:
                reasons.append(f"{sid}:detail_sealed=False")
            if dg["n_keys"] != spec.n_stage1:
                reasons.append(f"{sid}:keys={dg['n_keys']}")
        else:
            p = e["positive"]
            if not p["complete"]:
                reasons.append(f"{sid}:complete=False")
            if p["verdict"] not in ("PASS", "FAIL_power", "not_gated"):
                reasons.append(f"{sid}:verdict={p['verdict']}")
    if not delivery["complete"]:
        reasons.append("delivery_incomplete")
    # 绑定七轮（矩阵 57e）：正式收官批对三批 **73 条**的完成记录作总核
    # ——固定三批并集恰为全注册表，任一条件未交付即不算完成。
    # **绑定八轮（矩阵 57-2 收口）**：总核不再只问"有没有非空片"——逐条件
    # 从同身份已核片**核回获准键集与角色终局**（负端按获准阶段重算门结
    # 论、正端重算检出结论、A-2 重算明细封存；合法 FAIL/NA 仍可交付），
    # 未核回的条件点名。
    if only is None and batch_id == max(fixed_batches()):
        total_expected = sorted({sid for b in fixed_batches().values()
                                 for sid in b})
        unverified: list[str] = []
        for sid in total_expected:
            spec = gen.SCENARIOS[sid]
            paths = [p for st in (1, 2)
                     if runner.rep_range(sid, st)
                     for p in runner.list_shards(out_dir, sid, st)]
            try:
                if spec.role == "diagnostic":
                    merged = runner.merge_shards(
                        paths, expected_reps=runner.rep_range(sid, 1))
                    ok = not _a2_detail_bad_reps(merged)
                else:
                    got = _recompute_condition_conclusion(out_dir, sid,
                                                          paths)
                    legal = (("PASS", "FAIL_point", "FAIL_CP", "NA_struct",
                              "NA_capacity") if spec.role == "neg"
                             else ("PASS", "FAIL_power", "not_gated"))
                    ok = bool(got["complete"]) and got["verdict"] in legal
            except (ValueError, KeyError, RuntimeError):
                ok = False
            if not ok:
                unverified.append(sid)
        if unverified:
            reasons.append(
                f"delivery_unverified_total（{len(unverified)} 条未核回获准"
                f"键集/角色终局：{sorted(unverified)[:12]}…）——收官须从同"
                "身份已核片核回每条件的获准键集与角色终局（绑定八轮·"
                "矩阵 57）")
    batch_complete = not reasons
    _log(f"D2 合并键 {len(merged_d2)}（claim={claim}）；交付 complete="
         f"{delivery['complete']} 缺 {len(delivery['missing_conditions'])}")
    return {"out_dir": str(out_dir), "commit": commit, "run_id": run_id,
            "batch": batch_id, "results": results, "d2_rows": d2_rows,
            "d2_merged_rows": merged_d2, "d2_claim_ok": claim,
            "delivery": delivery, "delivery_complete": delivery["complete"],
            "batch_complete": batch_complete, "reasons": reasons,
            "checkpoint_had_manifest": checkpoint is not None}


# ---------------------------------------------------------------- 彩排


def run_rehearsal(run_id: str | None) -> dict:
    """小规模管道彩排（**不是正式矩阵**）：负 S-3 × 3、正 P1 × 3、
    A-2 A2-1000 × 3——该规模门判 INCOMPLETE 是预期；证明嵌套、键、清单、
    manifest 往返、续算接缝全通。**绑定七轮（矩阵 58）**：用户给的
    run_id **先校验**再拼路径建目录（写前隔离——不把原始 ID 直接拼入
    路径），彩排输出根做包含核。"""
    if run_id is not None:
        validate_run_id(run_id)  # 先于任何文件操作（绑定七轮·矩阵 58）
    commit = runner.run_identity()
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    # 绑定八轮（矩阵 58）：彩排输出收在**独立子根** `runs/rehearsal/`——
    # 彩排 `run_rehearsal("X")` 与正式批 `run_id="X-rehearsal"` 不再共写
    # `runs/<commit>-X-rehearsal` 同一目录（彩排写片后中断不得污染正式
    # 入口，反向亦然）；run_id 不含路径分隔符，正式目录恒为输出根的直接
    # 子目录，两者不可能相交。
    rehearsal_root = fixed_out_root() / "rehearsal"
    out_dir = rehearsal_root / f"{commit}-{run_id}"
    assert Path(out_dir).resolve().parent == rehearsal_root.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    _log(f"彩排 → {out_dir}（每条件 {REHEARSAL_REPS} rep）")
    out: dict = {"out_dir": str(out_dir), "commit": commit}

    sid = "S-3"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    si = _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    keys = sorted(merged)
    flat = runner.gate_inputs_from_records([merged[k] for k in keys],
                                           keys=keys)
    assert len(flat) == len(keys)
    spec = gen.SCENARIOS[sid]
    report = t234gates.false_positive_report(flat, m_min=spec.m_min,
                                             rep_keys=keys)
    assert report["verdict"] == "INCOMPLETE" and \
        report["completion_reason"] == "rep_keys_not_a_full_stage"
    man = runner.build_manifest(out_dir, commit=commit, run_id=run_id,
                                signature_sha256="0" * 64)  # 彩排非签件
    mp = runner.write_manifest(out_dir, man)
    read_back = runner.read_manifest(mp)
    assert read_back == man, "manifest 往返不一致"
    plan = runner.resume_plan(out_dir, sid, stage=1,
                              expected_reps=runner.rep_range(sid, 1),
                              manifest=read_back)
    assert plan["completed"] == list(range(REHEARSAL_REPS))
    out["neg"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                  "completed": si["completed_keys"],
                  "gate_verdict": report["verdict"],
                  "completion_reason": report["completion_reason"],
                  "manifest": str(mp),
                  "resume_completed": plan["completed"],
                  "resume_missing_n": len(plan["missing"])}

    sid = "P1"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    merged = runner.merge_shards(runner.list_shards(out_dir, sid, 1),
                                 expected_reps=list(range(REHEARSAL_REPS)))
    rows = [runner.positive_reps_from_run(merged[k]) for k in sorted(merged)]
    flat_rows = [x for row in rows for x in row]
    pspec = gen.SCENARIOS[sid]
    pos = t234gates.positive_report(flat_rows, planned_n=pspec.planned_n,
                                    role=pspec.role,
                                    expected_reps=pspec.n_stage1,
                                    m_min=pspec.m_min)
    assert pos["verdict"] == "INCOMPLETE"  # 3/200 主分母不足——预期
    out["pos"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                  "verdict": pos["verdict"]}

    sid = "A2-1000"
    runner.fill_missing(out_dir, sid, stage=1,
                        missing=list(range(REHEARSAL_REPS)))
    si = _check_inventories(out_dir, sid, 1, list(range(REHEARSAL_REPS)))
    out["a2"] = {"scenario": sid, "reps": REHEARSAL_REPS,
                 "completed": si["completed_keys"]}
    _log("彩排完成：" + json.dumps(
        {k: v for k, v in out.items() if k != "commit"},
        ensure_ascii=False)[:300] + "…")
    return out


# ---------------------------------------------------------------- 证据


def _forge_neg_env(sid: str, rep: int, *, rejected: bool = False,
                   h: int = 1, h1_rejected: bool = False) -> dict:
    """构造嵌套外层包（证据夹具——门函数仍独立判定，不注入结论）。
    H>1 的族 Holm 可观察且一致（adjusted 覆盖 H、rejected_ids 一致）。"""
    inner = [{"rejected": bool(rejected if i == 0 else False),
              "m_nz": 6, "capacity_insufficient": False,
              "not_testable_struct": False, "hypothesis_id": i + 1,
              "scenario": sid, "rep": int(rep)} for i in range(h)]
    fam = None
    if h > 1:
        adjusted = {f"h{i}": (0.001 if (i == 1 and h1_rejected) else 0.9)
                    for i in range(1, h + 1)}
        rejected_ids = ["h1"] if h1_rejected else []
        fam = {"can_start": bool(rejected_ids), "adjusted": adjusted,
               "rejected_ids": rejected_ids}
    return {"scenario": sid, "rep": int(rep), "records": inner,
            "family": fam, "pair_table_sha": "0" * 64}


def _forge_pos_env(sid: str, rep: int, *, h: int = 1,
                   h1_rejected: bool = True, retained: int = 200) -> dict:
    inner = [{"rejected": bool(h1_rejected if i == 0 else False),
              "m_nz": 6, "capacity_insufficient": False,
              "not_testable_struct": False, "hypothesis_id": i + 1,
              "pairs_retained": int(retained), "scenario": sid,
              "rep": int(rep)} for i in range(h)]
    adjusted = {f"h{i}": (0.001 if (i == 1 and h1_rejected) else 0.9)
                for i in range(1, h + 1)}
    fam = {"adjusted": adjusted,
           "source_sha256": "0" * 64,
           "rejected_ids": ["h1"] if h1_rejected else [],
           "can_start": bool(h1_rejected)}
    return {"scenario": sid, "rep": int(rep), "records": inner,
            "family": fam, "pair_table_sha": "0" * 64}


def _forge_a2_env(sid: str, rep: int) -> dict:
    """A-2 诊断外层包（明细封存字段非空且**逐对数一致**——绑定七轮·矩阵
    55：夹具本身缺 `pairs_retained` 的缺陷已修，供 _run_diagnostic 断言）。"""
    return {"scenario": sid, "rep": int(rep),
            "records": [{"rejected": False, "m_nz": 8, "h": 1,
                         "not_testable_struct": False,
                         "hypothesis_id": 1, "scenario": sid,
                         "rep": int(rep),
                         "pairs_retained": 1,
                         "a2_pairs": [{"t": 1, "c": 3, "hour": 13,
                                       "distance": 2, "x": 0}],
                         "a2_day_agg": [{"day": 1, "d": 0.0,
                                         "n_pairs": 1}]}],
            "family": None, "pair_table_sha": "0" * 64}


def _seed_stage(out_dir: Path, sid: str, stage: int, keys: list[int],
                forge) -> None:
    envs = {k: forge(sid, k) for k in keys}
    lo, hi = min(keys), max(keys) + 1
    runner.write_shard(out_dir, sid, stage=stage, rep_lo=lo, rep_hi=hi,
                       records=envs,
                       resources={str(k): {"status": "ok",
                                           "wall_seconds": 0.1,
                                           "peak_tracemalloc_bytes": 1024,
                                           "output_bytes": 64}
                                  for k in keys})


def _claim_seeded(out_dir: Path, sid: str, stage: int) -> None:
    """证据夹具的认领链（绑定八轮·矩阵 21：预置片与真实片同规——首批对账
    要求全部在盘片有认领依据）：intent → attest → release。意图键取该组
    全部片的**完整尝试键并集**（含纯停止片——无成功键也要有认领依据）。"""
    paths = runner.list_shards(out_dir, sid, stage)
    if not paths:
        return
    keys = sorted({int(k) for p in paths
                   for k in _shard_attempt_keys(runner.load_shard(p))})
    _append_intent(out_dir, sid, stage, keys)
    _append_attest(out_dir, _attest_entries(out_dir, sid, stage, keys))
    _append_checkpoint(out_dir,
                       _release_entries_for_intent(out_dir, sid, stage,
                                                   keys))


def run_evidence(run_id: str, signature: str) -> dict:
    """复送主证据（绑定四轮 §5 末段）：三组**直接经过正式 run_batch**、
    用写好的分片（不真跑 1000 个 rep）——① 同一可追加负条件 S-6 的
    0/500、20/500、30/500 分别交付 500、1,000、500 键终局；② 另一条件
    的停止片在重启后首个新 rep 之前阻断；③ 完整 200 键正端、200 键
    A-2 与 D2 十六键各自产出冻结口径的报告。
    **绑定六轮（争议④，矩阵 58）**：第一次文件操作**前**验名（单目录名）
    并核最终目录位于证据根内——含路径分量的参数不得写盘。**绑定七轮
    （矩阵 58/66）**：① **派生 ID 一并先验**（合法 64 字符原始 ID 会派生
    81 字符的 E1 ID——任何目录创建/种子片写入之前全部校验完，零写盘即
    拒）；② E2/E3 直接 mkdir 的路径同样做包含核；③ E3 三次 `run_batch`
    走正式批号核验（**不传 only**）、三批全量播种、具备批次完成资格，A-2
    用补齐字段的夹具——证据证明"正式第三批完整交付"（含三批 73 条
    总核）。"""
    validate_run_id(run_id)  # 先于任何文件操作
    # 绑定七轮（矩阵 58）：派生 ID 全部先验——零写盘即拒
    derived = [f"{run_id}-E1-{label}" for label in
               ("pass_0_of_500", "extend_20_of_500", "fail_point_30_of_500")]
    derived += [f"{run_id}-E2", f"{run_id}-E3"]
    for rid in derived:
        validate_run_id(rid)
    commit = runner.run_identity()
    _verify_signature(signature)
    out: dict = {"commit": commit, "run_id": run_id}
    # 绑定五轮（§3）：证据运行目录收在 evidence/ 子目录（与正式片隔离，
    # 正式入口拒绝复用证据运行身份）；正式 run_batch 的逐 50 键生成、
    # 每片核账、门与终局分支**原样**生效——差异仅在输入规模（伪造夹具，
    # 声明见证据记录）
    root = fixed_out_root() / "evidence"

    # ---- ① S-6 三首段终局（三个独立 run 目录，same 批次/正式路径）----
    e1 = {}
    for label, k_rej, stage2 in (("pass_0_of_500", 0, False),
                                 ("extend_20_of_500", 20, True),
                                 ("fail_point_30_of_500", 30, False)):
        rid = f"{run_id}-E1-{label}"
        d = root / f"{commit}-{rid}"
        assert Path(d).resolve().parent == root.resolve()  # 包含核
        d.mkdir(parents=True, exist_ok=True)
        s1 = runner.rep_range("S-6", 1)
        _seed_stage(d, "S-6", 1, s1,
                    lambda s, r, kr=k_rej: _forge_neg_env(s, r,
                                                          rejected=r < kr))
        _claim_seeded(d, "S-6", 1)  # 绑定八轮（矩阵 21）：预置片登记认领链
        if stage2:
            s2 = runner.rep_range("S-6", 2)
            _seed_stage(d, "S-6", 2, s2, _forge_neg_env)
            _claim_seeded(d, "S-6", 2)
        res = run_batch(1, rid, signature, only=["S-6"], out_root=root)
        fin = res["results"]["S-6"]["final"]
        e1[label] = {"n_keys": fin["n_keys"],
                     "approved_keys": fin["approved_keys"],
                     "verdict": fin["verdict"],
                     "signout": fin["signout"],
                     "complete": fin["complete"]}
        expect = {"pass_0_of_500": (500, "PASS"),
                  "extend_20_of_500": (1000, "PASS"),
                  "fail_point_30_of_500": (500, "FAIL_point")}[label]
        assert fin["n_keys"] == expect[0], (label, fin)
        assert fin["verdict"] == expect[1], (label, fin)
    out["e1"] = e1

    # ---- ② 停止片重启阻断（另一条件 P1 的停止片；首个新 rep 之前）----
    rid = f"{run_id}-E2"
    d = root / f"{commit}-{rid}"
    assert Path(d).resolve().parent == root.resolve()  # 包含核（绑定七轮）
    d.mkdir(parents=True, exist_ok=True)
    _seed_stage(d, "S-6", 1, runner.rep_range("S-6", 1)[:50],
                _forge_neg_env)  # 部分 S-6 首段（重启后想补的目标）
    _claim_seeded(d, "S-6", 1)  # 绑定八轮（矩阵 21）：预置片登记认领链
    runner.fill_missing(d, "P1", stage=1, missing=list(range(3)))
    _write_stop(d, "P1", 1, 3)  # 另一条件的停止凭据
    _claim_seeded(d, "P1", 1)  # 认领链含纯停止片（完整尝试键并集作意图键）
    # 原检查点（登记全部片，含停止片）——中断前的落盘状态
    man = runner.build_manifest(d, commit=commit, run_id=rid,
                                signature_sha256=signature)
    runner.write_manifest(d, man)
    mp_bytes_before = (d / "manifest.json").read_bytes()
    before = sorted(p.name for p in d.glob("shard-*.json"))
    s6_keys_before = runner.stage_inventory(d, "S-6", 1)["completed_keys"]
    p1_stop_name = next(n for n, info in man["shards"].items()
                        if n.startswith("shard-P1-stage1")
                        and any(v.get("status") == "sealed_stop"
                                for v in (info.get("resources")
                                          or {}).values()))
    stop_reason = man["shards"][p1_stop_name]["resources"]["3"].get("reason")
    assert stop_reason == "deterministic_error"  # 指定停止原因
    blocked = None
    try:
        # 重启：正式 run_batch 想补 S-6 首段——必须在首个新 rep 之前阻断
        run_batch(1, rid, signature, only=["S-6"], out_root=root)
    except RuntimeError as exc:
        blocked = str(exc)
    assert blocked is not None, "重启未被停止凭据阻断"
    assert "P1" in blocked and "stage1" in blocked         and "3" in blocked  # 确指 P1/stage1/rep 3（非阻断顺手项）
    after = sorted(p.name for p in d.glob("shard-*.json"))
    assert before == after, "阻断前不得写新片"
    s6_keys_after = runner.stage_inventory(d, "S-6", 1)["completed_keys"]
    assert s6_keys_before == s6_keys_after  # rep 尝试次数 0
    assert (d / "manifest.json").read_bytes() == mp_bytes_before  # 原摘要不变
    out["e2"] = {"blocked": True,
                 "reason_head": blocked[:120],
                 "stop_reason": stop_reason,
                 "rep_attempts": 0,
                 "no_new_shards": before == after,
                 "manifest_unchanged": True}

    # ---- ③ D2 十六键 + 完整 200 键正端 + 200 键 A-2（绑定七轮·矩阵 66：
    # 三批全量播种、正式批号核验不传 only、批次完成资格、73 条总核）----
    d2_neg = sorted(sid for sid in t234gates.D2_MUST_SET
                    if gen.SCENARIOS[sid].role == "neg")
    d2_pos = sorted(sid for sid in t234gates.D2_MUST_SET
                    if gen.SCENARIOS[sid].role != "neg")
    assert len(d2_neg) == 11 and len(d2_pos) == 5
    rid = f"{run_id}-E3"
    d3 = root / f"{commit}-{rid}"  # 与 run_batch 同一证据根（绑定五轮隔离）
    assert Path(d3).resolve().parent == root.resolve()  # 包含核（绑定七轮）
    d3.mkdir(parents=True, exist_ok=True)
    # 预置伪造分片（夹具构造、门函数独立判定；不真跑 1000 个 rep）——
    # **固定三批全部条件**（73 条）都播种，三次 run_batch 不传 only：
    # 正式批号核验、批次完成门与 73 条总核原样生效
    seeded = sorted({sid for b in (1, 2, 3) for sid in fixed_batches()[b]})
    assert len(seeded) == len(gen.SCENARIOS) == 73
    for sid in seeded:
        spec = gen.SCENARIOS[sid]
        if spec.role == "neg":
            _seed_stage(d3, sid, 1, runner.rep_range(sid, 1),
                        lambda s, r, sp=spec: _forge_neg_env(s, r, h=sp.h))
        elif spec.role == "diagnostic":
            _seed_stage(d3, sid, 1, runner.rep_range(sid, 1), _forge_a2_env)
        else:
            _seed_stage(d3, sid, 1, runner.rep_range(sid, 1),
                        lambda s, r, sp=spec: _forge_pos_env(
                            s, r, h=sp.h, h1_rejected=True,
                            retained=sp.planned_n or 200))
    # 绑定八轮（矩阵 21/58）：预置片与真实片同规——逐条件登记认领链，
    # 首批对账的认领覆盖核对证据片照常生效
    for sid in seeded:
        _claim_seeded(d3, sid, 1)
    r1 = run_batch(1, rid, signature, out_root=root)  # 不传 only（矩阵 66）
    r2 = run_batch(2, rid, signature, out_root=root)
    r3 = run_batch(3, rid, signature, out_root=root)
    # 绑定七轮（矩阵 66/57）：三次 run_batch 走正式批号核验且具备批次完成
    # 资格；直接断言**三次正式返回**的 D2 行数（11、16、16）、对应
    # d2_claim_ok、批次完成与交付
    assert len(r1["d2_merged_rows"]) == 11 and r1["d2_claim_ok"] is False
    assert len(r2["d2_merged_rows"]) == 16 and r2["d2_claim_ok"] is True
    assert len(r3["d2_merged_rows"]) == 16 and r3["d2_claim_ok"] is True
    assert r1["batch_complete"] and r2["batch_complete"] \
        and r3["batch_complete"]
    assert r1["delivery_complete"] and r2["delivery_complete"] \
        and r3["delivery_complete"]
    merged_d2 = r3["d2_merged_rows"]
    claim = r3["d2_claim_ok"]
    assert set(merged_d2) == set(t234gates.D2_MUST_SET)
    p4 = r2["results"]["P4"]["positive"]
    assert p4["n_keys"] == 200 and p4["verdict"] == "PASS" \
        and p4["signout"] == "allowed"
    a2 = r3["results"]["A2-1000"]["diagnostic"]
    assert a2["n_keys"] == 200 and a2["detail_sealed"]
    out["e3"] = {"d2_claim_ok": claim, "d2_keys": len(merged_d2),
                 "P4": p4, "A2-1000": a2,
                 "P28": r2["results"]["P28"]["positive"],
                 "batches": [{"batch": r["batch"],
                              "only_subset": False,
                              "batch_complete": r["batch_complete"],
                              "delivery_complete": r["delivery_complete"],
                              "reasons": r["reasons"]}
                             for r in (r1, r2, r3)]}
    _log("证据完成：" + json.dumps(out, ensure_ascii=False)[:300] + "…")
    return out


def _write_stop(out_dir: Path, sid: str, stage: int, rep: int) -> Path:
    """写一张停止凭据片（证据夹具；四字段资源齐全；-fill- 序号命名）。"""
    stop = [{"rep": rep, "reason": "deterministic_error", "detail": "证据"}]
    resources = {str(rep): {"status": "sealed_stop",
                            "reason": "deterministic_error",
                            "wall_seconds": 0.1,
                            "peak_tracemalloc_bytes": 1024,
                            "output_bytes": 0}}
    payload = runner._build_shard_payload(sid, stage, rep, rep + 1, {},
                                          resources, [])
    payload["meta"]["stop_records"] = stop
    payload.pop("sha256", None)
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    seq = 1
    while True:
        target = out_dir / (f"shard-{sid}-stage{stage}-fill-"
                            f"{rep:05d}-{rep + 1:05d}-{seq:03d}.json")
        if not target.exists():
            break
        seq += 1
    return runner._write_payload(target, payload)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rehearsal", action="store_true",
                    help="小规模管道彩排（不是正式矩阵）")
    ap.add_argument("--evidence", action="store_true",
                    help="三组复送主证据（预置分片 + 正式 run_batch）")
    ap.add_argument("--batch", type=int, choices=sorted(fixed_batches()),
                    help="正式批次号（1/2/3；45/27/1 划分）")
    ap.add_argument("--run-id", default=None,
                    help="运行 ID（正式运行必填，多命令须共同）")
    ap.add_argument("--signature-sha256", default=None,
                    help="签件 v2 SHA-256（正式运行必填，与 blob 实算比对）")
    ap.add_argument("--only", default=None,
                    help="仅跑这些条件（逗号分隔；批次定义不变，供证据）")
    args = ap.parse_args()
    if args.rehearsal:
        run_rehearsal(args.run_id)
        return 0
    if args.evidence:
        if not args.run_id or not args.signature_sha256:
            ap.error("--evidence 须显式给 --run-id 与 --signature-sha256")
        run_evidence(args.run_id, args.signature_sha256)
        return 0
    if args.batch is None:
        ap.error("正式运行须给 --batch（彩排 --rehearsal / 证据 --evidence）")
    if not args.run_id:
        ap.error("正式运行须显式给 --run-id（多命令共同，驱动不得各自生成）")
    if not args.signature_sha256:
        ap.error("正式运行须显式给 --signature-sha256（签件 v2 哈希，"
                 "与 blob 实算比对）")
    only = [s.strip() for s in args.only.split(",")] if args.only else None
    result = run_batch(args.batch, args.run_id, args.signature_sha256,
                       only=only)
    # 绑定六轮（争议③）：main 不丢弃返回对象；批次完成由
    # batch_complete 门判定（含 na+未批准第二段、detail_sealed=False、
    # --only 子集、交付不完整）——不完成即非零退出、不写"完成"摘要
    if not result.get("batch_complete"):
        _log("批次未完成：" + "; ".join(result.get("reasons") or [])
             + "——非零退出（manifest 仅为续算检查点，非完成记账）")
        return 2
    _log(f"批次完成：{json.dumps(result, ensure_ascii=False)[:200]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
