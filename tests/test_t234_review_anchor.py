"""T234 跨批外部锚与 §5.2 资源表工具——验收测试（裁决附加条款 (c)(d)）。

被测对象：``scripts/ops/t234_review_anchor.py``（本分支新建的运行方工具，
三个子命令 write / check / resource-table）。规格来源：
docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md「四条口径的裁决
原文」(c) 跨批外部锚、(d) §5.2 机时替换。

父版红（D118）：本文件在模块顶层按文件路径加载被测模块——父提交（main）
尚无该文件，导入即在收集期失败，红档记为**整文件收集失败**；实现后全部
转绿。

运行目录合成件按写端真实格式手写（格式规格只读自
``scripts/research/t234/run_fixed.py`` 与 ``runner.py``，不导入其模块）：

- ``checkpoint.jsonl``：intent → attest → release 行，prev = 前一行规范
  字节（键排序、紧凑分隔、ensure_ascii=False、UTF-8）的 SHA-256，首行
  prev="genesis"；落盘行按规范字节存（工具按裁决核「尾行 = 规范 JSON」）。
- ``manifest.json``：身份字段 commit / run_id / signature_v2_sha256；驱动
  哈希登记 ``code_hashes["run_fixed.py"]``；conditions 注册表
  （role / n_stage1 / stage2_reps）。
- ``d2-rows.jsonl``：每批一行 {batch, rows, line_sha256}。
- 分片：meta（scenario/stage/rep_lo/rep_hi/failed_reps/resources/
  resources_schema/stop_records）+ records（rep 键 → rep 输出，逐假设行含
  hypothesis_id/role/m_nz）+ 顶层 sha256（去 sha256 字段后的规范 ASCII
  字节 SHA-256——写端 ``_canonical_bytes`` 口径）。

全程只用临时目录（tmp_path 覆盖锚根）：不触真实的 %LOCALAPPDATA% 之下
任何既有内容，也不在锚根与运行目录之外写任何东西（用临时树快照断言）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "scripts" / "ops" / "t234_review_anchor.py"

# ---- 父版红：整文件收集失败（父提交无被测模块，顶层加载即失败）----
_spec = importlib.util.spec_from_file_location("t234_review_anchor", TOOL_PATH)
if _spec is None or not TOOL_PATH.is_file():
    raise ImportError(
        "scripts/ops/t234_review_anchor.py 不存在（父提交尚未实现）——本测试"
        "文件整体收集失败（父版红，D118）；实现后此处放行")
t234_review_anchor = importlib.util.module_from_spec(_spec)
sys.modules["t234_review_anchor"] = t234_review_anchor
_spec.loader.exec_module(t234_review_anchor)

# ----------------------------------------------------------------- 写端口径


def _canon_line(obj) -> bytes:
    """检查点/锚的规范字节（键排序、紧凑分隔、非 ASCII 原样、UTF-8）——
    写端 run_fixed.py ``_canonical_line`` 同一口径，独立重实现。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _canon_ascii(obj) -> bytes:
    """分片自哈希的规范字节（ASCII 转义、紧凑、禁非有限值）——写端
    runner.py ``_canonical_bytes`` 同一口径，独立重实现。"""
    return json.dumps(obj, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


COMMIT = "cad7" * 10  # 40 位十六进制（合成运行身份）
RUN_ID = "anchor3b"
SIG = "a1" * 32       # 合成签件哈希（只作登记值，不与文件字节比对）
# 合成驱动哈希：manifest 登记 code_hashes["run_fixed.py"]；--repo 核对时
# 用的是它的**原像字节**（SHA-256 无原像可造，先选字节再取哈希）
DRIVER_BYTES = b"t234 synthetic run_fixed driver bytes\n"
DRIVER = _sha(DRIVER_BYTES)


def _registry() -> dict:
    """合成条件注册表（role/n_stage1/stage2_reps 为工具读的键）。"""
    return {
        "N1-x": {"role": "neg", "h": 2, "n_stage1": 4, "n_max": 8,
                 "stage1_reps": [0, 1, 2, 3], "stage2_reps": [4, 5, 6, 7]},
        "N2-y": {"role": "neg", "h": 1, "n_stage1": 4, "n_max": 4,
                 "stage1_reps": [0, 1, 2, 3], "stage2_reps": []},
        "P5-z": {"role": "must", "h": 3, "n_stage1": 2, "n_max": 2,
                 "stage1_reps": [0, 1], "stage2_reps": []},
        "A9-d": {"role": "diagnostic", "h": 1, "n_stage1": 2, "n_max": 2,
                 "stage1_reps": [0, 1], "stage2_reps": []},
    }


def _rep_out(sid: str, role: str, mnz: list[int]) -> dict:
    """rep 输出（records 键的值）：逐假设明细行含 hypothesis_id/role/m_nz。"""
    return {"scenario": sid, "rep": 0,
            "records": [{"hypothesis_id": i + 1, "role": role, "m_nz": m}
                        for i, m in enumerate(mnz)]}


def _shard_name(sid: str, stage: int, lo: int, hi: int) -> str:
    return f"shard-{sid}-stage{stage}-{lo:05d}-{hi:05d}.json"


def _make_shard(sid: str, stage: int, records: dict, resources: dict,
                failed: list[int] | None = None,
                stop: list[dict] | None = None) -> tuple[dict, str]:
    """按写端 ``_build_shard_payload`` 形状造分片（自哈希同口径），返回
    (payload, 片名)。"""
    keys = ([int(k) for k in records] + [int(k) for k in resources]
            + list(failed or []))
    lo = min(keys) if keys else 0
    hi = (max(keys) + 1) if keys else 1
    meta = {"scenario": sid, "stage": stage, "rep_lo": lo, "rep_hi": hi,
            "rep_keys": {}, "rep_fingerprints": {},
            "failed_reps": sorted(failed or []),
            "resources": resources, "resources_schema": 1,
            "failure_convention": "失败的 rep 永不写入分片的 records",
            "sha256_object": "canonical JSON 去自哈希字段后字节的 SHA-256",
            "protocol": {"code_hashes": {}}}
    if stop is not None:
        meta["stop_records"] = stop
    payload: dict = {"meta": meta, "records": records}
    payload["sha256"] = _sha(_canon_ascii(payload))
    return payload, _shard_name(sid, stage, lo, hi)


def _ok_res(wall: float, peak: int, out: int) -> dict:
    return {"wall_seconds": wall, "peak_tracemalloc_bytes": peak,
            "output_bytes": out, "status": "ok"}


def _write_shard(run_dir: Path, payload: dict, name: str) -> str:
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    (run_dir / name).write_text(data, encoding="utf-8")
    return payload["sha256"]


def build_run_dir(base: Path, *, released: tuple[str, ...] = (
        "N1-x", "N2-y", "P5-z", "A9-d"), unreleased_extra: bool = False,
        include_signature: bool = True, include_driver: bool = True,
        manifest_commit: str | None = None,
        manifest_run_id: str | None = None) -> Path:
    """合成最小运行目录（写端真实格式）。返回运行目录路径。"""
    reg = _registry()
    d = base / f"{COMMIT}-{RUN_ID}"
    d.mkdir(parents=True)
    shard_defs = {
        "N1-x": (_make_shard("N1-x", 1, {"0": _rep_out("N1-x", "neg", [6, 5])},
                             {"0": _ok_res(1.25, 11111, 2222)}), [], None),
        "N2-y": (_make_shard("N2-y", 1, {"0": _rep_out("N2-y", "neg", [7])},
                             {"0": _ok_res(2.5, 2222, 555)}), [], None),
        "P5-z": (_make_shard("P5-z", 1, {},
                             {"0": {"wall_seconds": 0.5,
                                    "peak_tracemalloc_bytes": 3333,
                                    "output_bytes": 0, "status": "failed",
                                    "error": "ValueError('x')"}},
                             failed=[0]), [0], None),
        "A9-d": (_make_shard("A9-d", 1, {},
                             {"0": {"wall_seconds": 0.4,
                                    "peak_tracemalloc_bytes": 4444,
                                    "output_bytes": 0,
                                    "status": "sealed_stop",
                                    "reason": "deterministic_error"}},
                             stop=[{"rep": 0,
                                    "reason": "deterministic_error",
                                    "detail": "boom"}]), None,
         [{"rep": 0, "reason": "deterministic_error", "detail": "boom"}]),
    }
    lines: list[dict] = []
    inv: dict = {}

    def add(obj: dict) -> None:
        prev = _sha(_canon_line(lines[-1])) if lines else "genesis"
        lines.append(dict(obj, prev=prev))

    for sid in released:
        (payload, name), failed, _stop = shard_defs[sid]
        sha = _write_shard(d, payload, name)
        inv[name] = {"sha256": sha}
        keys = sorted(int(k) for k in payload["records"])
        att_keys = sorted(set(keys) | set(failed or [])
                          | {int(k) for k in payload["meta"]["resources"]})
        add({"kind": "intent", "scenario": sid, "stage": 1,
             "keys": list(reg[sid]["stage1_reps"])})
        add({"kind": "attest", "scenario": sid, "stage": 1, "shard": name,
             "sha256": sha, "keys": keys,
             "failed_keys": sorted(failed or []), "attempt_keys": att_keys})
        add({"kind": "release", "shard": name, "sha256": sha})
    (d / "checkpoint.jsonl").write_bytes(
        b"".join(_canon_line(ln) + b"\n" for ln in lines))
    d2_rows = {sid: {"complete": True, "verdict": "PASS",
                     "signout": "allowed",
                     "n_keys": len(shard_defs[sid][0][0]["records"]),
                     "source": {}}
               for sid in released if sid in ("N1-x", "N2-y")}
    d2_body = {"batch": 1, "rows": d2_rows}
    d2_line = dict(d2_body, line_sha256=_sha(_canon_line(d2_body)))
    (d / "d2-rows.jsonl").write_bytes(_canon_line(d2_line) + b"\n")
    if unreleased_extra:
        payload, _name = _make_shard(
            "N2-y", 1, {"0": _rep_out("N2-y", "neg", [1])},
            {"0": _ok_res(99.0, 999999, 999999)})
        _write_shard(d, payload, "shard-N2-y-stage1-fill-00000-00001-001.json")
    manifest = {"commit": manifest_commit if manifest_commit is not None
                else COMMIT,
                "run_id": manifest_run_id if manifest_run_id is not None
                else RUN_ID,
                "code_hashes": ({"run_fixed.py": DRIVER} if include_driver
                                else {}),
                "conditions": reg, "shards": inv,
                "generated_utc": "2026-12-02T00:00:00Z"}
    if include_signature:
        manifest["signature_v2_sha256"] = SIG
    (d / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   indent=1).encode("utf-8"))
    return d


