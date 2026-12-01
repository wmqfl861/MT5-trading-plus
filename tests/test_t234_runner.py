"""T234 纯合成预研：离线运行器的分片、续算、合并与输出目录用例（方案 v4 §5.3、§5.4）。

- 分片：条件 × 阶段 × 不重叠 rep 区间；分片与已完成 rep 的哈希封存；
  分片号、工作进程及完成顺序不入种子键。
- 续算：先核协议、代码、软件版本和已完成集合，只补原键缺项。
- 合并：检查无重无漏。
- 输出目录由参数给，默认在系统临时目录下（不写进仓库工作树）。
- 乱序重放：rep 乱序执行结果与顺序执行逐位相同。

端到端用最小情景（S-3：65 个工作日）与固定几何（P28），不读任何数据。
"""
import json
import sys
import tempfile
from pathlib import Path

import pytest

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import runner  # noqa: E402


# ---------------------------------------------------------- 单 rep 运行


def test_run_s3_rep_deterministic_and_out_of_order_replay():
    a = runner.run_scenario_rep("S-3", 0)
    b = runner.run_scenario_rep("S-3", 0)
    c = runner.run_scenario_rep("S-3", 1)
    assert a == b
    assert a != c
    assert a["records"][0]["scenario"] == "S-3"
    assert a["records"][0]["rep"] == 0
    # S-3 只有 65 个工作日、r=.50：触发约 30 上下、几何可跑通
    assert 10 <= a["records"][0]["n_triggers"] <= 50
    assert a["records"][0]["pairs_retained"] >= 5


def test_run_p28_fixed_geometry_339_pairs():
    """固定几何：跨 rep 状态日历与配对不变，只重抽结局。"""
    r0 = runner.run_scenario_rep("P28", 0)
    r1 = runner.run_scenario_rep("P28", 1)
    rec0, rec1 = r0["records"][0], r1["records"][0]
    assert rec0["pairs_retained"] == 339 and rec1["pairs_retained"] == 339
    assert r0["pair_table_sha"] == r1["pair_table_sha"]
    assert rec0["m_nz"] >= 5  # 68 个月全部有对
    assert rec0["months_cal"] == 68
    assert r0 != r1  # 结局重抽后 p 值不同


def test_run_neg_holm_family_four_hypotheses():
    out = runner.run_scenario_rep("H-200-d0", 0)
    assert len(out["records"]) == 4
    assert out["family"] is not None
    fam = out["family"]
    assert len(fam["adjusted"]) == 4
    assert len(fam["rejected_ids"]) <= 4


def test_run_a2_diagnostic_smoke():
    out = runner.run_scenario_rep("A2-1000", 0)
    rec = out["records"][0]
    assert rec["scenario"] == "A2-1000"
    assert rec["n_triggers"] > 500  # 2,296 日 × 日率 .4375 ≈ 1,000 个触发日
    assert rec["m_pairs"] > 0
    assert out["family"] is None


# ---------------------------------------------------------- 分片与续算


def _write_two_shards(tmp):
    recs = {rep: runner.run_scenario_rep("S-3", rep) for rep in range(4)}
    p1 = runner.write_shard(tmp, "S-3", stage=1, rep_lo=0, rep_hi=2,
                            records={rep: recs[rep] for rep in (0, 1)})
    p2 = runner.write_shard(tmp, "S-3", stage=1, rep_lo=2, rep_hi=4,
                            records={rep: recs[rep] for rep in (2, 3)})
    return recs, [p1, p2]


def test_shard_roundtrip_and_merge_no_dup_no_missing(tmp_path):
    recs, paths = _write_two_shards(tmp_path)
    merged = runner.merge_shards(paths, expected_reps=list(range(4)))
    assert sorted(merged.keys()) == [0, 1, 2, 3]
    for rep in range(4):
        assert merged[rep] == recs[rep]


def test_merge_detects_duplicate_and_missing(tmp_path):
    recs, paths = _write_two_shards(tmp_path)
    p3 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=1, rep_hi=2,
                            records={1: recs[1]})
    with pytest.raises(runner.MergeError):
        runner.merge_shards(paths + [p3], expected_reps=list(range(4)))  # 重
    with pytest.raises(runner.MergeError):
        runner.merge_shards([paths[0]], expected_reps=list(range(4)))  # 漏


def test_shard_hash_sealed_tamper_detected(tmp_path):
    recs, paths = _write_two_shards(tmp_path)
    payload = json.loads(paths[0].read_text(encoding="utf-8"))
    payload["records"]["0"]["records"][0]["p"] = 0.01  # 篡改
    paths[0].write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(runner.ShardHashError):
        runner.load_shard(paths[0])