def _nonempty_lines(data: bytes) -> list[bytes]:
    out = []
    for part in data.split(b"\n"):
        if part.endswith(b"\r"):
            part = part[:-1]
        if part.strip():
            out.append(part)
    return out


def _snapshot_tree(root: Path) -> dict:
    """临时树快照：相对路径 → (字节数, mtime_ns, sha256)。"""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            st = p.stat()
            out[p.relative_to(root).as_posix()] = (
                len(data), st.st_mtime_ns, _sha(data))
    return out


def _chain_append(lines: list[dict], obj: dict) -> dict:
    prev = _sha(_canon_line(lines[-1])) if lines else "genesis"
    obj = dict(obj, prev=prev)
    lines.append(obj)
    return obj


def _append_new_batch_line(run_dir: Path) -> None:
    """在检查点末尾追加一条合法新意图行（模拟下一批启动）。"""
    path = run_dir / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    add = _chain_append(lines, {"kind": "intent", "scenario": "P5-z",
                                "stage": 1, "keys": [0, 1]})
    path.write_bytes(path.read_bytes() + _canon_line(add) + b"\n")


ANCHOR_ROOT_NAME = "anchors"

UTC_PAT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


# ---------------------------------------------------------------- 验收 1：write


def test_write_produces_anchor_and_snapshots_fields_recomputable(tmp_path):
    """【父版红/实现后绿】write 产出锚与两份逐字节快照；锚各字段可由独立
    标准库计算复算；锚文件本身是规范 JSON 字节。"""
    d = build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    adir = root / f"{COMMIT}-{RUN_ID}"
    anchor_path = adir / "anchor-batch1-001.json"
    assert res["anchor"] == str(anchor_path) and res["seq"] == 1
    assert res["snapshot_manifest"] == str(adir / "manifest-batch1-001.json")
    assert res["snapshot_d2_rows"] == str(adir / "d2-rows-batch1-001.jsonl")
    anchor_bytes = anchor_path.read_bytes()
    anchor = json.loads(anchor_bytes.decode("utf-8"))
    # 锚文件字节 = 解析后再规范化的字节（规范 JSON、键排序）
    assert anchor_bytes == _canon_line(anchor)
    # 逐字段独立复算
    assert anchor["batch"] == 1
    assert anchor["run_commit"] == COMMIT and anchor["run_id"] == RUN_ID
    assert anchor["signature_sha256"] == SIG
    assert anchor["driver_sha256"] == DRIVER
    lines = _nonempty_lines((d / "checkpoint.jsonl").read_bytes())
    assert anchor["checkpoint_lines"] == len(lines) == 12
    tail = json.loads(lines[-1].decode("utf-8"))
    assert anchor["checkpoint_tail_sha256"] == _sha(_canon_line(tail))
    mb = (d / "manifest.json").read_bytes()
    assert anchor["manifest_bytes"] == len(mb)
    assert anchor["manifest_sha256"] == _sha(mb)
    db = (d / "d2-rows.jsonl").read_bytes()
    assert anchor["d2_bytes"] == len(db)
    assert anchor["d2_sha256"] == _sha(db)
    assert UTC_PAT.match(anchor["created_utc"])
    # 快照与原件逐字节相同
    assert (adir / "manifest-batch1-001.json").read_bytes() == mb
    assert (adir / "d2-rows-batch1-001.jsonl").read_bytes() == db
    # 资源行：四个情景全部可得（含失败与封存停止，如实列）
    rows = {r["scenario"]: r for r in anchor["resource_rows"]}
    assert set(rows) == {"N1-x", "N2-y", "P5-z", "A9-d"}
    r = rows["N1-x"]
    assert r["original_key"] == 0 and r["role"] == "neg"
    assert r["source_shard"] == "shard-N1-x-stage1-00000-00001.json"
    assert r["source_sha256"] == json.loads(
        (d / r["source_shard"]).read_text(encoding="utf-8"))["sha256"]
    assert r["wall_seconds"] == 1.25
    assert r["peak_tracemalloc_bytes"] == 11111
    assert r["output_bytes"] == 2222
    assert r["m_nz_by_hypothesis"] == {"1": 6, "2": 5}
    assert r["attempt_status"] == "ok"
    assert rows["P5-z"]["attempt_status"] == "failed"
    assert rows["P5-z"]["m_nz_by_hypothesis"] == {}
    assert rows["P5-z"]["wall_seconds"] == 0.5
    assert "ValueError" in rows["P5-z"]["attempt_detail"]
    assert rows["A9-d"]["attempt_status"] == "sealed_stop"
    assert rows["A9-d"]["attempt_detail"] == "deterministic_error"


def test_write_same_batch_again_new_seq_keeps_original_bytes(tmp_path):
    """【父版红/实现后绿】同一批重复留证 → 序号另起，原锚字节不变。"""
    d = build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    adir = root / f"{COMMIT}-{RUN_ID}"
    first = adir / "anchor-batch1-001.json"
    first_bytes = first.read_bytes()
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert res["seq"] == 2
    assert first.read_bytes() == first_bytes  # 原锚保留、字节不变
    assert (adir / "anchor-batch1-002.json").is_file()
    assert (adir / "manifest-batch1-002.json").read_bytes() == \
        (d / "manifest.json").read_bytes()
    assert (adir / "d2-rows-batch1-002.jsonl").read_bytes() == \
        (d / "d2-rows.jsonl").read_bytes()


def test_write_refuses_existing_target_and_overwrites_nothing(tmp_path):
    """【父版红/实现后绿】目标不是独占新建（同名已存在）→ 受控拒绝、绝不
    覆盖、零写入。序号自增（下一序号 = 既有最大 + 1），故先正常留一次锚，
    再预置下一序号的目标名制造冲突。"""
    d = build_run_dir(tmp_path / "run")
    sentinel = {"kept": True}

    def prep(root: Path, pre: str) -> tuple:
        adir = root / f"{COMMIT}-{RUN_ID}"
        adir.mkdir(parents=True)
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
        (adir / pre).write_bytes(_canon_line(sentinel))
        return adir, _snapshot_tree(root)

    # ① 锚文件名已存在
    root = tmp_path / "r1"
    adir, before = prep(root, "anchor-batch1-002.json")
    with pytest.raises(t234_review_anchor.ToolError, match="锚文件已存在"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(root) == before  # 零写入，哨兵与原锚字节不变
    assert json.loads((adir / "anchor-batch1-002.json").read_text(
        encoding="utf-8")) == sentinel
    # ② 只有 manifest 快照名已存在（锚名空闲）同样拒绝
    root = tmp_path / "r2"
    adir, before = prep(root, "manifest-batch1-002.json")
    with pytest.raises(t234_review_anchor.ToolError,
                       match="manifest 快照已存在"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(root) == before
    # ③ d2 快照名已存在同样拒绝
    root = tmp_path / "r3"
    adir, before = prep(root, "d2-rows-batch1-002.jsonl")
    with pytest.raises(t234_review_anchor.ToolError,
                       match="d2-rows 快照已存在"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(root) == before


# --------------------------------------------------------------- 验收 2：check


def _make_anchor(tmp_path, d=None, batch: int = 1):
    d = d or build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    res = t234_review_anchor.write_anchor(d, batch, COMMIT, anchor_root=root)
    return d, Path(res["anchor"]), root


def test_check_passes_untouched_and_after_checkpoint_append(tmp_path):
    """【父版红/实现后绿】原目录不变 → 通过；检查点末尾追加新行（模拟下一
    批）→ 前缀未变，仍通过。"""
    d, anchor, _ = _make_anchor(tmp_path)
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"
    assert got["checked"] == {"old_chain_prefix": True, "d2_prefix": True}
    _append_new_batch_line(d)
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"
    assert got["checked"]["old_chain_prefix"] is True


def test_check_fails_on_prefix_line_modification(tmp_path):
    """【父版红/实现后绿】改动前缀内任一行（第 2 行）→ 旧链前缀不成立、
    退出判定 fail；D2 前缀不受影响时另一项仍成立。"""
    d, anchor, _ = _make_anchor(tmp_path)
    path = d / "checkpoint.jsonl"
    raw = path.read_bytes()
    lines = raw.split(b"\n")
    # 改前缀内第 3 行（index 2，N1-x 的 release 行）：行字节变 → 其后一行的
    # prev 链接失配 → 旧链前缀不成立
    tampered = lines[2].replace(b'"release"', b'"releAse"', 1)
    assert tampered != lines[2]
    lines[2] = tampered
    path.write_bytes(b"\n".join(lines))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["old_chain_prefix"] is False
    assert any("旧链前缀" in p for p in got["problems"])
    assert got["checked"]["d2_prefix"] is True


def test_check_fails_on_tail_replacement(tmp_path):
    """【父版红/实现后绿】替换尾行内容（prev 链字段原样）→ 第 N 行规范
    SHA 不等锚记值 → 旧链前缀不成立。"""
    d, anchor, _ = _make_anchor(tmp_path)
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    lines[-1]["shard"] = "shard-GHOST-stage1-00000-00001.json"
    path.write_bytes(b"".join(_canon_line(o) + b"\n" for o in lines))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["old_chain_prefix"] is False


def test_check_d2_prefix_append_ok_modify_fail(tmp_path):
    """【父版红/实现后绿】d2-rows.jsonl 追加行 → 通过；改动已有行 → D2
    前缀不成立。"""
    d, anchor, _ = _make_anchor(tmp_path)
    (d / "d2-rows.jsonl").write_bytes(
        (d / "d2-rows.jsonl").read_bytes() + b'{"batch":2,"rows":{}}\n')
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"
    (d / "d2-rows.jsonl").write_bytes(
        (d / "d2-rows.jsonl").read_bytes().replace(b'"PASS"', b'"FAIL"', 1))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["d2_prefix"] is False
    assert got["checked"]["old_chain_prefix"] is True
    assert any("D2 前缀" in p for p in got["problems"])


def test_check_fails_when_fewer_checkpoint_lines(tmp_path):
    """【父版红/实现后绿】检查点行数少于锚记 → 旧链前缀不成立（行数不足）。"""
    d, anchor, _ = _make_anchor(tmp_path)
    path = d / "checkpoint.jsonl"
    lines = _nonempty_lines(path.read_bytes())[:5]
    path.write_bytes(b"".join(x + b"\n" for x in lines))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "fail"
    assert got["checked"]["old_chain_prefix"] is False
    assert any("行数" in p for p in got["problems"])


def test_check_is_zero_write_and_manifest_diff_is_info_only(tmp_path):
    """【父版红/实现后绿】check 零写入（运行目录字节与 mtime 不变）；当前
    manifest 与锚内快照的差异字段只作信息打印，不参与判定。"""
    d, anchor, _ = _make_anchor(tmp_path)
    before = _snapshot_tree(d)
    assert t234_review_anchor.check_anchor(d, anchor)["verdict"] == "pass"
    assert _snapshot_tree(d) == before
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    manifest["generated_utc"] = "2026-12-02T23:59:59Z"
    manifest["new_field"] = "x"
    (d / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   indent=1).encode("utf-8"))
    got = t234_review_anchor.check_anchor(d, anchor)
    assert got["verdict"] == "pass"  # 差异不参与判定
    joined = "\n".join(got["info"])
    assert "generated_utc" in joined and "new_field" in joined
    after = _snapshot_tree(d)
    del after["manifest.json"]      # 被测改动本身，不参与零写入对照
    del before["manifest.json"]
    assert set(after) == set(before)  # 除被测改动外无新增/缺失
    for k in before:
        assert after[k][2] == before[k][2]  # 字节不变
        assert after[k][1] == before[k][1]  # mtime 不变


# --------------------------------------------------------------- 验收 3：拒绝面


def test_reject_missing_signature_or_driver_hash(tmp_path):
    """【父版红/实现后绿】manifest 缺签件或驱动哈希 → 受控拒绝、运行目录
    零写入。"""
    d1 = build_run_dir(tmp_path / "r1", include_signature=False)
    d2 = build_run_dir(tmp_path / "r2", include_driver=False)
    root = tmp_path / ANCHOR_ROOT_NAME
    before1, before2 = _snapshot_tree(d1), _snapshot_tree(d2)
    with pytest.raises(t234_review_anchor.ToolError, match="signature"):
        t234_review_anchor.write_anchor(d1, 1, COMMIT, anchor_root=root)
    with pytest.raises(t234_review_anchor.ToolError, match="driver|run_fixed"):
        t234_review_anchor.write_anchor(d2, 1, COMMIT, anchor_root=root)
    assert _snapshot_tree(d1) == before1
    assert _snapshot_tree(d2) == before2
    assert not root.exists() or not any(root.rglob("*"))


def test_reject_run_id_and_commit_mismatch(tmp_path):
    """【父版红/实现后绿】run_id 与目录名不符、manifest commit 与
    --run-commit 不符、目录名 commit 与 --run-commit 不符 → 受控拒绝。"""
    d = build_run_dir(tmp_path / "r1", manifest_run_id="other")
    root = tmp_path / ANCHOR_ROOT_NAME
    with pytest.raises(t234_review_anchor.ToolError, match="run_id"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    d2 = build_run_dir(tmp_path / "r2", manifest_commit="beef" * 10)
    with pytest.raises(t234_review_anchor.ToolError, match="commit"):
        t234_review_anchor.write_anchor(d2, 1, COMMIT, anchor_root=root)
    d3 = build_run_dir(tmp_path / "r3")
    with pytest.raises(t234_review_anchor.ToolError, match="commit|目录"):
        t234_review_anchor.write_anchor(d3, 1, "beef" * 10, anchor_root=root)


def test_reject_non_canonical_checkpoint_tail(tmp_path):
    """【父版红/实现后绿】尾行非规范 JSON（落盘字节 != 规范重序列化）→
    受控拒绝。"""
    d = build_run_dir(tmp_path / "r1")
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    text = "".join(
        (json.dumps(o, ensure_ascii=False, sort_keys=True) if i ==
         len(lines) - 1 else _canon_line(o).decode("utf-8")) + "\n"
        for i, o in enumerate(lines))
    path.write_text(text, encoding="utf-8")
    with pytest.raises(t234_review_anchor.ToolError, match="规范"):
        t234_review_anchor.write_anchor(
            d, 1, COMMIT, anchor_root=tmp_path / ANCHOR_ROOT_NAME)


def test_reject_bad_run_commit_format(tmp_path):
    """【父版红/实现后绿】--run-commit 非 40 位十六进制 → 受控拒绝。"""
    d = build_run_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    for bad in ("92b8843", "zz" * 20, "CAD7" * 10 + "x", ""):
        with pytest.raises(t234_review_anchor.ToolError,
                           match="40 位十六进制"):
            t234_review_anchor.write_anchor(d, 1, bad, anchor_root=root)


def test_repo_check_driver_bytes(tmp_path):
    """【父版红/实现后绿】--repo 给出时把 manifest 登记的驱动哈希与仓库内
    驱动文件原始字节核对：不符 → 拒；相符 → 通过；repo 文件零写入。"""
    d = build_run_dir(tmp_path / "r1")
    root = tmp_path / ANCHOR_ROOT_NAME
    repo = tmp_path / "repo"
    driver = repo / "scripts" / "research" / "t234"
    driver.mkdir(parents=True)
    (driver / "run_fixed.py").write_bytes(b"driver bytes v1\n")
    with pytest.raises(t234_review_anchor.ToolError, match="驱动"):
        t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root,
                                        repo=repo)
    repo_before = _snapshot_tree(repo)
    (driver / "run_fixed.py").write_bytes(DRIVER_BYTES)
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root,
                                          repo=repo)
    assert res["seq"] == 1
    # 工具不写 repo：路径集合不变（驱动字节是本测试自己改的）
    assert set(_snapshot_tree(repo)) == set(repo_before)


# ------------------------------------------------------------- 验收 4：资源行


def test_rows_only_from_released_shards(tmp_path):
    """【父版红/实现后绿】rep=0 只从已核发布片取：未认领/未发布片里的
    rep=0 资源（wall=99.0 的诱饵）一律不采；行取检查点链序首张片。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x", "N2-y"),
                      unreleased_extra=True)
    rows = {r["scenario"]: r for r in t234_review_anchor.collect_resource_rows(
        d, json.loads((d / "manifest.json").read_text(encoding="utf-8")))}
    assert rows["N2-y"]["wall_seconds"] == 2.5  # 不是诱饵的 99.0
    assert rows["N2-y"]["source_shard"] == "shard-N2-y-stage1-00000-00001.json"


def test_resource_table_missing_rows_explicit(tmp_path):
    """【父版红/实现后绿】resource-table 缺行显式列出（不得填造）。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x", "N2-y"))
    table = t234_review_anchor.build_resource_table(run_dir=d)
    assert table["n_expected"] == 4
    got = {r["scenario"] for r in table["rows"]}
    assert got == {"N1-x", "N2-y"}
    assert table["missing_scenarios"] == ["A9-d", "P5-z"]
    assert all(s not in {r["scenario"] for r in table["rows"]}
               for s in table["missing_scenarios"])


def test_resource_table_estimates(tmp_path):
    """【父版红/实现后绿】工期估算按裁决 (d)：首段 = 各情景完整 rep 实测秒
    × 各自首段 rep 数之和；最坏再加可追加负条件各 500 次；只有 attempt
    ok 的行进估算；固定开销、核账与落盘另列不填造。"""
    d = build_run_dir(tmp_path / "r1")
    table = t234_review_anchor.build_resource_table(run_dir=d)
    est = table["estimate"]
    assert est["first_segment_seconds"] == pytest.approx(
        1.25 * 4 + 2.5 * 4)  # 只有 N1-x、N2-y 是 ok 行
    assert est["extra_reps_per_appendable_neg"] == 500
    assert est["appendable_neg_scenarios"] == ["N1-x"]
    assert est["worst_case_seconds"] == pytest.approx(
        est["first_segment_seconds"] + 1.25 * 500)
    assert sorted(est["excluded_rows_from_estimate"]) == ["A9-d", "P5-z"]
    assert est["unmeasured_items"]["fixed_overhead"] is None
    assert est["unmeasured_items"]["audit_and_ledger"] is None
    assert est["unmeasured_items"]["disk_write"] is None


def test_resource_table_from_anchors_union(tmp_path):
    """【父版红/实现后绿】--anchors 读多批锚并集：后续锚补记的行按
    （批, 序号）后者为准；缺行显式列出。"""
    d = build_run_dir(tmp_path / "r1", released=("N1-x", "N2-y"))
    root = tmp_path / ANCHOR_ROOT_NAME
    t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    # 模拟下一批：P5-z 原键补算成功并发布，追加检查点行
    payload, name = _make_shard("P5-z", 1,
                                {"0": _rep_out("P5-z", "must", [4, 3, 2])},
                                {"0": _ok_res(0.9, 777, 888)})
    sha = _write_shard(d, payload, name)
    path = d / "checkpoint.jsonl"
    lines = [json.loads(x.decode("utf-8")) for x in _nonempty_lines(
        path.read_bytes())]
    _chain_append(lines, {"kind": "intent", "scenario": "P5-z", "stage": 1,
                          "keys": [0, 1]})
    _chain_append(lines, {"kind": "attest", "scenario": "P5-z", "stage": 1,
                          "shard": name, "sha256": sha, "keys": [0],
                          "failed_keys": [], "attempt_keys": [0]})
    _chain_append(lines, {"kind": "release", "shard": name, "sha256": sha})
    path.write_bytes(b"".join(_canon_line(o) + b"\n" for o in lines))
    t234_review_anchor.write_anchor(d, 2, COMMIT, anchor_root=root)
    table = t234_review_anchor.build_resource_table(anchors_dir=root /
                                                    f"{COMMIT}-{RUN_ID}")
    got = {r["scenario"]: r for r in table["rows"]}
    assert set(got) == {"N1-x", "N2-y", "P5-z"}
    assert table["missing_scenarios"] == ["A9-d"]
    assert got["P5-z"]["wall_seconds"] == 0.9
    assert got["P5-z"]["row_source_anchor"] == "anchor-batch2-001.json"


# ------------------------------------------------------------- 验收 5：边界


def test_all_writes_confined_to_anchor_root(tmp_path):
    """【父版红/实现后绿】三个子命令的全部写入只落在锚根之下；运行目录与
    临时树其它位置一个字节不写（含 mtime）。"""
    base = tmp_path / "base"
    d = build_run_dir(base / "run")
    root = base / ANCHOR_ROOT_NAME
    before = _snapshot_tree(base)
    res = t234_review_anchor.write_anchor(d, 1, COMMIT, anchor_root=root)
    mid = _snapshot_tree(base)
    added = set(mid) - set(before)
    assert added and all(x.startswith(ANCHOR_ROOT_NAME + "/") for x in added)
    anchor = Path(res["anchor"])
    t234_review_anchor.check_anchor(d, anchor)
    t234_review_anchor.build_resource_table(run_dir=d)
    t234_review_anchor.build_resource_table(anchors_dir=anchor.parent)
    after = _snapshot_tree(base)
    added2 = set(after) - set(mid)
    assert not added2  # check / resource-table 零写入
    run_prefix = f"run/{COMMIT}-{RUN_ID}/"
    for key, val in before.items():
        if key.startswith(run_prefix):
            assert after[key] == val  # 运行目录字节与 mtime 不变


def test_default_anchor_root_from_localappdata(tmp_path, monkeypatch):
    """【父版红/实现后绿】缺省锚根 = %LOCALAPPDATA%\\T234\\review-anchors；
    缺 LOCALAPPDATA 受控拒绝（不退临时目录）。测试以临时目录覆盖环境。"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    assert t234_review_anchor.default_anchor_root() == \
        tmp_path / "lad" / "T234" / "review-anchors"
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    with pytest.raises(t234_review_anchor.ToolError, match="LOCALAPPDATA"):
        t234_review_anchor.default_anchor_root()


# ------------------------------------------------------------------- CLI


def test_cli_exit_codes_and_outputs(tmp_path):
    """【父版红/实现后绿】CLI：write 退出码 0 并打印摘要；check 判定失败
    退出码 2 且点名不成立项；拒绝面退出码 2、stderr 带 REJECT；resource-table
    打印规范 JSON 与其 SHA-256（哈希可独立复算）。"""
    d = build_run_dir(tmp_path / "run")
    root = tmp_path / ANCHOR_ROOT_NAME
    py = sys.executable
    tool = str(TOOL_PATH)

    def run(*args):
        return subprocess.run([py, tool, *args], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              cwd=str(tmp_path), timeout=120)

    p = run("write", "--run-dir", str(d), "--batch", "1",
            "--run-commit", COMMIT, "--anchor-root", str(root))
    assert p.returncode == 0, p.stderr
    summary = json.loads(p.stdout.strip().splitlines()[-1])
    anchor = summary["anchor"]
    p = run("check", "--run-dir", str(d), "--anchor", anchor)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout.strip())["verdict"] == "pass"
    _append_new_batch_line(d)
    p = run("check", "--run-dir", str(d), "--anchor", anchor)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout.strip())["verdict"] == "pass"
    # 篡改检查点前缀 → 退出码 2、点名旧链前缀
    path = d / "checkpoint.jsonl"
    raw = path.read_bytes()
    path.write_bytes(raw.replace(b'"intent"', b'"intENt"', 1))
    p = run("check", "--run-dir", str(d), "--anchor", anchor)
    assert p.returncode == 2
    assert "旧链前缀" in p.stdout
    path.write_bytes(raw)
    # 拒绝面：坏的 run-commit → 退出码 2、REJECT 前缀
    p = run("write", "--run-dir", str(d), "--batch", "1",
            "--run-commit", "nothex", "--anchor-root", str(root))
    assert p.returncode == 2 and "REJECT" in p.stderr
    # resource-table：规范 JSON + SHA-256 可复算
    p = run("resource-table", "--run-dir", str(d))
    assert p.returncode == 0
    out = p.stdout.strip().splitlines()
    table_bytes = out[0].encode("utf-8")
    table = json.loads(out[0])
    assert table_bytes == _canon_line(table)
    assert out[-1].startswith("sha256: ")
    assert out[-1].split("sha256: ", 1)[1] == _sha(table_bytes)
    assert table["n_expected"] == 4