def test_resume_fills_only_missing_keys(tmp_path):
    recs, paths = _write_two_shards(tmp_path)
    plan = runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)))
    assert plan["completed"] == [0, 1, 2, 3]
    assert plan["missing"] == []
    # 第二个分片（rep 2–3）丢失 → 缺 2、3，续算只补原键缺项
    paths[1].unlink()
    plan2 = runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)))
    assert plan2["completed"] == [0, 1]
    assert plan2["missing"] == [2, 3]
    filled = runner.fill_missing(tmp_path, "S-3", stage=1, missing=[2, 3])
    assert sorted(filled.keys()) == [2, 3]
    merged = runner.merge_shards(runner.list_shards(tmp_path, "S-3", stage=1),
                                 expected_reps=list(range(4)))
    assert merged[2] == recs[2]
    assert merged[3] == recs[3]


def test_resume_rejects_protocol_or_version_change(tmp_path):
    _write_two_shards(tmp_path)
    protocol = runner.default_protocol()
    plan = runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)),
                              protocol=protocol)
    assert plan["missing"] == []
    bad = dict(protocol)
    bad["version"] = "t234-a4-synth-02"
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)),
                           protocol=bad)
    bad2 = dict(protocol)
    bad2["code_hashes"] = dict(protocol["code_hashes"])
    bad2["code_hashes"]["runner.py"] = "0" * 64
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)),
                           protocol=bad2)


def test_resume_rejects_software_version_change(tmp_path):
    """F2（评审）：续算协议含软件版本——解释器或 numpy/pandas 版本变化即
    另立运行身份，不得续算。"""
    _write_two_shards(tmp_path)
    protocol = runner.default_protocol()
    assert set(protocol["software_versions"]) == {"python", "numpy", "pandas"}
    bad = dict(protocol)
    bad["software_versions"] = dict(protocol["software_versions"])
    bad["software_versions"]["numpy"] = "0.0-fake"
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)),
                           protocol=bad)
    bad2 = dict(protocol)
    bad2["software_versions"] = dict(protocol["software_versions"])
    bad2["software_versions"]["python"] = "3.99-fake"
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1, expected_reps=list(range(4)),
                           protocol=bad2)
    # 同协议同软件版本：续算放行
    plan = runner.resume_plan(tmp_path, "S-3", stage=1,
                              expected_reps=list(range(4)), protocol=protocol)
    assert plan["missing"] == []


def test_shard_keys_do_not_contain_shard_number_or_worker(tmp_path):
    recs, paths = _write_two_shards(tmp_path)
    payload = json.loads(paths[0].read_text(encoding="utf-8"))
    meta = payload["meta"]
    keys_blob = json.dumps(meta["rep_keys"])
    assert "shard" not in keys_blob.lower()
    assert "worker" not in keys_blob.lower()
    # 键与分片划分无关：同一 rep 在两个不同分片划分下的键相同
    k1 = runner.rep_key("S-3", 1, 0)
    k2 = runner.rep_key("S-3", 1, 0)
    assert k1 == k2 == [20261201, "t234-a4-synth-01", "S", "S-3", 1, 0]


# ---------------------------------------------------------- manifest 与输出目录


def test_manifest_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        man = runner.build_manifest(out)
        path = runner.write_manifest(out, man)
        read = runner.read_manifest(path)
        assert read == man
        assert man["seed_base"] == 20261201
        assert man["version"] == "t234-a4-synth-01"
        assert man["rng"] == "PCG64"
        assert "canonical_key" in man
        assert man["software_versions"]["python"]
        assert man["fixed_geometry_pair_table_sha"]
        assert len(man["code_hashes"]) >= 6  # 六个模块
        assert len(man["plan_sha256"]) == 64


def test_default_output_dir_is_temp_not_worktree():
    d = runner.default_output_dir()
    assert str(Path(tempfile.gettempdir())) in str(d)
    assert "t234-impl" not in str(d).lower()
    assert Path(__file__).resolve().parents[1] not in d.parents and d != Path(
        __file__).resolve().parents[1]


def test_stage_and_rep_ranges_frozen_constants():
    """负对照首段 0–499、预定追加 500–999；正对照与 A-2 0–199；固定几何 rep=-1。"""
    assert runner.rep_range("N0-200", stage=1) == list(range(500))
    assert runner.rep_range("N0-200", stage=2) == list(range(500, 1000))
    assert runner.rep_range("P28", stage=1) == list(range(200))
    assert runner.rep_range("A2-1000", stage=1) == list(range(200))
    assert runner.FIXED_GEOMETRY_REP == -1
