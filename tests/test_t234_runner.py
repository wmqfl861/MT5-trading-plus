"""T234 纯合成预研：离线运行器的分片、续算、合并与输出目录用例（方案 v4 §5.3、§5.4）。

- 分片：条件 × 阶段 × 不重叠 rep 区间；分片与已完成 rep 的哈希封存；
  分片号、工作进程及完成顺序不入种子键。
- 续算：先核协议、代码、软件版本和已完成集合，只补原键缺项。
- 合并：检查无重无漏。
- 输出目录由参数给，默认在系统临时目录下（不写进仓库工作树）。
- 乱序重放：rep 乱序执行结果与顺序执行逐位相同。

端到端用最小情景（S-3：65 个工作日）与固定几何（P28），不读任何数据。
"""
import hashlib
import json
import sys
import shutil
import tempfile
from pathlib import Path

import pytest

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import runner  # noqa: E402
from t234 import stats as t234stats  # noqa: E402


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


def test_positive_family_truth_planted_only_h1():
    """修1（审核①裁决第 1 项）：四假设正族真值 = (Δp, 0, 0, 0)——恰 h1
    植入、逐条记录实际效应；植入检出只以 h1 的调整后拒绝计。"""
    out = runner.run_scenario_rep("P5", 0)  # H=4、D0、Δp=.05、必须行
    assert [r["delta_p"] for r in out["records"]] == [0.05, 0.0, 0.0, 0.0]
    fam = out["family"]
    assert isinstance(fam["planted_detected"], bool)
    assert fam["planted_detected"] == ("h1" in fam["rejected_ids"])
    # 负族（全零效应）没有"植入检出"概念
    neg = runner.run_scenario_rep("H-200-d0", 0)["family"]
    assert neg["planted_detected"] is None


def test_family_detectability_rehearsal_vs_actual():
    """修2（审核①裁决第 2 项）：族可检性 = 逐 rep 按各条实际 m_nz 的几何
    最小 p 向量走完整 Holm——负族看能否启动、正族看 h1 能否到达；观察拒绝
    另计，族级口径覆盖单条 m_nz 判据。"""
    out = runner.run_scenario_rep("H-200-d0", 0)
    fam = out["family"]
    assert fam["rehearsal"]["min_p_vector"] == [
        2.0 ** (-r["m_nz"]) for r in out["records"]]
    # 负族：可检 = 预演能否启动（与本 rep 是否实际拒绝解耦）
    assert fam["rehearsal"]["can_start"] is True
    assert fam["family_testable"] is True
    for r in out["records"]:
        assert r["not_testable_struct"] is False
    # 正族：可检 = h1 到达其 Holm 步
    pos = runner.run_scenario_rep("P5", 0)["family"]
    assert pos["rehearsal"]["min_p_vector"] == [
        2.0 ** (-r["m_nz"]) for r in runner.run_scenario_rep("P5", 0)["records"]]
    assert pos["family_testable"] == ("h1" in pos["rehearsal"]["rejected_ids"])


def test_run_a2_diagnostic_smoke():
    out = runner.run_scenario_rep("A2-1000", 0)
    rec = out["records"][0]
    assert rec["scenario"] == "A2-1000"
    assert rec["n_triggers"] > 500  # 2,296 日 × 日率 .4375 ≈ 1,000 个触发日
    assert rec["m_pairs"] > 0
    assert out["family"] is None


def test_positive_reps_entry_conversion_and_validation():
    """第6项（审核①二轮第 6 项）：正端汇总入口显式转换并核字段——按假设
    ID 取 h1、检出取族级 rejected_ids（非逐条未校正 rejected）；缺字段/
    缺 h1 即报错。"""
    from t234 import gates as t234gates
    out = runner.run_scenario_rep("P5", 0)  # H=4、Δp=.05
    reps = runner.positive_reps_from_run(out)
    assert len(reps) == 1
    fam = out["family"]
    assert reps[0]["h1_rejected"] == ("h1" in fam["rejected_ids"])
    assert reps[0]["h1_retained"] == out["records"][0]["pairs_retained"]
    # 转换后可直接送 gates.positive_report（单 rep → INCOMPLETE、完成率 1/200）
    rep = t234gates.positive_report(reps, planned_n=101, role="must")
    assert rep["verdict"] == "INCOMPLETE"
    assert abs(rep["completion_rate"] - 1 / 200) < 1e-15


def test_positive_reps_entry_rejects_bad_input():
    """第6项：缺 family / 缺 h1 记录 → 显式报错（不静默取默认）。"""
    out = runner.run_scenario_rep("P5", 0)
    bad = dict(out)
    bad["family"] = None
    try:
        runner.positive_reps_from_run(bad)
        raised = False
    except ValueError:
        raised = True
    assert raised
    bad2 = {"family": out["family"], "records": out["records"][1:]}
    try:
        runner.positive_reps_from_run(bad2)
        raised = False
    except ValueError:
        raised = True
    assert raised  # 缺 h1


def test_positive_reps_uses_family_rejection_not_raw():
    """S8（评审第三轮）：h1_rejected 必须取族级 family.rejected_ids，而非
    逐条未校正的 records[i]["rejected"]——手工构造判别用例：raw
    rejected=True 而 family.rejected_ids 不含 h1 → h1_rejected 必须为
    False（变异 NM9"入口改用逐条 rejected"会被此用例捕获）。"""
    out = runner.run_scenario_rep("P5", 0)
    poisoned = dict(out)
    poisoned["records"] = [dict(r) for r in out["records"]]
    poisoned["records"][0]["rejected"] = True          # 逐条未校正拒绝
    poisoned["family"] = dict(out["family"])
    # 族级完整 Holm 未拒 h1（调整值与拒绝集一致——绑定三轮加核一致性）
    poisoned["family"]["adjusted"] = {f"h{i}": 0.9 for i in range(1, 5)}
    poisoned["family"]["rejected_ids"] = []
    reps = runner.positive_reps_from_run(poisoned)
    assert reps[0]["h1_rejected"] is False             # 取族级，不取逐条


def test_positive_reps_single_hypothesis_conditions():
    """第5项(a)（审核①四轮·固定运行指令 2）：P1、P28 等 13 个 H=1 条件
    （family=None）按唯一 h1 的检验结果转换——不再抛错。"""
    for sid in ("P1", "P28"):
        out = runner.run_scenario_rep(sid, 0)
        assert out["family"] is None
        reps = runner.positive_reps_from_run(out)
        assert len(reps) == 1
        assert reps[0]["h1_rejected"] == bool(out["records"][0]["rejected"])
        assert reps[0]["h1_retained"] == out["records"][0]["pairs_retained"]


def test_a2_pair_details_and_day_aggregation_sealed():
    """第5项(b)（审核①四轮·固定运行指令 3）：A-2 的日期/小时配对明细与
    按触发日的日级聚合显式封存——独立结果审可逐对与逐日核账。"""
    out = runner.run_scenario_rep("A2-1000", 0)
    rec = out["records"][0]
    pairs, agg = rec["a2_pairs"], rec["a2_day_agg"]
    assert len(pairs) == rec["pairs_retained"]
    for p in pairs:
        assert set(p) == {"t", "c", "hour", "distance", "x"}
        assert p["hour"] in (13, 17) and 2 <= p["distance"] <= 5
        assert p["x"] in (-1, 0, 1)
    days = sorted(a["day"] for a in agg)
    assert days == rec["retained_trigger_days"]
    assert sum(a["n_pairs"] for a in agg) == rec["pairs_retained"]
    by_day = {a["day"]: a for a in agg}
    xs_by_day = {}
    for p in pairs:
        xs_by_day.setdefault(p["t"], []).append(p["x"])
    for day, xs in xs_by_day.items():
        assert abs(by_day[day]["d"] - sum(xs) / len(xs)) < 1e-12  # 等权平均


def test_c2_claim_report_per_condition():
    """裁决二：C2 逐条件报认领数／触发数及合法候选数（claim-once 记账）。"""
    out = runner.run_scenario_rep("C2-200", 0)
    rec = out["records"][0]
    assert rec["c2_triggers"] == rec["n_triggers"]
    assert 0 < rec["c2_claimed"] <= rec["c2_triggers"]
    assert rec["c2_eligible_candidates"] >= rec["c2_claimed"]
    # S-6 档（130 日、r=.50）同样有记账
    out6 = runner.run_scenario_rep("C2-S6", 0)
    rec6 = out6["records"][0]
    assert rec6["c2_claimed"] >= 1 and rec6["c2_eligible_candidates"] >= rec6["c2_claimed"]


# ---------------------------------------------------------- 分片与续算


def _write_two_shards(tmp):
    recs = {rep: runner.run_scenario_rep("S-3", rep) for rep in range(4)}
    # 绑定三轮（读端 schema）：schema=1 分片必须逐尝试留资源记录
    ok = lambda: {"status": "ok", "wall_seconds": 0.1,
                  "peak_tracemalloc_bytes": 1024, "output_bytes": 64}
    p1 = runner.write_shard(tmp, "S-3", stage=1, rep_lo=0, rep_hi=2,
                            records={rep: recs[rep] for rep in (0, 1)},
                            resources={rep: ok() for rep in (0, 1)})
    p2 = runner.write_shard(tmp, "S-3", stage=1, rep_lo=2, rep_hi=4,
                            records={rep: recs[rep] for rep in (2, 3)},
                            resources={rep: ok() for rep in (2, 3)})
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


def test_merge_rejects_extra_reps_beyond_expected(tmp_path):
    """S3（评审）：合并拒绝 expected 之外的越界 rep。"""
    _, paths = _write_two_shards(tmp_path)  # rep 0..3
    with pytest.raises(runner.MergeError):
        runner.merge_shards(paths, expected_reps=list(range(2)))  # 多 2、3


def test_runner_wires_c2_invalid_stop_rule(monkeypatch):
    """S6（评审）：跨档对数 > 0 即 INVALID 在运行层接线——出现即 §5.4 立即停止。"""
    from t234 import matcher as t234match

    def _fake(view, cal, hour=13, enforce_band=True):
        res = t234match.MatchResult()
        res.cross_band_pairs = 1
        return res

    monkeypatch.setattr(t234match, "match_a1", _fake)
    with pytest.raises(runner.InvalidStop, match="INVALID"):
        runner.run_scenario_rep("N0-200", 0)


def test_shard_hash_sealed_tamper_detected(tmp_path):
    _, paths = _write_two_shards(tmp_path)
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



# ============ 审核①三轮 CI 修正：会话级干净检出夹具（pytest-output.txt 等
# 环境未跟踪文件不得影响 run_identity/_module_hashes；不削弱 run_identity
# 语义——默认仍拒绝任何 git status --porcelain 非空） ============

def _force_remove_temp_worktree(repo_root, td):
    """按**本次确切路径**清理 detached 临时工作树（12-02 清理实验）：
    remove --force → prune → 目录兜底删除。每步失败都不抛、逐步留痕——
    实测 Windows 下 remove 在检出目录有被占用文件时返回非零
    （rc=255 "failed to delete ... Invalid argument"），且 git 在删目录失败
    前已移除该工作树的元数据（重试报 128 "is not a working tree"）；
    旧夹具 check=True 在这里抛出，prune 与目录删除被跳过，留下清理不
    完整的残留（残留模式 2）。返回 [(步骤名, 退出码, 诊断尾), ...]。
    注意：进程被强停（TaskStop/超时硬退出）时本函数根本不会运行，那种
    残留（模式 1）只能靠运行手册按确切路径事后清理。"""
    import subprocess

    steps = []
    r = subprocess.run(["git", "worktree", "remove", "--force", str(td)],
                       capture_output=True, text=True, cwd=str(repo_root))
    steps.append(("worktree_remove", r.returncode,
                  (r.stderr or "")[-200:] if r.returncode else ""))
    r = subprocess.run(["git", "worktree", "prune"], capture_output=True,
                       text=True, cwd=str(repo_root))
    steps.append(("worktree_prune", r.returncode,
                  (r.stderr or "")[-200:] if r.returncode else ""))
    p = Path(td)
    if p.exists():
        import shutil
        shutil.rmtree(p, ignore_errors=True)
        gone = not p.exists()
        steps.append(("dir_delete", 0 if gone else 1,
                      "" if gone else "目录兜底删除失败（仍被占用？）"))
    return steps


@pytest.fixture(scope="session")
def clean_checkout():
    """从当前 HEAD 建一个**真正干净**的临时 detached 工作树（teardown 时
    按本次确切路径容错清理：force remove → prune → 目录兜底删除，每步
    失败不抛、逐步留痕，只在清理不彻底时告警——teardown 绝不因清理失败
    抛异常掩盖用例结果）。run_identity()/_module_hashes() 都在调用时读
    `t234stats.REPO_ROOT`——测试里 monkeypatch 指到本检出即可与仓库内
    逐位一致，且不受宿主工作树未跟踪文件（如 CI 的 pytest-output.txt）
    影响。"""
    import subprocess
    import tempfile
    import warnings

    repo_root = Path(__file__).resolve().parents[1]
    td = tempfile.mkdtemp(prefix="t234-clean-")
    subprocess.run(["git", "worktree", "add", "--detach", td, "HEAD"],
                   capture_output=True, check=True, cwd=str(repo_root))
    try:
        yield Path(td)
    finally:
        steps = _force_remove_temp_worktree(repo_root, td)
        bad = [s for s in steps if s[1] != 0]
        if bad:
            warnings.warn(f"clean_checkout 清理未彻底（按确切路径 {td}）:"
                          f"{bad}")


@pytest.fixture
def patch_repo_root(clean_checkout, monkeypatch):
    """把 t234stats.REPO_ROOT 指到干净检出（run_identity/_module_hashes/
    git_blob_sha256 都是调用时读取）。"""
    monkeypatch.setattr(t234stats, "REPO_ROOT", str(clean_checkout))
    return clean_checkout


def test_manifest_and_family_run_from_non_repo_cwd(clean_checkout, patch_repo_root):
    """F6(b)（评审）+ CI 修正：git 命令钉仓库（cwd=REPO_ROOT，模块路径推
    导）——从仓库之外的 cwd 构建 manifest、运行 H>1 情景不再崩，哈希与仓
    库内一致；research_dir 取**干净检出**的 scripts/research（宿主工作树
    的未跟踪文件不得影响）。"""
    import os
    import subprocess

    research_dir = Path(clean_checkout) / "scripts" / "research"
    code = (
        "import sys, json\n"
        f"sys.path.insert(0, r'{research_dir}')\n"
        "from t234 import runner\n"
        "m = runner.build_manifest(commit=runner.run_identity(),\n"
        "                          run_id='probe',\n"
        "                          signature_sha256='s' * 64)\n"
        "out = runner.run_scenario_rep('H-200-d0', 0)\n"
        "print(json.dumps({'plan': m['plan_sha256'],\n"
        "                  'codes': m['code_hashes'],\n"
        "                  'holm': m['holm_source_sha256'],\n"
        "                  'h4': out['family'] is not None,\n"
        "                  'semantics': m['hash_semantics']}))\n"
    )
    with tempfile.TemporaryDirectory() as td:
        proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=td,
                              capture_output=True, text=True,
                              env=dict(os.environ, PYTHONUTF8="1"))
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    # 与仓库内构建逐位一致（provenance 不随进程 cwd 漂移）
    m2 = runner.build_manifest(commit=runner.run_identity(), run_id="probe",
                               signature_sha256="s" * 64)
    assert payload["plan"] == m2["plan_sha256"]
    assert payload["codes"] == m2["code_hashes"]
    assert payload["holm"] == m2["holm_source_sha256"]
    assert payload["h4"] is True
    assert "git_blob_raw_bytes" in payload["semantics"]


def test_cross_checkout_resume_crlf_lf(tmp_path):
    """F6(c)（评审）：code_hashes = blob 字节（检出行尾无关）——同内容的
    CRLF 检出与 LF 检出协议逐字段一致，分片互相续算不误拒。
    **绑定十三次（写端 ii）**：驱动 `run_fixed.py` 同口径入表（路径已钉
    `text eol=lf`——检出不产生 CRLF 实体，归一仍恒等）。"""
    _write_two_shards(tmp_path)
    protocol = runner.default_protocol()
    # "LF 检出视角"：工作树（CRLF）字节按 LF 归一后哈希 == blob 哈希
    lf_hashes = {}
    for name in ("calendar", "generator", "matcher", "stats", "gates",
                 "runner", "run_fixed"):
        raw = (Path("scripts") / "research" / "t234" / f"{name}.py").read_bytes()
        lf_hashes[f"{name}.py"] = hashlib.sha256(
            raw.replace(b"\r\n", b"\n")).hexdigest()
    lf_protocol = dict(protocol)
    lf_protocol["code_hashes"] = lf_hashes
    lf_protocol["software_versions"] = dict(protocol["software_versions"])
    assert lf_protocol == protocol  # 检出行尾配置不影响续算协议
    plan = runner.resume_plan(tmp_path, "S-3", stage=1,
                              expected_reps=list(range(4)), protocol=lf_protocol)
    assert plan["missing"] == []  # 跨检出续算放行


def test_shard_keys_do_not_contain_shard_number_or_worker(tmp_path):
    _, paths = _write_two_shards(tmp_path)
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


def test_manifest_requires_identity_params(patch_repo_root):
    """第6项（审核①四轮·固定运行指令 4）：manifest 的完整提交、run ID 与
    签件 v2 SHA-256 三项须显式提供，缺失即拒绝（不由 build_manifest 自动
    生成）。"""
    with tempfile.TemporaryDirectory() as td:
        with pytest.raises(ValueError):
            runner.build_manifest(Path(td))
        with pytest.raises(ValueError):
            runner.build_manifest(Path(td), commit=runner.run_identity())
        with pytest.raises(ValueError):
            runner.build_manifest(Path(td), commit=runner.run_identity(),
                                  run_id="x")
        man = runner.build_manifest(Path(td), commit=runner.run_identity(),
                                    run_id="x",
                                    signature_sha256="s" * 64)
        assert man["commit"] == runner.run_identity()
        assert man["run_id"] == "x"


def test_run_identity_clean_tree(clean_checkout, patch_repo_root):
    """第6项 + CI 修正：run_identity 返回 HEAD 完整提交号并核工作树干净；
    反例在临时检出里做（未跟踪文件 / 改已跟踪文件 → 拒绝；还原 → 放行），
    绝不碰真实工作树，也不削弱 run_identity 语义。"""
    import subprocess

    def rev_parse():
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                              check=True, cwd=str(clean_checkout)
                              ).stdout.decode().strip()

    h = runner.run_identity()
    assert len(h) == 40 and all(c in "0123456789abcdef" for c in h)
    assert h == rev_parse()
    # 反例 1：未跟踪文件（CI 的 pytest-output.txt 场景）
    (Path(clean_checkout) / "pytest-output.txt").write_text("ci tee",
                                                            encoding="utf-8")
    try:
        with pytest.raises(RuntimeError):
            runner.run_identity()
    finally:
        (Path(clean_checkout) / "pytest-output.txt").unlink()
    assert runner.run_identity() == rev_parse()
    # 反例 2：改已跟踪文件
    tracked = (Path(clean_checkout) / "scripts" / "research" / "t234"
               / "calendar.py")
    orig = tracked.read_bytes()
    tracked.write_bytes(orig + b"\n# dirty\n")
    try:
        with pytest.raises(RuntimeError):
            runner.run_identity()
    finally:
        tracked.write_bytes(orig)
    assert runner.run_identity() == rev_parse()


def test_manifest_roundtrip(patch_repo_root):
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        man = runner.build_manifest(out, commit=runner.run_identity(),
                                    run_id="test", signature_sha256="s" * 64)
        path = runner.write_manifest(out, man)
        read = runner.read_manifest(path)
        assert read == man


# ============ 审核①绑定二轮（A 写片与清单 / B §5.4 停止路径 /
# C 正端入口 / D A-2 占用断言）——新用例在父提交上应红 ============


def test_write_shard_rejects_normalization_collision(tmp_path):
    """A1：write_shard 入口 int 归一的碰撞须在赋值前拒绝——整数 0 与字符串
    "0" 同时出现（501 条变 500 键）不得静默合并。"""
    out = runner.run_scenario_rep("S-3", 0)
    with pytest.raises(ValueError):
        runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=2,
                           records={0: out, "0": out})


def test_write_shard_normalizes_resource_keys_before_selfhash(tmp_path):
    """A3：资源键在算自哈希前统一成字符串——整数键 {2, 10} 的分片写盘、
    读回、再核自哈希不触发 ShardHashError（内存排序 2,10 与字符串排序
    "10","2" 不一致的原缺陷）。"""
    out = runner.run_scenario_rep("S-3", 0)
    res = {"status": "ok", "wall_seconds": 0.1}
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=3,
                           records={2: out, 10: out},
                           resources={2: res, 10: res})
    payload = runner.load_shard(p)  # 原缺陷：读回即 ShardHashError
    assert set(payload["meta"]["resources"]) == {"2", "10"}


def test_write_shard_is_exclusive_creation(tmp_path):
    """A4：写片只追加——独占创建（O_CREAT|O_EXCL 语义），同名已存在即拒。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out})
    with pytest.raises(FileExistsError):
        runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out})


def test_fill_missing_rejects_duplicate_missing():
    """A1：fill_missing 输入先判重——[7, 7] 拒绝（不静默去重跑一次）。"""
    with pytest.raises(ValueError):
        runner.fill_missing(Path(tempfile.gettempdir()), "S-3", stage=1,
                            missing=[7, 7])


def test_fill_missing_unknown_condition_is_sealed_stop():
    """B（缺条件）：未知条件的查表失败不得落入普通失败——封存类停止。"""
    with pytest.raises(runner.SealedStop) as ei:
        runner.fill_missing(Path(tempfile.gettempdir()), "NOPE-1", stage=1,
                            missing=[0])
    assert ei.value.reason == "unknown_condition"


def test_fill_missing_out_of_range_is_sealed_stop():
    """B（输入越界）：fill_missing 开跑前核阶段范围——S-3 首段的 500 越界。"""
    with pytest.raises(runner.SealedStop) as ei:
        runner.fill_missing(Path(tempfile.gettempdir()), "S-3", stage=1,
                            missing=[500, 0])
    assert ei.value.reason == "rep_out_of_range"


def test_fill_missing_stage2_requires_appendable():
    """B（固定样本）：S-3、S-4 无追加路径——stage2 的键全部越界（阶段范围
    为空），封存为 SealedStop（F9 后 detail 写明"没有第二段"，不再裸
    ValueError 崩溃）。"""
    with pytest.raises(runner.SealedStop) as ei:
        runner.fill_missing(Path(tempfile.gettempdir()), "S-3", stage=2,
                            missing=[500])
    assert ei.value.reason == "rep_out_of_range"


def test_fill_missing_stage2_requires_complete_stage1(tmp_path):
    """B（两段升级）：stage2 须首段完整——阶段一缺 rep 时拒绝（键取
    stage2 合法范围 500–999 内）。"""
    with pytest.raises(ValueError):
        runner.fill_missing(tmp_path, "S-6", stage=2, missing=[500])


def test_stage_inventory_checks_shard_identity(tmp_path):
    """A2：参与并集的分片先核片内条件、阶段——meta 与清单请求不一致即拒。"""
    out = runner.run_scenario_rep("S-3", 0)
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out})
    payload = json.loads(p.read_text(encoding="utf-8"))
    payload["meta"]["scenario"] = "S-4"
    payload.pop("sha256", None)  # 先弹旧自哈希再重算（load 才能过、到达目标断言）
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        runner.shard_inventory(tmp_path)
    with pytest.raises(ValueError):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_checks_protocol(tmp_path):
    """A2：参与并集的分片核协议（与当前一致，否则另立运行身份）。"""
    out = runner.run_scenario_rep("S-3", 0)
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out})
    payload = json.loads(p.read_text(encoding="utf-8"))
    payload["meta"]["protocol"]["version"] = "t234-a4-synth-99"
    payload.pop("sha256", None)  # 先弹旧自哈希再重算（load 才能过、到达目标断言）
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(runner.ProtocolMismatchError):
        runner.shard_inventory(tmp_path)


def test_stage_inventory_rejects_duplicate_completion_keys(tmp_path):
    """A2：跨片的重复完成键拒绝（不得静默并入并集）。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out})
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=1, rep_hi=2,
                       records={0: out})
    with pytest.raises(runner.MergeError):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_rejects_out_of_range_attempt_keys(tmp_path):
    """A2：全部尝试键（含 failed_reps）都核越界——另一片封存
    failed_reps=[500]（超出 S-6 首段 0–199）不得得到 missing=[]。"""
    out = runner.run_scenario_rep("S-6", 0)
    runner.write_shard(tmp_path, "S-6", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out})
    runner.write_shard(tmp_path, "S-6", stage=1, rep_lo=200, rep_hi=201,
                       records={}, failed_reps=[500])
    with pytest.raises(ValueError):
        runner.stage_inventory(tmp_path, "S-6", 1)


def test_deterministic_valueerror_seals_stop(tmp_path, monkeypatch):
    """B（非有限/核算异常）：Holm 宿主对非有限 p 抛的 ValueError、匹配器
    容斥失衡的 ValueError 等确定性错误——封存原因后终止，不记成普通
    failed 继续；下一个 rep 不执行；停止原因可从封存物恢复；续算不能
    越过封存的终止原因。"""
    real = runner.run_scenario_rep

    def flaky(sid, rep):
        if rep == 2:
            raise ValueError("非有限月和（模拟）")
        return real(sid, rep)

    monkeypatch.setattr(runner, "run_scenario_rep", flaky)
    with pytest.raises(runner.SealedStop) as ei:
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[1, 2, 3])
    assert ei.value.reason == "deterministic_error"
    assert ei.value.rep == 2
    shards = runner.list_shards(tmp_path, "S-3", 1)
    assert shards
    shard = runner.load_shard(shards[0])
    assert sorted(int(k) for k in shard["records"]) == [1]  # rep 3 未执行
    assert shard["meta"]["failed_reps"] == []  # 不记成普通 failed
    stops = shard["meta"].get("stop_records") or []
    assert stops and stops[0]["rep"] == 2
    assert stops[0]["reason"] == "deterministic_error"
    with pytest.raises(RuntimeError):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(500)))


def test_resume_plan_recomputes_rep_fingerprints(tmp_path):
    """B（哈希不符）：续算前逐 rep 重算已完成 rep 的 rep_fingerprints——
    篡改指纹（并重封自哈希）后 resume_plan 抛 ShardHashError。"""
    _write_two_shards(tmp_path)
    shards = runner.list_shards(tmp_path, "S-3", stage=1)
    payload = json.loads(shards[0].read_text(encoding="utf-8"))
    payload["meta"]["rep_fingerprints"]["0"] = "f" * 64  # 篡改指纹
    payload.pop("sha256", None)  # 先弹旧自哈希再重算（目标断言在 load 之后）
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()      # 重封自哈希
    shards[0].write_text(json.dumps(payload, ensure_ascii=False),
                         encoding="utf-8")
    with pytest.raises(runner.ShardHashError):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)))


def test_canonical_bytes_reject_non_finite():
    """B（非有限）：JSON 不得写出 NaN——canonical 字节遇到非有限值即抛。"""
    with pytest.raises(ValueError):
        runner._canonical_bytes({"x": float("nan")})


def test_positive_reps_validates_registry_and_family():
    """C（正端入口）：转换前按条件注册表核原始记录数与唯一 ID 全集；
    H>1 须有完整族结果（rejected_ids 缺失 → 拒绝，不静默计作未拒绝）。"""
    out = runner.run_scenario_rep("P5", 0)  # H=4
    short = dict(out)
    short["records"] = out["records"][:1]  # 记录数 1 != H=4
    with pytest.raises(ValueError):
        runner.positive_reps_from_run(short)
    dup = dict(out)
    dup["records"] = [out["records"][0],
                      dict(out["records"][1], hypothesis_id=2),
                      dict(out["records"][2], hypothesis_id=2)]
    with pytest.raises(ValueError):
        runner.positive_reps_from_run(dup)
    nofam = dict(out)
    nofam["family"] = {"adjusted": {}}  # 缺 rejected_ids
    with pytest.raises(ValueError):
        runner.positive_reps_from_run(nofam)


# ---------------------------------------------------------------------------
# 注：manifest 身份参数与 blob 口径的断言见上方 test_manifest_roundtrip 与
# test_manifest_requires_identity_params（第6项/修7 的仓内钉住版）。
# ---------------------------------------------------------------------------


def test_shard_saves_independent_audit_quantities(tmp_path):
    """第8项（审核①二轮·固定运行指令）：分片保存独立结果审所需的还原量——
    留存交易日序号、全表三种跨月归属、距离分组的 X 与有效对数；每 rep
    指纹、失败索引与哈希对象说明入 meta。"""
    out = runner.run_scenario_rep("C2-200", 0)
    rec = out["records"][0]
    for field in ("retained_trigger_days", "attribution_sensitivity",
                  "distance_groups"):
        assert field in rec, field
    dg = rec["distance_groups"]
    assert sum(v["n_pairs"] for v in dg.values()) == rec["pairs_retained"]
    assert sum(v["x_sum"] for v in dg.values()) == sum(rec["month_sums"].values())
    assert set(dg) <= {"2", "3", "4", "5"}
    p = runner.write_shard(tmp_path, "C2-200", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out},
                           resources={0: {"status": "ok", "wall_seconds": 0.1,
                                          "peak_tracemalloc_bytes": 1024,
                                          "output_bytes": 64}})
    payload = runner.load_shard(p)
    meta = payload["meta"]
    assert meta["failed_reps"] == []
    fp = hashlib.sha256(runner._canonical_bytes(payload["records"]["0"])).hexdigest()
    assert meta["rep_fingerprints"]["0"] == fp
    assert "canonical JSON" in meta["sha256_object"]
    inv = runner.shard_inventory(tmp_path)[p.name]
    assert inv["sha256"] == payload["sha256"]
    assert "canonical JSON" in inv["hash_object"]
    # A-2 与负族记录同样带审计字段
    for sid in ("A2-1000", "H-200-d0", "N0-200"):
        rec2 = runner.run_scenario_rep(sid, 0)["records"][0]
        assert "retained_trigger_days" in rec2 and "distance_groups" in rec2


def test_write_shard_normalizes_int_keys_and_rejects_bad(tmp_path):
    """第1项（审核①四轮）：write_shard 入口 int 归一——字符串整数键
    ("0","1") 与整数键产生同一分片字节；不可转的键（"abc"）拒绝。"""
    out = runner.run_scenario_rep("S-3", 0)
    p_int = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                               records={0: out})
    import tempfile as _tf
    with _tf.TemporaryDirectory() as td:
        p_str = runner.write_shard(Path(td), "S-3", stage=1, rep_lo=0, rep_hi=1,
                                   records={"0": out})
        # 字符串整数键与整数键 → 同一 canonical 字节 → 同一自哈希
        assert runner.load_shard(p_str)["sha256"] == runner.load_shard(p_int)["sha256"]
    with pytest.raises(ValueError):
        runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={"abc": out})


def test_shard_resources_and_failure_convention(tmp_path, patch_repo_root):
    """审核①三轮：每片资源记录（墙钟/峰值内存/输出字节/状态）入分片与
    清单；失败约定写明并在清单可验证——failed = expected − completed。"""
    out, res = runner.run_rep_with_resources("S-3", 0)
    assert out is not None and res["status"] == "ok"
    assert res["wall_seconds"] >= 0
    assert res["peak_tracemalloc_bytes"] > 0 and res["output_bytes"] > 0
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out}, resources={0: res})
    payload = runner.load_shard(p)
    assert payload["meta"]["resources"]["0"]["status"] == "ok"
    assert payload["meta"]["failed_reps"] == []
    assert "永不写入" in payload["meta"]["failure_convention"]
    inv = runner.shard_inventory(tmp_path)[p.name]
    assert inv["keys"] == [0] and inv["failed_reps_sealed"] == []
    assert inv["resources"]["0"]["status"] == "ok"
    assert "永不写入" in inv["failure_convention"]
    # 阶段还缺哪些键：missing = 阶段预期键 − 所有分片完成键并集（第3项——
    # 单片成功不再被计成阶段失败 499）
    stage = runner.stage_inventory(tmp_path, "S-3", 1)
    assert stage["missing"] == list(range(1, 500))
    assert stage["n_missing"] == 499 and stage["failed_attempts"] == []
    # manifest 写明失败约定
    assert "永不写入" in runner.build_manifest(
        commit=runner.run_identity(), run_id="test",
        signature_sha256="s" * 64)["failure_convention"]


def test_fill_missing_seals_failures(tmp_path, monkeypatch):
    """审核①三轮：失败的 rep 永不写入 records——fill_missing 封存
    failed_reps 与失败资源，清单给出 failed = expected − completed。"""
    real = runner.run_scenario_rep

    def flaky(sid, rep):
        if rep == 2:
            raise RuntimeError("boom")
        return real(sid, rep)

    monkeypatch.setattr(runner, "run_scenario_rep", flaky)
    records = runner.fill_missing(tmp_path, "S-3", stage=1, missing=[1, 2, 3])
    assert sorted(records) == [1, 3]  # rep 2 失败、不写入 records
    payload = runner.load_shard(runner.list_shards(tmp_path, "S-3", 1)[0])
    assert payload["meta"]["failed_reps"] == [2]
    assert payload["meta"]["resources"]["2"]["status"] == "failed"
    assert payload["meta"]["resources"]["1"]["status"] == "ok"
    stage = runner.stage_inventory(tmp_path, "S-3", 1)
    assert 2 in stage["missing"] and 0 in stage["missing"]  # expected − completed
    assert stage["failed_attempts"] == [2]
    shard_inv = runner.shard_inventory(tmp_path)
    failed_shards = [v for v in shard_inv.values()
                     if v["failed_reps_sealed"] == [2]]
    assert len(failed_shards) == 1  # 该次尝试的失败索引封存在它自己的片里


def test_fill_appends_without_overwriting_original(tmp_path, monkeypatch):
    """第4项(a)（审核①四轮）：补算按原键**追加**为新补片——原片字节与其
    指纹不变；合并结果包含原 47 条 + 补跑 2 条；首次失败资源仍在原片。"""
    real = runner.run_scenario_rep
    state = {"round": 0}

    def flaky(sid, rep):
        if state["round"] == 0 and rep in (0, 49):
            raise RuntimeError("boom-first")
        return real(sid, rep)

    monkeypatch.setattr(runner, "run_scenario_rep", flaky)
    runner.fill_missing(tmp_path, "S-3", stage=1, missing=list(range(50)))
    shards = runner.list_shards(tmp_path, "S-3", 1)
    original = shards[0]
    assert "fill-" not in original.name
    original_bytes = original.read_bytes()
    orig = runner.load_shard(original)
    assert sorted(orig["meta"]["failed_reps"]) == [0, 49]
    assert len(orig["records"]) == 48
    assert orig["meta"]["resources"]["0"]["status"] == "failed"  # 首次失败资源

    # 补跑两个键（第二次尝试成功）
    state["round"] = 1
    runner.fill_missing(tmp_path, "S-3", stage=1, missing=[0, 49])
    shards2 = runner.list_shards(tmp_path, "S-3", 1)
    assert shards2[0].read_bytes() == original_bytes  # 原片字节不变
    fills = [p for p in shards2 if "fill-" in p.name]
    assert len(fills) == 1
    merged = runner.merge_shards(shards2, expected_reps=list(range(50)))
    assert sorted(merged) == list(range(50))  # 原 48 + 补 2，无重无漏


def test_invalid_stop_seals_and_aborts_fill(tmp_path, monkeypatch):
    """第4项(b)（审核①四轮）：INVALID（§5.4 封存类停止）不被通用 except
    吞掉——run_rep_with_resources 上抛、fill_missing 封存已完成与资源后
    立即停止（failed_reps 不含 INVALID rep）。"""
    real = runner.run_scenario_rep

    def flaky(sid, rep):
        if rep == 2:
            raise runner.InvalidStop(rep=2, detail="INVALID：跨档对数 1 > 0")
        return real(sid, rep)

    monkeypatch.setattr(runner, "run_scenario_rep", flaky)
    with pytest.raises(runner.InvalidStop):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[1, 2, 3])
    shards = runner.list_shards(tmp_path, "S-3", 1)
    assert shards  # 已完成的 rep 1 已封存（rep 2 触发 INVALID → rep 3 不再尝试）
    shard = runner.load_shard(shards[0])
    assert sorted(int(k) for k in shard["records"]) == [1]
    assert shard["meta"]["failed_reps"] == []  # INVALID 不是失败 rep
    assert shard["meta"]["resources"]["1"]["status"] == "ok"


def test_manifest_f5_fields(tmp_path, patch_repo_root):
    """F5（评审）：manifest 补齐 §5.3 的每条件重复数与阶段、各分片与已完成
    rep 的哈希、§2.4 全部冻结常量。"""
    _write_two_shards(tmp_path)
    man = runner.build_manifest(tmp_path, commit=runner.run_identity(),
                                run_id="test", signature_sha256="s" * 64)
    # 每条件的重复数与阶段：73 个条件逐个入账
    assert len(man["conditions"]) == 73
    c28 = man["conditions"]["P28"]
    assert c28["role"] == "must" and c28["n_stage1"] == 200 and c28["n_max"] == 200
    assert c28["planned_n"] == 339 and len(c28["stage1_reps"]) == 200
    assert c28["stage2_reps"] == []
    n0 = man["conditions"]["N0-200"]
    assert n0["n_stage1"] == 500 and n0["n_max"] == 1000
    assert len(n0["stage1_reps"]) == 500 and len(n0["stage2_reps"]) == 500
    assert man["conditions"]["S-3"]["stage2_reps"] == []  # S-3 无追加路径
    assert man["conditions"]["S-6"]["stage2_reps"] == list(range(500, 1000))
    # 各分片与已完成 rep 的哈希
    shard_names = {p.name for p in runner.list_shards(tmp_path, "S-3", 1)}
    assert set(man["shards"]) == shard_names
    for p in runner.list_shards(tmp_path, "S-3", 1):
        inv = man["shards"][p.name]
        payload = runner.load_shard(p)
        assert inv["sha256"] == payload["sha256"]
        assert inv["keys"] == sorted(int(r) for r in payload["records"])
        assert inv["scenario"] == "S-3" and inv["stage"] == 1
    # 无分片的目录 → 空清单
    with tempfile.TemporaryDirectory() as td:
        man0 = runner.build_manifest(Path(td), commit=runner.run_identity(),
                                     run_id="test", signature_sha256="s" * 64)
        assert man0["shards"] == {}
    # §2.4 冻结常量
    fc = man["frozen_constants"]
    assert fc["calendar_start"] == "2017-01-02" and fc["slots_per_day"] == 24
    assert fc["k_hold"] == 24 and fc["atr_switch_prob"] == 0.05
    assert fc["chain_persistent_l_s5"]["p_10"] == 0.2
    assert abs(fc["chain_persistent_l_s5"]["r0.25"]["p_01"] - 1 / 15) < 1e-15
    assert fc["a2_day_rate"] == 0.4375
    assert fc["decision_hours_a1"] == [13] and fc["decision_hours_a2"] == [13, 17]
    assert fc["perm_vectors"] == 10000 and fc["exhaustive_max_m_nz"] == 13
    assert fc["m_min"] == {"h1": 5, "h4": 7, "h12": 8}
    assert fc["de_max_lag"] == 300 and fc["de_tail_bound_b10"] == 20 * 0.9 ** 301
    assert fc["control_distance_lo"] == 2 and fc["control_distance_hi"] == 5
    assert fc["alpha"] == 0.05 and fc["pos_n"] == 200
    assert fc["overdetect_warn_k"] == 56 and fc["availability_limit"] == 0.20
    assert fc["fixed_geometry_rep"] == -1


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


# ===========================================================================
# codex 审核①第三次绑定（对 24a8635）——三链 + 逐行判别用例（父提交应红）
# ===========================================================================


def _fake_env(sid, rep, *, rejected=False, m_nz=6, struct=False):
    """真实 runner 外层包形态的缩小版（嵌套结构：records 在内层）。"""
    return {"scenario": sid, "rep": int(rep),
            "records": [{"rejected": bool(rejected), "m_nz": int(m_nz),
                         "capacity_insufficient": False,
                         "not_testable_struct": bool(struct),
                         "hypothesis_id": 1, "scenario": sid,
                         "rep": int(rep)}],
            "family": None, "pair_table_sha": "0" * 64}


def _h4_env(sid, rep, *, can_start=True):
    inner = [{"rejected": False, "m_nz": 8, "capacity_insufficient": False,
              "not_testable_struct": False, "hypothesis_id": i + 1}
             for i in range(4)]
    # 绑定四轮：族 Holm 须可观察（adjusted 覆盖 H、rejected_ids 与调整值
    # 一致）——接口按注册表核，不再接受空 adjusted 的 can_start
    if can_start:
        fam = {"can_start": True,
               "adjusted": {**{f"h{i}": 0.9 for i in range(1, 5)},
                            "h1": 0.001},
               "rejected_ids": ["h1"]}
    else:
        fam = {"can_start": False,
               "adjusted": {f"h{i}": 0.9 for i in range(1, 5)},
               "rejected_ids": []}
    return {"scenario": sid, "rep": int(rep), "records": inner,
            "family": fam, "pair_table_sha": "0" * 64}


def _rewrite_meta(path, mutate):
    """改分片 meta 并重封自哈希（load_shard 能过、到达目标断言）。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    mutate(payload)
    payload.pop("sha256", None)
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    Path(path).write_text(json.dumps(payload, ensure_ascii=False),
                          encoding="utf-8")
    return path


_OK_RES = {"status": "ok", "wall_seconds": 0.1,
           "peak_tracemalloc_bytes": 1024, "output_bytes": 64}


# ---------------------------------------------------------------- 链 1：受控接口


def test_gate_inputs_convert_nested_envelopes():
    """链1（受控接口）：merge_shards 的每 rep 外层包（嵌套）→ 门输入的
    每 rep 一条扁平 dict；H=1 取唯一内层记录，H>1 的 rejected 取族级
    can_start。扁平 dict 直接传入须拒绝（防绕过接口），H>1 缺族结果须拒绝。"""
    flat = runner.gate_inputs_from_records([_fake_env("N0-200", 0)])
    assert flat == [{"rejected": False, "m_nz": 6,
                     "capacity_insufficient": False,
                     "not_testable_struct": False}]
    flat2 = runner.gate_inputs_from_records([_h4_env("H-200-b10", 3)])
    assert flat2[0]["rejected"] is True          # 族级：can_start
    assert flat2[0]["not_testable_struct"] is False
    flat3 = runner.gate_inputs_from_records(
        [_h4_env("H-200-b10", 4, can_start=False)])
    assert flat3[0]["rejected"] is False
    # 扁平输入（绕过接口）拒绝——正是裁决点名的错误接线形态
    with pytest.raises(ValueError):
        runner.gate_inputs_from_records(
            [{"rejected": False, "m_nz": 6, "not_testable_struct": False}])
    # H>1 缺完整族结果拒绝
    bad = _h4_env("H-200-b10", 5)
    bad["family"] = None
    with pytest.raises(ValueError):
        runner.gate_inputs_from_records([bad])


def test_stage1_decisions_via_controlled_interface():
    """链1（首段三判定共用一接口）：20 拒/500 可检 → extend（裁决例：
    点估计 4%、单侧 CP95 上界 5.759556%）；0/500 → pass；30/500 →
    fail_point——各自正确停在首段，不再是 n_testable=0 的 NA_struct。"""
    from t234 import gates as t234gates
    envs = [_fake_env("S-6", k, rejected=(k < 20)) for k in range(500)]
    rep = t234gates.false_positive_report(
        runner.gate_inputs_from_records(envs, keys=list(range(500))),
        m_min=5, rep_keys=list(range(500)))
    assert rep["stage1_decision"] == "extend"
    assert rep["n_testable"] == 500
    assert abs(rep["rate_all"]["hi"] * 100 - 5.759556) < 0.001
    envs0 = [_fake_env("S-6", k) for k in range(500)]
    rep0 = t234gates.false_positive_report(
        runner.gate_inputs_from_records(envs0, keys=list(range(500))),
        m_min=5, rep_keys=list(range(500)))
    assert rep0["stage1_decision"] == "pass" and rep0["verdict"] == "PASS"
    envs30 = [_fake_env("S-6", k, rejected=(k < 30)) for k in range(500)]
    rep30 = t234gates.false_positive_report(
        runner.gate_inputs_from_records(envs30, keys=list(range(500))),
        m_min=5, rep_keys=list(range(500)))
    assert rep30["stage1_decision"] == "fail_point"
    assert rep30["verdict"] == "FAIL_point"


def test_fill_missing_stage2_upgrade_via_controlled_interface(tmp_path):
    """链1（升级走通）：应追加的负端首段（20 拒/500，CP95 上界 5.76% >
    5%）经受控接口判 extend 后放行第二段——缺陷接线把嵌套包读成全结构
    不可检（n_testable=0、stage1_decision="na"）而拒绝追加。"""
    from t234 import gates as t234gates
    envs = [_fake_env("S-6", k, rejected=(k < 20)) for k in range(500)]
    runner.write_shard(tmp_path, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records={k: envs[k] for k in range(500)},
                       resources={k: dict(_OK_RES) for k in range(500)})
    records = runner.fill_missing(tmp_path, "S-6", stage=2,
                                  missing=[500, 501])
    assert sorted(records) == [500, 501]  # 不再被 NA_struct 拒绝
    si2 = runner.stage_inventory(tmp_path, "S-6", 2)
    assert si2["completed_keys"] == [500, 501]
    # 终局用同一接口：首段 500 + 追加 2 → 追加段未跑完 → INCOMPLETE
    st1 = runner.merge_shards(runner.list_shards(tmp_path, "S-6", 1),
                              expected_reps=list(range(500)))
    st2 = runner.merge_shards(runner.list_shards(tmp_path, "S-6", 2),
                              expected_reps=[500, 501])
    keys = sorted(st1) + sorted(st2)
    flat = runner.gate_inputs_from_records(
        [st1[k] for k in sorted(st1)] + [st2[k] for k in sorted(st2)],
        keys=keys)
    rep = t234gates.false_positive_report(flat, m_min=5, rep_keys=keys)
    assert rep["verdict"] == "INCOMPLETE"
    # 502 键既非完整首段也非完整追加段——第一道检查点先拦截（完整性优先）
    assert rep["completion_reason"] == "rep_keys_not_a_full_stage"


# ---------------------------------------------------------------- 链 2：manifest 往返


def _native_manifest(tmp_path, commit="c0ffee00"):
    man = runner.build_manifest(tmp_path, commit=commit, run_id="run-1",
                                signature_sha256="s" * 64)
    return runner.write_manifest(tmp_path, man)


def test_resume_plan_roundtrips_native_manifest(tmp_path, monkeypatch):
    """链2：build_manifest 原样落盘读回值直接可续——同身份放行，
    completed/missing 正确（缺陷：原生 manifest 缺顶层 protocol 键即拒）。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path)
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    plan = runner.resume_plan(tmp_path, "S-3", stage=1,
                              expected_reps=list(range(6)),
                              manifest=runner.read_manifest(mp))
    assert plan["completed"] == [0, 1, 2, 3]
    assert plan["missing"] == [4, 5]


def test_resume_plan_detects_missing_registered_shard(tmp_path, monkeypatch):
    """链2 判别一：原 manifest 已登记的分片丢失须被识别（不得变成"待补项"
    静默续算）。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path)
    runner.list_shards(tmp_path, "S-3", 1)[1].unlink()
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(runner.ProtocolMismatchError, match="已登记|丢失"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=runner.read_manifest(mp))


def test_resume_plan_detects_digest_drift_vs_manifest(tmp_path, monkeypatch):
    """链2 判别二：已登记片的记录被改、指纹重封、自哈希重算（load 可过）
    后，与原 manifest 登记的摘要不一致须被识别。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path)
    target = runner.list_shards(tmp_path, "S-3", 1)[0]

    def mutate(payload):
        rec = dict(payload["records"]["0"], pair_table_sha="f" * 64)
        payload["records"]["0"] = rec
        payload["meta"]["rep_fingerprints"]["0"] = hashlib.sha256(
            runner._canonical_bytes(rec)).hexdigest()

    _rewrite_meta(target, mutate)  # 片内自洽，但与原 manifest 摘要不同
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(runner.ProtocolMismatchError, match="摘要"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=runner.read_manifest(mp))


def test_resume_plan_detects_missing_fingerprint_entry(tmp_path, monkeypatch):
    """链2 判别三：删除一个指纹（if rep_str in fps 跳过的原缺陷）须被识别
    为指纹缺项，不得静默放行。"""
    _write_two_shards(tmp_path)
    target = runner.list_shards(tmp_path, "S-3", 1)[0]

    def mutate(payload):
        payload["meta"]["rep_fingerprints"].pop("1")

    _rewrite_meta(target, mutate)
    mp = _native_manifest(tmp_path)  # 先改再登记（判别点在指纹缺项本身）
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(runner.ShardHashError, match="指纹缺项"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=runner.read_manifest(mp))


def test_resume_plan_blocks_stop_credentials_beyond_selected_paths(
        tmp_path, monkeypatch):
    """链2 判别四：停止凭据的核查不限于本次选中的片——显式 shard_paths 只
    给好片、目录里有封存停止的片时仍须阻断（另立运行身份）。"""
    recs = {rep: runner.run_scenario_rep("S-3", rep) for rep in range(4)}
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=2,
                       records={0: recs[0], 1: recs[1]},
                       resources={0: dict(_OK_RES), 1: dict(_OK_RES)})
    target = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=2, rep_hi=4,
                                records={2: recs[2], 3: recs[3]},
                                resources={2: dict(_OK_RES), 3: dict(_OK_RES)})

    def mutate(payload):
        payload["meta"]["stop_records"] = [
            {"rep": 4, "reason": "deterministic_error", "detail": "x"}]
        payload["meta"]["resources"]["4"] = _four_field_stop()

    _rewrite_meta(target, mutate)
    mp = _native_manifest(tmp_path)
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(RuntimeError, match="封存|停止凭据"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           shard_paths=[runner.list_shards(tmp_path, "S-3", 1)[0]],
                           manifest=runner.read_manifest(mp))


def test_resume_plan_rejects_run_identity_mismatch(tmp_path, monkeypatch):
    """链2（运行身份）：manifest 的 commit 与当前运行身份不一致即拒绝。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path, commit="c0ffee00")
    monkeypatch.setattr(runner, "run_identity", lambda: "deadbeef")
    with pytest.raises(runner.ProtocolMismatchError, match="运行身份"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=runner.read_manifest(mp))


def test_resume_plan_rejects_duplicate_completed_keys_across_shards(tmp_path):
    """链2（completed.update 吞重复键）：跨片重复完成键在续算预检即拒
    （MergeError），不得并集后静默丢失。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out}, resources={0: dict(_OK_RES)})
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=2,
                       records={0: out, 1: out},
                       resources={0: dict(_OK_RES), 1: dict(_OK_RES)})
    with pytest.raises(runner.MergeError):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(2)))


def test_resume_plan_reconciles_manifest(tmp_path, monkeypatch):
    """B（受控版本变化）：续算前与**原 manifest 落盘读回值**对账——原生
    build_manifest 产物直接可用（不再手拼 protocol 键）；方案哈希被篡改
    即 ProtocolMismatchError。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path)
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    bad = runner.read_manifest(mp)
    bad["plan_sha256"] = "0" * 64
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)), manifest=bad)
    plan = runner.resume_plan(tmp_path, "S-3", stage=1,
                              expected_reps=list(range(4)),
                              manifest=runner.read_manifest(mp))
    assert plan["missing"] == []


# ---------------------------------------------------------------- 链 3：单停止片


def test_cross_band_stop_writes_exactly_one_stop_shard_with_full_resources(
        tmp_path, monkeypatch):
    """链3：rep 1 成功、rep 2 跨档 → **恰一份**含完整实测资源（墙钟/峰值/
    输出字节）的停止片；此前成功键各一份；rep 3 无尝试——缺陷控制流：内层
    seal 后外层再 seal 出第二片（两片都有键 1、第二片无停止记录）。"""
    from t234 import matcher as t234match
    real_match = t234match.match_a1
    calls = {"n": 0}

    def flaky_match(view, cal, hour=13, enforce_band=True):
        calls["n"] += 1
        if calls["n"] == 2:  # 第二个尝试的 rep（即 rep 2）触发跨档
            r = t234match.MatchResult()
            r.cross_band_pairs = 1
            return r
        return real_match(view, cal, hour=hour, enforce_band=enforce_band)

    monkeypatch.setattr(t234match, "match_a1", flaky_match)
    with pytest.raises(runner.InvalidStop):
        runner.fill_missing(tmp_path, "N0-200", stage=1, missing=[1, 2, 3])
    assert calls["n"] == 2  # rep 3 无尝试
    shards = runner.list_shards(tmp_path, "N0-200", 1)
    assert len(shards) == 1  # 恰一份（缺陷：两片）
    payload = runner.load_shard(shards[0])
    assert sorted(int(k) for k in payload["records"]) == [1]
    stops = payload["meta"]["stop_records"]
    assert len(stops) == 1 and stops[0]["rep"] == 2
    assert stops[0]["reason"] == "cross_band_invalid"
    r2 = payload["meta"]["resources"]["2"]
    assert r2["status"] == "sealed_stop"
    assert "wall_seconds" in r2 and "peak_tracemalloc_bytes" in r2 \
        and "output_bytes" in r2  # 停止 rep 的实测资源不再被丢弃
    si = runner.stage_inventory(tmp_path, "N0-200", 1)  # 缺陷下：重复键 MergeError
    assert si["completed_keys"] == [1]


# ---------------------------------------------------------------- 逐行判别


def test_fill_missing_refuses_already_completed_key_on_disk(tmp_path,
                                                            monkeypatch):
    """逐行（跨调用重跑）：同一阶段第二次 fill_missing([7]) 须先查磁盘——
    键 7 已完成即拒绝，不得重算再追加另一片（到阶段核账才发现重复）。"""
    out = runner.run_scenario_rep("S-3", 7)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=7, rep_hi=8,
                       records={7: out}, resources={7: dict(_OK_RES)})

    def boom(sid, rep):
        raise AssertionError("rep 7 已在磁盘完成——不得重跑")

    monkeypatch.setattr(runner, "run_rep_with_resources", boom)
    with pytest.raises(ValueError, match="已在磁盘完成|不得重跑"):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[7])


def test_fill_missing_refuses_already_sealed_stop_key(tmp_path, monkeypatch):
    """逐行（停止凭据）：请求键 7 已有封存停止凭据 → 拒绝并要求另立运行
    身份（续算不能越过封存的终止原因）。"""
    def flaky(sid, rep):
        raise runner.SealedStop("deterministic_error", rep=rep, detail="模拟")

    monkeypatch.setattr(runner, "run_rep_with_resources", flaky)
    with pytest.raises(runner.SealedStop):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[7])
    with pytest.raises(RuntimeError, match="另立运行身份"):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[7])


def test_stage_inventory_reports_stop_keys(tmp_path):
    """逐行（清单漏停止键）：stop_records 与资源里的停止键计入尝试键并
    单列 stopped_keys——首段完成 0–4、另有停止键 9 时 missing 须含 9。
    （片头 [0,10) 覆盖停止键 9——bind4 起片头区间也核失败/停止键。）"""
    outs = {i: runner.run_scenario_rep("S-3", i) for i in range(5)}
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=10,
                           records={i: outs[i] for i in range(5)},
                           resources={i: dict(_OK_RES) for i in range(5)})

    def mutate(payload):
        payload["meta"]["stop_records"] = [
            {"rep": 9, "reason": "deterministic_error", "detail": "x"}]
        payload["meta"]["resources"]["9"] = _four_field_stop()

    _rewrite_meta(p, mutate)
    si = runner.stage_inventory(tmp_path, "S-3", 1)
    assert si["stopped_keys"] == [9]
    assert 9 in si["missing"]


def test_stage_inventory_rejects_out_of_range_stop_keys(tmp_path):
    """逐行（越界停止键）：停止键也属尝试键——首段的停止键 500 越界即拒，
    不得报 missing=[] 假装完整。"""
    outs = {i: runner.run_scenario_rep("S-3", i) for i in range(5)}
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=5,
                           records={i: outs[i] for i in range(5)},
                           resources={i: dict(_OK_RES) for i in range(5)})

    def mutate(payload):
        payload["meta"]["stop_records"] = [
            {"rep": 500, "reason": "deterministic_error", "detail": "x"}]

    _rewrite_meta(p, mutate)
    with pytest.raises(ValueError, match="越界"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_verifies_record_rep_identity(tmp_path):
    """逐行（记录身份）：记录内 rep=0 写在键 2 下须被拒——键、记录内
    rep 与片头三方一致才可入并集。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=3,
                       records={2: out},  # out 内部 rep=0
                       resources={2: dict(_OK_RES)})
    with pytest.raises(ValueError, match="记录|rep"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_verifies_shard_header_range(tmp_path):
    """逐行（片头区间）：键 10 落在片头声明区间 [0,3) 之外须被拒。"""
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=3,
                       records={2: runner.run_scenario_rep("S-3", 2),
                                10: runner.run_scenario_rep("S-3", 10)},
                       resources={2: dict(_OK_RES), 10: dict(_OK_RES)})
    with pytest.raises(ValueError, match="区间|越界|片头"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_write_shard_rejects_resource_key_collision(tmp_path):
    """逐行（资源键碰撞）：{2, "2"} 两条资源在字符串化前查碰撞——不得在
    字典推导中静默覆盖。"""
    out = runner.run_scenario_rep("S-3", 0)
    with pytest.raises(ValueError, match="碰撞"):
        runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out},
                           resources={2: dict(_OK_RES), "2": dict(_OK_RES)})


def test_shard_inventory_enforces_schema_resource_coverage(tmp_path):
    """逐行（读端 schema）：resources_schema=1 的分片即使 resources={}
    也须核齐成功/失败/停止三类尝试的资源记录——有成功记录而无资源记录
    即拒（缺陷：if resources: 跳过）。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out})  # 未给 resources
    with pytest.raises(ValueError, match="资源"):
        runner.shard_inventory(tmp_path)


def test_shard_inventory_rejects_stop_resource_without_stop_record(tmp_path):
    """逐行（读端 schema·停止类）：资源里的 sealed_stop 键没有对应
    stop_records 须被拒（三类尝试互相核齐）。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out},
                       resources={0: dict(_OK_RES),
                                  "9": _four_field_stop()})
    with pytest.raises(ValueError, match="停止|stop"):
        runner.shard_inventory(tmp_path)


def test_positive_reps_rejects_incomplete_family_holm():
    """逐行（完整 Holm 伪造）：H=4 仅给 rejected_ids 即计检出、字符串
    "h10" 的子串误判、调整值不覆盖原 H / 非有限 / 越界 / 与拒绝集不一致
    ——一律拒绝；完整一致的族结果正例照常放行。"""
    out = runner.run_scenario_rep("P5", 0)  # H=4 真实运行
    base = out["family"]
    only_ids = dict(out, family={"rejected_ids": ["h1"]})
    with pytest.raises(ValueError, match="调整值|adjusted"):
        runner.positive_reps_from_run(only_ids)
    str_rid = dict(out, family=dict(base, rejected_ids="h10"))
    with pytest.raises(ValueError, match="rejected_ids"):
        runner.positive_reps_from_run(str_rid)
    short_cov = dict(out, family=dict(base, adjusted={"h1": 0.001}))
    with pytest.raises(ValueError, match="覆盖|H=4"):
        runner.positive_reps_from_run(short_cov)
    out_rng = dict(out, family=dict(
        base, adjusted={f"h{i}": (1.5 if i == 2 else 0.9)
                        for i in range(1, 5)}, rejected_ids=[]))
    with pytest.raises(ValueError, match="\\[0,1\\]|有限"):
        runner.positive_reps_from_run(out_rng)
    nan_fam = dict(out, family=dict(
        base, adjusted={f"h{i}": (float("nan") if i == 3 else 0.9)
                        for i in range(1, 5)}, rejected_ids=[]))
    with pytest.raises(ValueError, match="\\[0,1\\]|有限"):
        runner.positive_reps_from_run(nan_fam)
    incons = dict(out, family=dict(
        base, adjusted={f"h{i}": 0.9 for i in range(1, 5)},
        rejected_ids=["h1"]))
    with pytest.raises(ValueError, match="不一致"):
        runner.positive_reps_from_run(incons)
    good = dict(out, family=dict(
        base, adjusted={**{f"h{i}": 0.9 for i in range(1, 5)},
                         "h1": 0.001}, rejected_ids=["h1"]))
    rows = runner.positive_reps_from_run(good)
    assert rows[0]["h1_rejected"] is True


def test_delivered_conditions_reports_actual_delivery(tmp_path):
    """逐行（全批缺条件）：全批交付核查**实际交付**的条件集合（磁盘真实
    分片），计划清单（73 个）不能冒充交付。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out}, resources={0: dict(_OK_RES)})
    assert runner.delivered_conditions(tmp_path) == {"S-3": [1]}
    rep = runner.check_delivery(tmp_path,
                                expected_conditions=["S-3", "N0-200"])
    assert rep["missing_conditions"] == ["N0-200"]
    assert rep["complete"] is False
    assert runner.check_delivery(
        tmp_path, expected_conditions=["S-3"])["complete"] is True
    full = runner.check_delivery(tmp_path)  # 缺省期望 = 全注册表 73 条
    assert len(full["missing_conditions"]) == 72
    assert full["complete"] is False


def test_base_sealed_stop_not_swallowed_as_failed(monkeypatch):
    """逐行（异常层次）：下层直接抛出的基类 SealedStop 不得落入通用
    except 记成普通 failed 继续。"""
    def flaky(sid, rep):
        raise runner.SealedStop("external_seal", rep=rep, detail="下层直接抛")

    monkeypatch.setattr(runner, "run_scenario_rep", flaky)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("S-3", 1)
    assert ei.value.reason == "external_seal"


def test_holm_source_error_seals_stop(monkeypatch):
    """逐行（异常层次）：Holm 路径读受控 Git blob 失败的专用异常不得落入
    通用 except 记普通 failed——转封存类停止。"""
    import t234.stats as t234stats_mod

    def boom(path_rel):
        raise t234stats_mod.HolmSourceError(
            f"无法取 Git blob（模拟）：{path_rel}")

    monkeypatch.setattr(t234stats_mod, "git_blob_sha256", boom)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("H-200-b10", 0)  # h=4 → 族 Holm → blob
    assert ei.value.reason == "holm_source_unreadable"


def test_run_rep_rejects_non_finite_output_early(monkeypatch):
    """逐行（早拒 NaN）：单 rep 输出序列化用 allow_nan=False——含 NaN 的
    输出在 run_rep 内立即转封存类停止，不得写出或记 ok。"""
    def bad(sid, rep):
        return {"scenario": sid, "rep": rep, "p": float("nan")}

    monkeypatch.setattr(runner, "run_scenario_rep", bad)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("S-3", 0)
    assert ei.value.reason == "deterministic_error"


def test_fill_missing_stage2_empty_range_is_sealed_stop():
    """F9（评审②八轮）：stage-2 范围为空（S-3 无第二段）时，越界键的
    detail 不得在空集上 min()/max() 崩成裸 ValueError——仍封存为
    SealedStop，detail 写明该条件没有第二段。"""
    with pytest.raises(runner.SealedStop) as ei:
        runner.fill_missing(Path(tempfile.gettempdir()), "S-3", stage=2,
                            missing=[500])
    assert ei.value.reason == "rep_out_of_range"
    assert "没有第二段" in ei.value.detail


# ---------------------------------------------------------------- F10 到运行层


def test_run_scenario_rep_wires_occupancy_final_check_a1(monkeypatch):
    """F10（运行层）：run_scenario_rep 经真实 match_a1 → 占用终检以整张
    res.pairs 被调恰一次——删接线则本用例红。"""
    from t234 import matcher as t234match
    calls = []
    real = t234match.assert_occupancy_a1

    def spy(pairs):
        calls.append(pairs)
        return real(pairs)

    monkeypatch.setattr(t234match, "assert_occupancy_a1", spy)
    out = runner.run_scenario_rep("N0-200", 0)
    assert out["records"]
    assert len(calls) == 1 and len(calls[0]) >= 1


def test_run_scenario_rep_wires_occupancy_final_check_a2(monkeypatch):
    """F10（运行层·A-2）：run_scenario_rep 经真实 match_a2 → 槽占用终检
    以整张 res.pairs 被调恰一次。"""
    from t234 import matcher as t234match
    calls = []
    real = t234match.assert_occupancy_a2

    def spy(pairs):
        calls.append(pairs)
        return real(pairs)

    monkeypatch.setattr(t234match, "assert_occupancy_a2", spy)
    out = runner.run_scenario_rep("A2-1000", 0)
    assert out["records"]
    assert len(calls) == 1 and len(calls[0]) >= 1


def test_fill_missing_rejects_non_integer_rep_keys():
    """逐行（int(-0.5)==0）：非整数 rep 键在开跑前拒绝——int 归一会把
    -0.5 截断成合法 rep 0（静默改键）。"""
    with pytest.raises(ValueError, match="非整数"):
        runner.fill_missing(Path(tempfile.gettempdir()), "S-3", stage=1,
                            missing=[-0.5])


# ===========================================================================
# codex 审核①第四次绑定（对 417bb67）+ 评审②九轮 F11——判别用例
# ===========================================================================


def test_gate_inputs_rejects_h4_envelope_truncated_to_one_record():
    """bind4（完整负族接口）：按注册表核原 H——H=4 的包只剩一条内层记录
    不得按 H=1 放行。"""
    env = {"scenario": "H-200-b10", "rep": 0,
           "records": [{"rejected": False, "m_nz": 8,
                        "capacity_insufficient": False,
                        "not_testable_struct": False, "hypothesis_id": 1}],
           "family": {"can_start": False, "adjusted": {}, "rejected_ids": []},
           "pair_table_sha": "0" * 64}
    with pytest.raises(ValueError, match="H=4|注册表"):
        runner.gate_inputs_from_records([env])


def test_gate_inputs_rejects_can_start_only_family():
    """bind4：保留四条但单给 {"can_start": true}（无调整值）——不得计族
    拒绝，须核观察到的完整 Holm 结果。"""
    env = _h4_env("H-200-b10", 0)
    env["family"] = {"can_start": True}
    with pytest.raises(ValueError, match="调整值|Holm"):
        runner.gate_inputs_from_records([env])


def test_gate_inputs_rejects_incomplete_hypothesis_ids():
    """bind4：H=4 的四条内层记录假设 ID 全集须为 {1..4}（缺/重复即拒）。"""
    env = _h4_env("H-200-b10", 0)
    env["records"][3]["hypothesis_id"] = 1  # 全集变 {1,2,3}
    with pytest.raises(ValueError, match="假设 ID|hypothesis"):
        runner.gate_inputs_from_records([env])


def test_gate_inputs_accepts_consistent_h4_family():
    """bind4（正例）：H=4 四条 ID 齐全 + adjusted 覆盖/有限/在 [0,1] +
    rejected_ids 与调整值一致 → 照常转换。"""
    env = _h4_env("H-200-b10", 0)
    env["family"] = {"can_start": True,
                     "adjusted": {**{f"h{i}": 0.9 for i in range(1, 5)},
                                  "h1": 0.001},
                     "rejected_ids": ["h1"]}
    flat = runner.gate_inputs_from_records([env])
    assert flat[0]["rejected"] is True


def test_resume_plan_blocks_unregistered_shard_cross_condition(tmp_path,
                                                               monkeypatch):
    """bind4（运行级续算·未登记新片，单独用例）：续 S-3/stage1 时同目录
    S-6/stage2 的未登记新片须可见并拒绝——磁盘枚举与登记项不得先按
    条件+阶段过滤。"""
    _write_two_shards(tmp_path)
    runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500, rep_hi=501,
                       records={500: runner.run_scenario_rep("S-6", 500)},
                       resources={"500": _four_field_ok()})
    mp = _native_manifest(tmp_path)
    # 重启后又写一张未登记的新片（他条件他阶段）
    runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=501, rep_hi=502,
                       records={501: runner.run_scenario_rep("S-6", 501)},
                       resources={"501": _four_field_ok()})
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(runner.ProtocolMismatchError, match="未登记"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=runner.read_manifest(mp))


def test_resume_plan_detects_registered_completed_keys_drift(tmp_path,
                                                             monkeypatch):
    """bind4（运行级续算·登记完成键漂移，单独用例）：manifest 登记的完成
    键集合与分片实际不符须被识别（摘要/指纹均一致、只有登记漂移）。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path)
    bad = runner.read_manifest(mp)
    name = sorted(bad["shards"])[0]
    bad["shards"][name]["keys"] = [0, 9]  # 只漂移登记项
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(runner.ProtocolMismatchError, match="完成键集合"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=bad)


def test_resume_plan_checks_run_id_and_signature_identity(tmp_path,
                                                          monkeypatch):
    """bind4（运行身份）：manifest 的 run_id 与 signature_v2_sha256 参与
    身份比较——不符即另立运行身份。"""
    _write_two_shards(tmp_path)
    mp = _native_manifest(tmp_path)
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    good = runner.read_manifest(mp)
    with pytest.raises(runner.ProtocolMismatchError, match="run_id"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)), manifest=good,
                           run_id="other-run")
    with pytest.raises(runner.ProtocolMismatchError, match="签件|signature"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)), manifest=good,
                           signature_sha256="f" * 64)
    plan = runner.resume_plan(tmp_path, "S-3", stage=1,
                              expected_reps=list(range(4)), manifest=good,
                              run_id="run-1", signature_sha256="s" * 64)
    assert plan["missing"] == []


def _four_field_ok():
    return {"status": "ok", "wall_seconds": 0.1,
            "peak_tracemalloc_bytes": 1024, "output_bytes": 64}


def _four_field_stop(reason="deterministic_error"):
    return {"status": "sealed_stop", "reason": reason, "wall_seconds": 0.2,
            "peak_tracemalloc_bytes": 2048, "output_bytes": 0}


def test_resume_plan_blocks_stop_in_other_condition_or_stage(tmp_path,
                                                             monkeypatch):
    """bind4（运行级续算）：续 S-3/stage1 时 S-6/stage2 的封存停止片须可见
    ——重启后首个新 rep 之前阻断。"""
    _write_two_shards(tmp_path)
    p2 = runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500, rep_hi=501,
                            records={},
                            resources={"500": _four_field_stop()})

    def mutate(payload):
        payload["meta"]["stop_records"] = [
            {"rep": 500, "reason": "deterministic_error", "detail": "x"}]

    _rewrite_meta(p2, mutate)
    mp = _native_manifest(tmp_path)
    monkeypatch.setattr(runner, "run_identity", lambda: "c0ffee00")
    with pytest.raises(RuntimeError, match="封存|停止"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest=runner.read_manifest(mp))


def test_stage_inventory_rejects_stop_key_outside_shard_header(tmp_path):
    """bind4（阶段清单）：片头 [0,5) 写停止键 9（9 在阶段范围内）须被拒
    ——失败键、停止键也核片头区间。"""
    outs = {i: runner.run_scenario_rep("S-3", i) for i in range(5)}
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=5,
                           records={i: outs[i] for i in range(5)},
                           resources={i: _four_field_ok() for i in range(5)})

    def mutate(payload):
        payload["meta"]["stop_records"] = [
            {"rep": 9, "reason": "deterministic_error", "detail": "x"}]
        payload["meta"]["resources"]["9"] = _four_field_stop()

    _rewrite_meta(p, mutate)
    with pytest.raises(ValueError, match="区间|越界|片头"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_rejects_copied_inner_records(tmp_path):
    """bind4（阶段清单）：rep 0 的内层假设记录复制到多个外层键（键 2/10
    的包内层 rep=0）须被拒——内层记录身份核。"""
    out = runner.run_scenario_rep("S-3", 0)  # 内层 records[0].rep == 0
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=11,
                       records={2: dict(out, rep=2), 10: dict(out, rep=10)},
                       resources={2: _four_field_ok(), 10: _four_field_ok()})
    with pytest.raises(ValueError, match="内层|假设|记录"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_enforces_schema_independently(tmp_path):
    """bind4：stage_inventory 独立使用时也执行 schema 核验（有尝试无资源
    即拒；跨片重复键核仍先于 schema 核）。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out})  # schema=1 却无资源
    with pytest.raises(ValueError, match="资源"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_write_shard_rejects_non_integer_rep_keys(tmp_path):
    """bind4：write_shard 对 -0.5 这类非整数键拒绝（int(-0.5)==0 截断成
    合法 rep 0）。字符串整数键的归一保持不变。"""
    out = runner.run_scenario_rep("S-3", 0)
    with pytest.raises(ValueError, match="非整数|截断"):
        runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={-0.5: out})
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={"0": out})  # 字符串整数键照常归一
    assert runner.load_shard(p)["records"]["0"]["rep"] == 0


def test_fill_missing_precheck_sealed_stop_persists_credential(tmp_path):
    """bind4：越界预检的 SealedStop 也写**持久停止凭据片**（stop_records
    落盘，无成功键）——不止内存异常。"""
    with pytest.raises(runner.SealedStop):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[500])
    shards = runner.list_shards(tmp_path, "S-3", 1)
    assert len(shards) == 1
    payload = runner.load_shard(shards[0])
    assert payload["records"] == {}
    stops = payload["meta"]["stop_records"]
    assert stops and stops[0]["reason"] == "rep_out_of_range"
    assert payload["meta"]["resources"]["500"]["status"] == "sealed_stop"


def test_fill_missing_blocked_by_any_sealed_stop_in_stage(tmp_path,
                                                          monkeypatch):
    """bind4：键 7 已封存停止后，另一次仅请求 [8] 也不得开跑——停止是
    该条件/阶段的运行级终态。"""
    def flaky(sid, rep):
        raise runner.SealedStop("deterministic_error", rep=rep, detail="模拟")

    monkeypatch.setattr(runner, "run_rep_with_resources", flaky)
    with pytest.raises(runner.SealedStop):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[7])

    def boom(sid, rep):
        raise AssertionError("存在封存停止凭据——不得开跑任何新 rep")

    monkeypatch.setattr(runner, "run_rep_with_resources", boom)
    with pytest.raises(RuntimeError, match="另立运行身份"):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[8])


def test_run_rep_attaches_measured_resources_on_all_sealed_paths(
        monkeypatch):
    """bind4：基类 SealedStop（无自带资源）、KeyError、ValueError 三条转
    停止路径都把实测资源（墙钟/峰值/输出字节）挂回异常——读端四字段核的
    上游保障。"""
    def base_stop(sid, rep):
        raise runner.SealedStop("external_seal", rep=rep, detail="x")

    monkeypatch.setattr(runner, "run_scenario_rep", base_stop)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("S-3", 1)
    for f in ("wall_seconds", "peak_tracemalloc_bytes", "output_bytes",
              "status"):
        assert f in ei.value.resources, f

    def missing_key(sid, rep):
        raise KeyError("'NOPE-1'")

    monkeypatch.setattr(runner, "run_scenario_rep", missing_key)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("S-3", 1)
    assert ei.value.reason == "unknown_condition"
    for f in ("wall_seconds", "peak_tracemalloc_bytes", "output_bytes",
              "status"):
        assert f in ei.value.resources, f

    def bad_value(sid, rep):
        raise ValueError("非有限月和（模拟）")

    monkeypatch.setattr(runner, "run_scenario_rep", bad_value)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("S-3", 1)
    assert ei.value.reason == "deterministic_error"
    for f in ("wall_seconds", "peak_tracemalloc_bytes", "output_bytes",
              "status"):
        assert f in ei.value.resources, f


def test_shard_inventory_rejects_incomplete_resource_fields(tmp_path):
    """bind4（读端）：schema=1 的每条资源记录须四项齐全（墙钟/峰值/输出
    字节/status）——缺字段即拒。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out},
                       resources={0: {"status": "ok"}})  # 缺三项实测
    with pytest.raises(ValueError, match="字段|资源"):
        runner.shard_inventory(tmp_path)


def test_fill_missing_stage2_requires_extend_decision(tmp_path):
    """F11（评审②九轮）：S-6 首段 500 键全 pass → 请求 stage2 补片须抛
    ValueError（"未触发追加"）——原实现绿、删 extend 显式核的变异红。"""
    envs = [_fake_env("S-6", k, rejected=False) for k in range(500)]
    runner.write_shard(tmp_path, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records={k: envs[k] for k in range(500)},
                       resources={k: _four_field_ok() for k in range(500)})
    with pytest.raises(ValueError, match="未触发追加"):
        runner.fill_missing(tmp_path, "S-6", stage=2, missing=[500])


def test_fixed_batches_composition_and_order():
    """F12（评审②十轮）：钉死 fixed_batches 的 45/27/1 与角色构成——
    批 1 = 44 负（注册表序）+ P1 末位；批 2 = P28 先行 + P2–P27；
    批 3 = A2-1000 单列（不在批 1）；三批并集为全注册表 73 条且无重复；
    角色分流归属（负端/诊断/正端各归其批）。变异"批次改回字典序切分、
    删 45/27/1 内嵌断言"必红。"""
    import collections

    from t234 import run_fixed
    b = run_fixed.fixed_batches()
    assert sorted(b.keys()) == [1, 2, 3]
    neg = sorted(sid for sid, s in runner.gen.SCENARIOS.items()
                 if s.role == "neg")
    assert len(neg) == 44
    assert b[1] == neg + ["P1"]  # 44 负 + P1 末位、注册表序
    assert b[2] == ["P28"] + [f"P{i}" for i in range(2, 28)]  # P28 先行
    assert b[3] == ["A2-1000"]  # A-2 单列
    assert len(b[1]) == 45 and len(b[2]) == 27 and len(b[3]) == 1
    assert "A2-1000" not in b[1]
    counter = collections.Counter(b[1] + b[2] + b[3])
    assert set(counter) == set(runner.gen.SCENARIOS)  # 并集 = 全注册表
    assert set(counter.values()) == {1}  # 无重复
    for sid, spec in runner.gen.SCENARIOS.items():  # 角色分流归属
        if spec.role == "neg":
            assert sid in b[1] and sid not in b[2] and sid not in b[3]
        elif spec.role == "diagnostic":
            assert sid in b[3] and sid not in b[1] and sid not in b[2]
        elif sid == "P1":  # 功效不足对照行随批 1（裁决：44 负 + P1）
            assert b[1][-1] == "P1" and sid not in b[2] and sid not in b[3]
        else:  # 其余正端（must/report_only）在批 2
            assert sid in b[2] and sid not in b[1] and sid not in b[3]


# ===========================================================================
# codex 审核①第五次绑定（对 32a5aab）——反例先红（运行层 + 驱动）
# ===========================================================================


def test_gate_inputs_rejects_conflicting_can_start_flag():
    """bind5（链1 反例）：H=4、adjusted.h1=1/64、其余 1、rejected_ids=
    ["h1"]、can_start=False——rejected 必须由**已核实的拒绝集**生成
    （=True），与拒绝集冲突的 can_start 标志一律拒绝（原实现取
    can_start 把这条观察拒绝记成未拒绝，30/500 可把 FAIL_point 报成
    PASS）。无 can_start 键时直接用拒绝集。"""
    env = _h4_env("H-200-b10", 0)
    env["family"] = {"can_start": False,
                     "adjusted": {**{f"h{i}": 1.0 for i in range(1, 5)},
                                  "h1": 1 / 64},
                     "rejected_ids": ["h1"]}
    with pytest.raises(ValueError, match="can_start|冲突"):
        runner.gate_inputs_from_records([env])
    env_ok = dict(env)
    env_ok["family"] = {"adjusted": env["family"]["adjusted"],
                        "rejected_ids": ["h1"]}  # 无 can_start 键
    flat = runner.gate_inputs_from_records([env_ok])
    assert flat[0]["rejected"] is True  # 由已核实拒绝集生成


def test_gate_inputs_rejects_can_start_true_with_empty_derived():
    """bind5（链1 反向冲突）：can_start=True 而调整值拒绝集为空——同样
    冲突，拒绝。"""
    env = _h4_env("H-200-b10", 0, can_start=False)
    env["family"] = {"can_start": True,
                     "adjusted": {f"h{i}": 0.9 for i in range(1, 5)},
                     "rejected_ids": []}
    with pytest.raises(ValueError, match="can_start|冲突"):
        runner.gate_inputs_from_records([env])


def test_stage_inventory_rejects_inner_missing_identity(tmp_path):
    """bind5（阶段清单）：内层 scenario/rep **缺失**不得跳过比较——
    缺身份字段的内层记录即拒。"""
    env = runner.run_scenario_rep("S-3", 0)
    broken = dict(env)
    broken["records"] = [dict(env["records"][0])]
    for f in ("scenario", "rep"):
        broken["records"][0].pop(f, None)  # 内层身份缺失
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: broken},
                       resources={0: _four_field_ok()})
    with pytest.raises(ValueError, match="内层|身份"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_rejects_empty_inner_records(tmp_path):
    """bind5：内层 records=[] 不得跳过全集检查——H=1 的包内层为空即拒。"""
    env = runner.run_scenario_rep("S-3", 0)
    broken = dict(env, records=[])
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: broken},
                       resources={0: _four_field_ok()})
    with pytest.raises(ValueError, match="内层|假设|记录数"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_rejects_inner_without_hypothesis_ids(tmp_path):
    """bind5：内层无任何假设 ID 不得跳过全集检查。"""
    env = runner.run_scenario_rep("S-3", 0)
    broken = dict(env)
    broken["records"] = [dict(env["records"][0])]
    broken["records"][0].pop("hypothesis_id", None)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: broken},
                       resources={0: _four_field_ok()})
    with pytest.raises(ValueError, match="假设 ID|hypothesis"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_rejects_duplicate_hypothesis_ids(tmp_path):
    """bind5：重复假设 ID 不得被 set 抹掉——长度与集合双重核。"""
    env = runner.run_scenario_rep("P5", 0)  # H=4
    broken = dict(env)
    broken["records"] = [dict(r) for r in env["records"]]
    broken["records"][3]["hypothesis_id"] = 1  # [1,1,2,3]：set 后仍 {1,2,3}
    runner.write_shard(tmp_path, "P5", stage=1, rep_lo=0, rep_hi=1,
                       records={0: broken},
                       resources={0: _four_field_ok()})
    with pytest.raises(ValueError, match="假设 ID|hypothesis"):
        runner.stage_inventory(tmp_path, "P5", 1)


def test_stage_inventory_rejects_ok_resource_marked_failed(tmp_path):
    """bind5（schema 核索引一致性入共享助手）：成功键 0 的资源写成
    status="failed"、failed_reps=[]——stage_inventory 单独使用也不得把
    0 列为完成（此前只有 shard_inventory 拒）。"""
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out},
                       resources={0: {"status": "failed",
                                      "wall_seconds": 0.1,
                                      "peak_tracemalloc_bytes": 1,
                                      "output_bytes": 0}})
    with pytest.raises(ValueError, match="失败索引|failed|不一致"):
        si = runner.stage_inventory(tmp_path, "S-3", 1)
        assert 0 not in si["completed_keys"]


def test_run_rep_backfills_incomplete_sealed_resources(monkeypatch):
    """bind5（停止路径）：基类异常已带非空但**不完整**的
    {"status":"sealed_stop"} 时仍回填三项实测资源——不得因非空而跳过。"""
    def flaky(sid, rep):
        raise runner.SealedStop("external_seal", rep=rep, detail="x",
                                resources={"status": "sealed_stop"})

    monkeypatch.setattr(runner, "run_scenario_rep", flaky)
    with pytest.raises(runner.SealedStop) as ei:
        runner.run_rep_with_resources("S-3", 1)
    for f in ("wall_seconds", "peak_tracemalloc_bytes", "output_bytes",
              "status"):
        assert f in ei.value.resources, f


def test_write_shard_rejects_fraction_and_decimal_keys(tmp_path):
    """bind5：截断检查不限于内置 float——Fraction(-1,2)、Decimal("-0.5")
    一类非内置浮点键同样拒绝（int 归一曾把它们截成 0）。"""
    from decimal import Decimal
    from fractions import Fraction
    out = runner.run_scenario_rep("S-3", 0)
    for bad in (Fraction(-1, 2), Decimal("-0.5")):
        with pytest.raises(ValueError, match="非整数|截断"):
            runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0,
                               rep_hi=1, records={bad: out})


def test_fill_missing_persists_precheck_credentials(tmp_path):
    """bind5：未知条件/未知阶段/非整数/重复键的预检也写**持久凭据**
    （precheck-credentials.jsonl 追加留痕），异常类型保持不变。"""
    with pytest.raises(runner.SealedStop):
        runner.fill_missing(tmp_path, "S-3", stage=3, missing=[0])
    with pytest.raises(runner.SealedStop):
        runner.fill_missing(tmp_path, "NOPE-9", stage=1, missing=[0])
    with pytest.raises(ValueError):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[-0.5])
    with pytest.raises(ValueError):
        runner.fill_missing(tmp_path, "S-3", stage=1, missing=[7, 7])
    creds = runner.precheck_credentials(tmp_path)
    assert [c["reason"] for c in creds] == [
        "unknown_stage", "unknown_condition", "non_integer_key",
        "duplicate_key"]
    assert creds[1]["scenario"] == "NOPE-9"


def test_delivered_conditions_excludes_empty_and_stop_only_shards(tmp_path):
    """bind5：check_delivery 不把空片、纯停止片算条件出现。"""
    runner._write_stop_credential(
        tmp_path, "S-3", 1,
        [{"rep": 500, "reason": "rep_out_of_range", "detail": "x"}],
        {"500": {"status": "sealed_stop", "reason": "rep_out_of_range",
                 "wall_seconds": 0.0, "peak_tracemalloc_bytes": 0,
                 "output_bytes": 0}})
    assert runner.delivered_conditions(tmp_path) == {}  # 纯停止片不算交付
    out = runner.run_scenario_rep("S-6", 500)
    runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500, rep_hi=501,
                       records={500: out},
                       resources={"500": _four_field_ok()})
    assert runner.delivered_conditions(tmp_path) == {"S-6": [2]}


def test_write_manifest_atomic_replace(tmp_path, monkeypatch):
    """bind5：write_manifest 原子写（临时文件 + 替换）——写入中断不得
    损失原检查点；成功路径无临时残留。"""
    mp = tmp_path / "manifest.json"
    mp.write_text('{"old": true}', encoding="utf-8")

    def boom(src, dst, *a, **k):
        raise OSError("disk full（模拟写入中断）")

    monkeypatch.setattr(runner.os, "replace", boom)
    with pytest.raises(OSError):
        runner.write_manifest(tmp_path, {"new": 1})
    assert mp.read_text(encoding="utf-8") == '{"old": true}'  # 原检查点完好
    monkeypatch.undo()
    runner.write_manifest(tmp_path, {"new": 1})
    assert json.loads(mp.read_text(encoding="utf-8")) == {"new": 1}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["manifest.json"]


def test_run_id_must_be_single_directory_name():
    """bind5（驱动）：--run-id 验证为单个目录名——字符集、长度、无路径
    分隔符、不得为 . 或 ..。"""
    from t234 import run_fixed
    for bad in ("a/b", "a\\b", "..", ".", "a b", "a:b", "x" * 200, ""):
        with pytest.raises(ValueError):
            run_fixed.validate_run_id(bad)
    assert run_fixed.validate_run_id("BIND4EVID-001") == "BIND4EVID-001"


def test_negative_final_routes_unapproved_stage2_keys_to_gate(tmp_path):
    """bind5（驱动）：首段 pass 而磁盘另有完整第二段时，额外键必须送门
    （stage1_pass_with_full_stage2_keys → INCOMPLETE、complete=False），
    不得忽略后报 500/PASS/complete。"""
    from t234 import run_fixed
    envs1 = [_fake_env("S-6", k, rejected=False) for k in range(500)]
    runner.write_shard(tmp_path, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records={k: envs1[k] for k in range(500)},
                       resources={k: _four_field_ok() for k in range(500)})
    envs2 = [_fake_env("S-6", 500 + k, rejected=False) for k in range(500)]
    runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500, rep_hi=1000,
                       records={500 + k: envs2[k] for k in range(500)},
                       resources={500 + k: _four_field_ok()
                                  for k in range(500)})
    res = run_fixed._run_neg(tmp_path, "S-6", runner.gen.SCENARIOS["S-6"])
    fin = res["entry"]["final"]
    assert fin["completion_reason"] == "stage1_pass_with_full_stage2_keys"
    assert fin["verdict"] == "INCOMPLETE"
    assert fin["complete"] is False


def test_diagnostic_detail_sealed_checks_every_rep(tmp_path):
    """bind5（驱动）：A-2 的 detail_sealed **逐 rep** 核字段与配对数、
    日级计数一致性——rep 199 缺明细时全条件不得报 detail_sealed=true。"""
    from t234 import run_fixed
    keys = runner.rep_range("A2-1000", 1)
    envs = {}
    for k in keys:
        env = runner.run_scenario_rep("A2-1000", k) if k < 4 else None
        if env is None:
            base = runner.run_scenario_rep("A2-1000", 0)
            env = dict(base, rep=k)
            env["records"] = [dict(base["records"][0])]
            env["records"][0]["rep"] = k
            if k == keys[-1]:  # 最后一个 rep 缺逐对/日级明细
                env["records"][0]["a2_pairs"] = []
                env["records"][0]["a2_day_agg"] = []
        envs[k] = env
    runner.write_shard(tmp_path, "A2-1000", stage=1, rep_lo=0,
                       rep_hi=len(keys),
                       records={k: envs[k] for k in keys},
                       resources={str(k): _four_field_ok() for k in keys})
    res = run_fixed._run_diagnostic(tmp_path, "A2-1000",
                                    runner.gen.SCENARIOS["A2-1000"])
    diag = res["entry"]["diagnostic"]
    assert diag["detail_sealed"] is False
    assert diag["incomplete_detail_reps"] == [keys[-1]]


def test_checkpoint_chain_detects_tampering(tmp_path):
    """bind5（后续批中断）：批中已封片以**前驱哈希链**的检查点留登记依据
    ——重启按原键续算；链被篡改/断裂即拒。（绑定十轮适配：发布行改为
    intent → attest → release 完整认领链——正式写端只从已有 attest 生成
    release；父版对认领链同样放行，判别点不变。）"""
    from t234 import run_fixed
    out = runner.run_scenario_rep("S-3", 0)
    p1 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: out},
                            resources={"0": _four_field_ok()})
    run_fixed._append_intent(tmp_path, "S-3", 1, [0])
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, [0]))
    run_fixed._append_checkpoint(tmp_path, [
        {"shard": p1.name,
         "sha256": runner.load_shard(p1)["sha256"]}])
    out2 = runner.run_scenario_rep("S-3", 1)
    p2 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=1, rep_hi=2,
                            records={1: out2},
                            resources={"1": _four_field_ok()})
    run_fixed._append_intent(tmp_path, "S-3", 1, [1])
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, [1]))
    run_fixed._append_checkpoint(tmp_path, [
        {"shard": p2.name,
         "sha256": runner.load_shard(p2)["sha256"]}])
    lines = run_fixed._verify_checkpoint_chain(tmp_path)  # 完整链放行
    assert [ln["shard"] for ln in lines if ln.get("kind") == "release"] \
        == [p1.name, p2.name]
    # 篡改中间行（改 sha）→ 链断裂即拒
    cp = tmp_path / "checkpoint.jsonl"
    text = cp.read_text(encoding="utf-8").splitlines()
    obj = json.loads(text[0])
    obj["sha256"] = "f" * 64
    text[0] = json.dumps(obj, ensure_ascii=False)
    cp.write_text("\n".join(text) + "\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="检查点|链"):
        run_fixed._verify_checkpoint_chain(tmp_path)


def test_bind8_d2_rows_persist_and_reject_incomplete_sources(tmp_path):
    """bind5→bind8（矩阵 57-1）：D2 行持久化到运行目录并跨批追加——批 1
    十一行 + 批 2 五行、每行以 source 绑定其声称条件的在盘分片摘要、行以
    line_sha256 封口（bind7 行为保留）。bind8 收紧：16 个条件各只有 rep 0
    的来源片支撑不了全域 PASS（项目旧目标测试接受了该形态并给出
    claim=True）——读端必须核来源覆盖获准键集并用来源重算核对结论，
    不完整来源即拒。"""
    from t234 import gates as t234gates
    from t234 import run_fixed
    d2 = sorted(t234gates.D2_MUST_SET)
    for sid in d2:
        spec = runner.gen.SCENARIOS[sid]
        if spec.role == "neg":
            env = run_fixed._forge_neg_env(sid, 0, h=spec.h)
        else:
            env = run_fixed._forge_pos_env(sid, 0, h=spec.h,
                                           h1_rejected=True,
                                           retained=spec.planned_n or 200)
        runner.write_shard(tmp_path, sid, stage=1, rep_lo=0, rep_hi=1,
                           records={0: env},
                           resources={"0": _four_field_ok()})
    rows1 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2[:11]}
    rows2 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2[11:]}
    run_fixed._append_d2_rows(tmp_path, 1, rows1)
    run_fixed._append_d2_rows(tmp_path, 2, rows2)
    # 父版：读回成功且 claim=True（阻断）——修后：来源覆盖不足即拒
    with pytest.raises(RuntimeError, match="来源|覆盖|重算|键集"):
        run_fixed._load_d2_rows(tmp_path)
    lines = run_fixed._read_lines(tmp_path, run_fixed.D2_ROWS_FILE)
    assert len(lines) == 2
    assert all("source" in row for ln in lines
               for row in (ln.get("rows") or {}).values())
    assert all("line_sha256" in ln for ln in lines)


def test_run_batch_refuses_reused_evidence_identity(tmp_path, monkeypatch):
    """bind5（§3）：正式入口**拒绝复用证据运行身份**——同一 commit+run_id
    已在证据树（runs/evidence/）出现即拒，防止证据片混入正式交付。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    twin = run_fixed.fixed_out_root() / "evidence" / (
        f"{'f' * 40}-BIND5EV-REUSE")
    twin.mkdir(parents=True, exist_ok=True)
    sig = runner.t234stats.git_blob_sha256(
        run_fixed.SIGNATURE_DOC_POSIX)
    with pytest.raises(RuntimeError, match="复用证据运行身份"):
        run_fixed.run_batch(1, "BIND5EV-REUSE", sig)


# ===========================================================================
# codex 审核①第六次绑定（对 d49b4b6）——阻断项反例先红
# ===========================================================================


def test_fill_missing_precheck_logs_before_conversion(tmp_path):
    """bind6 阻断①（矩阵 40）：`fill_missing` 先执行 `int(r)`——None、
    非数字字符串、无穷值会在留痕前抛 TypeError/OverflowError。改：先
    `int(r)` 并捕获 TypeError/ValueError/OverflowError 三类转换异常留痕，
    再作类型检查后抛 ValueError（异常类型保持不变；措辞与源码一致，
    绑定七轮非阻断更正）。"""
    for bad in (None, "abc", float("inf")):
        with pytest.raises(ValueError, match="非整数|不可转"):
            runner.fill_missing(tmp_path, "S-3", stage=1, missing=[bad])
    creds = runner.precheck_credentials(tmp_path)
    assert [c["reason"] for c in creds] == ["non_integer_key"] * 3
    assert all(c["rep"] is None for c in creds)


def test_resume_consumes_run_level_credentials(tmp_path, monkeypatch):
    """bind6 阻断①（矩阵 40）：已有运行级停止凭据（如 unknown_condition）
    时，**首次恢复（无 manifest）与有 manifest 的恢复**都要在首个新 rep
    前消费它——同一运行身份不得再开始新 rep。"""
    from t234 import run_fixed
    runner._log_precheck_credential(tmp_path, "NOPE-9", 1,
                                    "unknown_condition", None, "x")
    with pytest.raises(RuntimeError, match="运行级停止凭据"):
        run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", "s")
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps({"shards": {}}), encoding="utf-8")
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    with pytest.raises(RuntimeError, match="运行级停止凭据"):
        run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", "s")


def test_checkpoint_intent_release_and_prev_discrimination(tmp_path):
    """bind6 阻断②（矩阵 21/56）+ bind7（矩阵 21）：**发布片前**留意图行
    （条件/阶段/确切键）；片内容确定后登记认领（片名/自哈希/完整尝试键）
    再发布，重启只接纳与登记相符的片；prev 前驱校验要能独立判别（仅改
    prev、片与摘要均真实时仍须红——旧测试改片摘要会被磁盘核先截住）。"""
    from t234 import run_fixed
    keys = [0, 1]
    run_fixed._append_intent(tmp_path, "S-3", 1, keys)
    out = runner.run_scenario_rep("S-3", 0)
    p1 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: out},
                            resources={"0": _four_field_ok()})
    # 内容确定后登记认领，再发布（绑定七轮·矩阵 21）
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, keys))
    entries = run_fixed._release_entries_for_intent(tmp_path, "S-3", 1,
                                                    keys)
    assert [e["shard"] for e in entries] == [p1.name]
    run_fixed._append_checkpoint(tmp_path, entries)
    lines = run_fixed._verify_checkpoint_chain(tmp_path)
    assert [ln["kind"] for ln in lines] == ["intent", "attest", "release"]
    stray = runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500,
                               rep_hi=501,
                               records={500: runner.run_scenario_rep(
                                   "S-6", 500)})
    adopted = run_fixed._checkpoint_adopted_shards(tmp_path, {})
    assert stray.name not in adopted  # 未登记片不获接纳
    assert p1.name in adopted
    # 绑定十轮适配：stray 的发布行同样走 intent → attest → release 完整
    # 认领链（正式写端只从已有 attest 生成 release；父版对认领链放行）
    run_fixed._append_intent(tmp_path, "S-6", 2, [500])
    run_fixed._append_attest(tmp_path, [{
        "shard": stray.name, "sha256": runner.load_shard(stray)["sha256"],
        "scenario": "S-6", "stage": 2, "keys": [500], "failed_keys": [],
        "attempt_keys": [500]}])
    run_fixed._append_checkpoint(tmp_path, [
        {"shard": stray.name, "sha256": runner.load_shard(stray)["sha256"]}])
    cp = tmp_path / "checkpoint.jsonl"
    text = cp.read_text(encoding="utf-8").splitlines()
    obj = json.loads(text[-1])
    obj["prev"] = "wrong-prev"  # 仅改 prev（片/摘要均真实）→ prev 判别
    text[-1] = json.dumps(obj, ensure_ascii=False)
    cp.write_text("\n".join(text) + "\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="链|prev"):
        run_fixed._verify_checkpoint_chain(tmp_path)


def test_stage_inventory_rejects_lossy_int_identity(tmp_path):
    """bind6 阻断（矩阵 29）：外层/内层 rep、假设 ID 直接取 int 放过有损
    转换——键 0 的内层 rep=0.5、H=1 的 hypothesis_id=1.9、外层 rep=0.5
    必须拒绝。"""
    env = runner.run_scenario_rep("S-3", 0)
    inner_bad = dict(env)
    inner_bad["records"] = [dict(env["records"][0])]
    inner_bad["records"][0]["rep"] = 0.5
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: inner_bad},
                       resources={0: _four_field_ok()})
    with pytest.raises(ValueError, match="整数|有损"):
        runner.stage_inventory(tmp_path, "S-3", 1)
    hid_bad = runner.run_scenario_rep("S-3", 1)
    hid_bad = dict(hid_bad)
    hid_bad["records"] = [dict(hid_bad["records"][0])]
    hid_bad["records"][0]["hypothesis_id"] = 1.9
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=1, rep_hi=2,
                       records={1: hid_bad},
                       resources={1: _four_field_ok()})
    with pytest.raises(ValueError, match="整数|有损"):
        runner.stage_inventory(tmp_path, "S-3", 1)
    outer_bad = dict(env, rep=0.5)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=5, rep_hi=6,
                       records={5: outer_bad},
                       resources={5: _four_field_ok()})
    with pytest.raises(ValueError, match="整数|有损"):
        runner.stage_inventory(tmp_path, "S-3", 1)


def test_stage_inventory_rejects_duplicate_ids_by_length(tmp_path):
    """bind6（矩阵 29）：重复 ID 判别用例改 **[1,2,3,4,4]**（裁决指定）——
    集合核 {1,2,3,4} 本可过，长度核才判别。"""
    env = runner.run_scenario_rep("P5", 0)  # H=4
    broken = dict(env)
    broken["records"] = [dict(r) for r in env["records"]]
    broken["records"].append(dict(broken["records"][3]))  # 复制第 4 条
    runner.write_shard(tmp_path, "P5", stage=1, rep_lo=0, rep_hi=1,
                       records={0: broken},
                       resources={0: _four_field_ok()})
    with pytest.raises(ValueError, match="假设 ID|hypothesis"):
        runner.stage_inventory(tmp_path, "P5", 1)


def test_scan_run_directory_enforces_schema_and_identity(tmp_path):
    """bind6 阻断（矩阵 44）：首批中断（无 manifest）的全目录对账必须
    执行 schema 与内层身份核验——另一条件的成功键资源写成 failed、
    failed_reps=[] 时，本条件不得先跑一个 50 键块才在片后核账失败。
    （bind8：预置片按矩阵 21 先登记 release 认领依据——缺检查点文件时
    无依据片在认领覆盖核即拒，不得遮蔽本行的判别。）"""
    from t234 import run_fixed
    out = runner.run_scenario_rep("S-6", 500)
    p = runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500, rep_hi=501,
                           records={500: out},
                           resources={"500": {"status": "failed",
                                              "wall_seconds": 0.1,
                                              "peak_tracemalloc_bytes": 1,
                                              "output_bytes": 0}})
    _release_claim(tmp_path, p)
    with pytest.raises(ValueError, match="失败索引|不一致"):
        run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", "s")


def test_negative_na_with_unapproved_stage2(tmp_path):
    """bind6 阻断（矩阵 45）：`stage1_decision == "na"`（可检为零）时盘上
    已有第二段——所有未经 extend 批准的第二段尝试都要核出
    （complete=False），不得忽略后写 complete=True。"""
    from t234 import run_fixed
    envs1 = [_fake_env("S-6", k, rejected=False, struct=True)
             for k in range(500)]
    runner.write_shard(tmp_path, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records={k: envs1[k] for k in range(500)},
                       resources={k: _four_field_ok() for k in range(500)})
    envs2 = [_fake_env("S-6", 500 + k, rejected=False) for k in range(500)]
    runner.write_shard(tmp_path, "S-6", stage=2, rep_lo=500, rep_hi=1000,
                       records={500 + k: envs2[k] for k in range(500)},
                       resources={500 + k: _four_field_ok()
                                  for k in range(500)})
    res = run_fixed._run_neg(tmp_path, "S-6", runner.gen.SCENARIOS["S-6"])
    fin = res["entry"]["final"]
    assert fin["verdict"] in ("NA_struct", "NA_capacity")
    assert fin["complete"] is False
    assert fin["unapproved_stage2_keys"] == 500


def test_fixed_single_stage_rejects_illegal_disk_stage(tmp_path):
    """bind6 阻断（矩阵 45）：固定单段角色（S-3/S-4 无追加路径）磁盘出现
    第二段分片即拒——磁盘阶段合法性核（首段伪造预置满，避免真实补跑）。"""
    from t234 import run_fixed
    envs = [_fake_env("S-3", k, rejected=False) for k in range(500)]
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=500,
                       records={k: envs[k] for k in range(500)},
                       resources={k: _four_field_ok() for k in range(500)})
    out2 = runner.run_scenario_rep("S-3", 500)
    runner.write_shard(tmp_path, "S-3", stage=2, rep_lo=500, rep_hi=501,
                       records={500: out2},
                       resources={"500": _four_field_ok()})
    with pytest.raises(RuntimeError, match="阶段|非法"):
        run_fixed._run_neg(tmp_path, "S-3", runner.gen.SCENARIOS["S-3"])


# ===========================================================================
# codex 审核①第六次绑定（对 d49b4b6）——阻断项反例先红
# ===========================================================================


def test_main_gates_completion_for_na_unapproved_and_only(tmp_path,
                                                          monkeypatch):
    """bind6 阻断（争议③，矩阵 54/57）：用例走到 **main**——na + 未批准
    第二段、以及 --only 子集都不得打印"批次完成"或退出 0。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    rid = "BIND6MAIN-01"
    d = run_fixed.fixed_out_root() / f"{commit}-{rid}"
    shutil.rmtree(d, ignore_errors=True)  # 清持久输出根中的同名目录
    d.mkdir(parents=True, exist_ok=True)
    envs1 = [_fake_env("S-6", k, rejected=False, struct=True)
             for k in range(500)]
    runner.write_shard(d, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records={k: envs1[k] for k in range(500)},
                       resources={k: _four_field_ok() for k in range(500)})
    envs2 = [_fake_env("S-6", 500 + k, rejected=False) for k in range(500)]
    runner.write_shard(d, "S-6", stage=2, rep_lo=500, rep_hi=1000,
                       records={500 + k: envs2[k] for k in range(500)},
                       resources={500 + k: _four_field_ok()
                                  for k in range(500)})
    for st in (1, 2):  # bind8：预置片按矩阵 21 登记认领依据（首个 main 前）
        for pp in runner.list_shards(d, "S-6", st):
            _release_claim(d, pp)
    sig = runner.t234stats.git_blob_sha256(
        run_fixed.SIGNATURE_DOC_POSIX)
    monkeypatch.setattr(sys, "argv",
                        ["run_fixed.py", "--batch", "1",
                         "--run-id", rid, "--signature-sha256", sig,
                         "--only", "S-6"])
    assert run_fixed.main() == 2  # na+未批准第二段 → 非零退出（--only 限
    # 本用例规模；完成门仍核 completion_reason=unapproved_stage2_keys）
    monkeypatch.setattr(sys, "argv",
                        ["run_fixed.py", "--batch", "1",
                         "--run-id", rid, "--signature-sha256", sig,
                         "--only", "S-6"])
    assert run_fixed.main() == 2  # --only 子集不得算批次完成


def test_diagnostic_deep_detail_validation(tmp_path):
    """bind6 阻断（矩阵 55）：A-2 明细只验非空与总数不够——
    a2_pairs=[{}]、a2_day_agg=[{"n_pairs":1}] 曾能标为已封存。核逐对
    必填字段、pairs_retained、按触发日分组的计数与日级 d；违规 rep 使
    detail_sealed=False（阻断第三批完成）。"""
    from t234 import run_fixed

    def forged(rep, *, pairs, agg, retained):
        base = runner.run_scenario_rep("A2-1000", 0)
        env = dict(base, rep=rep)
        env["records"] = [dict(base["records"][0])]
        env["records"][0]["rep"] = rep
        env["records"][0]["a2_pairs"] = pairs
        env["records"][0]["a2_day_agg"] = agg
        env["records"][0]["pairs_retained"] = retained
        return env

    # bind8（矩阵 55）：好明细的 x 修正为 {−1,0,1} 内取值——方案 §3.3 的
    # 两个二值赢标签之差只能取 −1/0/1，旧夹具的 x=3 不再是好明细
    good_pairs = [{"t": 10, "c": 12, "hour": 13, "distance": 2, "x": 1},
                  {"t": 20, "c": 18, "hour": 17, "distance": 2, "x": 0}]
    good_agg = [{"day": 10, "d": 1.0, "n_pairs": 1},
                {"day": 20, "d": 0.0, "n_pairs": 1}]
    keys = runner.rep_range("A2-1000", 1)[:4]
    envs = {
        keys[0]: forged(keys[0], pairs=good_pairs, agg=good_agg,
                        retained=2),
        keys[1]: forged(keys[1], pairs=[{}], agg=[{"n_pairs": 1}],
                        retained=1),
        keys[2]: forged(keys[2], pairs=[{"t": 10, "c": 12, "hour": 13,
                                         "distance": 2, "x": 1}],
                        agg=[{"day": 10, "d": 9.0, "n_pairs": 1}],
                        retained=1),
        keys[3]: forged(keys[3], pairs=good_pairs, agg=good_agg,
                        retained=99),
    }
    runner.write_shard(tmp_path, "A2-1000", stage=1, rep_lo=keys[0],
                       rep_hi=keys[-1] + 1,
                       records={k: envs[k] for k in keys},
                       resources={str(k): _four_field_ok() for k in keys})
    res = run_fixed._run_diagnostic(tmp_path, "A2-1000",
                                    runner.gen.SCENARIOS["A2-1000"])
    diag = res["entry"]["diagnostic"]
    assert diag["detail_sealed"] is False
    assert set(diag["incomplete_detail_reps"]) == {keys[1], keys[2],
                                                   keys[3]}
    assert diag["incomplete_detail_reps"]


def test_d2_ledger_binds_manifest_and_missing_line(tmp_path):
    """bind6/7 阻断（矩阵 56/57）：D2 账本行以 source 绑定其声称条件的
    在盘片摘要（来源被改写即拒）、区分"十六行齐其中有失败"与"账本缺行"；
    同批重发逐字节一致幂等接纳（不一致点名拒绝）。bind8（矩阵 57）：
    来源片按**获准键集全量**播种（500 键）——读端以来源重算结论，
    1 rep 的片支撑不了 PASS 行。"""
    from t234 import run_fixed
    from t234 import gates as t234gates
    d2 = sorted(t234gates.D2_MUST_SET)[:11]  # 批 1 应有的 11 个负条件
    shards = {}
    for sid in d2:
        spec = runner.gen.SCENARIOS[sid]
        keys = runner.rep_range(sid, 1)
        envs = {k: run_fixed._forge_neg_env(sid, k, h=spec.h) for k in keys}
        p = runner.write_shard(tmp_path, sid, stage=1, rep_lo=0,
                               rep_hi=len(keys), records=envs,
                               resources={k: _four_field_ok() for k in keys})
        shards[sid] = p
    _claim_all_seeded(tmp_path)  # 绑定九轮·矩阵 57-1：来源片须在已核库存（release 登记）
    rows = {sid: {"complete": True, "verdict": "PASS",
                  "signout": "allowed"} for sid in d2}
    target = shards["N2-200-b3"]
    original_bytes = target.read_bytes()
    run_fixed._append_d2_rows(tmp_path, 1, rows)  # source 绑定在盘片摘要
    # 来源核：片被改写（重封自哈希）即拒（绑定十四次 B2：读端先验链，拒点前移到链核「摘要不符」）
    _rewrite_meta(target, lambda payload: payload["meta"].update(
        {"failure_convention": "tampered"}))
    with pytest.raises(RuntimeError, match="来源|摘要不符"):
        run_fixed._load_d2_rows(tmp_path)
    # 恢复一致来源（原字节）后可读；同批原样重发幂等接纳
    target.write_bytes(original_bytes)
    assert run_fixed._load_d2_rows(tmp_path) == rows
    run_fixed._append_d2_rows(tmp_path, 1, dict(rows))
    assert len(run_fixed._read_lines(tmp_path, run_fixed.D2_ROWS_FILE)) == 1
    # 重算行与账本不一致 → 拒绝并点名批号
    rows_bad = dict(rows)
    rows_bad[d2[0]] = {"complete": True, "verdict": "FAIL_point",
                       "signout": "allowed"}
    with pytest.raises(RuntimeError, match="不一致|重算"):
        run_fixed._append_d2_rows(tmp_path, 1, rows_bad)
    # 缺行区分：要求批 {1,2} 而账本只有批 1 → RuntimeError（非静默）
    with pytest.raises(RuntimeError, match="缺行|2"):
        run_fixed._require_d2_lines(tmp_path, required_batches={1, 2})
    run_fixed._require_d2_lines(tmp_path, required_batches={1})


def test_run_evidence_validates_run_id_before_writes(monkeypatch):
    """bind6 阻断（争议④，矩阵 58）：证据入口在**第一次文件操作前**验名
    并核最终目录位于指定根内——含路径分量的参数不得写盘。"""
    from t234 import run_fixed
    root = run_fixed.fixed_out_root() / "evidence"
    before = sorted(str(p) for p in root.rglob("*")) if root.is_dir() else []
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    sig = runner.t234stats.git_blob_sha256(
        run_fixed.SIGNATURE_DOC_POSIX)
    with pytest.raises(ValueError):
        run_fixed.run_evidence("bad/id", sig)
    after = sorted(str(p) for p in root.rglob("*")) if root.is_dir() else []
    assert before == after  # 验名失败前零写盘


# ===========================================================================
# codex 审核①第七次绑定（对 68e920f）——阻断项反例先红
# ===========================================================================


def _a2_env_forged(base, rep, *, pairs, agg, retained="keep"):
    """A-2 明细夹具：以真实 rep 0 外层包为底，改 rep 号与明细三件套。"""
    env = dict(base, rep=rep)
    env["records"] = [dict(base["records"][0])]
    env["records"][0]["rep"] = rep
    env["records"][0]["a2_pairs"] = pairs
    env["records"][0]["a2_day_agg"] = agg
    if retained != "keep":
        env["records"][0]["pairs_retained"] = retained
    return env


def test_intent_claim_rejects_same_keys_different_content(tmp_path):
    """bind7 阻断（矩阵 21）：intent 只记条件/阶段/键不够——同条件、同键、
    内容不同但自哈希自洽的片必须被拒。片内容确定后、发布前须登记片名、
    自哈希与完整尝试键；恢复据此逐项比对；无认领依据的片在首批对账即拒。"""
    from t234 import run_fixed
    keys = [0, 1]
    run_fixed._append_intent(tmp_path, "S-3", 1, keys)
    legit = runner.run_scenario_rep("S-3", 0)
    p1 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: legit},
                            resources={"0": _four_field_ok()})
    # 内容不同的同键片（fill 命名、键 0、自哈希自洽——合法身份/资源）
    forged = dict(legit, pair_table_sha="f" * 64)
    planted = runner._write_payload(
        tmp_path / "shard-S-3-stage1-fill-00000-00001-001.json",
        runner._build_shard_payload("S-3", 1, 0, 1, {0: forged},
                                    {"0": _four_field_ok()}, []))
    adopted = run_fixed._checkpoint_adopted_shards(tmp_path, {})
    assert planted.name not in adopted  # 同键异内容不得凭 intent 被接纳
    with pytest.raises(RuntimeError, match="认领|未登记|依据"):
        run_fixed._scan_run_directory(tmp_path)  # 首批对账：无认领依据即拒
    # 绑定九轮（矩阵 21a）：planted 片**全程保持在盘**——同条件同阶段、
    # 完整尝试键集相同（{0}）而内容不同的两张未发布片，枚举助手不得把
    # 两张都列为认领候选（拒绝歧义；父版把两张都列为候选——红）
    assert planted.is_file()
    with pytest.raises(RuntimeError, match="认领|歧义|同键"):
        run_fixed._attest_entries(tmp_path, "S-3", 1, keys)
    # 无认领依据的片按"拒绝"处置（运行目录清理后才可继续）——随后按原
    # 键补片：内容确定后登记（片名+自哈希+完整尝试键）→ 发布 → 恢复
    # 逐项比对接纳
    planted.unlink()
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, keys))
    entries = run_fixed._release_entries_for_intent(tmp_path, "S-3", 1, keys)
    assert [e["shard"] for e in entries] == [p1.name]
    run_fixed._append_checkpoint(tmp_path, entries)
    adopted = run_fixed._checkpoint_adopted_shards(tmp_path, {})
    assert p1.name in adopted and planted.name not in adopted


def test_scan_rejects_missing_or_wrong_rep_fingerprints(tmp_path):
    """bind7 阻断（矩阵 44a）：首批中断对账（改写扫描）必须补回逐 rep
    指纹重算——整片自哈希正确而 rep_fingerprints 缺项或值错时不得开始
    新 rep。两个子例各用独立子目录（不共用目录、互不遮蔽）。"""
    from t234 import run_fixed
    env = runner.run_scenario_rep("S-3", 0)
    d_missing = tmp_path / "fp-missing"
    d_missing.mkdir()
    p = runner.write_shard(d_missing, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: env}, resources={"0": _four_field_ok()})
    _rewrite_meta(p, lambda payload:
                  payload["meta"]["rep_fingerprints"].pop("0"))
    _release_claim(d_missing, p)  # bind8：先给认领依据（矩阵 21），不遮蔽本行判别
    with pytest.raises(Exception, match="指纹缺项"):
        run_fixed._scan_run_directory(d_missing)
    with pytest.raises(Exception, match="指纹缺项"):
        runner.stage_inventory(d_missing, "S-3", 1)
    d_wrong = tmp_path / "fp-wrong"
    d_wrong.mkdir()
    p2 = runner.write_shard(d_wrong, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: env}, resources={"0": _four_field_ok()})
    _rewrite_meta(p2, lambda payload:
                  payload["meta"]["rep_fingerprints"].update({"0": "f" * 64}))
    _release_claim(d_wrong, p2)
    with pytest.raises(Exception, match="指纹不符"):
        run_fixed._scan_run_directory(d_wrong)
    with pytest.raises(Exception, match="指纹不符"):
        runner.stage_inventory(d_wrong, "S-3", 1)


def test_scan_verifies_enumerated_paths_not_filename_prefix(tmp_path):
    """bind7 阻断（矩阵 44b）：扫描按片头分组后不得丢弃已枚举路径、改按
    文件名前缀重新枚举——错名片（文件名 stage2、片头 stage1）可能逃过
    身份/资源/停止记录核验。"""
    from t234 import run_fixed
    env = runner.run_scenario_rep("S-6", 0)
    payload = runner._build_shard_payload("S-6", 1, 0, 1, {0: env},
                                          {"0": {"status": "failed",
                                                 "wall_seconds": 0.1}},
                                          [])  # 资源缺四字段（schema 违规）
    payload.pop("sha256", None)
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    # 文件名挂在 stage2 前缀下、片头是 stage1——旧扫描按前缀枚举漏掉它
    planted = runner._write_payload(
        tmp_path / "shard-S-6-stage2-00500-00501.json", payload)
    _release_claim(tmp_path, planted)  # bind8：认领依据先行（矩阵 21）
    with pytest.raises(Exception, match="失败索引|资源|不一致"):
        run_fixed._scan_run_directory(tmp_path)


def test_positive_and_diagnostic_reject_second_stage_on_disk(tmp_path):
    """bind7 阻断（矩阵 45）：正端与 A-2 都是固定单段角色——盘上出现第二
    段（pass/fail_point/na 任一）必须在补片前拒绝，不得只枚举第一段。"""
    from t234 import run_fixed
    d1 = tmp_path / "pos"
    d1.mkdir()
    envs1 = {k: run_fixed._forge_pos_env("P1", k, h1_rejected=True,
                                         retained=55)
             for k in runner.rep_range("P1", 1)}
    runner.write_shard(d1, "P1", stage=1, rep_lo=0, rep_hi=200,
                       records=envs1,
                       resources={k: _four_field_ok()
                                  for k in runner.rep_range("P1", 1)})
    runner.write_shard(d1, "P1", stage=2, rep_lo=200, rep_hi=201,
                       records={200: run_fixed._forge_pos_env("P1", 200)},
                       resources={"200": _four_field_ok()})
    with pytest.raises(RuntimeError, match="阶段|非法"):
        run_fixed._run_positive(d1, "P1", runner.gen.SCENARIOS["P1"])
    d2 = tmp_path / "a2"
    d2.mkdir()
    base = runner.run_scenario_rep("A2-1000", 0)
    a2envs = {}
    for k in runner.rep_range("A2-1000", 1):
        a2envs[k] = _a2_env_forged(
            base, k,
            pairs=[{"t": 1, "c": 3, "hour": 13, "distance": 2, "x": 0}],
            agg=[{"day": 1, "d": 0.0, "n_pairs": 1}], retained=1)
    runner.write_shard(d2, "A2-1000", stage=1, rep_lo=0, rep_hi=200,
                       records=a2envs,
                       resources={k: _four_field_ok()
                                  for k in runner.rep_range("A2-1000", 1)})
    runner.write_shard(d2, "A2-1000", stage=2, rep_lo=200, rep_hi=201,
                       records={200: base},
                       resources={"200": _four_field_ok()})
    with pytest.raises(RuntimeError, match="阶段|非法"):
        run_fixed._run_diagnostic(d2, "A2-1000",
                                  runner.gen.SCENARIOS["A2-1000"])


def test_manifest_resume_rejects_registered_illegal_role_stage(
        tmp_path, monkeypatch):
    """bind7 阻断（矩阵 45）：有 manifest 的恢复要对全部登记片核角色的
    合法阶段——已登记且摘要、指纹自洽的 P1 第二段不得躲过。"""
    from t234 import run_fixed
    env = run_fixed._forge_pos_env("P1", 200)
    p2 = runner.write_shard(tmp_path, "P1", stage=2, rep_lo=200, rep_hi=201,
                            records={200: env},
                            resources={"200": _four_field_ok()})
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    man = runner.build_manifest(tmp_path, commit="f" * 40, run_id="rid",
                                signature_sha256=sig)
    assert p2.name in man["shards"]  # 登记在案、摘要/指纹自洽
    runner.write_manifest(tmp_path, man)  # 有 manifest 的恢复路径
    with pytest.raises(RuntimeError, match="阶段|非法|登记"):
        run_fixed._resume_checkpoint(tmp_path, ["P1"], "rid", sig)


def test_diagnostic_rejects_missing_retained_missing_d_duplicate_day(tmp_path):
    """bind7 阻断（矩阵 55）：A-2 明细缺 pairs_retained 须核验失败（不是
    跳过）；缺 d 须失败（不是取 NaN 漏判）；日聚合"重复一天、漏掉另一天"
    （行数相等）也须拒。三个子例各用独立子目录；每个目录按全 200 键播种
    （其余 rep 为好明细）——`_complete_stage` 无缺可补、不触发真实补跑。"""
    from t234 import run_fixed
    base = runner.run_scenario_rep("A2-1000", 0)
    # bind8（矩阵 55）：好明细的 x 修正为 {−1,0,1} 内取值（方案 §3.3）——
    # 旧夹具的 x=3/d=3.0 不再是好明细
    good_pairs = [{"t": 10, "c": 12, "hour": 13, "distance": 2, "x": 1},
                  {"t": 20, "c": 18, "hour": 17, "distance": 2, "x": 0}]
    good_agg = [{"day": 10, "d": 1.0, "n_pairs": 1},
                {"day": 20, "d": 0.0, "n_pairs": 1}]
    clean = {k: _a2_env_forged(base, k, pairs=good_pairs, agg=good_agg,
                               retained=2)
             for k in runner.rep_range("A2-1000", 1)}
    no_retained = _a2_env_forged(base, 0, pairs=good_pairs, agg=good_agg)
    del no_retained["records"][0]["pairs_retained"]  # 缺字段本身
    cases = {
        "missing-retained": no_retained,
        "missing-d": _a2_env_forged(
            base, 0, pairs=good_pairs,
            agg=[{"day": 10, "n_pairs": 1},
                 {"day": 20, "d": 3.0, "n_pairs": 1}], retained=2),
        "dup-day": _a2_env_forged(
            base, 0, pairs=good_pairs,
            agg=[{"day": 10, "d": 1.0, "n_pairs": 1},
                 {"day": 10, "d": 1.0, "n_pairs": 1}], retained=2),
        "ok": _a2_env_forged(base, 0, pairs=good_pairs, agg=good_agg,
                             retained=2),
    }
    for name, env in cases.items():
        d = tmp_path / name
        d.mkdir()
        envs = dict(clean)
        envs[0] = env
        runner.write_shard(d, "A2-1000", stage=1, rep_lo=0,
                           rep_hi=len(envs),
                           records=envs,
                           resources={k: _four_field_ok() for k in envs})
        res = run_fixed._run_diagnostic(d, "A2-1000",
                                        runner.gen.SCENARIOS["A2-1000"])
        diag = res["entry"]["diagnostic"]
        if name == "ok":
            assert diag["detail_sealed"] is True  # 好明细可按日复核
        else:
            assert diag["detail_sealed"] is False, name
            assert 0 in diag["incomplete_detail_reps"], name


def test_d2_row_append_idempotent_and_mismatch_named(tmp_path):
    """bind7 阻断（矩阵 56）：批 1/2 已追加 D2 行、尚未写新 manifest 时
    中断——按同一身份重发原批，重算行与账本逐字节一致须幂等接纳并继续
    （不得无条件"重复批"拒绝）；不一致须拒绝并点名批次。"""
    from t234 import run_fixed
    from t234 import gates as t234gates
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out}, resources={"0": _four_field_ok()})
    d2 = sorted(t234gates.D2_MUST_SET)[:11]
    rows = {sid: {"complete": True, "verdict": "PASS",
                  "signout": "allowed"} for sid in d2}
    run_fixed._append_d2_rows(tmp_path, 1, rows)
    # 同一批原样重发 → 幂等接纳（父版：无条件"重复批"拒绝）
    run_fixed._append_d2_rows(tmp_path, 1, dict(rows))
    lines = run_fixed._read_lines(tmp_path, run_fixed.D2_ROWS_FILE)
    assert len(lines) == 1  # 不追加第二行
    # 重算行与账本不一致 → 拒绝并点名批号
    rows_bad = dict(rows)
    rows_bad[d2[0]] = {"complete": True, "verdict": "FAIL_point",
                       "signout": "allowed"}
    with pytest.raises(RuntimeError, match="不一致|重算"):
        run_fixed._append_d2_rows(tmp_path, 1, rows_bad)


def _d2_pos_seed(tmp_path, sids=("P4", "P6", "P16", "P20", "P25")):
    """批 2 D2 正端条件的来源片（bind8·矩阵 57 起按**获准键集全量**
    播种 200 键——读端以来源重算结论，1 rep 的片支撑不了全域 PASS）。
    `sids` 供目录里已有同名全量片的调用方跳过（固定名独占创建）。"""
    from t234 import run_fixed
    shards = {}
    for sid in sids:
        spec = runner.gen.SCENARIOS[sid]
        keys = runner.rep_range(sid, 1)
        envs = {k: run_fixed._forge_pos_env(sid, k, h=spec.h,
                                            h1_rejected=True,
                                            retained=spec.planned_n)
                for k in keys}
        p = runner.write_shard(tmp_path, sid, stage=1, rep_lo=0,
                               rep_hi=len(keys), records=envs,
                               resources={k: _four_field_ok() for k in keys})
        shards[sid] = runner.load_shard(p)["sha256"]
    return shards


def _d2_pos_rows():
    return {sid: {"complete": True, "verdict": "PASS", "signout": "allowed"}
            for sid in ("P4", "P6", "P16", "P20", "P25")}


def test_d2_ledger_rejects_tampered_verdict(tmp_path):
    """bind7 阻断（矩阵 57b）：账本行绑定到来源片摘要与条件键并封行哈希
    ——只改账本 verdict 不得改变 claim（改了就读不回）。"""
    from t234 import run_fixed
    _d2_pos_seed(tmp_path)
    _claim_all_seeded(tmp_path)  # 绑定九轮·矩阵 57-1：读端把来源核回已核库存
    rows = _d2_pos_rows()
    run_fixed._append_d2_rows(tmp_path, 2, rows)
    merged = run_fixed._load_d2_rows(tmp_path)
    assert set(merged) == set(rows)
    path = tmp_path / run_fixed.D2_ROWS_FILE
    lines = path.read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[0])
    obj["rows"]["P4"]["verdict"] = "FAIL_power"  # 只改账本
    lines[0] = json.dumps(obj, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="篡改|line_sha|账本行"):
        run_fixed._load_d2_rows(tmp_path)


def test_d2_append_rejects_incomplete_condition_key_set(tmp_path):
    """bind7 阻断（矩阵 57a/c）：每批应有自己的条件键集合（批 2 五条），
    少一条条件行必须报错——不得只得到 claim=False。"""
    from t234 import run_fixed
    _d2_pos_seed(tmp_path)
    rows = _d2_pos_rows()
    rows.pop("P20")  # 少一条
    with pytest.raises(RuntimeError, match="条件键|应有|少"):
        run_fixed._append_d2_rows(tmp_path, 2, rows)


def test_d2_ledger_rejects_foreign_source_shard(tmp_path):
    """bind7 阻断（矩阵 57a/f）：读端必须核结果行来自哪个条件——用 S-3 片
    支撑 N2-200-b3 PASS 的账本行不得被接受。"""
    from t234 import run_fixed
    from t234 import gates as t234gates
    out = runner.run_scenario_rep("S-3", 0)
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: out}, resources={"0": _four_field_ok()})
    sha = runner.load_shard(p)["sha256"]
    d2 = sorted(t234gates.D2_MUST_SET)[:11]
    rows = {sid: {"complete": True, "verdict": "PASS", "signout": "allowed",
                  "source": {p.name: sha}} for sid in d2}
    body = {"batch": 1, "rows": rows}
    line = dict(body, basis={p.name: sha},
                line_sha256=hashlib.sha256(
                    run_fixed._canonical_line(body)).hexdigest())
    with open(tmp_path / run_fixed.D2_ROWS_FILE, "a",
              encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
    with pytest.raises(RuntimeError, match="来源|条件"):
        run_fixed._load_d2_rows(tmp_path)


def test_d2_ledger_rejects_duplicate_batch_and_update_overwrite(tmp_path):
    """bind7 阻断（矩阵 57d）：读端不得用 update 覆盖重复条件/重复批行。"""
    from t234 import run_fixed
    _d2_pos_seed(tmp_path)
    _claim_all_seeded(tmp_path)  # 绑定九轮·矩阵 57-1：读端把来源核回已核库存
    rows = _d2_pos_rows()

    def _line(verdict):
        b = {"batch": 2, "rows": {}}
        for sid, row in rows.items():
            b["rows"][sid] = dict(row, verdict=verdict, source={
                p.name: runner.load_shard(p)["sha256"]
                for p in sorted(tmp_path.glob(
                    f"shard-{sid}-stage*.json"))})
        return dict(b, line_sha256=hashlib.sha256(
            run_fixed._canonical_line(b)).hexdigest())

    with open(tmp_path / run_fixed.D2_ROWS_FILE, "a",
              encoding="utf-8") as fh:
        for verdict in ("PASS", "FAIL_power"):
            fh.write(json.dumps(_line(verdict), ensure_ascii=False,
                                sort_keys=True) + "\n")
    with pytest.raises(RuntimeError, match="重复|覆盖|多行"):
        run_fixed._load_d2_rows(tmp_path)


def test_subset_run_does_not_write_formal_d2_ledger(tmp_path, monkeypatch):
    """bind7（争议④）：只要传了非空 --only，该次运行不得先写正式 D2 账本
    ——否则随后同身份跑完整第二批会遇到重复批拒绝。子集入口账本写入要
    隔离或禁止。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    envs = {k: run_fixed._forge_pos_env("P4", k, h1_rejected=True,
                                        retained=82)
            for k in runner.rep_range("P4", 1)}
    runner.write_shard(tmp_path, "P4", stage=1, rep_lo=0, rep_hi=200,
                       records=envs,
                       resources={k: _four_field_ok()
                                  for k in runner.rep_range("P4", 1)})
    for pp in runner.list_shards(tmp_path, "P4", 1):  # bind8：认领依据（矩阵 21）
        _release_claim(tmp_path, pp)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    res = run_fixed.run_batch(2, "BIND7SUB-01", sig, only=["P4"],
                              out_root=tmp_path)
    assert res["batch_complete"] is False  # 子集不具完成资格（维持）
    assert not (tmp_path / run_fixed.D2_ROWS_FILE).exists()  # 不写正式账本
    assert res["d2_merged_rows"] == {}
    # 随后同身份跑完整批 2 的账本写入不再遇"重复批"拒绝（P4 的全量来源
    # 片已在本用例开头播种——只补其余四条，固定名独占创建不得撞名）
    _d2_pos_seed(tmp_path, sids=("P6", "P16", "P20", "P25"))
    run_fixed._append_d2_rows(tmp_path, 2, _d2_pos_rows())


def _evidence_root_snapshot():
    from t234 import run_fixed
    root = run_fixed.fixed_out_root() / "evidence"
    return {str(p) for p in root.rglob("*")} if root.is_dir() else set()


def _evidence_cleanup_new_dirs(before):
    """只清理本次测试新建的 evidence 顶层目录。"""
    from t234 import run_fixed
    root = run_fixed.fixed_out_root() / "evidence"
    if not root.is_dir():
        return
    after = {str(p) for p in root.rglob("*")}
    for name in sorted(after - before):
        p = Path(name)
        if p.is_dir() and p.parent == root:
            shutil.rmtree(p, ignore_errors=True)


def test_run_evidence_third_batch_formal_complete(monkeypatch):
    """bind7 阻断（矩阵 66/57）：E3 的三次 run_batch 必须走正式批号核验
    （不传 only）、具备批次完成资格，A-2 用补齐字段的夹具；证据要能证明
    正式第三批完整交付（含三批 73 条总核）。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    before = _evidence_root_snapshot()
    recorded = []
    real_run_batch = run_fixed.run_batch

    def spy(batch_id, run_id, signature, only=None, out_root=None):
        res = real_run_batch(batch_id, run_id, signature, only=only,
                             out_root=out_root)
        recorded.append((run_id, batch_id, only, res))
        return res

    monkeypatch.setattr(run_fixed, "run_batch", spy)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    try:
        out = run_fixed.run_evidence("BIND7EV-R1", sig)
        e3_calls = [r for r in recorded if r[0].endswith("-E3")]
        assert len(e3_calls) == 3
        for rid, batch, only, res in e3_calls:
            assert only is None, f"E3 批 {batch} 不得传 only"
            assert res["batch_complete"] is True, f"E3 批 {batch} 未完成"
            assert res["delivery_complete"] is True
        assert out["e3"]["d2_claim_ok"] is True
        assert out["e3"]["d2_keys"] == 16
        assert len(out["e3"]["batches"]) == 3
        assert all(b["batch_complete"] is True
                   for b in out["e3"]["batches"])
    finally:
        _evidence_cleanup_new_dirs(before)


def test_run_evidence_validates_derived_ids_before_writes(monkeypatch):
    """bind7 阻断（矩阵 58）：合法 64 字符原始 ID 会派生 81 字符的 E1 ID
    ——派生 ID 的校验必须在任何目录创建/种子片写入之前（零写盘即拒）。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    before = _evidence_root_snapshot()
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    long_id = "B" * 64  # 合法原始 ID；派生 E1 ID 81 字符必拒
    try:
        with pytest.raises(ValueError):
            run_fixed.run_evidence(long_id, sig)
        assert _evidence_root_snapshot() == before  # 派生 ID 校验前零写盘
    finally:
        _evidence_cleanup_new_dirs(before)


def test_run_rehearsal_validates_run_id_before_mkdir(monkeypatch):
    """bind7 阻断（矩阵 58）：run_rehearsal 不得把用户原始 ID 直接拼入
    路径并建目录——先校验再建；证据/彩排输出全部走写前隔离。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)

    class _RehearsalProbe(RuntimeError):
        pass

    def _stub(*a, **k):
        raise _RehearsalProbe("fill_missing 被探针替换")

    monkeypatch.setattr(runner, "fill_missing", _stub)
    out_root = run_fixed.fixed_out_root()
    before = {str(p) for p in out_root.rglob("*")} if out_root.is_dir() \
        else set()
    try:
        with pytest.raises(ValueError):
            run_fixed.run_rehearsal("bad/id")
        after = {str(p) for p in out_root.rglob("*")} if out_root.is_dir() \
            else set()
        assert before == after  # 校验失败前零建目录
    finally:
        after = {str(p) for p in out_root.rglob("*")} if out_root.is_dir() \
            else set()
        for name in sorted(after - before):
            p = Path(name)
            if p.is_dir() and p.parent == out_root:
                shutil.rmtree(p, ignore_errors=True)


# ===========================================================================
# codex 审核①第八次绑定（对 a7a13ea）——阻断项反例先红（行 21/44/55/57/58）
# ===========================================================================


def _four_field_failed():
    """普通失败 rep 的四字段资源（fill_missing 失败封存形态）。"""
    return {"status": "failed", "wall_seconds": 0.2,
            "peak_tracemalloc_bytes": 512, "output_bytes": 0,
            "error": "RuntimeError('普通失败（注入）')"}


def _release_claim(out, path):
    """测试夹具：为一张在盘片登记**完整认领链** intent → attest → release
    （绑定十轮起正式写端只从已有 attest 生成 release、链核与已核库存只认
    有前驱同名同摘要 attest 的发布行——夹具与正式写端同规；attest 行按片
    内容手工构造，不经过 `_attest_entries`——同组如有 planted 重叠片时枚举
    会按"拒绝歧义/重叠"拒，夹具须能精确登记指定片）。"""
    from t234 import run_fixed
    path = Path(path)
    payload = runner.load_shard(path)
    meta = payload["meta"]
    sid = meta.get("scenario")
    stage = meta.get("stage")
    keys = sorted(run_fixed._shard_attempt_keys(payload))
    run_fixed._append_intent(out, sid, stage, keys)
    run_fixed._append_attest(out, [{
        "shard": path.name, "sha256": payload["sha256"], "scenario": sid,
        "stage": stage,
        "keys": sorted(int(k) for k in payload["records"]),
        "failed_keys": sorted(int(r) for r in meta.get("failed_reps") or []),
        "attempt_keys": keys}])
    run_fixed._append_checkpoint(out, [{"shard": path.name,
                                        "sha256": payload["sha256"]}])


def _claim_all_seeded(out):
    """测试夹具：为目录中每个（条件, 阶段）组的全部在盘片补
    intent → attest → release 认领链（绑定八轮·矩阵 21 的完整认领依据）。"""
    from t234 import run_fixed
    groups: dict = {}
    for path in sorted(Path(out).glob("shard-*.json")):
        meta = runner.load_shard(path)["meta"]
        groups.setdefault((meta.get("scenario"), meta.get("stage")),
                          []).append(path)
    for (sid, stage) in sorted(groups, key=lambda kv: (str(kv[0]), kv[1])):
        keys = sorted({int(k) for p in groups[(sid, stage)]
                       for k in run_fixed._shard_attempt_keys(
                           runner.load_shard(p))})
        run_fixed._append_intent(out, sid, stage, keys)
        run_fixed._append_attest(out, run_fixed._attest_entries(
            out, sid, stage, keys))
        run_fixed._append_checkpoint(out, run_fixed._release_entries_for_intent(
            out, sid, stage, keys))


# ---------------------------------------------------------- 矩阵 21：认领依据


def test_bind8_attest_requires_full_attempt_keys_within_intent(tmp_path):
    """bind8 阻断（矩阵 21）：`_attest_entries` 只要求成功键非空且 ⊆ 请求——
    请求 {0} 时，成功 {0}、另含意图之外失败键 {1} 的片也能被认领。认领
    候选必须按**完整尝试键集合**筛选（成功键、失败键都不得越出意图键），
    且 planted 片保持在盘、真正覆盖候选枚举路径（不在调用前删除）。"""
    from t234 import run_fixed
    keys = [0]
    run_fixed._append_intent(tmp_path, "S-3", 1, keys)
    legit = runner.run_scenario_rep("S-3", 0)
    p1 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: legit},
                            resources={"0": _four_field_ok()})
    # 同片另含意图之外的失败键 1（fill 命名、自哈希自洽、成功键 ⊆ 请求）
    forged_payload = runner._build_shard_payload(
        "S-3", 1, 0, 2, {0: legit},
        {"0": _four_field_ok(), "1": _four_field_failed()}, [1])
    planted = runner._write_payload(
        tmp_path / "shard-S-3-stage1-fill-00000-00002-001.json",
        forged_payload)
    assert planted.is_file()  # planted 片保持在盘——候选枚举真实覆盖它
    entries = run_fixed._attest_entries(tmp_path, "S-3", 1, keys)
    names = [e["shard"] for e in entries]
    assert planted.name not in names  # 完整尝试键 {0,1} 越出意图 {0}——不得认领
    assert p1.name in names           # 合法片照常认领


def test_bind8_driver_attests_pure_failure_shard(tmp_path, monkeypatch):
    """bind8 阻断（矩阵 21）：最后一个待补 rep 普通失败时 `fill_missing`
    正常封存失败片并返回，驱动不得因成功键为空漏记 attest——失败片也要有
    认领依据（attest 记录其完整键集与摘要），重启不得把自己生成的片当
    无依据片拒。"""
    from t234 import run_fixed
    keys = [0]
    run_fixed._append_intent(tmp_path, "S-3", 1, keys)

    def _boom(sid, rep):
        raise RuntimeError("普通失败（非封存类，注入）")

    monkeypatch.setattr(runner, "run_scenario_rep", _boom)
    recs = runner.fill_missing(tmp_path, "S-3", stage=1, missing=keys)
    assert recs == {}  # 无成功键——失败片已封存（fill_missing 正常返回）
    monkeypatch.undo()
    failure_shards = [p for p in tmp_path.glob("shard-S-3-stage1-*.json")
                      if not runner.load_shard(p)["records"]]
    assert len(failure_shards) == 1  # 失败片在盘（records 空、failed_reps=[0]）
    # 驱动序列：内容确定后登记认领 → 发布
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, keys))
    entries = run_fixed._release_entries_for_intent(tmp_path, "S-3", 1, keys)
    assert [e["shard"] for e in entries] == [failure_shards[0].name]
    run_fixed._append_checkpoint(tmp_path, entries)
    adopted = run_fixed._checkpoint_adopted_shards(tmp_path, {})
    assert failure_shards[0].name in adopted  # 失败片获认领接纳
    run_fixed._scan_run_directory(tmp_path)  # 重启对账：不得把失败片当无依据片拒


def test_bind8_scan_rejects_planted_shards_without_checkpoint(tmp_path):
    """bind8 阻断（矩阵 21）：首批无 manifest 且 `checkpoint.jsonl` 整个
    缺失时认领覆盖检查直接跳过——身份、指纹与资源自洽的预置片不得进入
    正式运行（无认领依据即拒）。"""
    from t234 import run_fixed
    out = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: out},
                       resources={"0": _four_field_ok()})
    assert not (tmp_path / "checkpoint.jsonl").exists()
    with pytest.raises(RuntimeError, match="认领|依据|检查点"):
        run_fixed._scan_run_directory(tmp_path)


# ---------------------------------------------------------- 矩阵 44：manifest 恢复


def test_bind8_manifest_resume_scans_whole_directory_inner_identity(
        tmp_path, monkeypatch):
    """bind8 阻断（矩阵 44）：有 manifest 的恢复走 `resume_plan`（核登记
    摘要、键、指纹和停止记录），却没对全目录执行与首批扫描同一套内层身份
    与资源核验——已登记的 P1 第一段片外键 0、内层 rep=1、摘要与逐 rep
    指纹均按该内容正确计算时，恢复另一条件仍可先开始新 rep。修后：有
    manifest 的恢复在首个新 rep 前对全目录做同一套核验。"""
    from t234 import run_fixed
    env = runner.run_scenario_rep("P1", 0)
    bad = dict(env)
    bad["records"] = [dict(env["records"][0])]
    bad["records"][0]["rep"] = 1  # 内层 rep 与外层键不符（内容自洽）
    p = runner.write_shard(tmp_path, "P1", stage=1, rep_lo=0, rep_hi=1,
                           records={0: bad},
                           resources={0: _four_field_ok()})
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    man = runner.build_manifest(tmp_path, commit="f" * 40, run_id="rid",
                                signature_sha256=sig)
    assert p.name in man["shards"]  # 登记、自哈希与逐 rep 指纹均自洽
    runner.write_manifest(tmp_path, man)
    with pytest.raises(Exception, match="内层|身份|rep"):
        run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", sig)


# ---------------------------------------------------------- 矩阵 55：A-2 类型严格


def test_bind8_diagnostic_type_strict_x_and_n_pairs(tmp_path):
    """bind8 阻断（矩阵 55）：日均核验先对逐对 `x` 与日计数 `n_pairs` 取
    `int()`——x=0.75、d=0、n_pairs=1 与 x=1、d=1、n_pairs=1.9 都被判封存；
    x=2（整数但越出 {−1,0,1}）也曾按"好明细"放行。修后：类型严格——
    `x` ∈ {−1,0,1}（布尔拒）、`n_pairs` 为正整数且等于逐对计数、`t`/`day`
    严格整数——非整值即 `detail_sealed=False`。四个子例各用独立子目录，
    按全 200 键播种（其余 rep 为好明细）。"""
    from t234 import run_fixed
    base = runner.run_scenario_rep("A2-1000", 0)
    good_pairs = [{"t": 10, "c": 12, "hour": 13, "distance": 2, "x": 1},
                  {"t": 20, "c": 18, "hour": 17, "distance": 2, "x": -1}]
    good_agg = [{"day": 10, "d": 1.0, "n_pairs": 1},
                {"day": 20, "d": -1.0, "n_pairs": 1}]
    clean = {k: _a2_env_forged(base, k, pairs=good_pairs, agg=good_agg,
                               retained=2)
             for k in runner.rep_range("A2-1000", 1)}
    cases = {
        "x-float": _a2_env_forged(
            base, 0,
            pairs=[{"t": 10, "c": 12, "hour": 13, "distance": 2, "x": 0.75}],
            agg=[{"day": 10, "d": 0.0, "n_pairs": 1}], retained=1),
        "npairs-float": _a2_env_forged(
            base, 0,
            pairs=[{"t": 10, "c": 12, "hour": 13, "distance": 2, "x": 1}],
            agg=[{"day": 10, "d": 1.0, "n_pairs": 1.9}], retained=1),
        "x-out-of-range": _a2_env_forged(
            base, 0,
            pairs=[{"t": 10, "c": 12, "hour": 13, "distance": 2, "x": 2}],
            agg=[{"day": 10, "d": 2.0, "n_pairs": 1}], retained=1),
        "ok": _a2_env_forged(base, 0, pairs=good_pairs, agg=good_agg,
                             retained=2),
    }
    for name, env in cases.items():
        d = tmp_path / name
        d.mkdir()
        envs = dict(clean)
        envs[0] = env
        runner.write_shard(d, "A2-1000", stage=1, rep_lo=0,
                           rep_hi=len(envs), records=envs,
                           resources={k: _four_field_ok() for k in envs})
        res = run_fixed._run_diagnostic(d, "A2-1000",
                                        runner.gen.SCENARIOS["A2-1000"])
        diag = res["entry"]["diagnostic"]
        if name == "ok":
            assert diag["detail_sealed"] is True  # 好明细（x ∈ {−1,0,1}）可复核
        else:
            assert diag["detail_sealed"] is False, name
            assert 0 in diag["incomplete_detail_reps"], name


# ------------------------------------------------- 矩阵 57：读端与收官


def test_bind8_d2_readside_recomputes_conclusion_from_sources(tmp_path):
    """bind8 阻断（矩阵 57-1a）：读端核来源片存在、摘要相符、片头条件正确
    后直接返回账本三个结论字段——没有核来源是否覆盖获准的 500/1,000 或
    200 键，也没用来源重算核对结论；`line_sha256` 能发现单改 verdict，不能
    证明 verdict 由来源算出。16 个条件各只有 rep 0 的来源不得给出全域
    PASS claim。"""
    from t234 import gates as t234gates
    from t234 import run_fixed
    d2 = sorted(t234gates.D2_MUST_SET)
    for sid in d2:
        spec = runner.gen.SCENARIOS[sid]
        if spec.role == "neg":
            env = run_fixed._forge_neg_env(sid, 0, h=spec.h)
        else:
            env = run_fixed._forge_pos_env(sid, 0, h=spec.h,
                                           h1_rejected=True,
                                           retained=spec.planned_n or 200)
        runner.write_shard(tmp_path, sid, stage=1, rep_lo=0, rep_hi=1,
                           records={0: env},
                           resources={"0": _four_field_ok()})
    rows1 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2[:11]}
    rows2 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2[11:]}
    run_fixed._append_d2_rows(tmp_path, 1, rows1)
    run_fixed._append_d2_rows(tmp_path, 2, rows2)
    # 父版：读回成功、十六键齐、claim=True（阻断）——修后：来源覆盖不足/
    # 重算不符即拒
    with pytest.raises(RuntimeError, match="来源|覆盖|重算|键集"):
        run_fixed._load_d2_rows(tmp_path)


def test_bind8_d2_readside_rejects_duplicate_condition_keys_in_raw_json(
        tmp_path):
    """bind8 阻断（矩阵 57-1b）：同一 JSON `rows` 内重名条件在
    `json.loads` 时已被末值覆盖，后面的重复检查只能看到一个——重名条件
    必须在解析层（object_pairs_hook）就拒。手写一行账本：rows 内 "P4"
    出现两次（PASS 与 FAIL_power），line_sha256 按解析后末值（FAIL_power）
    计算——父版末值覆盖后一切检查照旧通过。"""
    from t234 import run_fixed
    _d2_pos_seed(tmp_path)
    rows = {sid: {"complete": True, "verdict": "PASS", "signout": "allowed",
                  "source": {p.name: runner.load_shard(p)["sha256"]
                             for p in sorted(tmp_path.glob(
                                 f"shard-{sid}-stage*.json"))}}
            for sid in ("P4", "P6", "P16", "P20", "P25")}
    body_last = {"batch": 2,
                 "rows": {**rows, "P4": dict(rows["P4"],
                                             verdict="FAIL_power")}}
    line_sha = hashlib.sha256(
        run_fixed._canonical_line(body_last)).hexdigest()
    p4_pass = json.dumps(rows["P4"], ensure_ascii=False, sort_keys=True)
    p4_fail = json.dumps(body_last["rows"]["P4"], ensure_ascii=False,
                         sort_keys=True)
    others = ", ".join(
        json.dumps(sid) + ": " +
        json.dumps(rows[sid], ensure_ascii=False, sort_keys=True)
        for sid in ("P6", "P16", "P20", "P25"))
    raw = ('{"batch": 2, "rows": {"P4": ' + p4_pass + ", " + others +
           ', "P4": ' + p4_fail + '}, "line_sha256": "' + line_sha + '"}')
    with open(tmp_path / run_fixed.D2_ROWS_FILE, "a", encoding="utf-8") as fh:
        fh.write(raw + "\n")
    with pytest.raises(RuntimeError, match="重复"):
        run_fixed._load_d2_rows(tmp_path)


def test_bind8_final_total_check_verifies_approved_keys_and_finality(
        tmp_path, monkeypatch):
    """bind8 阻断（矩阵 57-2）：收官 `delivered_conditions` 对每个条件只
    要求一张可读、阶段 1 或 2、records 非空的片——56 个历史条件各留一张
    1 rep 非空片时，父版收官总核返回 missing=[] 并宣告批次完成（D2 十六
    行也齐）。修后：收官必须从同身份已核片核回每个条件的**获准键集**与
    **角色终局**（合法 FAIL/NA 仍可交付），未核回的条件点名、批次不算
    完成。D2 的 11+5 条与第三批派工的 A2-1000 按获准键集全量播种（账本
    重算要求），其余 56 条各 1 rep（父版即算交付的漏洞面）。"""
    from t234 import gates as t234gates
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    # run_batch 的运行目录是 out_root 下的 `<commit>-<run_id>` 子目录——
    # 预置片、认领链与账本都落在这个**确切目录**（与 run_batch 同目录）。
    d = tmp_path / f"{commit}-BIND8TOTAL-01"
    d.mkdir(parents=True)
    d2_neg = sorted(sid for sid in t234gates.D2_MUST_SET
                    if runner.gen.SCENARIOS[sid].role == "neg")
    d2_pos = sorted(sid for sid in t234gates.D2_MUST_SET
                    if runner.gen.SCENARIOS[sid].role != "neg")
    assert len(d2_neg) == 11 and len(d2_pos) == 5
    fully_seeded = set(d2_neg) | set(d2_pos) | {"A2-1000"}
    for sid in d2_neg:
        spec = runner.gen.SCENARIOS[sid]
        run_fixed._seed_stage(
            d, sid, 1, runner.rep_range(sid, 1),
            lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
    for sid in d2_pos:
        spec = runner.gen.SCENARIOS[sid]
        run_fixed._seed_stage(
            d, sid, 1, runner.rep_range(sid, 1),
            lambda s, r, sp=spec: run_fixed._forge_pos_env(
                s, r, h=sp.h, h1_rejected=True, retained=sp.planned_n))
    run_fixed._seed_stage(d, "A2-1000", 1, runner.rep_range("A2-1000", 1),
                          run_fixed._forge_a2_env)
    onerep = []
    for sid in sorted(runner.gen.SCENARIOS):
        if sid in fully_seeded:
            continue
        spec = runner.gen.SCENARIOS[sid]
        if spec.role == "neg":
            forge = (lambda s, r, sp=spec: run_fixed._forge_neg_env(
                s, r, h=sp.h))
        else:
            forge = (lambda s, r, sp=spec: run_fixed._forge_pos_env(
                s, r, h=sp.h, h1_rejected=True, retained=sp.planned_n))
        run_fixed._seed_stage(d, sid, 1, [0], forge)
        onerep.append(sid)
    assert len(onerep) == len(runner.gen.SCENARIOS) - 17 == 56
    _claim_all_seeded(d)  # 绑定八轮·矩阵 21：全部在盘片须有认领依据
    rows1 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2_neg}
    rows2 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2_pos}
    run_fixed._append_d2_rows(d, 1, rows1)
    run_fixed._append_d2_rows(d, 2, rows2)
    res = run_fixed.run_batch(3, "BIND8TOTAL-01", sig, out_root=tmp_path)
    # 父版：56 张 1 rep 非空片全部被计作交付 → batch_complete=True（阻断）
    assert res["batch_complete"] is False  # 修后：未核回获准键集/终局即不算完成
    named = "; ".join(res["reasons"])
    assert "delivery_unverified" in named
    assert "C1-200" in named and "N0-200" in named  # 点名 1 rep 条件（前 12 个）
    for sid in ("N2-200-b3", "P4", "A2-1000"):  # 全量已核条件不得误伤
        assert sid not in named
    assert res["delivery_complete"] is True  # 旧口径（按片存在）不变


# ---------------------------------------------------------- 矩阵 58：彩排隔离


def test_bind8_rehearsal_dir_disjoint_from_formal_run_id(monkeypatch):
    """bind8 阻断（矩阵 58）：彩排 `run_rehearsal("X")` 与正式批
    `run_id="X-rehearsal"` 都用 `runs/<commit>-X-rehearsal`——彩排写出
    前三个 S-3 rep 后、写 manifest 前中断，正式入口即遇行 21 的无检查点
    接纳路径；反向彩排也可能向正式目录写片。修后：彩排目录收在独立子根，
    与任何正式 run_id 目录不相交（探针只核路径运算：fill_missing 换成
    探针，彩排建目录后立即中断）。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)

    class _RehearsalProbe(RuntimeError):
        pass

    def _stub(*a, **k):
        raise _RehearsalProbe("fill_missing 被探针替换")

    monkeypatch.setattr(runner, "fill_missing", _stub)
    root = run_fixed.fixed_out_root()
    before = {str(p) for p in root.rglob("*")} if root.is_dir() else set()
    try:
        with pytest.raises(_RehearsalProbe):
            run_fixed.run_rehearsal("BIND8R")
        after = {str(p) for p in root.rglob("*")} if root.is_dir() else set()
        new_dirs = sorted(Path(x) for x in after - before
                          if Path(x).is_dir())
        assert new_dirs, "彩排探针应在建目录后中断"
        formal = root / f"{commit}-BIND8R-rehearsal"
        rehearsal_sub = root / "rehearsal"
        for d in new_dirs:
            if d == rehearsal_sub:
                continue  # 独立彩排子根本身（修后新出现，预期）
            # 彩排目录收在独立子根下、不与任何正式 run_id 目录重合
            #（父版彩排目录恰为 formal——阻断）
            assert d != formal, d
            assert d.parent == rehearsal_sub, d
        assert not formal.exists()  # 正式身份目录未被彩排触碰
    finally:
        # 绑定九轮（非阻断清理修正）：本次新建的嵌套彩排目录按**确切路径**
        # 清理——rehearsal/ 子根可能早已存在，旧 finally 只清输出根直属的
        # 新目录，会留下 rehearsal/<commit>-BIND8R（同根复跑时 before/after
        # 无差、new_dirs=[] 而失败）。
        shutil.rmtree(root / "rehearsal" / f"{commit}-BIND8R",
                      ignore_errors=True)
        after = {str(p) for p in root.rglob("*")} if root.is_dir() else set()
        for name in sorted(after - before):
            p = Path(name)
            if p.is_dir() and p.parent == root:
                shutil.rmtree(p, ignore_errors=True)


# ===========================================================================
# codex 审核①第九次绑定（对 d07938f）——剩余三项阻断反例先红（行 21a/57-1/57-2）
# ===========================================================================


def _write_raw_checkpoint_line(out, line):
    """测试夹具：按正确 prev 链位手工追加一条检查点原始行（键列表等字段
    原样入账——用于账本键类型/键集语义的反例构造）。"""
    from t234 import run_fixed
    lines = run_fixed._read_lines(out, run_fixed.CHECKPOINT_FILE)
    prev = (hashlib.sha256(run_fixed._canonical_line(lines[-1])).hexdigest()
            if lines else "genesis")
    with open(Path(out) / run_fixed.CHECKPOINT_FILE, "a",
              encoding="utf-8") as fh:
        fh.write(json.dumps(dict(line, prev=prev), ensure_ascii=False,
                            sort_keys=True) + "\n")


def test_bind9_recovery_rejects_non_integer_ledger_keys(tmp_path):
    """bind9 阻断（矩阵 21a）：恢复端对账本键先取 `int()`——attest 登记
    `attempt_keys=[0.75]`、实际片键 {0}，`int(0.75)==0` 使链核与采纳核均
    判为匹配；意图行的键同样无人核。修后：账本键列表（意图 keys、认领
    keys/failed_keys/attempt_keys）类型严格——非 int、bool、字符串一律
    拒，不经 int() 折算。四个子例各用独立子目录（float/字符串/意图行三个
    为判别红；bool 子例父版碰巧以"键集不符"拒绝，属回归红）。"""
    from t234 import run_fixed
    legit = runner.run_scenario_rep("S-3", 0)
    cases = {
        "float-attest": ([0], [0.75]),   # 判别红：int(0.75)==0 放行
        "str-attest": ([0], ["0"]),      # 判别红：int("0")==0 放行
        "bool-attest": ([0], [True]),    # 回归红：int(True)==1 键集不符拒
        "float-intent": ([0.5], [0]),    # 判别红：意图行键无人核
    }
    for name, (intent_keys, attempts) in cases.items():
        d = tmp_path / name
        d.mkdir()
        _write_raw_checkpoint_line(d, {"kind": "intent", "scenario": "S-3",
                                       "stage": 1, "keys": intent_keys})
        p1 = runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                                records={0: legit},
                                resources={"0": _four_field_ok()})
        _write_raw_checkpoint_line(d, {
            "kind": "attest", "scenario": "S-3", "stage": 1,
            "shard": p1.name, "sha256": runner.load_shard(p1)["sha256"],
            "keys": [0], "failed_keys": [], "attempt_keys": attempts})
        with pytest.raises(RuntimeError, match="非整数|键|21a"):
            run_fixed._verify_checkpoint_chain(d)
        with pytest.raises(RuntimeError, match="非整数|键|21a"):
            run_fixed._checkpoint_adopted_shards(d, {})


def test_bind9_attest_keys_must_match_preceding_intent(tmp_path):
    """bind9 阻断（矩阵 21a）：恢复端跳过认领行与意图行的语义核验——
    `intent(keys=[0])` 前驱哈希正确，下一条认领行与实际片都记键 [1]：
    `_verify_checkpoint_chain` 只比认领与片（互相一致），首批认领覆盖核
    也承认这张片。修后：认领必须回核前驱对应意图行的条件/阶段/键集——
    完整尝试键越出意图键集即拒。"""
    from t234 import run_fixed
    run_fixed._append_intent(tmp_path, "S-3", 1, [0])
    env = runner.run_scenario_rep("S-3", 1)
    p1 = runner._write_payload(
        tmp_path / "shard-S-3-stage1-fill-00001-00002-001.json",
        runner._build_shard_payload("S-3", 1, 1, 2, {1: env},
                                    {"1": _four_field_ok()}, []))
    _write_raw_checkpoint_line(tmp_path, {
        "kind": "attest", "scenario": "S-3", "stage": 1, "shard": p1.name,
        "sha256": runner.load_shard(p1)["sha256"],
        "keys": [1], "failed_keys": [], "attempt_keys": [1]})
    # 判别点（父版链核、采纳核与首批覆盖核均放行——红）
    with pytest.raises(RuntimeError, match="意图|键集|21a|认领"):
        run_fixed._verify_checkpoint_chain(tmp_path)
    with pytest.raises(RuntimeError, match="意图|键集|21a|认领"):
        run_fixed._checkpoint_adopted_shards(tmp_path, {})
    with pytest.raises(RuntimeError, match="意图|键集|21a|认领"):
        run_fixed._scan_run_directory(tmp_path)


def test_bind9_attest_rejects_same_attempt_key_unreleased_twins(tmp_path):
    """bind9 阻断（矩阵 21a 写端证据边界）：两张未发布片完整尝试键都为
    {0}、内容不同——父版权枚举助手把两张都列为认领候选（随后一起登记、
    一起发布）。修后：**拒绝歧义**（RuntimeError）——认领行是"片名+自
    哈希+键集"的证据绑定，键集相同而内容不同即无法证明哪张是真实补片
    结果；恢复端则只认与 attest 摘要相符的那一张（配套用例钉住）。"""
    from t234 import run_fixed
    run_fixed._append_intent(tmp_path, "S-3", 1, [0])
    legit = runner.run_scenario_rep("S-3", 0)
    p1 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: legit},
                            resources={"0": _four_field_ok()})
    forged = dict(legit, pair_table_sha="f" * 64)
    twin = runner._write_payload(
        tmp_path / "shard-S-3-stage1-fill-00000-00001-002.json",
        runner._build_shard_payload("S-3", 1, 0, 1, {0: forged},
                                    {"0": _four_field_ok()}, []))
    assert p1.is_file() and twin.is_file()  # 两张都在盘、都未发布
    # 判别点（父版两张都列为候选——红）
    with pytest.raises(RuntimeError, match="歧义|同键|认领"):
        run_fixed._attest_entries(tmp_path, "S-3", 1, [0])


def test_bind9_recovery_adopts_only_attested_twin(tmp_path):
    """bind9（矩阵 21a 配套钉住）：恢复端对"同完整键、内容不同"的两张片
    只认与 attest 登记摘要相符的那一张——另一张不在任何认领/发布行内，
    首批对账按"无认领依据"拒绝（正例/回归绿：父版与修后行为一致）。"""
    from t234 import run_fixed
    run_fixed._append_intent(tmp_path, "S-3", 1, [0])
    legit = runner.run_scenario_rep("S-3", 0)
    p1 = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: legit},
                            resources={"0": _four_field_ok()})
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, [0]))
    run_fixed._append_checkpoint(
        tmp_path, run_fixed._release_entries_for_intent(tmp_path, "S-3",
                                                        1, [0]))
    forged = dict(legit, pair_table_sha="f" * 64)
    twin = runner._write_payload(
        tmp_path / "shard-S-3-stage1-fill-00000-00001-002.json",
        runner._build_shard_payload("S-3", 1, 0, 1, {0: forged},
                                    {"0": _four_field_ok()}, []))
    adopted = run_fixed._checkpoint_adopted_shards(tmp_path, {})
    assert p1.name in adopted and twin.name not in adopted
    with pytest.raises(RuntimeError, match="认领|依据|无认领"):
        run_fixed._scan_run_directory(tmp_path)  # 双胞胎片无认领依据


def test_bind9_d2_source_must_be_in_registered_inventory(tmp_path):
    """bind9 阻断（矩阵 57-1）：读端直接使用账本指定的来源片——只核文件
    在盘、摘要相符、片头是同一条件，再对该文件重算；没有把片名与摘要核回
    **本次运行的已核库存**（检查点 release 登记）。同条件、同样完整 200 键
    的未登记副本（检出 200/200 → PASS）可替代已登记正式片（检出 0/200 →
    FAIL_power）支撑全域 PASS claim。修后：来源不在已核库存即拒；已登记
    正式片的合法 FAIL_power 行仍可交付（正例，独立子目录）。"""
    from t234 import run_fixed
    sids = ("P4", "P6", "P16", "P20", "P25")
    d_attack = tmp_path / "unregistered-copy"
    d_attack.mkdir()
    _d2_pos_seed(d_attack, sids)
    # P4 已登记正式片改播种为检出 0/200（FAIL_power——合法可交付终局）
    (d_attack / "shard-P4-stage1-00000-00200.json").unlink()
    keys4 = runner.rep_range("P4", 1)
    assert len(keys4) == 200
    envs4 = {k: run_fixed._forge_pos_env("P4", k, h=1, h1_rejected=False,
                                         retained=82) for k in keys4}
    p4 = runner.write_shard(d_attack, "P4", stage=1, rep_lo=0, rep_hi=200,
                            records=envs4,
                            resources={k: _four_field_ok() for k in keys4})
    # 未登记副本：同条件、同样完整 200 键、检出 200/200（PASS、普通文件名）
    copy_envs = {k: run_fixed._forge_pos_env("P4", k, h=1, h1_rejected=True,
                                             retained=82) for k in keys4}
    copy = runner._write_payload(
        d_attack / "shard-P4-stage1-fill-00000-00200-777.json",
        runner._build_shard_payload(
            "P4", 1, 0, 200, copy_envs,
            {str(k): _four_field_ok() for k in keys4}, []))
    # 已核库存 = 检查点 release 登记行：只登记五张正式片（副本不登记）
    for sid in sids:
        for p in runner.list_shards(d_attack, sid, 1):
            if p.name != copy.name:
                _release_claim(d_attack, p)
    assert runner.load_shard(p4)["sha256"] != \
        runner.load_shard(copy)["sha256"]
    rows = {}
    for sid in sids:
        src = {p.name: runner.load_shard(p)["sha256"]
               for p in runner.list_shards(d_attack, sid, 1)
               if p.name != copy.name}
        rows[sid] = {"complete": True, "verdict": "PASS",
                     "signout": "allowed", "source": src}
    rows["P4"] = {"complete": True, "verdict": "PASS", "signout": "allowed",
                  "source": {copy.name: runner.load_shard(copy)["sha256"]}}
    body = {"batch": 2, "rows": rows}
    line = dict(body, line_sha256=hashlib.sha256(
        run_fixed._canonical_line(body)).hexdigest())
    with open(d_attack / run_fixed.D2_ROWS_FILE, "a",
              encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
    # 判别点（父版读回 P4=PASS——副本满足"在盘/摘要/片头/重算"全部既有核）
    with pytest.raises(RuntimeError, match="库存|来源|登记"):
        run_fixed._load_d2_rows(d_attack)
    # 正例（独立子目录）：已登记正式片（检出 0/200）+ 合法 FAIL_power 行
    # → 可交付（重算一致，不被来源库存核误伤）
    d_legal = tmp_path / "registered-fail"
    d_legal.mkdir()
    _d2_pos_seed(d_legal, sids)
    (d_legal / "shard-P4-stage1-00000-00200.json").unlink()
    envs4f = {k: run_fixed._forge_pos_env("P4", k, h=1, h1_rejected=False,
                                          retained=82) for k in keys4}
    p4f = runner.write_shard(d_legal, "P4", stage=1, rep_lo=0, rep_hi=200,
                             records=envs4f,
                             resources={k: _four_field_ok() for k in keys4})
    for sid in sids:
        for p in runner.list_shards(d_legal, sid, 1):
            _release_claim(d_legal, p)
    assert p4f.name == "shard-P4-stage1-00000-00200.json"
    rows_legal = {sid: {"complete": True, "verdict": "PASS",
                        "signout": "allowed"} for sid in sids}
    rows_legal["P4"] = {"complete": True, "verdict": "FAIL_power",
                        "signout": "allowed"}
    run_fixed._append_d2_rows(d_legal, 2, rows_legal)
    merged = run_fixed._load_d2_rows(d_legal)
    assert merged["P4"]["verdict"] == "FAIL_power"
    assert merged["P4"]["complete"] is True


def test_bind9_read_end_flags_unapproved_stage2_na_case(tmp_path):
    """bind9 阻断（矩阵 57-2）：写端 `_run_neg` 对未经 extend 批准的第二段
    强制 complete=False（统计门外，`test_negative_na_with_unapproved_stage2`
    钉住），读端 `_recompute_condition_conclusion` 的镜像分支漏了这一步——
    S-6 首段 500 rep 全部结构不可检（na）+ 盘上完整未批准第二段：父版读端
    complete=True/NA_capacity/n_keys=1000（收官可计作已核回）。修后读端与
    写端同一完成规则：complete=False。"""
    from t234 import run_fixed
    d = tmp_path / "na-stage2"
    d.mkdir()
    envs1 = {k: _fake_env("S-6", k, rejected=False, struct=True)
             for k in range(500)}
    runner.write_shard(d, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records=envs1,
                       resources={k: _four_field_ok() for k in range(500)})
    envs2 = {500 + k: _fake_env("S-6", 500 + k) for k in range(500)}
    runner.write_shard(d, "S-6", stage=2, rep_lo=500, rep_hi=1000,
                       records=envs2,
                       resources={500 + k: _four_field_ok()
                                  for k in range(500)})
    paths = (runner.list_shards(d, "S-6", 1)
             + runner.list_shards(d, "S-6", 2))
    got = run_fixed._recompute_condition_conclusion(d, "S-6", paths)
    assert got["complete"] is False  # 判别点（父版 True is False——红）
    assert got["verdict"] == "NA_capacity"
    assert got["n_keys"] == 1000


def test_bind9_read_end_flags_unapproved_stage2_failure_only(tmp_path):
    """bind9 阻断（矩阵 57-2）：首段 PASS、第二段只有一次普通失败、零个
    成功键——写端仍判未完成（completion_reason 兜底 unapproved_stage2_
    keys、complete=False），父版读端却得到 complete=True/PASS/n_keys=500。
    修后读端与写端同一完成规则：存在未经批准的第二段尝试即 complete=False。"""
    from t234 import run_fixed
    d = tmp_path / "pass-stage2fail"
    d.mkdir()
    envs1 = {k: _fake_env("S-6", k) for k in range(500)}
    runner.write_shard(d, "S-6", stage=1, rep_lo=0, rep_hi=500,
                       records=envs1,
                       resources={k: _four_field_ok() for k in range(500)})
    fail_payload = runner._build_shard_payload("S-6", 2, 500, 501, {},
                                               {"500": _four_field_failed()},
                                               [500])
    p2 = runner._write_payload(
        d / "shard-S-6-stage2-fill-00500-00501-001.json", fail_payload)
    paths = runner.list_shards(d, "S-6", 1) + [p2]
    got = run_fixed._recompute_condition_conclusion(d, "S-6", paths)
    assert got["complete"] is False  # 判别点（父版 True is False——红）
    assert got["verdict"] == "PASS"
    assert got["n_keys"] == 500


def test_bind9_final_total_check_names_unapproved_stage2_condition(
        tmp_path, monkeypatch):
    """bind9 阻断（矩阵 57-2 收官端）：第三批收官 73 条总核经
    `_recompute_condition_conclusion` 逐条件核回获准键集与角色终局——非
    D2 的可追加负条件 N0-200 首段 500 rep 全部结构不可检（na）、盘上有
    未经批准的完整第二段：父版读端 complete=True/NA_capacity（合法终局）
    → 总核不点名、条件被计作已核回；写端对同一盘面判 complete=False。
    修后读端同规则 → 总核点名 N0-200、批次不算完成（批末 D2 与 manifest
    先于 batch_complete，第三批独立核回这条规则）。"""
    from t234 import gates as t234gates
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    d = tmp_path / f"{commit}-BIND9TOTAL-01"
    d.mkdir(parents=True)
    d2_neg = sorted(sid for sid in t234gates.D2_MUST_SET
                    if runner.gen.SCENARIOS[sid].role == "neg")
    d2_pos = sorted(sid for sid in t234gates.D2_MUST_SET
                    if runner.gen.SCENARIOS[sid].role != "neg")
    for sid in d2_neg:
        spec = runner.gen.SCENARIOS[sid]
        run_fixed._seed_stage(
            d, sid, 1, runner.rep_range(sid, 1),
            lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
    for sid in d2_pos:
        spec = runner.gen.SCENARIOS[sid]
        run_fixed._seed_stage(
            d, sid, 1, runner.rep_range(sid, 1),
            lambda s, r, sp=spec: run_fixed._forge_pos_env(
                s, r, h=sp.h, h1_rejected=True, retained=sp.planned_n))
    run_fixed._seed_stage(d, "A2-1000", 1, runner.rep_range("A2-1000", 1),
                          run_fixed._forge_a2_env)
    # N0-200（非 D2、可追加负条件）：首段 500 rep 全部结构不可检（na）+
    # 未经批准的完整第二段
    envs1 = {k: _fake_env("N0-200", k, rejected=False, struct=True)
             for k in range(500)}
    runner.write_shard(d, "N0-200", stage=1, rep_lo=0, rep_hi=500,
                       records=envs1,
                       resources={k: _four_field_ok() for k in range(500)})
    envs2 = {500 + k: _fake_env("N0-200", 500 + k) for k in range(500)}
    runner.write_shard(d, "N0-200", stage=2, rep_lo=500, rep_hi=1000,
                       records=envs2,
                       resources={500 + k: _four_field_ok()
                                  for k in range(500)})
    fully = set(d2_neg) | set(d2_pos) | {"A2-1000", "N0-200"}
    onerep = []
    for sid in sorted(runner.gen.SCENARIOS):
        if sid in fully:
            continue
        spec = runner.gen.SCENARIOS[sid]
        if spec.role == "neg":
            forge = (lambda s, r, sp=spec: run_fixed._forge_neg_env(
                s, r, h=sp.h))
        else:
            forge = (lambda s, r, sp=spec: run_fixed._forge_pos_env(
                s, r, h=sp.h, h1_rejected=True, retained=sp.planned_n))
        run_fixed._seed_stage(d, sid, 1, [0], forge)
        onerep.append(sid)
    assert len(onerep) == len(runner.gen.SCENARIOS) - 18 == 55
    _claim_all_seeded(d)  # 绑定八轮·矩阵 21：全部在盘片须有认领依据
    rows1 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2_neg}
    rows2 = {sid: {"complete": True, "verdict": "PASS",
                   "signout": "allowed"} for sid in d2_pos}
    run_fixed._append_d2_rows(d, 1, rows1)
    run_fixed._append_d2_rows(d, 2, rows2)
    res = run_fixed.run_batch(3, "BIND9TOTAL-01", sig, out_root=tmp_path)
    assert res["batch_complete"] is False
    named = "; ".join(res["reasons"])
    assert "delivery_unverified" in named
    # 判别点（父版 N0-200 被 complete=True/NA_capacity 计作已核回——红）
    assert "N0-200" in named
    for sid in ("N2-200-b3", "P4", "A2-1000"):  # 全量已核条件不得误伤
        assert sid not in named
    assert res["delivery_complete"] is True  # 旧口径（按片存在）不变


# ===========================================================================
# codex 审核①第十次绑定（对 8460439）——三个必关反例 + 孤立 release 先红
# ===========================================================================


def test_bind10_overlap_partial_attempt_keys_rejected(tmp_path):
    """bind10 阻断（矩阵 21a，裁决反例一·认领重叠）：同一意图下两张未发布
    片的完整尝试键**部分重叠**——真片成功 150–198、封存普通失败 199（完整
    尝试键 {150…199}），fill 返回后、认领枚举前另有一张只报 {199} 成功的
    片在盘。父版权拒"完整键集相等"，部分重叠时枚举器把两张都列为候选、
    发布选择器也列出两张；按这些条目组成检查点后链核/采纳核也放行——外来
    成功记录被认领，被真片封存为失败的 rep 199 计成成功。修后：**同一意图
    行下认领片的完整尝试键两两不相交**——枚举端拒绝登记（RuntimeError），
    链核与采纳核对同意图行下重叠的认领行拒绝（一次意图授权只尝试每个
    rep 一次；互不重叠的多片与后续新意图的原键重试另行钉住）。"""
    from t234 import run_fixed
    keys = list(range(150, 200))
    run_fixed._append_intent(tmp_path, "S-3", 1, keys)
    legit = {k: runner.run_scenario_rep("S-3", k) for k in range(150, 199)}
    p_true = runner.write_shard(
        tmp_path, "S-3", stage=1, rep_lo=150, rep_hi=200, records=legit,
        resources={**{str(k): _four_field_ok() for k in range(150, 199)},
                   "199": _four_field_failed()},
        failed_reps=[199])
    env199 = runner.run_scenario_rep("S-3", 199)
    foreign = runner._write_payload(
        tmp_path / "shard-S-3-stage1-fill-00199-00200-001.json",
        runner._build_shard_payload("S-3", 1, 199, 200, {199: env199},
                                    {"199": _four_field_ok()}, []))
    assert p_true.is_file() and foreign.is_file()  # 两张都在盘、都未发布
    # 判别点①（父版两张都列为候选——红）：枚举器不得列出部分重叠的两张
    with pytest.raises(RuntimeError, match="重叠|候选|认领"):
        run_fixed._attest_entries(tmp_path, "S-3", 1, keys)
    # 判别点②③（父版放行——红）：按枚举/发布选择器会列出的两条认领行
    # 组成检查点后，链核与采纳核都必须拒绝同意图行下的重叠认领
    run_fixed._append_attest(tmp_path, [
        {"shard": p_true.name, "sha256": runner.load_shard(p_true)["sha256"],
         "scenario": "S-3", "stage": 1, "keys": list(range(150, 199)),
         "failed_keys": [199], "attempt_keys": list(range(150, 200))},
        {"shard": foreign.name,
         "sha256": runner.load_shard(foreign)["sha256"],
         "scenario": "S-3", "stage": 1, "keys": [199], "failed_keys": [],
         "attempt_keys": [199]}])
    with pytest.raises(RuntimeError, match="重叠|认领|21a"):
        run_fixed._verify_checkpoint_chain(tmp_path)
    with pytest.raises(RuntimeError, match="重叠|认领|21a"):
        run_fixed._checkpoint_adopted_shards(tmp_path, {})


def test_bind10_disjoint_multi_shard_and_new_intent_retry_stay_legal(tmp_path):
    """bind10 配套钉住（矩阵 21a，父版与修后行为一致——非判别红）：①同一
    意图行下**互不重叠**的合法多片照常一起认领、一起发布、链核/采纳核放行；
    ②后续**新意图行**下的原键重试合法——旧失败片（已发布）与新成功片各自
    绑定自己的意图行，一次意图授权只尝试每个 rep 一次的口径不误伤原键
    续算（方案 §5.4）。"""
    from t234 import run_fixed
    envs = {k: runner.run_scenario_rep("S-3", k) for k in (0, 1, 2)}
    # ① 互不重叠的多片共用同一意图
    run_fixed._append_intent(tmp_path, "S-3", 1, [0, 1, 2])
    pa = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: envs[0]},
                            resources={"0": _four_field_ok()})
    pb = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=1, rep_hi=3,
                            records={1: envs[1], 2: envs[2]},
                            resources={"1": _four_field_ok(),
                                       "2": _four_field_ok()})
    entries = run_fixed._attest_entries(tmp_path, "S-3", 1, [0, 1, 2])
    assert [e["shard"] for e in entries] == [pa.name, pb.name]
    run_fixed._append_attest(tmp_path, entries)
    run_fixed._append_checkpoint(tmp_path, run_fixed._release_entries_for_intent(
        tmp_path, "S-3", 1, [0, 1, 2]))
    run_fixed._verify_checkpoint_chain(tmp_path)
    assert set(run_fixed._checkpoint_adopted_shards(tmp_path, {})) \
        == {pa.name, pb.name}
    # ② 新意图行下的原键重试（独立子目录；旧失败片已发布 → 补算成功片
    # 认领不歧义）
    d2 = tmp_path / "retry"
    d2.mkdir()
    run_fixed._append_intent(d2, "S-3", 1, [0])
    fail_payload = runner._build_shard_payload(
        "S-3", 1, 0, 1, {}, {"0": _four_field_failed()}, [0])
    pf = runner._write_payload(
        d2 / "shard-S-3-stage1-fill-00000-00001-001.json", fail_payload)
    run_fixed._append_attest(d2, run_fixed._attest_entries(d2, "S-3", 1, [0]))
    run_fixed._append_checkpoint(d2, run_fixed._release_entries_for_intent(
        d2, "S-3", 1, [0]))
    run_fixed._append_intent(d2, "S-3", 1, [0])  # 新意图行（重试授权）
    runner.fill_missing(d2, "S-3", stage=1, missing=[0])
    run_fixed._append_attest(d2, run_fixed._attest_entries(d2, "S-3", 1, [0]))
    run_fixed._append_checkpoint(d2, run_fixed._release_entries_for_intent(
        d2, "S-3", 1, [0]))
    run_fixed._verify_checkpoint_chain(d2)
    inv = run_fixed._registered_shard_inventory(d2)
    assert pf.name in inv and len(inv) == 2


def test_bind10_numeric_attempt_indices_checked_before_conversion(tmp_path):
    """bind10 阻断（矩阵 21a，裁决反例一·片内数值截断）：片内数值型尝试
    索引先经 int() 截断再与严格整数账本比对——`failed_reps=[-0.75]` 与
    资源键 `" 0"`（sealed_stop）都经 int() 折算成 rep 0，账本（意图/attest）
    记整数 0 时链核、未发布片采纳核与阶段清单全部放行，阶段清单报
    `failed_attempts=[0]`/`stopped_keys=[0]`——伪造出从未发生过的 rep 0
    尝试。修后：**数值数组在转换前核原值**（failed_reps 逐项严格整数、
    stop_records rep 严格整数、records 键与资源键规范整数字符串），两个
    子例各用独立子目录。"""
    from t234 import run_fixed

    def _resealed(payload):
        payload.pop("sha256", None)
        payload["sha256"] = hashlib.sha256(
            runner._canonical_bytes(payload)).hexdigest()
        return payload

    # 子例一：failed_reps=[-0.75] + 资源键 "0"（failed 状态，与截断值一致）
    d1 = tmp_path / "float-failed"
    d1.mkdir()
    payload1 = runner._build_shard_payload(
        "S-3", 1, 0, 1, {}, {"0": _four_field_failed()}, [])
    payload1["meta"]["failed_reps"] = [-0.75]  # 直接改 meta 后重封自哈希
    p1 = runner._write_payload(
        d1 / "shard-S-3-stage1-fill-00000-00001-001.json", _resealed(payload1))
    run_fixed._append_intent(d1, "S-3", 1, [0])
    run_fixed._append_attest(d1, [{
        "shard": p1.name, "sha256": runner.load_shard(p1)["sha256"],
        "scenario": "S-3", "stage": 1, "keys": [], "failed_keys": [0],
        "attempt_keys": [0]}])
    with pytest.raises((ValueError, RuntimeError), match="整数|原值|21a"):
        runner.stage_inventory(d1, "S-3", 1)  # 不得报 failed_attempts=[0]
    with pytest.raises(RuntimeError, match="整数|原值|21a"):
        run_fixed._verify_checkpoint_chain(d1)
    with pytest.raises(RuntimeError, match="整数|原值|21a"):
        run_fixed._checkpoint_adopted_shards(d1, {})
    # 子例二：sealed_stop 资源键 " 0"（别名字符串）+ stop_records rep 0
    d2 = tmp_path / "alias-resource"
    d2.mkdir()
    base2 = runner._build_shard_payload("S-3", 1, 0, 1, {}, {}, [])
    base2["meta"]["resources"] = {" 0": dict(_four_field_failed(),
                                             status="sealed_stop",
                                             reason="deterministic_error")}
    base2["meta"]["stop_records"] = [{"rep": 0,
                                      "reason": "deterministic_error",
                                      "detail": "注入"}]
    p2 = runner._write_payload(
        d2 / "shard-S-3-stage1-fill-00000-00001-002.json",
        _resealed(base2))
    run_fixed._append_intent(d2, "S-3", 1, [0])
    run_fixed._append_attest(d2, [{
        "shard": p2.name, "sha256": runner.load_shard(p2)["sha256"],
        "scenario": "S-3", "stage": 1, "keys": [], "failed_keys": [],
        "attempt_keys": [0]}])
    with pytest.raises((ValueError, RuntimeError), match="整数|规范|原值|21a"):
        runner.stage_inventory(d2, "S-3", 1)  # 不得报 stopped_keys=[0]
    with pytest.raises(RuntimeError, match="整数|规范|原值|21a"):
        run_fixed._verify_checkpoint_chain(d2)
    with pytest.raises(RuntimeError, match="整数|规范|原值|21a"):
        run_fixed._checkpoint_adopted_shards(d2, {})


def test_bind10_resume_completes_pending_release_after_attest_gap(
        tmp_path, monkeypatch):
    """bind10 阻断（矩阵 21a/57-1，裁决反例二）：合法的 attest → release
    中断不能靠重发原命令恢复——最后一张真片写完 attest 后进程在追加
    release 前中止；重启时 `_complete_stage` 见 missing=[] 直接返回，
    release 永远不写，已核库存缺片，批末对同一条合法交付行报「D2 账本
    来源片不在本次运行已核库存」，同一身份再跑仍无发布机会。修后：恢复
    核验通过后**幂等补写**待发布的认领（再决定是否补 rep）；第二次恢复
    不得产生新行（幂等）。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    keys = list(range(50))
    envs = {k: runner.run_scenario_rep("S-3", k) for k in keys}
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=50,
                           records=envs,
                           resources={k: _four_field_ok() for k in keys})
    run_fixed._append_intent(tmp_path, "S-3", 1, keys)
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, keys))
    man = runner.build_manifest(tmp_path, commit=commit, run_id="rid",
                                signature_sha256=sig)
    runner.write_manifest(tmp_path, man)
    lines0 = run_fixed._read_lines(tmp_path, run_fixed.CHECKPOINT_FILE)
    assert not [ln for ln in lines0 if ln.get("kind") == "release"]
    # 重启（重发原命令）：恢复核验通过 → 幂等补写待发布 release
    run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", sig)
    lines = run_fixed._read_lines(tmp_path, run_fixed.CHECKPOINT_FILE)
    rels = [ln for ln in lines if ln.get("kind") == "release"]
    assert [ln["shard"] for ln in rels] == [p.name]  # 判别点（父版空——红）
    run_fixed._verify_checkpoint_chain(tmp_path)  # 补写后链核通过
    assert p.name in run_fixed._registered_shard_inventory(tmp_path)
    # 同一身份再跑：幂等（不再产生新行）
    n_before = len(run_fixed._read_lines(tmp_path, run_fixed.CHECKPOINT_FILE))
    run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", sig)
    assert len(run_fixed._read_lines(tmp_path, run_fixed.CHECKPOINT_FILE)) \
        == n_before


def test_bind10_same_window_failure_gap_refill_without_ambiguity(
        tmp_path, monkeypatch):
    """bind10 阻断（矩阵 21a，裁决反例二·同窗口全失败块）：50 键块全部
    普通失败、attest 写完后在同一窗口中断，重启按原键补算成功后，旧失败
    片（attest 已写、release 未写）与新成功片的完整尝试键相同——父版枚举
    触发「认领歧义」，原键续算被卡死。修后：恢复核验通过后先幂等补发布
    旧失败片，再补 rep——枚举时它已不在未发布候选里，旧失败片与新成功片
    的关系 = **先后两条意图行各授权一次尝试**（上条用例钉住幂等性，本条
    钉住原键补算不再被判歧义，方案 §5.4 的原键续算保住）。"""
    from t234 import run_fixed
    commit = "f" * 40
    real_rep = runner.run_scenario_rep
    monkeypatch.setattr(runner, "run_identity", lambda: commit)

    def _boom(sid, rep):
        raise RuntimeError("普通失败（非封存类，注入）")

    run_fixed._append_intent(tmp_path, "S-3", 1, [0])
    monkeypatch.setattr(runner, "run_scenario_rep", _boom)
    recs = runner.fill_missing(tmp_path, "S-3", stage=1, missing=[0])
    assert recs == {}  # 失败片已封存（fill_missing 正常返回）
    monkeypatch.setattr(runner, "run_scenario_rep", real_rep)
    pf = next(p for p in tmp_path.glob("shard-S-3-stage1-*.json")
              if not runner.load_shard(p)["records"])
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, [0]))
    man = runner.build_manifest(tmp_path, commit=commit, run_id="rid",
                                signature_sha256=sig)
    runner.write_manifest(tmp_path, man)
    # 重启：恢复核验通过 → 补发布旧失败片 → 原键补算成功片
    run_fixed._resume_checkpoint(tmp_path, ["S-3"], "rid", sig)
    run_fixed._append_intent(tmp_path, "S-3", 1, [0])  # 新意图行（原键重试）
    runner.fill_missing(tmp_path, "S-3", stage=1, missing=[0])
    # 判别点（父版「认领歧义」RuntimeError——红）：旧失败片已补发布，
    # 补算片照常认领、发布
    run_fixed._append_attest(tmp_path, run_fixed._attest_entries(
        tmp_path, "S-3", 1, [0]))
    run_fixed._append_checkpoint(tmp_path, run_fixed._release_entries_for_intent(
        tmp_path, "S-3", 1, [0]))
    run_fixed._verify_checkpoint_chain(tmp_path)
    inv = run_fixed._registered_shard_inventory(tmp_path)
    assert pf.name in inv and len(inv) == 2


def test_bind10_orphan_release_rejected(tmp_path):
    """bind10 阻断（矩阵 57-1·G4c 并入运行前关闭）：无前驱匹配 attest 的
    **孤立 release** 行能给副本登记身份——父版链核与已核库存两处均放行。
    正式写端只从已有 attest 生成 release；链核须核对每条 release 的前驱
    同名、同摘要 attest 存在且相符，否则拒；已核库存（D2 读端来源归属的
    依据）同样只认有认领依据的发布行。正例（独立子目录）：attest →
    release 的合法链照常放行。"""
    from t234 import run_fixed
    legit = runner.run_scenario_rep("S-3", 0)
    p = runner.write_shard(tmp_path, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: legit},
                           resources={"0": _four_field_ok()})
    run_fixed._append_checkpoint(tmp_path, [
        {"shard": p.name, "sha256": runner.load_shard(p)["sha256"]}])
    # 判别点①②③（父版放行——红）：链核、已核库存、首批对账三处都须拒
    with pytest.raises(RuntimeError, match="孤立|attest|登记"):
        run_fixed._verify_checkpoint_chain(tmp_path)
    with pytest.raises(RuntimeError, match="孤立|attest|登记"):
        run_fixed._registered_shard_inventory(tmp_path)
    with pytest.raises(RuntimeError, match="孤立|attest|登记"):
        run_fixed._scan_run_directory(tmp_path)
    # 正例（独立子目录）：合法认领链不受影响
    d2 = tmp_path / "legit"
    d2.mkdir()
    p2 = runner.write_shard(d2, "S-3", stage=1, rep_lo=0, rep_hi=1,
                            records={0: legit},
                            resources={"0": _four_field_ok()})
    run_fixed._append_intent(d2, "S-3", 1, [0])
    run_fixed._append_attest(d2, run_fixed._attest_entries(d2, "S-3", 1, [0]))
    run_fixed._append_checkpoint(d2, run_fixed._release_entries_for_intent(
        d2, "S-3", 1, [0]))
    run_fixed._verify_checkpoint_chain(d2)
    assert p2.name in run_fixed._registered_shard_inventory(d2)
    run_fixed._scan_run_directory(d2)


def test_bind10_d2_row_must_list_all_registered_sources(tmp_path):
    """bind10 阻断（矩阵 57-1/57-2，裁决反例三）：D2 行能漏列已登记的
    第二段改变全域主张——N2-200-b3 首段 500 键完整且 PASS，第二段只有一次
    未经批准的普通失败、零成功键（两段都有匹配的 intent/attest/release，
    链核与目录扫描通过）。给重算函数全部登记片得 `False, PASS, n_keys=
    500`；仅在 D2 行的 source 中省去第二段片并重封行哈希，逐行核验接受
    `True, PASS`——`d2_claim_ok` 由 False 变 True。修后：读端**独立取得
    该条件的已核来源**并核「行里列全了」——漏列任一在盘片（含零成功键的
    片）即拒。对照（独立子目录）：行列全两段、三结论 (False, PASS,
    allowed) 照常读回（合法写路径不误伤）。"""
    from t234 import run_fixed
    d2_neg = sorted(run_fixed._d2_expected_conditions(1))
    assert len(d2_neg) == 11

    def _seed_all(d):
        for sid in d2_neg:
            spec = runner.gen.SCENARIOS[sid]
            run_fixed._seed_stage(
                d, sid, 1, runner.rep_range(sid, 1),
                lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
        runner._write_payload(
            d / "shard-N2-200-b3-stage2-fill-00500-00501-001.json",
            runner._build_shard_payload(
                "N2-200-b3", 2, 500, 501, {},
                {"500": _four_field_failed()}, [500]))
        _claim_all_seeded(d)  # 两段都有 intent → attest → release

    d = tmp_path / "omit-stage2"
    d.mkdir()
    _seed_all(d)
    # 两态基线：给全部登记片 → (False, PASS, n_keys=500)
    paths_all = (runner.list_shards(d, "N2-200-b3", 1)
                 + runner.list_shards(d, "N2-200-b3", 2))
    got = run_fixed._recompute_condition_conclusion(d, "N2-200-b3", paths_all)
    assert (got["complete"], got["verdict"], got["n_keys"]) \
        == (False, "PASS", 500)
    # 攻击：仅在 N2-200-b3 行的 source 省去第二段片，重封行哈希
    rows = {}
    for sid in d2_neg:
        row = {"complete": True, "verdict": "PASS", "signout": "allowed"}
        if sid != "N2-200-b3":
            row["source"] = run_fixed._d2_row_sources(d, sid)
        rows[sid] = row
    s1 = runner.list_shards(d, "N2-200-b3", 1)[0]
    rows["N2-200-b3"]["source"] = {s1.name: runner.load_shard(s1)["sha256"]}
    body = {"batch": 1, "rows": rows}
    line = dict(body, line_sha256=hashlib.sha256(
        run_fixed._canonical_line(body)).hexdigest())
    with open(d / run_fixed.D2_ROWS_FILE, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
    # 判别点（父版逐行核验接受 True/PASS——红）：读端必须核「行里列全了」
    with pytest.raises(RuntimeError, match="来源|列全|遗漏|登记"):
        run_fixed._load_d2_rows(d)
    # 对照（独立子目录）：行列全两段、三结论取 (False, PASS, allowed)
    d2c = tmp_path / "full-sources"
    d2c.mkdir()
    _seed_all(d2c)
    rows_full = {sid: {"complete": True, "verdict": "PASS",
                       "signout": "allowed"} for sid in d2_neg}
    rows_full["N2-200-b3"] = {"complete": False, "verdict": "PASS",
                              "signout": "allowed"}
    run_fixed._append_d2_rows(d2c, 1, rows_full)  # source 由写端全量绑定
    merged = run_fixed._load_d2_rows(d2c)
    assert merged["N2-200-b3"]["complete"] is False
    assert merged["N2-200-b3"]["verdict"] == "PASS"


# ===========================================================================
# codex 审核①第十一次绑定（对 6ec76ee）——两项阻断反例先红（行 21a/57-1）
# ===========================================================================


def test_bind11_failed_manifest_resume_releases_nothing_before_reconciliation(
        tmp_path, monkeypatch):
    """bind11 阻断一（矩阵 21a/57-1，裁决①）：有 manifest 时，失败的恢复
    会**先推进正式库存再对账拒绝**——attest 已写、release 未写的真片在
    `_resume_checkpoint` 里先被幂等补发布（追加式检查点留下发布凭据），
    之后 `resume_plan` 才因原 manifest 对账失败抛错。三个对照都应
    「先对账拒绝、零发布」：①盘上另有一张自洽、未登记的外来片（resume
    报「磁盘出现原 manifest 未登记的分片」）；②原 manifest 的 run_id
    不符；③原 manifest 对**待发布片本身**登记了不同摘要。修后：先用已核
    attest 在内存中构造候选库存，完成原 manifest 的全部 resume_plan 对账，
    再幂等补发布——被判身份或摘要不符的恢复**零追加**。合法恢复正例
    （attest → release 中断可恢复、幂等）由 bind10 用例钉住，不得回退。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    env0 = runner.run_scenario_rep("S-3", 0)
    env1 = runner.run_scenario_rep("S-3", 1)

    def _pending_true_shard(d):
        p = runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                               records={0: env0},
                               resources={"0": _four_field_ok()})
        run_fixed._append_intent(d, "S-3", 1, [0])
        run_fixed._append_attest(d, run_fixed._attest_entries(d, "S-3", 1, [0]))
        return p

    # 子例①（主对照）：manifest 先落盘（登记 0 片）→ 真片 attest 窗口 +
    # 一张内容自洽、未登记的外来片（成功键 {1}，与 {0} 无重复完成键）
    d1 = tmp_path / "extra-unregistered"
    d1.mkdir()
    man = runner.build_manifest(d1, commit=commit, run_id="rid",
                                signature_sha256=sig)
    runner.write_manifest(d1, man)
    _pending_true_shard(d1)
    runner.write_shard(d1, "S-3", stage=1, rep_lo=1, rep_hi=2,
                       records={1: env1}, resources={"1": _four_field_ok()})
    n0 = len(run_fixed._read_lines(d1, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(runner.ProtocolMismatchError, match="未登记"):
        run_fixed._resume_checkpoint(d1, ["S-3"], "rid", sig)
    # 判别点（父版红：对账拒绝前已为真片补了 1 条 release）
    lines = run_fixed._read_lines(d1, run_fixed.CHECKPOINT_FILE)
    assert len(lines) == n0
    assert not [ln for ln in lines if ln.get("kind") == "release"]

    # 子例②（对照）：原 manifest 的 run_id 不符——同样先对账拒绝、零发布
    d2 = tmp_path / "run-id-mismatch"
    d2.mkdir()
    man2 = runner.build_manifest(d2, commit=commit, run_id="rid",
                                 signature_sha256=sig)
    runner.write_manifest(d2, man2)
    _pending_true_shard(d2)
    runner.write_shard(d2, "S-3", stage=1, rep_lo=1, rep_hi=2,
                       records={1: env1}, resources={"1": _four_field_ok()})
    n2 = len(run_fixed._read_lines(d2, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(runner.ProtocolMismatchError, match="run_id"):
        run_fixed._resume_checkpoint(d2, ["S-3"], "other", sig)
    lines2 = run_fixed._read_lines(d2, run_fixed.CHECKPOINT_FILE)
    assert len(lines2) == n2
    assert not [ln for ln in lines2 if ln.get("kind") == "release"]

    # 子例③（对照）：原 manifest 对待发布片本身登记了不同摘要（无外来片
    # ——摘要核先于一切补发布）
    d3 = tmp_path / "wrong-digest"
    d3.mkdir()
    p3 = _pending_true_shard(d3)
    man3 = runner.build_manifest(d3, commit=commit, run_id="rid",
                                 signature_sha256=sig)
    man3["shards"] = {p3.name: {"sha256": "0" * 64, "keys": [0]}}
    runner.write_manifest(d3, man3)
    n3 = len(run_fixed._read_lines(d3, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(runner.ProtocolMismatchError,
                       match="摘要与原 manifest 登记不一致"):
        run_fixed._resume_checkpoint(d3, ["S-3"], "rid", sig)
    lines3 = run_fixed._read_lines(d3, run_fixed.CHECKPOINT_FILE)
    assert len(lines3) == n3
    assert not [ln for ln in lines3 if ln.get("kind") == "release"]


def test_bind11_d2_expected_sources_come_from_registered_claims(tmp_path):
    """bind11 阻断二（矩阵 57-1/57-2，裁决②）：D2「应列全集」不能只来自
    文件名前缀——已登记（intent → attest → release 完整认领链、片头明确
    登记该条件/阶段、摘要相符）、但文件名不匹配条件前缀的第二段片可被
    漏列并改变全域主张。同一盘面同一检查点：行列全部登记片 → 从来源重算
    `(False, PASS, allowed)`（500 成功键）→ 读端必须**接受**并按全部尝试
    重算；只列首段片 → 重算 `(True, PASS, allowed)` → 读端必须**拒绝**
    （省掉已登记片）。父版读端按前缀 glob 取全集，方向恰好相反（拒绝列
    全行、接受漏列行）——两条都判别。修后：读端按已核 attest 登记的条件
    关联 release，取得该条件**全部登记片**并入应列全集（在盘前缀枚举
    保留：未登记的前缀植入片照样使行不可列全，fail-closed 不回退）；无关
    JSON（未登记、非前缀名）的现有处理不变。"""
    from t234 import run_fixed
    d2_neg = sorted(run_fixed._d2_expected_conditions(1))
    assert len(d2_neg) == 11

    def _seed_all(d):
        for sid in d2_neg:
            spec = runner.gen.SCENARIOS[sid]
            run_fixed._seed_stage(
                d, sid, 1, runner.rep_range(sid, 1),
                lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
        # 第二段只有一次未获准普通失败、零成功键；**片名不含 stage2 段**
        # （非前缀名），但片头明确登记 N2-200-b3 / stage 2
        runner._write_payload(
            d / "shard-N2-200-b3-extra-00500-00501.json",
            runner._build_shard_payload(
                "N2-200-b3", 2, 500, 501, {},
                {"500": _four_field_failed()}, [500]))
        _claim_all_seeded(d)  # 全部前缀名片：intent → attest → release
        # 错名片走完整认领链（片头条件/阶段与认领行一致，语义核可过）
        bad = d / "shard-N2-200-b3-extra-00500-00501.json"
        _release_claim(d, bad)

    base = tmp_path / "base"
    base.mkdir()
    _seed_all(base)
    # 前提自证（codex 复算的盘面）：链核通过；错名片已登记（已核库存 12
    # 张 = 11 张首段 + 1 张错名第二段）；首批全目录扫描通过（有认领依据
    # + 全目录内层核）；前缀 glob 恰好漏掉它
    run_fixed._verify_checkpoint_chain(base)
    inv = run_fixed._registered_shard_inventory(base)
    bad_name = "shard-N2-200-b3-extra-00500-00501.json"
    assert bad_name in inv and len(inv) == 12
    assert runner.list_shards(base, "N2-200-b3", 2) == []
    run_fixed._scan_run_directory(base)
    # 两态基线：全部登记片重算 (False, PASS, 500)；只列首段片 (True, PASS,
    # 500)——同一盘面，结论取决于是否列入错名第二段片
    d_all = [p for p in sorted(base.glob("shard-*.json"))
             if runner.load_shard(p)["meta"].get("scenario") == "N2-200-b3"]
    got = run_fixed._recompute_condition_conclusion(base, "N2-200-b3", d_all)
    assert (got["complete"], got["verdict"], got["n_keys"]) \
        == (False, "PASS", 500)
    got10 = run_fixed._recompute_condition_conclusion(
        base, "N2-200-b3", runner.list_shards(base, "N2-200-b3", 1))
    assert (got10["complete"], got10["verdict"], got10["n_keys"]) \
        == (True, "PASS", 500)

    def _variant(name, row_n2):
        d = tmp_path / name
        shutil.copytree(base, d)
        rows = {}
        for sid in d2_neg:
            row = {"complete": True, "verdict": "PASS", "signout": "allowed"}
            if sid != "N2-200-b3":
                row["source"] = run_fixed._d2_row_sources(d, sid)
            rows[sid] = row
        rows["N2-200-b3"] = dict(row_n2)
        body = {"batch": 1, "rows": rows}
        line = dict(body, line_sha256=hashlib.sha256(
            run_fixed._canonical_line(body)).hexdigest())
        with open(d / run_fixed.D2_ROWS_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True)
                     + "\n")
        return d

    s1 = runner.list_shards(base, "N2-200-b3", 1)[0]
    src_full = {s1.name: runner.load_shard(s1)["sha256"],
                bad_name: inv[bad_name]}
    # ① 行列全部登记片、三结论取重算值 (False, PASS, allowed)——读端必须
    # 接受（父版红：报「行列 2 片、该条件在盘 1 片」）
    d_full = _variant("full", {"complete": False, "verdict": "PASS",
                               "signout": "allowed", "source": src_full})
    merged = run_fixed._load_d2_rows(d_full)
    assert merged["N2-200-b3"]["complete"] is False
    assert merged["N2-200-b3"]["verdict"] == "PASS"
    # ② 行只列首段片、三结论取漏列后的重算值 (True, PASS, allowed)——
    # 读端必须拒绝（父版红：接受漏列行、全域主张由 False 变 True）
    d_omit = _variant("omit", {"complete": True, "verdict": "PASS",
                               "signout": "allowed",
                               "source": {s1.name: src_full[s1.name]}})
    with pytest.raises(RuntimeError, match="来源|不完整|列全|应列|登记"):
        run_fixed._load_d2_rows(d_omit)
    # ③ 行列全部登记片、但三结论谎报 (True, PASS, allowed)——读端必须按
    # 全部尝试**重算**核对结论（父版红：拒在「列全」门、未到结论门）
    d_true = _variant("full-true", {"complete": True, "verdict": "PASS",
                                    "signout": "allowed",
                                    "source": dict(src_full)})
    with pytest.raises(RuntimeError, match="结论与来源重算不符"):
        run_fixed._load_d2_rows(d_true)


# ===========================================================================
# codex 审核①第十二次绑定（对 92b8843）——两项阻断反例先红（行 21a/57-1）
# ===========================================================================


def test_bind12_non_object_shards_container_rejected_before_reconciliation(
        tmp_path, monkeypatch):
    """bind12 阻断一（矩阵 21a，裁决原文反例）：原 manifest 的 `shards`
    写成合法 JSON 键值对数组 `[N, 错摘要登记]`、`[N, 真摘要登记]`（同名
    两项、完成键同为 {0}、盘上无外来片）时，父版 `ext["shards"] =
    dict(checkpoint.get("shards") or {})` 对重复片名**保留末值**——冲突
    摘要在原清单对账前消失，正式入口（`_resume_checkpoint`）通过检查点
    并追加 1 条 release；同一份原清单交给 `runner.resume_plan` 却以
    `TypeError: unhashable type: 'list'` 拒绝——两条路径一拒一过。修后：
    `_resume_checkpoint` 在**复制原清单登记之前**核落盘原 `shards` 的
    容器——必须为 JSON 对象（缺省视同空对象），键值对数组、列表、字符串
    等一律在任何追加前受控拒绝（不留下发布凭据）；`resume_plan` 一侧父版
    即拒——对同一份原清单两条路径同拒（同口径）。合法对象清单的正例钉住
    第十四轮行为不回退：首次恢复补 1 条待发布 release、二次恢复补 0 条。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    env0 = runner.run_scenario_rep("S-3", 0)

    def _pending_true_shard(d):
        # 已 attest、尚未 release 的 S-3 真片（成功键 {0}）——合法的
        # attest → release 中断窗口
        p = runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                               records={0: env0},
                               resources={"0": _four_field_ok()})
        run_fixed._append_intent(d, "S-3", 1, [0])
        run_fixed._append_attest(d, run_fixed._attest_entries(
            d, "S-3", 1, [0]))
        return p

    base = tmp_path / "base"
    base.mkdir()
    p = _pending_true_shard(base)
    true_sha = runner.load_shard(base / p.name)["sha256"]

    def _with_manifest(name, shards_value):
        # 同一盘面（真片 + intent/attest），只换原清单的 shards 表示
        d = tmp_path / name
        shutil.copytree(base, d)
        man = runner.build_manifest(d, commit=commit, run_id="rid",
                                    signature_sha256=sig)
        man["shards"] = shards_value
        runner.write_manifest(d, man)
        return d

    def _no_append(d, n_before):
        lines = run_fixed._read_lines(d, run_fixed.CHECKPOINT_FILE)
        assert len(lines) == n_before
        assert not [ln for ln in lines if ln.get("kind") == "release"]

    wrong = {"sha256": "0" * 64, "keys": [0]}
    truth = {"sha256": true_sha, "keys": [0]}

    # 子例①（裁决原文反例）：同名冲突键值对数组——正式入口父版通过检查点
    # 并为真片追加 1 条 release（红）；修后在任何追加前受控拒绝且行数不变
    d1 = _with_manifest("pair-array-conflict",
                        [[p.name, wrong], [p.name, truth]])
    n0 = len(run_fixed._read_lines(d1, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(RuntimeError, match="shards"):
        run_fixed._resume_checkpoint(d1, ["S-3"], "rid", sig)  # 判别点（父版红）
    _no_append(d1, n0)
    # 同一份原清单，`resume_plan` 一侧同样拒绝（**绑定十三次·阻断1 起**
    # 两入口共用 runner.manifest_shards_container：键值对数组在容器核受控
    # 拒绝——父版 resume_plan 一侧的裸 TypeError 由共用规则取代，两入口
    # 同拒的裁决口径不变）
    with pytest.raises(runner.ProtocolMismatchError, match="shards"):
        runner.resume_plan(d1, "S-3", stage=1,
                           expected_reps=runner.rep_range("S-3", 1),
                           manifest=runner.read_manifest(
                               d1 / "manifest.json"),
                           run_id="rid", signature_sha256=sig)

    # 子例②：无冲突的单项键值对数组同样按容器拒绝——manifest 格式要求
    # JSON 对象，不引入「须无损核对旧表示」的旁路（父版会转换后放行并追加）
    d2 = _with_manifest("pair-array-single", [[p.name, truth]])
    n2 = len(run_fixed._read_lines(d2, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(RuntimeError, match="shards"):
        run_fixed._resume_checkpoint(d2, ["S-3"], "rid", sig)
    _no_append(d2, n2)

    # 子例③：字符串容器同拒（dict(str) 一类意外异常不再可达）
    d3 = _with_manifest("string-container", p.name)
    n3 = len(run_fixed._read_lines(d3, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(RuntimeError, match="shards"):
        run_fixed._resume_checkpoint(d3, ["S-3"], "rid", sig)
    _no_append(d3, n3)

    # 子例④（正例对照，第十四轮行为不回退）：合法对象清单——首次恢复补
    # 1 条待发布 release、二次恢复补 0 条（幂等）
    d4 = _with_manifest("object-legal", {p.name: truth})
    run_fixed._resume_checkpoint(d4, ["S-3"], "rid", sig)
    lines4 = run_fixed._read_lines(d4, run_fixed.CHECKPOINT_FILE)
    assert [ln["shard"] for ln in lines4 if ln.get("kind") == "release"] \
        == [p.name]
    n4 = len(lines4)
    run_fixed._resume_checkpoint(d4, ["S-3"], "rid", sig)
    assert len(run_fixed._read_lines(d4, run_fixed.CHECKPOINT_FILE)) == n4


def test_bind12_d2_cross_prefix_shard_owned_by_registration_not_underlisted(
        tmp_path):
    """bind12 阻断二（矩阵 57-1/57-2，裁决原文反例·缩小规模）：已核登记给
    `N2-200-b3` 的片（片头/记录/摘要/认领条件一致指向 N2-200-b3 / stage 1）
    只因**文件名**取 `shard-N2-400-b3-stage1-fill-…` 而命中另一条件的规范
    前缀（名字与 N2-400-b3 自己的片名均不同）——父版读端把该片算进
    N2-400-b3 的「应列全集」：N2-400-b3 行列自己的登记片被拒「行列 1 片、
    应列 2 片」，把该片列入又被拒「属条件 'N2-200-b3'」——两个条件各自
    列全自己登记片的 D2 行不能同时读回（正确行被拒）。修后（读端方案
    延续）：`_load_d2_rows` 对命中本条件规范前缀的盘上文件区分「全局未
    登记」与「已核登记给另一条件」——后者不是本条件的欠列片，不进本条件
    应列全集；各条件按自己的登记片列全即读回 `complete=True, PASS,
    allowed`。中性错名片（不命中任何条件前缀）的三行对照由既有 bind11
    用例钉住；「全局未登记的前缀植入片仍拒」（§23 B8，fail-closed）与本
    用例的漏列拒、归属不符拒一并钉住不回退。注：该盘面不再能用
    `build_manifest` 出新清单（`shard_inventory` 因文件名与片头归属冲突
    拒绝——裁决原文已点名），登记归属以检查点认领链为准。"""
    from t234 import run_fixed
    d2_neg = sorted(run_fixed._d2_expected_conditions(1))
    assert len(d2_neg) == 11
    assert {"N2-200-b3", "N2-400-b3"} <= set(d2_neg)
    renamed = "shard-N2-400-b3-stage1-fill-00250-00500-001.json"

    def _seed_all(d):
        for sid in d2_neg:
            if sid == "N2-200-b3":
                continue
            spec = runner.gen.SCENARIOS[sid]
            run_fixed._seed_stage(
                d, sid, 1, runner.rep_range(sid, 1),
                lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
        spec = runner.gen.SCENARIOS["N2-200-b3"]
        # N2-200-b3 拆两片（多片条件）：0–249 规范名；250–499 写规范名后
        # **只改文件名**命中 N2-400-b3 规范前缀（片头/内容不动）
        run_fixed._seed_stage(d, "N2-200-b3", 1, list(range(250)),
                              lambda s, r: run_fixed._forge_neg_env(
                                  s, r, h=spec.h))
        run_fixed._seed_stage(d, "N2-200-b3", 1, list(range(250, 500)),
                              lambda s, r: run_fixed._forge_neg_env(
                                  s, r, h=spec.h))
        (d / "shard-N2-200-b3-stage1-00250-00500.json").rename(d / renamed)
        _claim_all_seeded(d)  # 前缀名片：intent → attest → release
        _release_claim(d, d / renamed)  # 改名片按片头登记给 N2-200-b3

    base = tmp_path / "base"
    base.mkdir()
    _seed_all(base)
    # 前提自证（裁决盘面）：链核通过；已核库存 12 张、改名片在册且归属
    # N2-200-b3；改名片命中 N2-400-b3 规范前缀、与其自己的片名不同；
    # N2-200-b3 的前缀 glob 只剩规范片；首批全目录扫描通过
    run_fixed._verify_checkpoint_chain(base)
    inv = run_fixed._registered_shard_inventory(base)
    assert len(inv) == 12 and renamed in inv
    assert {p.name for p in runner.list_shards(base, "N2-400-b3", 1)} == \
        {"shard-N2-400-b3-stage1-00000-00500.json", renamed}
    assert len(runner.list_shards(base, "N2-200-b3", 1)) == 1
    run_fixed._scan_run_directory(base)

    def _own_sources(d, sid):
        # 「本条件登记片」按内容片头取（本构造中与登记归属一致）：
        # N2-200-b3 → 规范片 + 改名片；N2-400-b3 → 只自己的规范片
        return {p.name: runner.load_shard(p)["sha256"]
                for p in sorted(d.glob("shard-*.json"))
                if runner.load_shard(p)["meta"].get("scenario") == sid}

    def _variant(name, fixup):
        d = tmp_path / name
        shutil.copytree(base, d)
        rows = {}
        for sid in d2_neg:
            row = {"complete": True, "verdict": "PASS", "signout": "allowed"}
            if sid not in ("N2-200-b3", "N2-400-b3"):
                row["source"] = run_fixed._d2_row_sources(d, sid)
            rows[sid] = row
        rows["N2-200-b3"] = {"complete": True, "verdict": "PASS",
                             "signout": "allowed",
                             "source": _own_sources(d, "N2-200-b3")}
        rows["N2-400-b3"] = {"complete": True, "verdict": "PASS",
                             "signout": "allowed",
                             "source": _own_sources(d, "N2-400-b3")}
        fixup(rows, d)
        body = {"batch": 1, "rows": rows}
        line = dict(body, line_sha256=hashlib.sha256(
            run_fixed._canonical_line(body)).hexdigest())
        with open(d / run_fixed.D2_ROWS_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False, sort_keys=True)
                     + "\n")
        return d

    # ①（判别红）：两条件各自列全自己登记片——读端必须同时读回（父版红：
    # N2-400-b3 行被拒「行列 1 片、该条件应列 2 片」——改名片被算进应列全集）
    d_ok = _variant("both-correct", lambda rows, d: None)
    merged = run_fixed._load_d2_rows(d_ok)
    assert merged["N2-200-b3"] == {"complete": True, "verdict": "PASS",
                                   "signout": "allowed"}
    assert merged["N2-400-b3"] == {"complete": True, "verdict": "PASS",
                                   "signout": "allowed"}

    # ②（漏列仍拒，不回退）：N2-200-b3 行只列前缀名片、漏登记的改名片
    # ——两个版本都必须拒（列全门）
    def _omit(rows, d):
        rows["N2-200-b3"]["source"] = {
            p.name: runner.load_shard(p)["sha256"]
            for p in runner.list_shards(d, "N2-200-b3", 1)}

    d_omit = _variant("omit-registered", _omit)
    with pytest.raises(RuntimeError, match="来源|不完整|列全|应列|登记"):
        run_fixed._load_d2_rows(d_omit)

    # ③（归属不符仍拒，不回退）：把改名片列进 N2-400-b3 行（前缀枚举恰好
    # 含它）——两个版本都必须拒在「属条件」（不得因修后全集剔除而放行）
    def _steal(rows, d):
        rows["N2-400-b3"]["source"] = run_fixed._d2_row_sources(
            d, "N2-400-b3")

    d_steal = _variant("steal-foreign", _steal)
    with pytest.raises(RuntimeError, match="属条件"):
        run_fixed._load_d2_rows(d_steal)

    # ④（§23 B8 不回退）：全局未登记的前缀植入片（无任何认领/发布登记）
    # ——N2-400-b3 行只列自己的登记片仍必须拒（该植入片照样使行不可列全）
    def _plant(rows, d):
        planted = runner._write_payload(
            d / "shard-N2-400-b3-stage1-fill-00500-00501-001.json",
            runner._build_shard_payload(
                "N2-400-b3", 1, 500, 501, {},
                {"500": _four_field_failed()}, [500]))
        assert planted.name not in inv  # 全局未登记（对照改名片在册）

    d_plant = _variant("unregistered-planted", _plant)
    with pytest.raises(RuntimeError, match="来源|不完整|列全|应列|登记"):
        run_fixed._load_d2_rows(d_plant)


# ===========================================================================
# codex 审核①第十三次绑定（对 20fe4c8，本轮起点 9ef6f1a）——两项绑定阻断
# ＋写端两项（规范行字节、登记驱动哈希）各带直接父版行为红测
# ===========================================================================


def _bind13_pending_true_shard(d, env0):
    """已 attest、尚未 release 的 S-3 真片（成功键 {0}）——合法的
    attest → release 中断窗口（bind13 manifest 各盘面共用）。"""
    from t234 import run_fixed
    p = runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                           records={0: env0},
                           resources={"0": _four_field_ok()})
    run_fixed._append_intent(d, "S-3", 1, [0])
    run_fixed._append_attest(d, run_fixed._attest_entries(d, "S-3", 1, [0]))
    return p


def test_bind13_manifest_explicit_null_shards_rejected_by_both_entries(
        tmp_path, monkeypatch):
    """bind13 阻断一（裁决反例）：落盘 `shards` 为**显式 JSON null**、同一
    张待发布真片（成功键 {0}、已有 intent/attest 的两行检查点）——父版
    正式入口的 `checkpoint.get("shards") is None` 把缺键与显式 null 合并：
    恢复通过且为真片补写 1 条 release（2 行变 3 行）；同一份清单原样交
    `resume_plan` 却拒（消息不含 shards）——同一原清单两个 API 一过一拒。
    修后：两入口共用 `runner.manifest_shards_container`——缺键可缺省、键
    在则值必须为 JSON 对象（null 一律拒），正式入口在任何追加前受控拒绝、
    检查点逐字节不变，`resume_plan` 同拒。真正缺键的正例（视同 {}）由
    `test_bind13_manifest_missing_key_and_reconciliation_controls_zero_append`
    钉住不回退。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    env0 = runner.run_scenario_rep("S-3", 0)
    base = tmp_path / "base"
    base.mkdir()
    _bind13_pending_true_shard(base, env0)
    d = tmp_path / "explicit-null"
    shutil.copytree(base, d)
    man = runner.build_manifest(d, commit=commit, run_id="rid",
                                signature_sha256=sig)
    man["shards"] = None
    runner.write_manifest(d, man)
    cp_before = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
    # 判别点（父版红：正式入口放行并为待发布真片补 1 条 release）
    with pytest.raises(RuntimeError, match="shards"):
        run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)
    assert (d / run_fixed.CHECKPOINT_FILE).read_bytes() == cp_before
    # 同一份原清单，`resume_plan` 一侧同拒（两入口共用同一规则、同点名
    # shards；父版以「磁盘出现原 manifest 未登记的分片」拒——消息不含
    # shards，一拒一过）
    with pytest.raises(RuntimeError, match="shards"):
        runner.resume_plan(d, "S-3", stage=1,
                           expected_reps=runner.rep_range("S-3", 1),
                           manifest=runner.read_manifest(
                               d / "manifest.json"),
                           run_id="rid", signature_sha256=sig)


def test_bind13_manifest_falsy_shards_rejected_by_both_entries(
        tmp_path, monkeypatch):
    """bind13 阻断一（裁决反例·空盘隔离容器判断）：`shards` 为 `[]`、
    `false`、`0`、`""`（空假值）——父版 `resume_plan` 的
    `manifest.get("shards") or {}` 把四者全吞成 {}（四者均通过）；正式入口
    （is None 只合并缺键与 null）对四者受控拒绝。修后：两入口共用同一
    规则——键在则必须为 JSON 对象，四者同拒（resume 侧判别红；正式入口
    两版同拒，钉住不回退）。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    for i, falsy in enumerate(([], False, 0, "")):
        d = tmp_path / f"falsy-{i}"
        d.mkdir()
        man = runner.build_manifest(d, commit=commit, run_id="rid",
                                    signature_sha256=sig)
        man["shards"] = falsy
        runner.write_manifest(d, man)
        # 判别点（父版红：`or {}` 吞空假值——四者均通过）
        with pytest.raises(RuntimeError, match="shards"):
            runner.resume_plan(d, "S-3", stage=1,
                               expected_reps=runner.rep_range("S-3", 1),
                               manifest=runner.read_manifest(
                                   d / "manifest.json"),
                               run_id="rid", signature_sha256=sig)
        # 正式入口同一规则（父版已受控拒，两版同拒）
        with pytest.raises(RuntimeError, match="shards"):
            run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)


def test_bind13_manifest_duplicate_members_rejected_from_raw_bytes(
        tmp_path, monkeypatch):
    """bind13 阻断一（裁决反例·重复对象成员）：从**原始 JSON 字节**构造
    同一片名出现两次的原清单（第一项错摘要、第二项真摘要）——父版
    `read_manifest` 用普通 `json.loads`，首项在容器检查前消失：错前真后
    两入口都通过（正式入口还为真片补 1 条 release），颠倒顺序后两路才都
    拒（拒在摘要门，解析层仍静默）；嵌套层级的重复成员同样保留末值。
    修后：`read_manifest` 在**解析层**拒绝任何层级的重复对象成员（受控
    RuntimeError、与驱动 `_no_duplicate_json_keys` 同口径），两个入口在读
    清单时即拒、零追加、不留下发布凭据。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    env0 = runner.run_scenario_rep("S-3", 0)
    base = tmp_path / "base"
    base.mkdir()
    p = _bind13_pending_true_shard(base, env0)
    true_sha = runner.load_shard(base / p.name)["sha256"]
    wrong = json.dumps({p.name: {"sha256": "0" * 64, "keys": [0]}},
                       sort_keys=True, separators=(",", ":"))
    truth = json.dumps({p.name: {"sha256": true_sha, "keys": [0]}},
                       sort_keys=True, separators=(",", ":"))

    def _dup_dir(name, first, second):
        d = tmp_path / name
        shutil.copytree(base, d)
        raw = ('{"commit":"' + commit + '","run_id":"rid",'
               '"signature_v2_sha256":"' + sig + '","shards":' + first
               + ',"shards":' + second + '}')
        (d / "manifest.json").write_text(raw, encoding="utf-8")
        return d

    # ① 错在前、真在后（裁决反例顺序）：解析层即拒（父版返回 dict、末值
    # 保留，正式入口放行并补 1 条 release——判别红）
    d1 = _dup_dir("dup-wrong-first", wrong, truth)
    with pytest.raises(RuntimeError, match="重复"):
        runner.read_manifest(d1 / "manifest.json")
    n1 = len(run_fixed._read_lines(d1, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(RuntimeError, match="重复"):
        run_fixed._resume_checkpoint(d1, ["S-3"], "rid", sig)
    assert len(run_fixed._read_lines(
        d1, run_fixed.CHECKPOINT_FILE)) == n1  # 逐行不变（零追加）
    # 同一份原清单原样交 `resume_plan`：同拒（读层拒绝先于一切对账）
    with pytest.raises(RuntimeError, match="重复"):
        runner.resume_plan(
            d1, "S-3", stage=1, expected_reps=runner.rep_range("S-3", 1),
            manifest=runner.read_manifest(d1 / "manifest.json"),
            run_id="rid", signature_sha256=sig)

    # ② 真在前、错在后（颠倒顺序）：同样在读层拒（父版两路才拒在摘要门，
    # 解析层静默——判别红）
    d2 = _dup_dir("dup-truth-first", truth, wrong)
    with pytest.raises(RuntimeError, match="重复"):
        runner.read_manifest(d2 / "manifest.json")
    n2 = len(run_fixed._read_lines(d2, run_fixed.CHECKPOINT_FILE))
    with pytest.raises(RuntimeError, match="重复"):
        run_fixed._resume_checkpoint(d2, ["S-3"], "rid", sig)
    assert len(run_fixed._read_lines(d2, run_fixed.CHECKPOINT_FILE)) == n2

    # ③ 嵌套层级的重复成员（至少一例）：shard 登记对象内 `keys` 出现两次
    # ——解析层同样拒（父版保留末值后返回）
    d3 = tmp_path / "dup-nested"
    shutil.copytree(base, d3)
    raw3 = ('{"commit":"' + commit + '","shards":{"' + p.name + '":'
            '{"sha256":"' + true_sha + '","keys":[0],"keys":[0,0]}}}')
    (d3 / "manifest.json").write_text(raw3, encoding="utf-8")
    with pytest.raises(RuntimeError, match="重复"):
        runner.read_manifest(d3 / "manifest.json")


def test_bind13_manifest_missing_key_and_reconciliation_controls_zero_append(
        tmp_path, monkeypatch):
    """bind13 阻断一正例钉（不回退）：真正缺 `shards` 键仍视同 {}——合法
    恢复经已核 attest 补登（首次 +1 条 release、再次 +0，第十四轮行为）；
    第十三次裁决复核过的五个对账负对照（未登记外来片 / run_id 不符 /
    待发布片登记不同摘要 / 登记片丢失 / 对另一已发布片登记不同摘要）继续
    「先对账拒绝、检查点逐字节零追加」。"""
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    env0 = runner.run_scenario_rep("S-3", 0)
    env1 = runner.run_scenario_rep("S-3", 1)

    # 正例：缺键视同 {}（行为与修前一致——首次 +1、再次 +0）
    d0 = tmp_path / "missing-key"
    d0.mkdir()
    p0 = _bind13_pending_true_shard(d0, env0)
    man0 = runner.build_manifest(d0, commit=commit, run_id="rid",
                                 signature_sha256=sig)
    man0.pop("shards")
    runner.write_manifest(d0, man0)
    run_fixed._resume_checkpoint(d0, ["S-3"], "rid", sig)
    lines0 = run_fixed._read_lines(d0, run_fixed.CHECKPOINT_FILE)
    assert [ln["shard"] for ln in lines0
            if ln.get("kind") == "release"] == [p0.name]
    n0 = len(lines0)
    run_fixed._resume_checkpoint(d0, ["S-3"], "rid", sig)
    assert len(run_fixed._read_lines(d0, run_fixed.CHECKPOINT_FILE)) == n0

    base = tmp_path / "base"
    base.mkdir()
    _bind13_pending_true_shard(base, env0)

    def _control(name, fixup, run_id="rid"):
        d = tmp_path / name
        shutil.copytree(base, d)
        man = runner.build_manifest(d, commit=commit, run_id="rid",
                                    signature_sha256=sig)
        fixup(d, man)
        runner.write_manifest(d, man)
        before = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
        with pytest.raises(RuntimeError):
            run_fixed._resume_checkpoint(d, ["S-3"], run_id, sig)
        assert (d / run_fixed.CHECKPOINT_FILE).read_bytes() == before

    # 对照①：盘上另有一张自洽、未登记的外来片（成功键 {1}）
    _control("extra-shard", lambda d, man: runner.write_shard(
        d, "S-3", stage=1, rep_lo=1, rep_hi=2, records={1: env1},
        resources={"1": _four_field_ok()}))
    # 对照②：原 manifest 的 run_id 不符
    _control("run-id-mismatch", lambda d, man: None, run_id="other")
    # 对照③：原 manifest 对待发布片本身登记了不同摘要
    def _wrong_pending(d, man):
        man["shards"][runner.list_shards(d, "S-3", 1)[0].name] = \
            {"sha256": "0" * 64, "keys": [0]}
    _control("wrong-pending-digest", _wrong_pending)
    # 对照④：登记片丢失（manifest 登记两张、盘上删一张）
    def _lost(d, man):
        p2 = runner.write_shard(d, "S-3", stage=1, rep_lo=1, rep_hi=2,
                                records={1: env1},
                                resources={"1": _four_field_ok()})
        man2 = runner.build_manifest(d, commit=commit, run_id="rid",
                                     signature_sha256=sig)
        man.clear()
        man.update(man2)
        (d / p2.name).unlink()
    _control("registered-lost", _lost)
    # 对照⑤：对另一张**已发布**片登记不同摘要（真片全链 + 待发布片）
    d5 = tmp_path / "released-wrong-digest"
    d5.mkdir()
    rel = runner.write_shard(d5, "S-3", stage=1, rep_lo=0, rep_hi=1,
                             records={0: env0},
                             resources={"0": _four_field_ok()})
    run_fixed._append_intent(d5, "S-3", 1, [0])
    run_fixed._append_attest(d5, run_fixed._attest_entries(
        d5, "S-3", 1, [0]))
    run_fixed._append_checkpoint(d5, run_fixed._release_entries_for_intent(
        d5, "S-3", 1, [0]))
    runner.write_shard(d5, "S-3", stage=1, rep_lo=1, rep_hi=2,
                       records={1: env1},
                       resources={"1": _four_field_ok()})
    run_fixed._append_intent(d5, "S-3", 1, [1])
    run_fixed._append_attest(d5, run_fixed._attest_entries(
        d5, "S-3", 1, [1]))
    man5 = runner.build_manifest(d5, commit=commit, run_id="rid",
                                 signature_sha256=sig)
    man5["shards"][rel.name] = {"sha256": "0" * 64, "keys": [0]}
    runner.write_manifest(d5, man5)
    before5 = (d5 / run_fixed.CHECKPOINT_FILE).read_bytes()
    with pytest.raises(RuntimeError):
        run_fixed._resume_checkpoint(d5, ["S-3"], "rid", sig)
    assert (d5 / run_fixed.CHECKPOINT_FILE).read_bytes() == before5


def _bind13_seed_16key_ledger(d):
    """16 个 D2 键已齐的整数账盘面（裁决阻断二构造的底账）：批 1 的 11 个
    D2 负条件首段全量播种（全部通过）+ 认领链；批 2 的 5 个 D2 正条件
    （P4/P6/P16/P20/P25）200 键检出全量播种 + 认领链；`N2-400-b3` 另有
    一张**规范前缀名**的 stage 2 片（只有封存失败键 500、零成功键），经
    真实发布（intent → attest → release 归属 `N2-400-b3` / stage 2）。返回
    （stage 2 片路径, 真摘要）。"""
    from t234 import run_fixed
    d2_neg = sorted(run_fixed._d2_expected_conditions(1))
    assert len(d2_neg) == 11 and "N2-400-b3" in d2_neg
    for sid in d2_neg:
        spec = runner.gen.SCENARIOS[sid]
        run_fixed._seed_stage(
            d, sid, 1, runner.rep_range(sid, 1),
            lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
    _d2_pos_seed(d)
    _claim_all_seeded(d)
    s2 = runner._write_payload(
        d / "shard-N2-400-b3-stage2-00500-00501.json",
        runner._build_shard_payload(
            "N2-400-b3", 2, 500, 501, {},
            {"500": _four_field_failed()}, [500]))
    _release_claim(d, s2)  # 真实发布：片头/认领/发布均属 N2-400-b3
    return s2, runner.load_shard(s2)["sha256"]


def _bind13_forge_foreign_reassignment(d, s2, sha):
    """真实发布之后，再接一组 `S-6` / stage 2 的 intent、attest、release
    ——沿用**同一片名、同一真摘要**，`prev` 逐行正确（裁决阻断二的虚假
    外条件归属；与真实认领行的完整尝试键不重叠——不同意图行）。"""
    from t234 import run_fixed
    payload = runner.load_shard(s2)
    run_fixed._append_intent(d, "S-6", 2, [500])
    run_fixed._append_attest(d, [{
        "shard": s2.name, "sha256": sha, "scenario": "S-6", "stage": 2,
        "keys": sorted(int(k) for k in payload["records"]),
        "failed_keys": sorted(
            int(r) for r in payload["meta"].get("failed_reps") or []),
        "attempt_keys": sorted(run_fixed._shard_attempt_keys(payload))}])
    run_fixed._append_checkpoint(d, [{"shard": s2.name, "sha256": sha}])


def _bind13_write_d2_lines(d):
    """批 1（11 条负端）+ 批 2（5 条正端）两行 D2 账本——`N2-400-b3` 行
    **漏列** stage 2 片（裁决反例的行形态），其余行列自己的登记片；行
    以 `line_sha256` 封口（与正式账本同构）。"""
    from t234 import run_fixed
    d2_neg = sorted(run_fixed._d2_expected_conditions(1))
    s1 = runner.list_shards(d, "N2-400-b3", 1)[0]
    rows1 = {}
    for sid in d2_neg:
        if sid == "N2-400-b3":
            src = {s1.name: runner.load_shard(s1)["sha256"]}
        else:
            src = run_fixed._d2_row_sources(d, sid)
        rows1[sid] = {"complete": True, "verdict": "PASS",
                      "signout": "allowed", "source": src}
    rows2 = {}
    for sid in ("P4", "P6", "P16", "P20", "P25"):
        rows2[sid] = {"complete": True, "verdict": "PASS",
                      "signout": "allowed",
                      "source": run_fixed._d2_row_sources(d, sid)}
    with open(d / run_fixed.D2_ROWS_FILE, "a", encoding="utf-8") as fh:
        for batch, rows in ((1, rows1), (2, rows2)):
            body = {"batch": batch, "rows": rows}
            line = dict(body, line_sha256=hashlib.sha256(
                run_fixed._canonical_line(body)).hexdigest())
            fh.write(json.dumps(line, ensure_ascii=False,
                                sort_keys=True) + "\n")


def _bind13_assert_readback_flip_or_block(d, message_pattern):
    """独立读回入口的判别器（父版/修后双路径）：父版读回 16 键全域主张
    （全 True / PASS / allowed、`d2_claim_ok=True`）→ `pytest.fail` 点名
    判别红；修后在返回 D2 行前拒绝（异常消息点名拒绝原因）。"""
    from t234 import run_fixed
    from t234 import gates as t234gates
    try:
        merged = run_fixed._require_d2_lines(d, required_batches={1, 2})
    except RuntimeError as exc:
        assert any(w in str(exc) for w in message_pattern), exc
        return str(exc)
    assert set(merged) == set(t234gates.D2_MUST_SET), sorted(merged)
    assert all(v == {"complete": True, "verdict": "PASS",
                     "signout": "allowed"}
               for v in merged.values()), merged
    assert t234gates.d2_claim_ok(merged) is True
    pytest.fail("独立读回入口未经链核与认领语义核验即读回 16 键全域主张"
                "（父版红判别点：虚假外归属把 N2-400-b3 翻成 True/PASS/"
                "allowed、d2_claim_ok=True）")


def test_bind13_d2_readback_rejects_unverified_foreign_reassignment(
        tmp_path):
    """bind13 阻断二（裁决原文反例·按原样复现）：16 键已齐的账上，
    `N2-400-b3` 首段 500 键已通过、未获准追加；其规范前缀 stage 2 片
    （只有封存失败键 500、零成功键）真实发布之后，再接一组 `S-6` /
    stage 2 的 intent、attest、release（同一片名、同一真摘要、`prev`
    逐行正确），`N2-400-b3` 行漏列该片。完整 `_verify_checkpoint_chain`
    拒「片头 N2-400-b3 与登记 S-6 不一致」，但父版 `_require_d2_lines`
    直接进入读端——`_d2_registered_claims` 以末次归属把该片当"已核登记
    给另一条件"从应列全集剔除，行漏列即合法 → 读回全部 16 键、该条件
    True / PASS / allowed、`d2_claim_ok=True`（十六键全域主张翻转）。
    修后：独立读回入口在取得归属（外条件剔除）之前，先做与正式入口同一
    份的链核与认领语义核验——在返回 D2 行前拒绝。"""
    from t234 import run_fixed
    base = tmp_path / "base"
    base.mkdir()
    s2, sha = _bind13_seed_16key_ledger(base)
    # 前提自证：伪造归属之前链核通过
    run_fixed._verify_checkpoint_chain(base)
    _bind13_forge_foreign_reassignment(base, s2, sha)
    # 裁决原文：完整链核拒「片头 N2-400-b3 与登记 S-6 不一致」
    with pytest.raises(RuntimeError, match="片头|不一致"):
        run_fixed._verify_checkpoint_chain(base)
    _bind13_write_d2_lines(base)
    # 判别点（父版红：DID NOT RAISE 路径——读回 16 键、d2_claim_ok=True）
    _bind13_assert_readback_flip_or_block(base, ("片头", "不一致", "认领"))


def test_bind13_d2_readback_rejects_only_fake_foreign_registration(
        tmp_path):
    """bind13 阻断二变体（裁决原文：「只有一组虚假外条件登记的变体，同样
    能读过第一批 11 行，因此仅拒重复 release 不足以闭合」）：stage 2 片
    **没有真实发布**——唯一一组登记就是 `S-6` / stage 2 的虚假外归属
    （intent → attest → release，片名/摘要自洽、`prev` 正确）。父版读端
    照样以末次归属剔除该片并读回 16 键全域主张（True / PASS / allowed）。
    修后：链核在返回 D2 行前拒「片头与登记不一致」。"""
    from t234 import run_fixed
    d = tmp_path / "only-fake"
    d.mkdir()
    d2_neg = sorted(run_fixed._d2_expected_conditions(1))
    for sid in d2_neg:
        spec = runner.gen.SCENARIOS[sid]
        run_fixed._seed_stage(
            d, sid, 1, runner.rep_range(sid, 1),
            lambda s, r, sp=spec: run_fixed._forge_neg_env(s, r, h=sp.h))
    _d2_pos_seed(d)
    _claim_all_seeded(d)  # 此时盘上还没有 stage 2 片——只有前缀真片
    s2 = runner._write_payload(
        d / "shard-N2-400-b3-stage2-00500-00501.json",
        runner._build_shard_payload(
            "N2-400-b3", 2, 500, 501, {},
            {"500": _four_field_failed()}, [500]))
    _bind13_forge_foreign_reassignment(d, s2,
                                       runner.load_shard(s2)["sha256"])
    _bind13_write_d2_lines(d)
    # 判别点（父版红：DID NOT RAISE 路径——读回 16 键、d2_claim_ok=True）
    _bind13_assert_readback_flip_or_block(d, ("片头", "不一致", "认领"))


def test_bind13_writer_canonical_lines_pass_anchor_write_and_check(
        tmp_path, monkeypatch):
    """bind13 写端 (i)（裁决第 6 点·检查点规范字节落盘）：intent、attest、
    release 与 D2 行的**实际写端产出**必须是 UTF-8 紧凑、排序键的规范行体
    ＋显式 LF 分行（与锚工具 `canonical_line_bytes` 同一口径；`prev` 链仍
    按前一行解析体的规范字节计算）。父红**单独越过驱动哈希门**——manifest
    注入 `code_hashes["run_fixed.py"]`（写端 (ii) 之前的口径），使命中的
    拒点是锚工具的「非规范尾行」拒点：父版写端产出的检查点字节过不了锚
    工具 `write`；绿版用写端实际产出的字节通过 `write` 和下一批的
    `check`，D2 的 `line_sha256` 与整份文件的原始字节锚（锚记 `d2_sha256`）
    两算了然分明，旧快照原字节保留（只追加、不重写）。"""
    import importlib.util
    from t234 import run_fixed
    commit = "f" * 40
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)
    tool_path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / \
        "t234_review_anchor.py"
    spec = importlib.util.spec_from_file_location(
        "t234_review_anchor_bind13", tool_path)
    anchor = importlib.util.module_from_spec(spec)
    sys.modules["t234_review_anchor_bind13"] = anchor
    spec.loader.exec_module(anchor)

    d = tmp_path / f"{commit}-bind13w"
    d.mkdir()
    env0 = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: env0},
                       resources={"0": _four_field_ok()})
    run_fixed._append_intent(d, "S-3", 1, [0])
    run_fixed._append_attest(d, run_fixed._attest_entries(d, "S-3", 1, [0]))
    run_fixed._append_checkpoint(d, run_fixed._release_entries_for_intent(
        d, "S-3", 1, [0]))
    d2_line = run_fixed._append_d2_rows(d, 1, {
        sid: {"complete": True, "verdict": "PASS", "signout": "allowed"}
        for sid in sorted(run_fixed._d2_expected_conditions(1))})
    man = runner.build_manifest(d, commit=commit, run_id="bind13w",
                                signature_sha256=sig)
    # 单独越过驱动哈希门：注入驱动登记（写端 (ii) 之前的 manifest 口径）
    driver_path = Path(runner.t234stats.REPO_ROOT) / "scripts" / \
        "research" / "t234" / "run_fixed.py"
    man["code_hashes"]["run_fixed.py"] = hashlib.sha256(
        driver_path.read_bytes()).hexdigest()
    runner.write_manifest(d, man)

    # ① 检查点行体必须是规范字节＋显式 LF（父版红：json.dumps 默认分隔符
    # 的非规范体；断言失败即字节对照可读）
    cp_raw = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
    cp_lines = [ln for ln in cp_raw.split(b"\n") if ln.strip()]
    assert cp_lines[-1] == anchor.canonical_line_bytes(
        json.loads(cp_lines[-1]))
    assert cp_raw.endswith(b"\n") and not cp_raw.endswith(b"\r\n")
    # ② D2 行体同口径
    d2_raw = (d / run_fixed.D2_ROWS_FILE).read_bytes()
    d2_lines = [ln for ln in d2_raw.split(b"\n") if ln.strip()]
    assert len(d2_lines) == 1
    assert d2_lines[0] == anchor.canonical_line_bytes(
        json.loads(d2_lines[0]))
    assert d2_raw.endswith(b"\n")
    # ③ 锚工具 write：写端实际产出的字节必须通过（父版红：命中「非规范
    # 尾行」拒点——驱动哈希门已被注入的登记越过）
    anchors = tmp_path / "anchors"
    result = anchor.write_anchor(d, 1, commit, anchor_root=anchors)
    anchor_obj = json.loads(Path(result["anchor"]).read_bytes())
    assert anchor_obj["d2_sha256"] == hashlib.sha256(d2_raw).hexdigest()
    # D2 行哈希与整份文件的原始字节锚两算了然分明
    assert d2_line["line_sha256"] != anchor_obj["d2_sha256"]
    # ④ 下一批：只追加规范行、旧快照原字节保留 → check 通过
    cp_before = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
    run_fixed._append_intent(d, "S-3", 1, [0])
    cp_after = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
    assert cp_after.startswith(cp_before)
    chk = anchor.check_anchor(d, Path(result["anchor"]))
    assert chk["verdict"] == "pass", chk["problems"]


def test_bind13_writer_keeps_legacy_noncanonical_snapshot_bytes(tmp_path):
    """bind13 写端 (i)·旧快照取舍（裁决验收「保留旧快照原字节」）：已有
    检查点里的**非规范行**（历史写端产出：默认分隔符、CRLF 行尾）不被
    重写；新行以规范字节追加（`prev` 链按前一行**解析体**的规范字节计算
    ——与落盘字节形态无关）；读端（`_verify_checkpoint_chain`）对旧的非
    规范行仍按既有方式读，不新增「拒非规范」读端拒点（取舍见实现说明
    §16：规范字节门只住在锚工具 `write` 的尾行核，读端不拒）。"""
    from t234 import run_fixed
    d = tmp_path / "legacy"
    d.mkdir()
    legacy = (b'{"kind": "intent", "scenario": "S-3", "stage": 1,'
              b' "keys": [0], "prev": "genesis"}\r\n')
    (d / run_fixed.CHECKPOINT_FILE).write_bytes(legacy)
    run_fixed._append_intent(d, "S-3", 1, [0])
    raw = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
    assert raw.startswith(legacy)  # 旧行原字节保留（只追加、不重写）
    lines = [ln for ln in raw.split(b"\n") if ln.strip()]
    assert len(lines) == 2
    # 判别点（父版红：追加行仍是非规范体）：新行必须是规范字节
    assert lines[1] == json.dumps(
        json.loads(lines[1]), ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")
    assert raw.endswith(b"\n") and not raw.endswith(b"\r\n")
    # 读端对旧非规范行照常读（prev 链按解析体规范字节相接）
    run_fixed._verify_checkpoint_chain(d)


_DRIVER_REL = "scripts/research/t234/run_fixed.py"


def _bind13_driver_worktree_bytes():
    return (Path(runner.t234stats.REPO_ROOT) / _DRIVER_REL).read_bytes()


def _bind13_driver_crlf_sha256():
    """驱动内容的 **CRLF 实体字节** SHA-256（裁决口径：LF 驱动仅改行尾，
    哈希即变——实体字节可分辨）。"""
    raw = _bind13_driver_worktree_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw.replace(b"\n", b"\r\n")).hexdigest()


def test_bind13_driver_hash_registered_in_code_hashes(tmp_path, monkeypatch):
    """bind13 写端 (ii)（裁决第 6 点·登记驱动并钉行尾）：驱动
    `run_fixed.py` 以签件 v2 的 **Git blob 原始字节 SHA-256** 口径登记进
    `code_hashes["run_fixed.py"]`（口径同六模块，签件/manifest/锚工具同一
    身份链）。对驱动路径钉 `text eol=lf` 后，受控检出里工作树原始字节与
    blob 相等；把驱动内容在内存改成 CRLF 再算哈希即与 blob 失配——实体
    字节可分辨。manifest（`build_manifest`）、续算协议
    （`default_protocol`）、片内协议（分片 meta.protocol）三处的
    `code_hashes` 键集一致（同一 `_module_hashes`）——顶层增键不让诚实
    续算误拒：带登记的原清单原样对账放行。"""
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    hashes = runner._module_hashes()
    # 判别红（父版）：驱动未登记进 code_hashes
    assert "run_fixed.py" in hashes
    blob_sha = runner.t234stats.git_blob_sha256(_DRIVER_REL)
    worktree_sha = hashlib.sha256(
        _bind13_driver_worktree_bytes()).hexdigest()
    assert hashes["run_fixed.py"] == blob_sha      # blob 原始字节口径（同六模块）
    assert hashes["run_fixed.py"] == worktree_sha  # 受控检出（eol=lf）下相等
    crlf_sha = _bind13_driver_crlf_sha256()
    assert crlf_sha != hashes["run_fixed.py"]      # CRLF 实体字节与 blob 失配
    # 三处协议一致：续算协议、顶层 manifest、片内 meta.protocol 同一 sources
    proto = runner.default_protocol()
    assert proto["code_hashes"] == hashes
    man = runner.build_manifest(tmp_path, commit="f" * 40, run_id="rid",
                                signature_sha256="s" * 64)
    assert man["code_hashes"] == proto["code_hashes"]
    payload = runner._build_shard_payload(
        "S-3", 1, 0, 1, {0: {"scenario": "S-3", "rep": 0, "records": []}},
        {"0": _four_field_ok()}, None)
    assert payload["meta"]["protocol"]["code_hashes"] == proto["code_hashes"]
    # 诚实续算不误拒：带登记的原清单原样对账放行
    runner.resume_plan(tmp_path, "S-3", stage=1,
                       expected_reps=runner.rep_range("S-3", 1),
                       manifest=man, run_id="rid", signature_sha256="s" * 64)


def test_bind13_driver_hash_resume_rejects_missing_registration(
        tmp_path, monkeypatch):
    """bind13 写端 (ii)·缺登记 → 拒：manifest 的 `code_hashes` 缺
    `run_fixed.py`（父版六键口径的清单）与当前协议（含驱动）不一致——
    少登记驱动即另立运行身份，不得续算。父版红：清单与父版协议一致 →
    对账放行（DID NOT RAISE）。"""
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    man = runner.build_manifest(tmp_path, commit="f" * 40, run_id="rid",
                                signature_sha256="s" * 64)
    man["code_hashes"].pop("run_fixed.py", None)
    runner.write_manifest(tmp_path, man)
    # 判别点（父版红：六键清单与父版协议一致，对账通过）
    with pytest.raises(runner.ProtocolMismatchError, match="续算协议"):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=runner.rep_range("S-3", 1),
                           manifest=runner.read_manifest(
                               tmp_path / "manifest.json"),
                           run_id="rid", signature_sha256="s" * 64)


def test_bind13_driver_hash_resume_rejects_crlf_entity_bytes(tmp_path,
                                                        monkeypatch):
    """bind13 写端 (ii)·CRLF 实体字节失配 → 拒：把驱动内容在内存改成
    CRLF 再算哈希、登记进 manifest 的 `code_hashes["run_fixed.py"]`——
    与当前 blob 失配，续算拒绝（另立运行身份）。裁决口径：LF 驱动
    118,429 字节、仅改 CRLF 即成 120,500 字节、SHA-256 变为
    `aec11be2…fa18`——实体字节（行尾）是身份的一部分。父版红：驱动根本
    未登记（成员断言先败）。"""
    monkeypatch.setattr(runner, "run_identity", lambda: "f" * 40)
    # 判别红（父版）：当前协议不含驱动登记
    assert "run_fixed.py" in runner.default_protocol()["code_hashes"]
    man = runner.build_manifest(tmp_path, commit="f" * 40, run_id="rid",
                                signature_sha256="s" * 64)
    man["code_hashes"]["run_fixed.py"] = _bind13_driver_crlf_sha256()
    runner.write_manifest(tmp_path, man)
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=runner.rep_range("S-3", 1),
                           manifest=runner.read_manifest(
                               tmp_path / "manifest.json"),
                           run_id="rid", signature_sha256="s" * 64)


# ===========================================================================
# codex 审核①第十四次绑定（对 c608be5）——三项阻断（原清单的有损完成键与矛盾
# 归属、D2 归属读回的证据来源、嵌套协议遮蔽顶层驱动登记）各带直接父版行为
# 红测；N1 写端逐行断言
# ===========================================================================

_BIND14_COMMIT = "f" * 40


def _bind14_signature():
    from t234 import run_fixed
    return runner.t234stats.git_blob_sha256(run_fixed.SIGNATURE_DOC_POSIX)


def _bind14_pending_ledger(tmp_path, env0):
    """B1/B3 共用底账（裁决 Q1 表）：一张 `S-3 / stage 1` 片（成功键 {0}）、
    已有 intent、attest 两行、尚待 release（2 行检查点）；原生清单登记该片。
    返回（底账目录, 片路径, 原生清单 dict）。"""
    base = tmp_path / "base"
    base.mkdir()
    p = _bind13_pending_true_shard(base, env0)
    man = runner.build_manifest(base, commit=_BIND14_COMMIT, run_id="rid",
                                signature_sha256=_bind14_signature())
    return base, p, man


def _bind14_row_dir(tmp_path, base, name, man, fixup):
    """每行从同一底账重新开始：复制盘面，**只改原清单里 fixup 点名的字段**
    （清单深拷贝后改、落盘到该行自己的目录）。"""
    import copy
    d = tmp_path / name
    shutil.copytree(base, d)
    m = copy.deepcopy(man)
    fixup(m)
    runner.write_manifest(d, m)
    return d


def _bind14_read_both_entries(d, logs):
    """两个恢复入口各读一次（裁决表的两列；**只记读数、不下结论**）：
    - plain：`read_manifest → resume_plan`（接受时记 completed）；
    - formal：正式 `_resume_checkpoint` 连续两次（记检查点行数序列与
      release 行的片名——「2→3→3」即首次补发布、再次幂等）。
    每个入口的结果三分：accept／reject（RuntimeError 子类＝受控拒）／
    uncontrolled（其余异常类型——TypeError、AttributeError 之类裸异常）。
    `logs` 收集驱动 `_log` 输出（调用方把 `run_fixed._log` 换成列表
    append），摘录「幂等补写」「对账通过」两行作发布凭据的证据。"""
    from t234 import run_fixed
    sig = _bind14_signature()
    cp = d / run_fixed.CHECKPOINT_FILE
    before = cp.read_bytes()
    reading = {"plain": None, "plain_same": None, "formal": None,
               "cp_lines": [before.count(b"\n")], "releases": [],
               "same": True, "logs": []}

    def _outcome(fn):
        try:
            return ("accept", fn())
        except RuntimeError as exc:
            return ("reject", type(exc).__name__, str(exc))
        except Exception as exc:  # noqa: BLE001 —— 不受控的异常类型照录
            return ("uncontrolled", type(exc).__name__, str(exc))

    def _plain():
        plan = runner.resume_plan(
            d, "S-3", stage=1, expected_reps=runner.rep_range("S-3", 1),
            manifest=runner.read_manifest(d / "manifest.json"),
            run_id="rid", signature_sha256=sig)
        return plan["completed"]

    reading["plain"] = _outcome(_plain)
    reading["plain_same"] = cp.read_bytes() == before
    for _ in range(2):
        logs.clear()
        out = _outcome(
            lambda: run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig))
        # 正式入口的返回值（原清单 dict）不入读数——只记接受与否
        reading["formal"] = out if out[0] != "accept" else ("accept", None)
        reading["logs"] += [m for m in list(logs)
                            if "幂等补写" in m or "对账通过" in m]
        after = cp.read_bytes()
        reading["cp_lines"].append(after.count(b"\n"))
        reading["same"] = reading["same"] and after == before
    reading["releases"] = [
        ln["shard"] for ln in
        run_fixed._read_lines(d, run_fixed.CHECKPOINT_FILE)
        if ln.get("kind") == "release"]
    return reading


def _bind14_fmt(outcome):
    if outcome[0] == "accept":
        return "接受" if outcome[1] is None else \
            "接受（completed=%s）" % (outcome[1],)
    kind = "受控拒" if outcome[0] == "reject" else "不受控异常"
    return "%s %s: %s" % (kind, outcome[1], outcome[2][:70])


def _bind14_formal_evidence(r):
    return "formal 行数 %s、release %s、日志 %s" % (
        "→".join(map(str, r["cp_lines"])), r["releases"] or "无",
        [m[:24] for m in r["logs"][:2]])


def _bind14_assert_rows_rejected(rows, pattern, point):
    """判别器：每个坏例在**两个入口**都必须受控拒绝（RuntimeError 子类、消息
    命中 pattern）、检查点逐字节不变、release 增量为零；任一不满足即
    `pytest.fail` 并逐行列出读数（父版红判别点）。"""
    import re
    bad = []
    for label, r in rows:
        problems = []
        if r["plain"][0] != "reject" or not re.search(pattern, r["plain"][2]):
            problems.append("plain " + _bind14_fmt(r["plain"]))
        if not r["plain_same"]:
            problems.append("plain 改写了检查点")
        if r["formal"][0] != "reject" or not re.search(pattern,
                                                        r["formal"][2]):
            problems.append("formal " + _bind14_fmt(r["formal"]) + "（"
                            + _bind14_formal_evidence(r) + "）")
        elif r["cp_lines"] != [2, 2, 2] or not r["same"] or r["releases"]:
            problems.append("formal 受控拒但检查点被改写（"
                            + _bind14_formal_evidence(r) + "）")
        if problems:
            bad.append("  %s：%s" % (label, "；".join(problems)))
    if bad:
        pytest.fail(
            "父版红判别点（绑定十四次·%s）：%d/%d 个坏例未在两个入口受控"
            "拒绝且零追加——\n%s" % (point, len(bad), len(rows),
                                     "\n".join(bad)))


def _bind14_assert_rows_accepted(rows, point):
    """正例钉的判别器：两个入口都放行——plain 完成 [0]；formal 首次补 1 条
    release（2→3）、再次幂等（3→3）。"""
    bad = []
    for label, r in rows:
        problems = []
        if r["plain"][0] != "accept" or r["plain"][1] != [0]:
            problems.append("plain " + _bind14_fmt(r["plain"]))
        if r["formal"][0] != "accept" or r["cp_lines"] != [2, 3, 3] \
                or len(r["releases"]) != 1:
            problems.append("formal " + _bind14_fmt(r["formal"]) + "（"
                            + _bind14_formal_evidence(r) + "）")
        if problems:
            bad.append("  %s：%s" % (label, "；".join(problems)))
    if bad:
        pytest.fail("正例钉未放行（绑定十四次·%s）——\n%s"
                    % (point, "\n".join(bad)))


def test_bind14_manifest_lossy_completed_keys_rejected_by_both_entries(
        tmp_path, monkeypatch):
    """bind14 阻断 B1（裁决 Q1 表·有损完成键）：原清单对同一张待发布真片
    （`S-3 / stage 1`、成功键 {0}、intent＋attest 两行）把登记完成键写成
    `keys=[0.75]`、`[false]`、`{"0":"other"}`（分别试验）——父版 `resume_plan`
    对原值逐项 `int(k)`：`0.75` 与 `false` 都成了整数 `0`、对象被当作键序列，
    `read_manifest → resume_plan` 接受且完成 `[0]`，正式 `_resume_checkpoint`
    接受同一份对账并随即补发布（2→3→3）。修后：登记的完成键按**原值**核整数
    列表（`int` 且非 `bool`；`0.75`、`0.0`、`false`/`true`、字符串、对象／
    数组、`null`，以及整个值不是列表——对象、字符串 `"0"` 被当键序列，
    `null`／数字不可迭代——一律受控拒）；非对象登记项同受控拒（父版裸
    `AttributeError`）。两个入口都判、检查点逐字节相同、release 增量为零；
    诚实登记 `keys=[0]` 两个入口照常放行（首次 +1、再次 +0）。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    logs = []
    monkeypatch.setattr(run_fixed, "_log", lambda msg: logs.append(msg))
    env0 = runner.run_scenario_rep("S-3", 0)
    base, p, man = _bind14_pending_ledger(tmp_path, env0)
    name = p.name
    assert man["shards"][name]["keys"] == [0]  # 前提自证：诚实登记

    def _keys(value):
        return lambda m: m["shards"][name].__setitem__("keys", value)

    bad = [("keys=[0.75]", _keys([0.75])), ("keys=[false]", _keys([False])),
           ("keys=[true]", _keys([True])), ("keys=[0.0]", _keys([0.0])),
           ('keys={"0":"other"}', _keys({"0": "other"})),
           ('keys=["0"]', _keys(["0"])),
           ("keys=[{'a':0}]", _keys([{"a": 0}])), ("keys=[[0]]", _keys([[0]])),
           ("keys=[null]", _keys([None])), ('keys="0"', _keys("0")),
           ("keys=null", _keys(None)), ("keys=0", _keys(0))]
    rows = []
    for i, (label, fixup) in enumerate(bad):
        d = _bind14_row_dir(tmp_path, base, f"keys-{i}", man, fixup)
        rows.append((label, _bind14_read_both_entries(d, logs)))
    for i, (label, value) in enumerate((("登记项=null", None),
                                        ("登记项=[]", []),
                                        ('登记项="x"', "x"))):
        d = _bind14_row_dir(tmp_path, base, f"entry-{i}", man,
                            lambda m, v=value: m["shards"].__setitem__(name, v))
        rows.append((label, _bind14_read_both_entries(d, logs)))
    # 判别点：坏例逐行在两个入口受控拒绝、检查点逐字节不变、零 release
    _bind14_assert_rows_rejected(rows, "登记完成键|登记项", "B1 完成键原值核")
    # 正例钉（不回退）：诚实登记两个入口放行——首次 +1 条 release、再次 +0
    d0 = _bind14_row_dir(tmp_path, base, "honest", man, lambda m: None)
    _bind14_assert_rows_accepted(
        [("keys=[0]", _bind14_read_both_entries(d0, logs))], "B1 诚实登记")


def test_bind14_manifest_contradicting_ownership_rejected_by_both_entries(
        tmp_path, monkeypatch):
    """bind14 阻断 B1（裁决 Q1 表·矛盾归属）：同一张待发布真片，只把该片在
    原清单中的归属改为 `S-6 / stage 2`（片头仍为 `S-3 / stage 1`）——父版
    `resume_plan` 取片头条件和阶段核角色阶段合法性，从不核回原登记已写明的
    条件和阶段：两个入口接受并补发布（2→3→3）。修后：**已声明的**条件和
    阶段核回片头（类型同构且相等——`1.0`／`true`／`"1"` 与 `1` 的 Python
    相等不算一致），不符受控拒；两键都没写即未声明、不作比对（原生写端恒写
    两键；只写 `sha256`/`keys` 的合法登记对象照旧放行，bind12 ④ 口径）。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    logs = []
    monkeypatch.setattr(run_fixed, "_log", lambda msg: logs.append(msg))
    env0 = runner.run_scenario_rep("S-3", 0)
    base, p, man = _bind14_pending_ledger(tmp_path, env0)
    name = p.name
    assert (man["shards"][name]["scenario"], man["shards"][name]["stage"]) \
        == ("S-3", 1)  # 前提自证：诚实归属

    def _owner(sc, st):
        def _fix(m):
            m["shards"][name]["scenario"] = sc
            m["shards"][name]["stage"] = st
        return _fix

    def _undeclared(m):
        m["shards"][name].pop("scenario")
        m["shards"][name].pop("stage")

    bad = [("归属 S-6/stage2（裁决原例）", _owner("S-6", 2)),
           ("仅条件改 S-6", _owner("S-6", 1)),
           ("仅阶段改 stage2", _owner("S-3", 2)),
           ("阶段 1.0（与 1 相等但非 int）", _owner("S-3", 1.0)),
           ("阶段 true", _owner("S-3", True)),
           ('阶段 "1"', _owner("S-3", "1")),
           ("条件 null", _owner(None, 1))]
    rows = []
    for i, (label, fixup) in enumerate(bad):
        d = _bind14_row_dir(tmp_path, base, f"owner-{i}", man, fixup)
        rows.append((label, _bind14_read_both_entries(d, logs)))
    # 判别点：矛盾归属在两个入口受控拒绝、检查点逐字节不变、零 release
    _bind14_assert_rows_rejected(rows, "登记归属|片头", "B1 归属核回片头")
    # 正例钉（不回退）：诚实声明与未声明两种合法登记对象都放行
    good = []
    for label, name2, fixup in (("诚实声明 S-3/stage1", "honest",
                                 lambda m: None),
                                ("未声明归属（仅 sha256/keys）", "undeclared",
                                 _undeclared)):
        d = _bind14_row_dir(tmp_path, base, name2, man, fixup)
        good.append((label, _bind14_read_both_entries(d, logs)))
    _bind14_assert_rows_accepted(good, "B1 诚实/未声明登记")


_BIND14_FLIPPED = {"complete": True, "verdict": "PASS", "signout": "allowed"}


def _bind14_flip_view(merged):
    """读回结果的全域主张读数：（键数, 是否全 True/PASS/allowed, d2_claim_ok）。"""
    from t234 import gates as t234gates
    return (len(merged),
            all(v == _BIND14_FLIPPED for v in merged.values()),
            t234gates.d2_claim_ok(merged)
            if set(merged) == set(t234gates.D2_MUST_SET) else False)


def _bind14_interleave_after_verify(monkeypatch, forge, callers=None):
    """审核② B9 的交错（§25.1：在门核通过之后、读端读取之前追加虚假登记）：
    包装 `run_fixed._verify_checkpoint_chain`——**真实链核通过之后**执行
    `forge()`，再把已核行**原样返回**。`callers` 给定时只在「门」的那一次
    链核触发（调用栈上最近的调用方名——跳过读端取行助手——落在 `callers`
    里）；缺省首次链核后即触发（`--only` 子集在父版只有恢复时的那一次
    链核、没有门）。返回 state：`fired` 记触发次数、`cp_after` 记触发后
    的检查点字节。"""
    import inspect
    from t234 import run_fixed
    real = run_fixed._verify_checkpoint_chain
    state = {"fired": 0, "cp_after": None}

    def _wrapped(out_dir):
        lines = real(out_dir)  # 门核：触发之前的盘面通过
        names = [fr.function for fr in inspect.stack()[1:4]]
        hit = callers is None or any(n in callers for n in names)
        if hit and not state["fired"]:
            state["fired"] += 1
            forge()
            state["cp_after"] = (Path(out_dir) / run_fixed.CHECKPOINT_FILE
                                 ).read_bytes()
        return lines

    monkeypatch.setattr(run_fixed, "_verify_checkpoint_chain", _wrapped)
    return state


def _bind14_claim_lines(out):
    return [ln for ln in out.splitlines() if "claim=" in ln]


def test_bind14_d2_readback_consumes_verified_lines_not_reread(
        tmp_path, monkeypatch):
    """bind14 阻断 B2（裁决 Q1 第 2 点·审核② B9）：独立读回入口
    `_require_d2_lines` 的门核已通过（返回已核行），读端却在 L1222 丢弃
    返回值、经库存（L861）、外条件归属（L901）、逐条件登记（L1174）**重读
    文件**——核后、读前追加的虚假外归属被读端采信：`N2-400-b3` 行漏列
    stage 2 片即合法，读回 16 键全 True / PASS / allowed、`d2_claim_ok=True`。
    修后（裁决 Q2.1：「同一份」取同一份已核内容）：读端只消费验链返回的行
    ——按**原已核视图**拒绝漏列（该 stage 2 片在已核视图里登记给
    `N2-400-b3`），读端自身零写入。②带外直调：静止 forged 盘面（虚假行
    已在盘）直接 `_load_d2_rows`——读端自身先验链、只用其返回值（父版
    函数不核链，照样读回翻转，§25.8 争议一 (a)）。"""
    from t234 import run_fixed
    base = tmp_path / "interleaved"
    base.mkdir()
    s2, sha = _bind13_seed_16key_ledger(base)
    _bind13_write_d2_lines(base)
    # 前提自证：虚假行追加之前链核通过
    run_fixed._verify_checkpoint_chain(base)
    d_static = tmp_path / "static-forged"
    shutil.copytree(base, d_static)
    state = _bind14_interleave_after_verify(
        monkeypatch,
        lambda: _bind13_forge_foreign_reassignment(base, s2, sha),
        callers={"_require_d2_lines", "_load_d2_rows"})
    # ① 门内交错（B9）：门核通过 → 追加虚假外归属 → 读端读取
    try:
        merged = run_fixed._require_d2_lines(base, required_batches={1, 2})
    except RuntimeError as exc:
        assert state["fired"] == 1, "交错未在门核之后触发——拒绝另有来源"
        # 按原已核视图拒绝漏列（不是重新验链才拒：消息是列全门）
        assert "不完整" in str(exc) and "应列 2 片" in str(exc), str(exc)
        assert (base / run_fixed.CHECKPOINT_FILE).read_bytes() \
            == state["cp_after"]  # 读端零写入
    else:
        pytest.fail(
            "父版红判别点（绑定十四次·B2·B9）：门核通过后、读端读取之前"
            "追加的虚假外归属被读端**重读**采信——独立读回入口读回 %d 键、"
            "全 True/PASS/allowed=%s、d2_claim_ok=%s"
            % _bind14_flip_view(merged))
    # ② 带外直调（静止 forged 盘面）：读端自身先验链，只用其返回值
    _bind13_forge_foreign_reassignment(d_static, s2, sha)
    try:
        merged = run_fixed._load_d2_rows(d_static)
    except RuntimeError as exc:
        assert "片头" in str(exc) or "不一致" in str(exc), str(exc)
    else:
        pytest.fail(
            "父版红判别点（绑定十四次·B2·带外直调）：静止 forged 盘面直接"
            "读端读回 %d 键、全 True/PASS/allowed=%s、d2_claim_ok=%s（函数"
            "自身不核链）" % _bind14_flip_view(merged))


def test_bind14_d2_full_batch_claim_consumes_gate_returned_rows(
        tmp_path, monkeypatch):
    """bind14 阻断 B2（裁决：「完整批最终计算 d2_claim_ok 时也须消费这次门
    返回的行」——L1568／L1569）：完整批（不传 only）批末的门核通过之后、
    读端读取之前追加虚假外归属——父版门内读回（L1223）与随后的 L1569 重读
    都采信重读的登记：`run_batch` 返回 `d2_claim_ok=True`、合并 16 键全
    True / PASS / allowed，并把 `claim=True` 写进日志。修后：批末
    `d2_claim_ok` 直接取门返回的行（已核视图）——按原已核视图拒绝漏列，
    不再重读。盘面＝16 键账（`_bind13_seed_16key_ledger`）＋批 3 的
    A2-1000 全量播种（完整批只跑这一条，不真跑 rep）。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    monkeypatch.setattr(run_fixed, "fixed_out_root", lambda: tmp_path / "runs")
    rid = "BIND14FULL-01"
    d = tmp_path / f"{_BIND14_COMMIT}-{rid}"
    d.mkdir()
    s2, sha = _bind13_seed_16key_ledger(d)
    run_fixed._seed_stage(d, "A2-1000", 1, runner.rep_range("A2-1000", 1),
                          run_fixed._forge_a2_env)
    _release_claim(d, runner.list_shards(d, "A2-1000", 1)[0])
    _bind13_write_d2_lines(d)
    logs = []
    monkeypatch.setattr(run_fixed, "_log", lambda msg: logs.append(msg))
    state = _bind14_interleave_after_verify(
        monkeypatch, lambda: _bind13_forge_foreign_reassignment(d, s2, sha),
        callers={"_require_d2_lines", "_load_d2_rows"})
    try:
        res = run_fixed.run_batch(3, rid, _bind14_signature(), out_root=tmp_path)
    except RuntimeError as exc:
        assert state["fired"] == 1, "交错未在批末门核之后触发——拒绝另有来源"
        assert "不完整" in str(exc) and "应列 2 片" in str(exc), str(exc)
        assert not [m for m in logs if "claim=True" in m]
        return
    pytest.fail(
        "父版红判别点（绑定十四次·B2·完整批）：批末 d2_claim_ok 由验链后"
        "**重读**的登记算出——返回值 d2_claim_ok=%s、合并 %d 键、全 True/"
        "PASS/allowed=%s、batch_complete=%s；日志 %s"
        % (res["d2_claim_ok"], len(res["d2_merged_rows"]),
           all(v == _BIND14_FLIPPED for v in res["d2_merged_rows"].values()),
           res["batch_complete"], _bind14_claim_lines("\n".join(logs))))


def test_bind14_d2_only_subset_readback_verified_and_claim_not_exposed(
        tmp_path, monkeypatch, capsys):
    """bind14 阻断 B2（裁决 Q2.2：「--only 可以少批、少行。凡计算并对外
    给出 16 键布尔值，必须走已核归属读回」）：`--only` 子集在父版跳过批末
    的门，L1569 直接读端——恢复核验之后、读端读取之前追加的虚假外归属被
    采信：返回值 `d2_claim_ok=True`、L1660 无条件把 `claim=True` 写进日志
    （stdout）、CLI 因 `only_subset` 返回 rc=2（审核② 所记「不外露」有误）。
    修后：子集末的读回同样先验链、只消费其返回值——交错盘面受控拒绝、
    对外不给出翻转的 16 键布尔值；诚实盘面照常读回（`N2-400-b3` 仍为
    `False / PASS / allowed`、全域 `False`）、不写正式 D2 行、`batch_complete
    =False`、rc=2。三段各用独立运行目录，均经 `main()` 实走（返回值取自
    `run_batch` 的返回对象、stdout 取实际输出、退出码取 `main()` 返回）。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    monkeypatch.setattr(run_fixed, "fixed_out_root", lambda: tmp_path / "runs")
    sig = _bind14_signature()
    real_batch = run_fixed.run_batch
    captured = {}

    def _spy(*args, **kwargs):
        captured["res"] = real_batch(*args, **kwargs)
        return captured["res"]

    monkeypatch.setattr(run_fixed, "run_batch", _spy)

    def _ledger(rid, honest):
        d = tmp_path / "runs" / f"{_BIND14_COMMIT}-{rid}"
        d.mkdir(parents=True)
        s2, sha = _bind13_seed_16key_ledger(d)
        run_fixed._seed_stage(d, "S-3", 1, runner.rep_range("S-3", 1),
                              run_fixed._forge_neg_env)
        _release_claim(d, runner.list_shards(d, "S-3", 1)[0])
        if honest:
            # 诚实账：N2-400-b3 行列全两段（stage 2 片零成功键、未获准追加）
            rows1 = {sid: {"complete": True, "verdict": "PASS",
                           "signout": "allowed"}
                     for sid in sorted(run_fixed._d2_expected_conditions(1))}
            rows1["N2-400-b3"]["complete"] = False
            run_fixed._append_d2_rows(d, 1, rows1)  # source 由写端全量绑定
            run_fixed._append_d2_rows(d, 2, _d2_pos_rows())
        else:
            _bind13_write_d2_lines(d)  # N2-400-b3 行漏列 stage 2 片
        monkeypatch.setattr(sys, "argv",
                            ["run_fixed.py", "--batch", "1", "--run-id", rid,
                             "--signature-sha256", sig, "--only", "S-3"])
        return d, s2, sha

    def _run_main():
        capsys.readouterr()
        captured.clear()
        rc = run_fixed.main()
        return rc, capsys.readouterr().out, captured["res"]

    # ① 诚实盘面（正例钉，父版与修后行为一致）：子集读回 False、rc=2、
    # 不写正式 D2 行
    d, s2, sha = _ledger("BIND14ONLY-A", honest=True)
    d2_before = (d / run_fixed.D2_ROWS_FILE).read_bytes()
    rc, out, res = _run_main()
    assert rc == 2 and res["batch_complete"] is False
    assert res["d2_claim_ok"] is False
    assert res["d2_merged_rows"]["N2-400-b3"] == {
        "complete": False, "verdict": "PASS", "signout": "allowed"}
    assert "D2 合并键 16（claim=False）" in out
    assert "批次未完成：only_subset" in out
    assert (d / run_fixed.D2_ROWS_FILE).read_bytes() == d2_before

    # ② 交错（父版 `--only` 路径唯一的那次链核＝恢复核验；核后、读前追加）
    d, s2, sha = _ledger("BIND14ONLY-B", honest=False)
    state = _bind14_interleave_after_verify(
        monkeypatch, lambda: _bind13_forge_foreign_reassignment(d, s2, sha))
    try:
        rc, out, res = _run_main()
    except RuntimeError as exc:
        assert state["fired"] == 1, "交错未在恢复核验之后触发——拒绝另有来源"
        # 第六批 Q1·R1：同一缺陷在更早处受控拒——恢复出口的写前核对（核后、
        # 交回批次之前盘面已变）；读端自身的链核拒点不再到达
        assert ("已变化" in str(exc) or "片头" in str(exc)
                or "不一致" in str(exc)), str(exc)
        assert all("claim=True" not in ln
                   for ln in _bind14_claim_lines(capsys.readouterr().out))
        return
    pytest.fail(
        "父版红判别点（绑定十四次·B2·--only）：恢复核验之后、读端读取之前"
        "追加的虚假外归属被重读采信并对外给出——返回值 d2_claim_ok=%s"
        "（合并 %d 键）、stdout %s、退出码 %s（only_subset）"
        % (res["d2_claim_ok"], len(res["d2_merged_rows"]),
           _bind14_claim_lines(out), rc))


def test_bind14_d2_only_subset_final_readback_goes_through_gate(
        tmp_path, monkeypatch, capsys):
    """bind14 B2 配套（本版单侧验收·`--only` 子集末的读回先经链核）：门
    （`_load_d2_rows`／`_require_d2_lines`）的那一次链核通过之后追加虚假外
    归属——父版 `--only` 路径根本没有这一次链核（触发计数为 0）；修后子集
    末的读回走门、且只消费门返回的行：按原已核视图拒绝漏列（消息是列全
    门、不是重新验链的「片头与登记不一致」）、stdout 不外露 `claim=True`。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    monkeypatch.setattr(run_fixed, "fixed_out_root", lambda: tmp_path / "runs")
    sig = _bind14_signature()
    rid = "BIND14ONLY-C"
    d = tmp_path / "runs" / f"{_BIND14_COMMIT}-{rid}"
    d.mkdir(parents=True)
    s2, sha = _bind13_seed_16key_ledger(d)
    run_fixed._seed_stage(d, "S-3", 1, runner.rep_range("S-3", 1),
                          run_fixed._forge_neg_env)
    _release_claim(d, runner.list_shards(d, "S-3", 1)[0])
    _bind13_write_d2_lines(d)
    monkeypatch.setattr(sys, "argv",
                        ["run_fixed.py", "--batch", "1", "--run-id", rid,
                         "--signature-sha256", sig, "--only", "S-3"])
    state = _bind14_interleave_after_verify(
        monkeypatch, lambda: _bind13_forge_foreign_reassignment(d, s2, sha),
        callers={"_require_d2_lines", "_load_d2_rows"})
    with pytest.raises(RuntimeError, match="片头|不一致|不完整|应列") as ei:
        run_fixed.main()
    out = capsys.readouterr().out
    assert all("claim=True" not in ln for ln in _bind14_claim_lines(out))
    assert state["fired"] == 1, "`--only` 子集末的读回未经链核门"
    assert "不完整" in str(ei.value) and "应列 2 片" in str(ei.value)
    assert (d / run_fixed.CHECKPOINT_FILE).read_bytes() == state["cp_after"]


def test_bind14_nested_protocol_cannot_shadow_top_level_driver_registration(
        tmp_path, monkeypatch):
    """bind14 阻断 B3（裁决 Q1 第 4 点·续算身份前置）：父版 `resume_plan`
    只要原清单有字典型 `protocol` 就优先用它、顶层五字段一字不核——仅删
    顶层 `code_hashes["run_fixed.py"]`、删整张 `code_hashes` 表、或顶层填
    CRLF 实体哈希（三者无嵌套时本受控拒），各加一份正确的七键 `protocol`
    即被两个恢复入口接受并补发布（2→3→3）；锚工具
    `extract_identity_hashes` 只读顶层 `code_hashes['run_fixed.py']`，对同
    一份清单实际拒绝。修后（裁决 Q2.4）：**正式运行身份以顶层登记为准**
    ——顶层五字段恒与当前协议逐字段相等；`protocol` 键存在时须为 JSON
    对象且与当前协议相等（两种协议表示并存时须一致；非对象不作「未
    声明」——父版静默忽略 null／数组）。诚实原生七键与两份一致的表示放
    行；旧六键材料保留数据可读性（`read_manifest`／`load_shard`／
    `merge_shards` 不受影响），续算依既有规则受控拒。"""
    import copy
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    logs = []
    monkeypatch.setattr(run_fixed, "_log", lambda msg: logs.append(msg))
    env0 = runner.run_scenario_rep("S-3", 0)
    base, p, man = _bind14_pending_ledger(tmp_path, env0)
    proto = runner.default_protocol()
    assert "run_fixed.py" in proto["code_hashes"]  # 前提自证：当前协议七键
    crlf_sha = _bind13_driver_crlf_sha256()
    assert crlf_sha != proto["code_hashes"]["run_fixed.py"]

    def _six(q):
        q = copy.deepcopy(q)
        q["code_hashes"].pop("run_fixed.py")
        return q

    def _crlf(q):
        q = copy.deepcopy(q)
        q["code_hashes"]["run_fixed.py"] = crlf_sha
        return q

    def _nested(value):
        return lambda m: m.__setitem__("protocol", copy.deepcopy(value))

    def _drop_driver(m):
        m["code_hashes"].pop("run_fixed.py")

    def _drop_table(m):
        m.pop("code_hashes")

    def _crlf_top(m):
        m["code_hashes"]["run_fixed.py"] = crlf_sha

    def _drop_rng(m):
        m.pop("rng")

    def _both(first, second):
        def _fix(m):
            first(m)
            second(m)
        return _fix

    bad = [("顶层缺驱动键＋正确嵌套（裁决）", _both(_drop_driver, _nested(proto))),
           ("顶层缺整张 code_hashes＋正确嵌套（裁决）", _both(_drop_table, _nested(proto))),
           ("顶层 CRLF 哈希＋正确嵌套（裁决）", _both(_crlf_top, _nested(proto))),
           ("顶层缺 rng＋正确嵌套", _both(_drop_rng, _nested(proto))),
           ("顶层缺整张表＋嵌套 null", _both(_drop_table, _nested(None))),
           ("顶层诚实＋嵌套 null（被静默忽略）", _nested(None)),
           ("顶层诚实＋嵌套 []（被静默忽略）", _nested([])),
           ("顶层诚实＋嵌套六键（两份不一致）", _nested(_six(proto))),
           ("顶层 CRLF＋嵌套 CRLF（两份一致但都错）", _both(_crlf_top, _nested(_crlf(proto))))]
    rows = []
    for i, (label, fixup) in enumerate(bad):
        d = _bind14_row_dir(tmp_path, base, f"proto-{i}", man, fixup)
        rows.append((label, _bind14_read_both_entries(d, logs)))
    # 判别点：非法例在两个入口受控拒绝、检查点逐字节不变、零 release
    _bind14_assert_rows_rejected(rows, "续算协议", "B3 顶层登记恒核")
    # 正例钉（不回退）：诚实原生七键、两份一致的表示——两个入口放行
    good = []
    for label, name2, fixup in (
            ("诚实原生七键（无嵌套）", "native", lambda m: None),
            ("两份一致的表示", "dual", _nested(proto))):
        d = _bind14_row_dir(tmp_path, base, name2, man, fixup)
        good.append((label, _bind14_read_both_entries(d, logs)))
    _bind14_assert_rows_accepted(good, "B3 诚实/一致表示")
    # 旧六键材料保留数据可读性（续算依既有规则受控拒）
    d6 = tmp_path / "legacy-six"
    d6.mkdir()
    man6 = _six(man)
    man6["shards"] = {}
    mp6 = runner.write_manifest(d6, man6)
    read6 = runner.read_manifest(mp6)
    assert len(read6["code_hashes"]) == 6 \
        and "run_fixed.py" not in read6["code_hashes"]
    payload = runner._build_shard_payload("S-3", 1, 0, 1, {0: env0},
                                          {"0": _four_field_ok()}, None)
    payload["meta"]["protocol"]["code_hashes"].pop("run_fixed.py")
    payload.pop("sha256", None)
    payload["sha256"] = hashlib.sha256(
        runner._canonical_bytes(payload)).hexdigest()
    six_shard = runner._write_payload(
        d6 / "shard-S-3-stage1-00000-00001.json", payload)
    assert set(runner.load_shard(six_shard)["meta"]["protocol"][
        "code_hashes"]) == set(proto["code_hashes"]) - {"run_fixed.py"}
    assert set(runner.merge_shards([six_shard], expected_reps=[0])) == {0}
    with pytest.raises(runner.ProtocolMismatchError, match="续算协议"):
        runner.resume_plan(d6, "S-3", stage=1,
                           expected_reps=[0], manifest=read6,
                           run_id="rid", signature_sha256=_bind14_signature())
    with pytest.raises(runner.ProtocolMismatchError, match="分片协议"):
        runner.resume_plan(d6, "S-3", stage=1, expected_reps=[0],
                           shard_paths=[six_shard])


def test_bind14_writer_every_line_canonical_bytes_no_cr(tmp_path, monkeypatch):
    """bind14 N1（裁决 Q3·写端用例逐行断言）：bind13 的 writer 用例只核
    检查点**最后一行**（release）与文件结尾——attest 写端若回归为文本模式
    写端（默认分隔符的非规范体＋文本层 CRLF 行尾），官方测试全绿（审核②
    变异 M7 存活）。本用例对四处写端的**实际产出**逐行断言：intent、
    attest、release 三行与 D2 行每一行都等于规范字节（UTF-8 紧凑、排序键
    ——独立口径 `json.dumps` 与锚工具 `canonical_line_bytes`、驱动
    `_canonical_line` 三者逐字节相等），全文无 CR、以 LF 分行且无空行；
    `prev` 链按前一行解析体的规范字节续接；D2 行内 `line_sha256`＝去掉
    该字段的 body 的规范字节哈希。保留真实锚工具 `write`／`check`。"""
    import importlib.util
    from t234 import run_fixed
    commit = _BIND14_COMMIT
    monkeypatch.setattr(runner, "run_identity", lambda: commit)
    sig = _bind14_signature()
    tool_path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / \
        "t234_review_anchor.py"
    spec = importlib.util.spec_from_file_location(
        "t234_review_anchor_bind14", tool_path)
    anchor = importlib.util.module_from_spec(spec)
    sys.modules["t234_review_anchor_bind14"] = anchor
    spec.loader.exec_module(anchor)

    def _canonical(obj):
        # 规范字节的独立口径（不借驱动 `_canonical_line`）
        return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")

    def _assert_canonical_file(path, kinds):
        raw = path.read_bytes()
        assert b"\r" not in raw, "全文不得有 CR（显式 LF 分行）"
        assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
        lines = raw.split(b"\n")[:-1]
        assert all(lines), "不得有空行"
        objs = [json.loads(ln) for ln in lines]
        for ln, obj in zip(lines, objs):
            assert ln == _canonical(obj), (ln[:80],)
            assert ln == anchor.canonical_line_bytes(obj)
            assert ln == run_fixed._canonical_line(obj)
        assert [o.get("kind") for o in objs] == kinds
        return objs

    d = tmp_path / f"{commit}-bind14w"
    d.mkdir()
    env0 = runner.run_scenario_rep("S-3", 0)
    runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                       records={0: env0},
                       resources={"0": _four_field_ok()})
    # 四处写端的实际产出：intent → attest → release（检查点三行）＋ D2 一行
    run_fixed._append_intent(d, "S-3", 1, [0])
    run_fixed._append_attest(d, run_fixed._attest_entries(d, "S-3", 1, [0]))
    run_fixed._append_checkpoint(d, run_fixed._release_entries_for_intent(
        d, "S-3", 1, [0]))
    d2_line = run_fixed._append_d2_rows(d, 1, {
        sid: {"complete": True, "verdict": "PASS", "signout": "allowed"}
        for sid in sorted(run_fixed._d2_expected_conditions(1))})
    cp_objs = _assert_canonical_file(d / run_fixed.CHECKPOINT_FILE,
                                     ["intent", "attest", "release"])
    d2_objs = _assert_canonical_file(d / run_fixed.D2_ROWS_FILE, [None])
    # prev 链按前一行解析体的规范字节续接（首行 genesis）
    prev = "genesis"
    for obj in cp_objs:
        assert obj["prev"] == prev
        prev = hashlib.sha256(_canonical(obj)).hexdigest()
    # D2 行内 line_sha256＝去掉该字段的 body 的规范字节哈希
    body = {k: v for k, v in d2_objs[0].items() if k != "line_sha256"}
    assert d2_objs[0]["line_sha256"] == d2_line["line_sha256"] \
        == hashlib.sha256(_canonical(body)).hexdigest()
    # 真实锚工具 write / check：写端实际产出的字节留锚、追加一行后前缀核对通过
    man = runner.build_manifest(d, commit=commit, run_id="bind14w",
                                signature_sha256=sig)
    runner.write_manifest(d, man)
    result = anchor.write_anchor(d, 1, commit, anchor_root=tmp_path / "anchors")
    anchor_obj = json.loads(Path(result["anchor"]).read_bytes())
    assert anchor_obj["d2_sha256"] == hashlib.sha256(
        (d / run_fixed.D2_ROWS_FILE).read_bytes()).hexdigest()
    cp_before = (d / run_fixed.CHECKPOINT_FILE).read_bytes()
    run_fixed._append_intent(d, "S-3", 1, [0])
    assert (d / run_fixed.CHECKPOINT_FILE).read_bytes().startswith(cp_before)
    chk = anchor.check_anchor(d, Path(result["anchor"]))
    assert chk["verdict"] == "pass", chk["problems"]


def test_bind14_d2_full_batch_claim_is_the_gate_return_value(tmp_path,
                                                             monkeypatch):
    """bind14 B2 配套（裁决 Q2.2：「完整批应直接使用 L1568 的返回值」）：
    诚实盘面的完整批（不传 only）——`run_batch` 返回的 `d2_merged_rows`
    **就是**门 `_require_d2_lines` 返回的那个对象（同一份已核读回，批末
    不另读一遍），`d2_claim_ok` 由它算出（`N2-400-b3` 仍为 `False / PASS /
    allowed`、全域 `False`）。父版（及变异「门之后另读一遍」）丢弃门的返回
    值、以第二次读取的对象入账——对象不同一即红。翻转类用例杀不到「第二
    次读不验链」的变异（诚实行列全的行在 forged 归属下只会被误拒为漏列、
    漏列行已被门拒——失败关闭），本用例按裁决口径钉住结构：门返回值被
    **直接使用**。"""
    from t234 import gates as t234gates
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    monkeypatch.setattr(run_fixed, "fixed_out_root", lambda: tmp_path / "runs")
    rid = "BIND14GATE-01"
    d = tmp_path / f"{_BIND14_COMMIT}-{rid}"
    d.mkdir()
    _bind13_seed_16key_ledger(d)
    run_fixed._seed_stage(d, "A2-1000", 1, runner.rep_range("A2-1000", 1),
                          run_fixed._forge_a2_env)
    _release_claim(d, runner.list_shards(d, "A2-1000", 1)[0])
    # 诚实账：N2-400-b3 行列全两段（stage 2 片零成功键、未获准追加）
    rows1 = {sid: {"complete": True, "verdict": "PASS", "signout": "allowed"}
             for sid in sorted(run_fixed._d2_expected_conditions(1))}
    rows1["N2-400-b3"]["complete"] = False
    run_fixed._append_d2_rows(d, 1, rows1)  # source 由写端全量绑定
    run_fixed._append_d2_rows(d, 2, _d2_pos_rows())
    real_gate = run_fixed._require_d2_lines
    captured = {}

    def _gate_spy(*args, **kwargs):
        captured["rows"] = real_gate(*args, **kwargs)
        return captured["rows"]

    monkeypatch.setattr(run_fixed, "_require_d2_lines", _gate_spy)
    res = run_fixed.run_batch(3, rid, _bind14_signature(), out_root=tmp_path)
    assert captured["rows"] is not None and len(captured["rows"]) == 16
    assert res["d2_merged_rows"] is captured["rows"]
    assert res["d2_claim_ok"] is False \
        and res["d2_claim_ok"] is t234gates.d2_claim_ok(captured["rows"])
    assert res["d2_merged_rows"]["N2-400-b3"] == {
        "complete": False, "verdict": "PASS", "signout": "allowed"}


# ===========================================================================
# codex 审核①第十五次 Q2 ⑧（合并裁决 D129 Q7 第 1 位）——恢复路径核后重读
# （争议 ⑧）：独审 §8 的 V0／V2／V1／V3／V5 直接父对照＋无清单恢复对照
# ===========================================================================
#
# 位置（第十五次签准的固定顶 453c98f 的驱动行号）：`_resume_checkpoint` 在
# L1299 调 `_verify_checkpoint_chain` 却不取返回值，其后候选登记（L1319 →
# `_checkpoint_adopted_shards` L585）、待发布选择（L1334 → L566 → L539）与
# 追加端（L568 → `_append_checkpoint` L678）三次以 `_read_lines` **重读**
# 检查点；无清单路径的补发布（L1295）同样重读 L1292 扫描已核过的盘面。
# 手法同 B9（`_bind14_interleave_after_verify`）：包装真实的核验步骤，**真实
# 核验通过之后**改盘面，再返回已核结果。逐行读数：候选片（候选清单 `ext`
# 相对原清单登记多出的片）、对账完成键（`resume_plan` 返回的 completed）、
# 检查点行数（外部变化前→外部变化后→本进程之后）与本进程净追加、下一次
# 链核。通过时读数随输出打印（`-rP`／`-s`），不符合时整表进失败消息。


def _rr8_outcome(fn):
    """一次调用的结果三分：accept／reject（RuntimeError 子类＝受控拒）／
    uncontrolled（其余异常类型——裸异常照录）。"""
    try:
        return ("accept", fn())
    except RuntimeError as exc:
        return ("reject", type(exc).__name__, str(exc))
    except Exception as exc:  # noqa: BLE001 —— 不受控的异常类型照录
        return ("uncontrolled", type(exc).__name__, str(exc))


def _rr8_forge_line(d, obj, broken_prev=False):
    """外部写者的一条检查点行：prev 取当前盘上末行的规范字节哈希（与正式
    写端同形——规范行体＋显式 LF）；`broken_prev=True` 时写 genesis（链断）。"""
    from t234 import run_fixed
    lines = run_fixed._read_lines(d, run_fixed.CHECKPOINT_FILE)
    prev = (hashlib.sha256(run_fixed._canonical_line(lines[-1])).hexdigest()
            if lines else "genesis")
    if broken_prev:
        prev = "genesis"
    with open(Path(d) / run_fixed.CHECKPOINT_FILE, "ab") as fh:
        fh.write(run_fixed._canonical_line(dict(obj, prev=prev)) + b"\n")


def _rr8_hooks(monkeypatch, registered, forge=None, at=None):
    """交错夹具：`at` 点名的真实步骤**通过之后**执行一次 `forge()`。
    - "verify"：包装 `run_fixed._verify_checkpoint_chain`（有清单路径 L1299
      的那一次链核——与 B9 同型）；
    - "inventory"：包装 `run_fixed._full_directory_inventory`（无清单路径＝
      首批扫描 L1292 的链核与认领覆盖核之后、L1295 补发布之前；该步是扫描
      的最后一步，空目录态同样经过）；
    - "reconcile"：包装 `runner.resume_plan`（原清单全部对账通过之后、
      L1334 补发布之前）。
    `runner.resume_plan` 的包装同时记录候选登记（候选清单 `ext` 相对原清单
    登记 `registered` 多出的片）与对账完成键（返回的 completed；抛错记拒）。
    返回 state：`fired`、`cp_after`（外部写者落盘之后的检查点字节）、
    `plans`、`real_verify`（未经包装的链核，供「下一次链核」读数）。"""
    from t234 import run_fixed
    real_verify = run_fixed._verify_checkpoint_chain
    real_inventory = run_fixed._full_directory_inventory
    real_plan = runner.resume_plan
    state = {"fired": 0, "cp_after": None, "plans": [],
             "real_verify": real_verify}

    def _fire(out_dir):
        if forge is not None and not state["fired"]:
            state["fired"] += 1
            forge()
            cp = Path(out_dir) / run_fixed.CHECKPOINT_FILE
            state["cp_after"] = cp.read_bytes() if cp.is_file() else b""

    def _verify(out_dir):
        lines = real_verify(out_dir)  # 真实链核：触发之前的盘面通过
        if at == "verify":
            _fire(out_dir)
        return lines

    def _inventory(out_dir):
        out = real_inventory(out_dir)
        if at == "inventory":
            _fire(out_dir)
        return out

    def _plan(*args, **kwargs):
        ext = kwargs.get("manifest")
        cands = sorted(set(ext["shards"]) - set(registered)) if (
            isinstance(ext, dict) and isinstance(ext.get("shards"), dict)) \
            else []
        try:
            plan = real_plan(*args, **kwargs)
        except Exception as exc:
            state["plans"].append(
                {"candidates": cands, "completed": None,
                 "raised": "%s: %s" % (type(exc).__name__, str(exc)[:40])})
            raise
        state["plans"].append(
            {"candidates": cands, "completed": plan["completed"]})
        if at == "reconcile":
            _fire(kwargs.get("out_dir", args[0] if args else None))
        return plan

    monkeypatch.setattr(run_fixed, "_verify_checkpoint_chain", _verify)
    monkeypatch.setattr(run_fixed, "_full_directory_inventory", _inventory)
    monkeypatch.setattr(runner, "resume_plan", _plan)
    return state


def _rr8_releases(raw):
    return [ln["shard"] for ln in
            (json.loads(x) for x in raw.splitlines() if x.strip())
            if ln.get("kind") == "release"]


def _rr8_run(d, monkeypatch, sig, registered=(), forge=None, at=None):
    """在盘面 `d` 上实走一次正式恢复 `_resume_checkpoint`（交错按 `forge`／
    `at`），返回读数：外部变化前／后与本进程之后的检查点字节、本进程净追加
    字节（外部变化后的字节之后的部分）、恢复结果三分、对账记录、下一次链核
    （未经包装的 `_verify_checkpoint_chain`）、驱动日志。"""
    from t234 import run_fixed
    logs = []
    monkeypatch.setattr(run_fixed, "_log", lambda msg: logs.append(msg))
    state = _rr8_hooks(monkeypatch, registered, forge, at)
    cp = d / run_fixed.CHECKPOINT_FILE
    before = cp.read_bytes() if cp.is_file() else b""
    out = _rr8_outcome(
        lambda: run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig))
    external = state["cp_after"] if state["fired"] else before
    after = cp.read_bytes() if cp.is_file() else b""
    chain = _rr8_outcome(lambda: state["real_verify"](d))
    net = after[len(external):] if after.startswith(external) else None
    return {"before": before, "external": external, "after": after,
            "net": net, "out": out,
            "plan": state["plans"][-1] if state["plans"] else None,
            "chain": chain, "fired": state["fired"], "logs": list(logs)}


_RR8_STALE = "已变化|核验之后|受控退出|零追加"


def _rr8_fmt(label, r, names):
    """一行读数：恢复结果｜候选片｜对账完成键｜检查点行数（外部变化前→
    外部变化后→本进程之后；外部变化后的字节长度与 SHA-256 前 12 位）与
    本进程净追加｜下一次链核。"""
    import re
    p = r["plan"]
    if p is None:
        cands = done = "—（未到对账）"
    else:
        cands = "[%s]" % ", ".join(names.get(n, n) for n in p["candidates"])
        done = ("拒（%s）" % p["raised"]) if p["completed"] is None \
            else str(p["completed"])
    net = "?" if r["net"] is None else \
        "%d 行/%d B" % (r["net"].count(b"\n"), len(r["net"]))
    if r["chain"][0] == "accept":
        chain = "通过"
    else:
        chain = "拒「%s」" % re.sub(r"\s+", " ", r["chain"][2])[:36]
    if r["out"][0] == "accept":
        out = "接受"
    else:
        out = "%s %s「%s」" % (
            "受控拒" if r["out"][0] == "reject" else "不受控异常",
            r["out"][1], re.sub(r"\s+", " ", r["out"][2])[:44])
    return ("%s：恢复 %s｜候选片 %s｜对账完成键 %s｜检查点 %d→%d→%d 行"
            "（外部变化后 %d B，sha256 %s…）、本进程净追加 %s｜下一次链核 %s"
            % (label, out, cands, done, r["before"].count(b"\n"),
               r["external"].count(b"\n"), r["after"].count(b"\n"),
               len(r["external"]),
               hashlib.sha256(r["external"]).hexdigest()[:12], net, chain))


def _rr8_problems(r, expect, pattern, foreign, net, gain, chain):
    """判别器：返回该行不符合预期的问题列表（空＝符合）。
    `expect`＝恢复须受控拒绝还是接受；`pattern`＝拒绝消息须命中的正则；
    `foreign`＝不得进入候选登记的片；`net`＝本进程净追加行数；`gain`＝
    本进程允许新增的 release 片名；`chain`＝下一次链核（"accept"＝通过，
    其余为拒绝消息须命中的正则）。另核：对账完成键不得超出真片的 {0}。"""
    import re
    problems = []
    if expect == "reject":
        if r["out"][0] != "reject":
            problems.append(
                "恢复须受控拒绝，实际%s" % (
                    "接受" if r["out"][0] == "accept"
                    else "不受控异常 " + r["out"][1]))
        elif not re.search(pattern, r["out"][2]):
            problems.append("拒点消息未命中 /%s/：%s"
                            % (pattern, r["out"][2][:60]))
    elif r["out"][0] != "accept":
        problems.append("恢复须接受，实际 %s：%s"
                        % (r["out"][1], r["out"][2][:60]))
    p = r["plan"]
    if p is not None:
        hit = sorted(set(p["candidates"]) & set(foreign))
        if hit:
            problems.append("候选登记含外来片 %s" % hit)
        if p["completed"] is not None and set(p["completed"]) - {0}:
            problems.append("对账完成键被改成 %s" % p["completed"])
    got_net = None if r["net"] is None else r["net"].count(b"\n")
    if got_net != net:
        problems.append("本进程净追加须 %d 行，实际 %s"
                        % (net, "不可分辨" if got_net is None
                           else "%d 行" % got_net))
    added = set(_rr8_releases(r["after"])) - set(_rr8_releases(r["external"]))
    if added != set(gain):
        problems.append("本进程新增 release %s（应恰为 %s）"
                        % (sorted(added) or "无", sorted(gain) or "无"))
    if chain == "accept":
        if r["chain"][0] != "accept":
            problems.append("下一次链核应通过，实际拒「%s」" % r["chain"][2][:40])
    elif r["chain"][0] != "reject" or not re.search(chain, r["chain"][2]):
        problems.append("下一次链核须拒且命中 /%s/，实际%s"
                        % (chain, "通过" if r["chain"][0] == "accept"
                           else "拒「%s」" % r["chain"][2][:40]))
    return problems


def test_rr8_manifest_recovery_consumes_verified_view(tmp_path, monkeypatch):
    """第十五次 Q2 ⑧（独审 §8·有清单路径；直接父红）：验链通过之后、候选
    登记／待发布选择／追加 `prev` 之前盘面被改——父版三处重读采信未核行：
    V1／V3（Y＋伪造的孤立 release 行，prev 分别正确与 genesis）接受，候选
    登记含 Y、对账完成键由 `[0]` 变 `[0, 1]`，并在伪造行之后补 1 条
    release（2→4）；V5（对账通过之后、补发布之前插伪造 attest，指向不存在
    的片）接受，为未经核验的认领行补写发布凭据（2→5）。修后：L1299 的已核
    行贯穿候选登记与待发布选择——伪造行不在已核视图，Y 不获接纳、对账按
    「磁盘出现原 manifest 未登记的分片」拒；V5 的待发布集合只含真片，追加
    前核对盘上检查点与已核视图逐行相等，变化即受控退出。已核前缀失效时
    本进程**净追加零**、不取得发布凭据、完成键不增；下一次链核对遗留的
    伪造行照旧拒。对照：V0（无插入）首次 +1、重试 +0；V2（只放 Y，不插行）
    两版同拒。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    env1 = runner.run_scenario_rep("S-3", 1)
    ghost = "shard-S-3-stage1-fill-00002-00003-001.json"
    y_name = "shard-S-3-stage1-00001-00002.json"

    def _ledger(i):
        # 底账＝B1 的待发布片（intent、attest 两行）＋原生清单（登记该片）
        d = tmp_path / ("m%d" % i)
        d.mkdir()
        p = _bind13_pending_true_shard(d, env0)
        man = runner.build_manifest(d, commit=_BIND14_COMMIT, run_id="rid",
                                    signature_sha256=sig)
        runner.write_manifest(d, man)
        return d, p.name, tuple(man["shards"])

    def _put_y(d):
        return runner.write_shard(d, "S-3", stage=1, rep_lo=1, rep_hi=2,
                                  records={1: env1},
                                  resources={"1": _four_field_ok()})

    def _orphan_release(d, broken):
        def _forge():
            y = _put_y(d)
            _rr8_forge_line(d, {"kind": "release", "shard": y.name,
                                "sha256": runner.load_shard(y)["sha256"]},
                            broken_prev=broken)
        return _forge

    def _ghost_attest(d):
        def _forge():
            _rr8_forge_line(d, {
                "kind": "attest", "scenario": "S-3", "stage": 1,
                "shard": ghost, "sha256": "a" * 64, "keys": [2],
                "failed_keys": [], "attempt_keys": [2]})
        return _forge

    _, true, registered = _ledger(0)
    assert registered == (true,)  # 前提自证：原生清单只登记待发布真片
    names = {true: "真片", y_name: "Y", ghost: "幽灵片"}
    rows = [
        ("V0 对照（无插入）", None, None,
         dict(expect="accept", pattern=None, foreign=(), net=1, gain=[true],
              chain="accept")),
        ("V2 对照（只放 Y，不插行）",
         lambda d: (lambda: _put_y(d)), "verify",
         dict(expect="reject", pattern="未登记", foreign=(y_name,), net=0,
              gain=(), chain="accept")),
        ("V1 Y＋孤立 release（prev 正确）",
         lambda d: _orphan_release(d, False), "verify",
         dict(expect="reject", pattern="未登记|" + _RR8_STALE,
              foreign=(y_name,), net=0, gain=(), chain="孤立|断裂")),
        ("V3 Y＋孤立 release（prev=genesis，链断）",
         lambda d: _orphan_release(d, True), "verify",
         dict(expect="reject", pattern="未登记|" + _RR8_STALE,
              foreign=(y_name,), net=0, gain=(), chain="孤立|断裂")),
        ("V5 对账后、补发布前插伪造 attest（不存在的片）",
         _ghost_attest, "reconcile",
         dict(expect="reject", pattern=_RR8_STALE, foreign=(), net=0,
              gain=(), chain="丢失")),
    ]
    readings, bad = [], []
    for i, (label, make_forge, at, want) in enumerate(rows):
        d, _, registered_i = _ledger(i + 1)
        forge = make_forge(d) if make_forge else None
        r = _rr8_run(d, monkeypatch, sig, registered=registered_i,
                     forge=forge, at=at)
        readings.append(_rr8_fmt(label, r, names))
        problems = _rr8_problems(r, **want)
        if make_forge is None:
            # 诚实待发布：首次 +1（已核 attest 的 release）之后重试 +0
            run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)
            if (d / run_fixed.CHECKPOINT_FILE).read_bytes() != r["after"]:
                problems.append("重试不是 +0")
        if problems:
            bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "父版红判别点（第十五次 Q2 ⑧·有清单路径）：%d/%d 行不符合——\n%s\n"
            "逐行读数：\n%s"
            % (len(bad), len(rows), "\n".join(bad), table))


def test_rr8_no_manifest_scan_threads_verified_view(tmp_path, monkeypatch):
    """第十五次 Q2 ⑧（无清单恢复对照；直接父红）：首批中断路径的扫描
    （L1292：链核＋认领覆盖核）通过之后、补发布（L1295）之前盘面被改——父版
    补发布以重读的盘面选待发布集合、以重读的末行算 `prev`：①扫描后插 Y＋
    伪造的孤立 release 行→本进程的 release 接在伪造行之后（2→4，下一次链核
    拒「孤立 release」）；②扫描后插伪造 attest（指向不存在的片）→为未经
    核验的认领行补写发布凭据（2→4，下一次链核拒「检查点登记的分片丢失」）；
    ③空目录态扫描后出现一条伪造 attest→父版为它补写 release（1→2 行）。
    修后（第十五次 Q2 ⑧）：扫描的已核行贯穿补发布——待发布集合只含已核
    attest，追加前核对盘上检查点与已核视图逐行规范字节相等，变化即受控
    退出、本进程净追加零。**第六批 Q1·R1**：空目录态的已核视图为空、无待
    发布，同样在交回批次之前核对盘面——预期由「接受、0」改为**受控拒、0**
    （此前恢复接受之后，批次随即为伪造认领补写 release，见
    `test_rr8_r1_recovery_exit_checks_view_before_batch`）。对照：首批中断·
    诚实待发布首次 +1、重试 +0；空目录·诚实不产生检查点文件。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    env1 = runner.run_scenario_rep("S-3", 1)
    ghost = "shard-S-3-stage1-fill-00002-00003-001.json"
    y_name = "shard-S-3-stage1-00001-00002.json"

    def _ledger(i, empty=False):
        d = tmp_path / ("n%d" % i)
        d.mkdir()
        if empty:
            return d, None
        return d, _bind13_pending_true_shard(d, env0).name

    def _put_y(d):
        return runner.write_shard(d, "S-3", stage=1, rep_lo=1, rep_hi=2,
                                  records={1: env1},
                                  resources={"1": _four_field_ok()})

    def _orphan_release(d):
        def _forge():
            y = _put_y(d)
            _rr8_forge_line(d, {"kind": "release", "shard": y.name,
                                "sha256": runner.load_shard(y)["sha256"]})
        return _forge

    def _ghost_attest(d):
        def _forge():
            _rr8_forge_line(d, {
                "kind": "attest", "scenario": "S-3", "stage": 1,
                "shard": ghost, "sha256": "a" * 64, "keys": [2],
                "failed_keys": [], "attempt_keys": [2]})
        return _forge

    _, true = _ledger(0)
    names = {true: "真片", y_name: "Y", ghost: "幽灵片"}
    rows = [
        ("N0 对照·首批中断诚实待发布", False, None, None,
         dict(expect="accept", pattern=None, foreign=(), net=1, gain=[true],
              chain="accept")),
        ("N-V1 扫描后插 Y＋孤立 release（prev 正确）", False,
         _orphan_release, "inventory",
         dict(expect="reject", pattern=_RR8_STALE, foreign=(y_name,), net=0,
              gain=(), chain="孤立|断裂")),
        ("N-V5 扫描后插伪造 attest（不存在的片）", False,
         _ghost_attest, "inventory",
         dict(expect="reject", pattern=_RR8_STALE, foreign=(), net=0,
              gain=(), chain="丢失")),
        ("N-空目录·诚实", True, None, None,
         dict(expect="accept", pattern=None, foreign=(), net=0, gain=(),
              chain="accept")),
        ("N-空目录·扫描后出现伪造 attest（不存在的片）", True,
         _ghost_attest, "inventory",
         dict(expect="reject", pattern=_RR8_STALE, foreign=(), net=0, gain=(),
              chain="丢失")),
    ]
    readings, bad = [], []
    for i, (label, empty, make_forge, at, want) in enumerate(rows):
        d, _ = _ledger(i + 1, empty)
        forge = make_forge(d) if make_forge else None
        r = _rr8_run(d, monkeypatch, sig, forge=forge, at=at)
        readings.append(_rr8_fmt(label, r, names))
        problems = _rr8_problems(r, **want)
        if make_forge is None:
            run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)  # 重试
            cp = d / run_fixed.CHECKPOINT_FILE
            if empty:
                if cp.exists():
                    problems.append("空目录·诚实产生了检查点文件")
            elif cp.read_bytes() != r["after"]:
                problems.append("重试不是 +0")
        if problems:
            bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "父版红判别点（第十五次 Q2 ⑧·无清单路径）：%d/%d 行不符合——\n%s\n"
            "逐行读数：\n%s"
            % (len(bad), len(rows), "\n".join(bad), table))


def test_rr8_multi_pending_consecutive_prev_and_retry_idempotent(
        tmp_path, monkeypatch):
    """第十五次 Q2 ⑧ 正例钉（两版一致，不回退）：合法的**多条**待发布认领
    （同一意图行下互不重叠的两张片，attest 已写、release 未写）在两条恢复
    路径（有清单／无清单）上各自补写 2 条 release——`prev` 连续相接（首条
    接在已核视图末行即最后一条 attest 的规范字节哈希上，第二条接在第一条
    release 上），下一次链核通过、已核库存两片俱在；同一身份重试 +0
    （幂等）；全文逐行规范字节、显式 LF、无 CR。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    envs = {k: runner.run_scenario_rep("S-3", k) for k in (0, 1)}
    for tag, with_manifest in (("manifest", True), ("scan", False)):
        d = tmp_path / ("multi-" + tag)
        d.mkdir()
        run_fixed._append_intent(d, "S-3", 1, [0, 1])
        pa = runner.write_shard(d, "S-3", stage=1, rep_lo=0, rep_hi=1,
                                records={0: envs[0]},
                                resources={"0": _four_field_ok()})
        pb = runner.write_shard(d, "S-3", stage=1, rep_lo=1, rep_hi=2,
                                records={1: envs[1]},
                                resources={"1": _four_field_ok()})
        run_fixed._append_attest(d, run_fixed._attest_entries(d, "S-3", 1,
                                                               [0, 1]))
        if with_manifest:
            runner.write_manifest(d, runner.build_manifest(
                d, commit=_BIND14_COMMIT, run_id="rid", signature_sha256=sig))
        cp = d / run_fixed.CHECKPOINT_FILE
        raw0 = cp.read_bytes()
        assert [ln["kind"] for ln in run_fixed._read_lines(
            d, run_fixed.CHECKPOINT_FILE)] == ["intent", "attest", "attest"]
        run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)
        raw1 = cp.read_bytes()
        assert raw1.startswith(raw0) and b"\r" not in raw1
        assert raw1.endswith(b"\n") and not raw1.endswith(b"\n\n")
        added = [json.loads(x) for x in
                 raw1[len(raw0):].decode("utf-8").splitlines()]
        assert [ln["kind"] for ln in added] == ["release", "release"]
        assert [ln["shard"] for ln in added] == [pa.name, pb.name]
        head = [json.loads(x) for x in raw0.decode("utf-8").splitlines()]
        prev = hashlib.sha256(
            run_fixed._canonical_line(head[-1])).hexdigest()
        for ln in added:  # prev 连续相接：已核视图末行 → release₁ → release₂
            assert ln["prev"] == prev
            prev = hashlib.sha256(run_fixed._canonical_line(ln)).hexdigest()
        for raw_line in raw1.split(b"\n")[:-1]:  # 逐行规范字节（独立口径）
            assert raw_line == json.dumps(
                json.loads(raw_line), ensure_ascii=False, sort_keys=True,
                separators=(",", ":")).encode("utf-8")
        run_fixed._verify_checkpoint_chain(d)
        assert set(run_fixed._registered_shard_inventory(d)) == {pa.name,
                                                                 pb.name}
        run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)  # 重试 +0
        assert cp.read_bytes() == raw1


# ===========================================================================
# codex 2026-12-04 第六批裁决 Q1（D129）——⑧独审残留 R1／R2 合办（基线驱动
# 5cc4e1d5）：恢复出口的写前核对（R1）与写前核对的逐行规范字节比较（R2）；
# rr8 测试缺口（K6／K3／K4）入永久回归；旧快照正对照；初次验链遇坏行的既有
# 异常契约。手法同上：包装真实的核验步骤，真实核验通过之后改盘面。f1／f4 走
# **正常批次控制流**（`run_batch`，`only=["S-3"]`，只把 S-3 的首段 rep 范围换
# 成 0–4——补片与核账都按 `rep_range` 取范围）。读数随输出打印（`-rP`／`-s`），
# 不符合时整表进失败消息。
# ===========================================================================

_RR8_GHOST = "shard-S-3-stage1-fill-00002-00003-001.json"  # 盘上不存在的幽灵片


def _rr8_ghost(d):
    """外部写者的一条伪造认领行：指向盘上不存在的幽灵片（prev 取盘上末行）。"""
    return lambda: _rr8_forge_line(d, {
        "kind": "attest", "scenario": "S-3", "stage": 1, "shard": _RR8_GHOST,
        "sha256": "a" * 64, "keys": [2], "failed_keys": [], "attempt_keys": [2]})


def _rr8_released(d, env0):
    """「无待发布」底账：S-3 / stage 1 真片（成功键 {0}）已认领、已发布——
    intent、attest、release 三行。返回片路径。"""
    from t234 import run_fixed
    p = _bind13_pending_true_shard(d, env0)
    run_fixed._append_checkpoint(
        d, run_fixed._release_entries_for_intent(d, "S-3", 1, [0]))
    return p


def _rr8_ledger(d, env0, pending, manifest, rid="rid"):
    """一条恢复路径的底账：`pending`＝待发布真片（intent＋attest 两行），否则
    已发布真片（三行）；`manifest`＝另落原生清单（run_id＝`rid`）。返回
    （真片路径, 原生清单登记的片名元组——无清单为空）。"""
    p = _bind13_pending_true_shard(d, env0) if pending \
        else _rr8_released(d, env0)
    registered = ()
    if manifest:
        man = runner.build_manifest(d, commit=_BIND14_COMMIT, run_id=rid,
                                    signature_sha256=_bind14_signature())
        runner.write_manifest(d, man)
        registered = tuple(man["shards"])
    return p, registered


def _rr8_rewrite(d, idx, field, value):
    """外部写者**就地改写**第 `idx` 行（0 起）的一个字段、按规范行体写回——
    行数不变。类型改写（`1`→`1.0`／`true`、`[0]`→`[0.0]`／`[false]`）解析后与
    原值 Python 相等，规范字节不同。"""
    from t234 import run_fixed
    cp = d / run_fixed.CHECKPOINT_FILE
    lines = cp.read_bytes().split(b"\n")
    obj = json.loads(lines[idx])
    obj[field] = value
    lines[idx] = run_fixed._canonical_line(obj)
    cp.write_bytes(b"\n".join(lines))


def _rr8_unsort_line(d, idx):
    """外部写者只把第 `idx` 行（0 起）改写成键序反转的字节——解析体与规范
    字节都不变（非规范行体）。"""
    from t234 import run_fixed
    cp = d / run_fixed.CHECKPOINT_FILE
    lines = cp.read_bytes().split(b"\n")
    obj = dict(reversed(list(json.loads(lines[idx]).items())))
    lines[idx] = json.dumps(obj, ensure_ascii=False, sort_keys=False,
                            separators=(",", ":")).encode("utf-8")
    assert lines[idx] != run_fixed._canonical_line(obj)  # 自证：字节确有变化
    cp.write_bytes(b"\n".join(lines))


def _rr8_append_raw(d, raw):
    """外部写者直接追加原始字节（撕裂的半行、非 UTF-8 字节）。"""
    from t234 import run_fixed
    with open(Path(d) / run_fixed.CHECKPOINT_FILE, "ab") as fh:
        fh.write(raw)


def _rr8_restyle(d, style):
    """把盘上检查点**整体**改写成旧写者的非规范字节（解析体不变；原地重写，
    返回新字节）：`keys`＝键序反转、`space`＝分隔符带空格、`blank`＝首尾与行间
    各加空行、`crlf`＝CRLF 行尾、`all`＝四者俱全。"""
    from t234 import run_fixed
    cp = d / run_fixed.CHECKPOINT_FILE
    sep = (", ", ": ") if style in ("space", "all") else (",", ":")
    out = []
    for obj in run_fixed._read_lines(d, run_fixed.CHECKPOINT_FILE):
        if style in ("keys", "all"):
            obj = dict(reversed(list(obj.items())))
        out.append(json.dumps(obj, ensure_ascii=False, sort_keys=False,
                              separators=sep))
    body = "\n".join(out)
    if style in ("blank", "all"):
        body = "\n\n" + body.replace("\n", "\n\n") + "\n\n"
    raw = (body + "\n").encode("utf-8")
    if style in ("crlf", "all"):
        raw = raw.replace(b"\n", b"\r\n")
    cp.write_bytes(raw)
    return raw


def _rr8_lines(raw):
    """检查点原始字节逐行解析（跳过空行；不可解析的行照录为
    ("<不可解析>", 原始行)，不抛）。"""
    out = []
    for x in raw.splitlines():
        if not x.strip():
            continue
        try:
            out.append(json.loads(x))
        except Exception:  # noqa: BLE001 —— 外部字节照录
            out.append(("<不可解析>", x))
    return out


def _rr8_kind(ln):
    return ln.get("kind") if isinstance(ln, dict) else ln[0]


def _rr8_release_shards(raw):
    """检查点原始字节里各 release 行的片名（按链序）。"""
    return [ln["shard"] for ln in _rr8_lines(raw)
            if isinstance(ln, dict) and ln.get("kind") == "release"]


def _rr8_added(raw, base):
    """`base` 之后新增部分的（行数, 字节数, 各行 kind）；不是原样续接记
    `None`。"""
    if not raw.startswith(base):
        return None
    net = raw[len(base):]
    return (net.count(b"\n"), len(net), [_rr8_kind(ln) for ln in _rr8_lines(net)])


def _rr8_short(out, n=70):
    """一次调用结果三分的短记：接受／受控拒／不受控异常（消息压成单行）。"""
    import re
    if out[0] == "accept":
        return "接受"
    return "%s %s「%s」" % (
        "受控拒" if out[0] == "reject" else "不受控异常", out[1],
        re.sub(r"\s+", " ", out[2])[:n])


def _rr8_row_fmt(label, r, names, n=96):
    """一行读数（`_rr8_run` 的返回）：恢复结果（消息取前 `n` 字）｜检查点行数
    （外部变化前→外部变化后→本进程之后）与本进程净追加、新增 release｜下一次
    链核。"""
    net = "?" if r["net"] is None else \
        "%d 行/%d B" % (r["net"].count(b"\n"), len(r["net"]))
    added = [names.get(s, s) for s in sorted(
        set(_rr8_release_shards(r["after"]))
        - set(_rr8_release_shards(r["external"])))]
    return ("%s：恢复 %s｜检查点 %d→%d→%d 行、本进程净追加 %s｜新增 release %s"
            "｜下一次链核 %s"
            % (label, _rr8_short(r["out"], n),
               r["before"].count(b"\n"), r["external"].count(b"\n"),
               r["after"].count(b"\n"), net, added or "无",
               _rr8_short(r["chain"], 44)))


def _rr8_paths():
    """两条恢复路径的（标签, 是否有清单, 交错点）。"""
    return (("有清单", True, "reconcile"), ("无清单", False, "inventory"))


def _rr8_batch_env(monkeypatch, out_root):
    """走**正常批次控制流**的环境：运行身份取常量；只把 S-3 的首段 rep 范围
    换成 0–4（其余条件、阶段不变——批内补片与核账都按 `rep_range` 取范围）；
    固定输出根换到 `out_root`。返回（commit, 输出根）。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    real_range = runner.rep_range
    monkeypatch.setattr(runner, "rep_range", lambda sid, st: (
        list(range(5)) if (sid, st) == ("S-3", 1) else real_range(sid, st)))
    monkeypatch.setattr(run_fixed, "fixed_out_root", lambda: out_root)
    return _BIND14_COMMIT, out_root


def _rr8_batch(d, rid, out_root, monkeypatch, registered, forge, at):
    """在运行目录 `d` 上走一次**正常批次控制流**
    `run_batch(1, rid, sig, only=["S-3"], out_root=…)`；交错按 `forge`／`at`
    （同 `_rr8_hooks`），恢复段与批中段分开记。返回读数：`before`／`external`／
    `resume_at`／`after`＝检查点字节（运行前／外部写者落盘后／恢复交回批次
    时／批走完之后；无外部变化时 `external` 取恢复交回时的字节），`net`＝外部
    变化之后本进程追加的部分，`resume_net`＝恢复段净追加（有外部变化时自
    外部写者落盘后起算），`resume_at is None`＝恢复没有交回批次，
    `resume_file`＝恢复交回时检查点
    文件是否已在盘，`batch`＝`run_batch` 的结果三分（恢复段的异常原样穿出
    批次），`fills`＝`runner.fill_missing` 的（条件, 阶段, 键）列表，
    `resume_log`＝恢复段日志里的「对账通过」行，`plan`＝恢复段对账记录，
    `chain`＝下一次链核（未经包装），`completed_before`／`completed`＝运行
    前／后的盘上 S-3 / stage 1 完成键，`shards`／`added_rels`＝批走完之后
    盘上的分片／相对 `external` 新增的 release 片名。"""
    from t234 import run_fixed
    real_resume, real_fill = run_fixed._resume_checkpoint, runner.fill_missing
    cp = d / run_fixed.CHECKPOINT_FILE
    state = {"resume_at": None, "resume_file": None, "fills": []}
    logs = []

    def _read():
        return cp.read_bytes() if cp.is_file() else b""

    def _resume(*args, **kwargs):
        out = real_resume(*args, **kwargs)
        state["resume_at"], state["resume_file"] = _read(), cp.is_file()
        return out

    def _fill(*args, **kwargs):
        keys = args[3] if len(args) > 3 else kwargs.get("missing")
        state["fills"].append((args[1], args[2], list(keys)))
        return real_fill(*args, **kwargs)

    monkeypatch.setattr(run_fixed, "_log", lambda msg: logs.append(msg))
    monkeypatch.setattr(run_fixed, "_resume_checkpoint", _resume)
    monkeypatch.setattr(runner, "fill_missing", _fill)
    hooks = _rr8_hooks(monkeypatch, registered, forge, at)
    before = _read()
    completed_before = runner.stage_inventory(d, "S-3", 1)["completed_keys"]
    batch = _rr8_outcome(lambda: run_fixed.run_batch(
        1, rid, _bind14_signature(), only=["S-3"], out_root=out_root))
    external = hooks["cp_after"] if hooks["fired"] else \
        (state["resume_at"] if state["resume_at"] is not None else b"")
    after = _read()
    passed = [m for m in logs if "对账通过" in m or "扫描通过" in m]
    return {
        "before": before, "external": external, "after": after,
        "net": _rr8_added(after, external),
        "resume_at": state["resume_at"], "resume_file": state["resume_file"],
        "resume_net": (_rr8_added(state["resume_at"],
                                  hooks["cp_after"] if hooks["fired"] else before)
                       if state["resume_at"] is not None else None),
        "batch": batch, "fills": state["fills"],
        "resume_log": passed[0] if passed else None,
        "plan": hooks["plans"][0] if hooks["plans"] else None,
        "chain": _rr8_outcome(lambda: hooks["real_verify"](d)),
        "completed_before": completed_before,
        "completed": runner.stage_inventory(d, "S-3", 1)["completed_keys"],
        "shards": sorted(p.name for p in d.glob("shard-*.json")),
        "added_rels": sorted(set(_rr8_release_shards(after))
                             - set(_rr8_release_shards(external))),
    }


def _rr8_batch_fmt(label, r, names):
    """一行读数（`_rr8_batch` 的返回）：恢复（接受＝恢复段净追加与恢复日志；
    受控退出＝批次抛出的消息）｜批中补片｜检查点行数（运行前→外部变化后→
    恢复交回时→批走完之后；恢复没有交回批次时该位记「—」）与本进程净追加｜
    新增 release｜盘上完成键｜批次结果｜下一次链核。"""
    if r["resume_at"] is None:
        resume = "受控退出（%s）" % _rr8_short(r["batch"], 64)
    else:
        resume = "接受（恢复段 %s；日志「%s」）" % (
            "%d 行" % r["resume_net"][0] if r["resume_net"] else "不可分辨",
            r["resume_log"])
    net = "?" if r["net"] is None else "%d 行/%d B（%s）" % (
        r["net"][0], r["net"][1], "、".join(r["net"][2]))
    at_resume = (r["resume_at"].count(b"\n")
                 if r["resume_at"] is not None else "—")
    return ("%s：恢复 %s｜批中补片 %s｜检查点 %d→%d→%s→%d 行、本进程净追加 %s"
            "｜新增 release %s｜盘上完成键 %s｜批次 %s｜下一次链核 %s"
            % (label, resume, r["fills"] or "无",
               r["before"].count(b"\n"), r["external"].count(b"\n"), at_resume,
               r["after"].count(b"\n"), net,
               [names.get(s, s) for s in r["added_rels"]] or "无",
               r["completed"], _rr8_short(r["batch"], 40),
               _rr8_short(r["chain"], 40)))


def test_rr8_r1_recovery_exit_checks_view_before_batch(tmp_path, monkeypatch):
    """codex 第六批裁决 Q1·R1（⑧独审 §三(f) 的 f1、f4；直接父红）：恢复路径
    **没有待发布可写**时写前核对不到达——空目录扫描之后、有清单但无待发布的
    对账通过之后出现一条指向不存在片的伪造 attest，`_resume_checkpoint` 返回
    「接受」且净追加零，批次随即进入 `_complete_stage`：以盘上末行取 `prev`、
    把在盘未发布的认领全列为发布对象，追加 **4 行**（intent、attest、新片的
    release、**幽灵片的 release**）。本例走**正常批次控制流**（`run_batch`）。
    修后：两条恢复出口在成功交回批次之前核对盘上检查点＝已核视图，变化即受
    控退出——不进入补片，以外部注入完成后的原始字节为基准本进程追加 0 字节、
    无新 release、无新增完成键。对照（两版一致，走完整批）：诚实首批中断待
    发布（恢复 +1、批中 +3）、诚实无待发布（恢复 +0、批中 +3）、诚实空目录
    （恢复不建检查点、批中 +3），下一次链核都通过。"""
    import re
    from t234 import run_fixed
    commit, out_root = _rr8_batch_env(monkeypatch, tmp_path / "runs")
    assert "S-3" in run_fixed.fixed_batches()[1]  # 前提自证：S-3 属批 1
    env0 = runner.run_scenario_rep("S-3", 0)
    true = "shard-S-3-stage1-00000-00001.json"
    new14 = "shard-S-3-stage1-00001-00005.json"  # 批中补 1–4 的片
    new04 = "shard-S-3-stage1-00000-00005.json"  # 批中补 0–4 的片
    names = {true: "真片", new14: "新片(1–4)", new04: "新片(0–4)",
             _RR8_GHOST: "幽灵片"}

    def _dir(setup, rid):
        d = out_root / f"{commit}-{rid}"
        d.mkdir(parents=True)
        if setup == "empty":
            return d, ()
        # pending＝首批中断（无清单）；released＝有清单、真片已发布（无待发布）
        return (d,) + _rr8_ledger(d, env0, setup == "pending",
                                  setup == "released", rid)[1:]

    # （标签, 盘面, 外部写者, 交错点, 预期, 批中应补的键, 应新增的片）
    rows = [
        ("f1 空目录·扫描后出现伪造 attest", "empty", _rr8_ghost, "inventory",
         "reject", None, ()),
        ("f4 有清单·无待发布·对账通过后出现伪造 attest", "released",
         _rr8_ghost, "reconcile", "reject", None, ()),
        ("对照·首批中断诚实待发布", "pending", None, None,
         "accept", [1, 2, 3, 4], (new14,)),
        ("对照·有清单诚实无待发布", "released", None, None,
         "accept", [1, 2, 3, 4], (new14,)),
        ("对照·诚实空目录", "empty", None, None,
         "accept", [0, 1, 2, 3, 4], (new04,)),
    ]
    readings, bad = [], []
    for i, (label, setup, make_forge, at, want, fill_keys, gain) in enumerate(rows):
        rid = "R1-%d" % i
        d, registered = _dir(setup, rid)
        forge = make_forge(d) if make_forge else None
        r = _rr8_batch(d, rid, out_root, monkeypatch, registered, forge, at)
        readings.append(_rr8_batch_fmt(label, r, names))
        problems = []
        plan = r["plan"]
        if want == "reject":
            if r["resume_at"] is not None:
                problems.append(
                    "恢复须在交回批次之前受控退出，实际接受并交回批次（恢复段"
                    "日志「%s」）" % r["resume_log"])
            elif r["batch"][0] != "reject" or not re.search(
                    _RR8_STALE, r["batch"][2]):
                problems.append("批次须以受控拒（/%s/）退出，实际 %s"
                                % (_RR8_STALE, _rr8_short(r["batch"])))
            if r["fills"]:
                problems.append("不得进入补片，实际 fill_missing 调用 %s"
                                % (r["fills"],))
            if r["after"] != r["external"]:
                added = _rr8_added(r["after"], r["external"])
                problems.append(
                    "检查点须等于外部注入完成后的原始字节（本进程追加 0 字节），"
                    "实际本进程追加 %s"
                    % ("%d 行/%d B（%s）" % added if added else "不可分辨",))
            if r["added_rels"]:
                problems.append("不得新增 release，实际新增 %s"
                                % ([names.get(x, x) for x in r["added_rels"]],))
            if r["completed"] != r["completed_before"]:
                problems.append("完成键不得增加：%s → %s"
                                % (r["completed_before"], r["completed"]))
            if r["shards"] != ([] if setup == "empty" else [true]):
                problems.append("不得新增分片，盘上 %s" % (r["shards"],))
            if plan is not None and plan["completed"] != [0]:
                problems.append("对账完成键须保持 [0]，实际 %s" % (plan["completed"],))
            if r["chain"][0] != "reject" or not re.search("丢失", r["chain"][2]):
                problems.append("下一次链核须拒「分片丢失」，实际 %s"
                                % _rr8_short(r["chain"]))
        else:
            want_resume = 1 if setup == "pending" else 0
            net = (_rr8_added(r["after"], r["resume_at"] or b"")
                   if r["resume_at"] is not None else None)
            if r["resume_at"] is None:
                problems.append("诚实盘面恢复须接受，实际 %s"
                                % _rr8_short(r["batch"]))
            elif r["resume_net"] is None or r["resume_net"][0] != want_resume:
                problems.append("恢复段净追加须 %d 行，实际 %s"
                                % (want_resume, r["resume_net"]))
            if setup == "empty" and r["resume_file"]:
                problems.append("诚实空目录的恢复不得建检查点文件")
            want_fill = [("S-3", 1, fill_keys)] if fill_keys else []
            if r["fills"] != want_fill:
                problems.append("批中补片须恰为 %s，实际 %s"
                                % (want_fill, r["fills"]))
            if r["batch"][0] != "accept":
                problems.append("诚实盘面须走完整批，实际 %s"
                                % _rr8_short(r["batch"]))
            elif r["batch"][1]["checkpoint_had_manifest"] is not (
                    setup == "released"):
                problems.append("checkpoint_had_manifest 应为 %s，实际 %s"
                                % (setup == "released",
                                   r["batch"][1]["checkpoint_had_manifest"]))
            if net is None or net[0] != 3 or \
                    net[2] != ["intent", "attest", "release"]:
                problems.append(
                    "批中须追加 3 行（intent、attest、release），实际 %s" % (net,))
            if sorted(r["added_rels"]) != sorted(gain):
                problems.append("新增 release 须恰为 %s，实际 %s"
                                % (sorted(gain), sorted(r["added_rels"])))
            if r["chain"][0] != "accept":
                problems.append("下一次链核应通过，实际 %s" % _rr8_short(r["chain"]))
            if r["completed"] != [0, 1, 2, 3, 4]:
                problems.append("盘上完成键应为 0–4，实际 %s" % (r["completed"],))
        if problems:
            bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "父版红判别点（第六批 Q1·R1·正常批次控制流）：%d/%d 行不符合——\n%s\n"
            "逐行读数：\n%s" % (len(bad), len(rows), "\n".join(bad), table))


def test_rr8_r1_exit_view_keeps_own_release_rejects_later_change(
        tmp_path, monkeypatch):
    """codex 第六批 Q1·R1（「合法补写后不得拿旧视图误拒本进程刚写的
    release」；直接父红）：有待发布、恢复已为已核认领补写 1 条 release
    **之后**、交回批次之前盘面又出现一条伪造 attest——父版没有出口核对，照常
    返回「接受」。修后：出口核对期望的盘面＝已核视图＋刚补写的 release（不拿
    旧视图误拒自己的行），只拒其后出现的外部行——受控退出，消息写明「已核视图
    3 行、盘上现有 4 行，盘上多出 1 行」与「此前已为已核认领补写 1 条
    release」；本进程写的仍只有真片的 release，无幽灵片的 release。两条恢复
    路径各一行。交错点＝补发布之后的那条驱动日志（`_log`「幂等补写」）。"""
    import re
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    readings, bad = [], []
    for i, (tag, manifest, _at) in enumerate(_rr8_paths()):
        d = tmp_path / ("own%d" % i)
        d.mkdir()
        p, _ = _rr8_ledger(d, env0, True, manifest)
        cp = d / run_fixed.CHECKPOINT_FILE
        before = cp.read_bytes()
        real_verify = run_fixed._verify_checkpoint_chain
        fired, logs = [], []

        def _log(msg):
            logs.append(msg)
            if "幂等补写" in msg and not fired:
                fired.append(1)
                _rr8_ghost(d)()

        monkeypatch.setattr(run_fixed, "_log", _log)
        out = _rr8_outcome(
            lambda: run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig))
        after = cp.read_bytes()
        chain = _rr8_outcome(lambda: real_verify(d))
        added = _rr8_added(after, before)
        tail = [_rr8_kind(ln) for ln in _rr8_lines(after[len(before):])] \
            if added else None
        added_rels = sorted(set(_rr8_release_shards(after))
                            - set(_rr8_release_shards(before)))
        readings.append(
            "%s：恢复 %s｜检查点 %d→%d 行、本进程净追加 %s（%s）｜新增 release "
            "%s｜下一次链核 %s"
            % (tag, _rr8_short(out, 150), before.count(b"\n"),
               after.count(b"\n"), "%d 行/%d B" % added[:2] if added else "不可分辨",
               tail, added_rels or "无", _rr8_short(chain, 40)))
        problems = []
        if len(fired) != 1:
            problems.append("交错须在补发布之后触发恰一次，实际 %d 次" % len(fired))
        if out[0] != "reject" or not re.search(
                r"已核视图 3 行、盘上现有 4 行，盘上多出 1 行", out[2]) \
                or "已为已核认领补写 1 条 release" not in out[2]:
            problems.append("恢复须受控拒且消息写明「4 行／多出 1 行／已补写 "
                            "1 条」，实际 %s" % _rr8_short(out, 150))
        if tail != ["release", "attest"] or added_rels != [p.name]:
            problems.append("本进程写的须恰为真片的 1 条 release（另一行是外部"
                            "的伪造 attest），实际新增行 %s、新增 release %s"
                            % (tail, added_rels))
        if chain[0] != "reject" or "丢失" not in chain[2]:
            problems.append("下一次链核须拒「分片丢失」，实际 %s" % _rr8_short(chain))
        if problems:
            bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "父版红判别点（第六批 Q1·R1·出口视图含本进程刚补写的 release）："
            "%d/%d 行不符合——\n%s\n逐行读数：\n%s"
            % (len(bad), len(_rr8_paths()), "\n".join(bad), table))


def test_rr8_r2_prefix_check_compares_canonical_line_bytes(tmp_path, monkeypatch):
    """codex 第六批裁决 Q1·R2（⑧独审 §三(c) C4–C8；直接父红）：验链通过之后、
    写前核对之前，盘上某行被外部写者就地改写成**数值同值的类型**——末行
    attest 的 `stage` `1→1.0`／`1→true`、`keys` `[0]→[0.0]`／`[0]→[false]`，
    或首行 intent 的同四种改写——解析后 Python `==` 相等：父版写前核对放行
    并追加 1 行（接在下一次链核即拒的前缀之后）。修后
    `_require_checkpoint_prefix` 按行数与每行 `_canonical_line` 比较：报前缀
    失效、给出首个差异行（行号与两侧规范行）、本进程净追加零。有清单、无清单
    各验；无待发布时在恢复出口同样核对。另两行钉「放行判断与首个差异行定位
    同一口径」：首行类型改写＋末行只改键序→首差异行＝第 1 行；首行只改键序＋
    末行类型改写→第 2 行（只改键序的行字节不同、规范字节相同，不算差异）。"""
    import re
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    rewrites = [
        ("attest 末行 stage 1→1.0", 1, "stage", 1.0),
        ("attest 末行 stage 1→true", 1, "stage", True),
        ("attest 末行 keys [0]→[0.0]", 1, "keys", [0.0]),
        ("attest 末行 keys [0]→[false]", 1, "keys", [False]),
        ("intent 首行 stage 1→1.0", 0, "stage", 1.0),
        ("intent 首行 stage 1→true", 0, "stage", True),
        ("intent 首行 keys [0]→[0.0]", 0, "keys", [0.0]),
        ("intent 首行 keys [0]→[false]", 0, "keys", [False])]
    # （标签, 是否有待发布, 是否有清单, 交错点, 外部写者, 首个差异行下标）
    rows = []
    for tag, manifest, at in _rr8_paths():
        for label, idx, field, value in rewrites:
            rows.append(("%s·待发布·%s" % (tag, label), True, manifest, at,
                         ("rewrite", idx, field, value), idx))
        for label, idx, field, value in (rewrites[0], rewrites[3]):
            rows.append(("%s·无待发布·%s" % (tag, label), False, manifest, at,
                         ("rewrite", idx, field, value), idx))
        rows.append(("%s·待发布·首行 stage 1→1.0＋末行只改键序" % tag,
                     True, manifest, at, ("mixed", 0), 0))
        rows.append(("%s·待发布·首行只改键序＋末行 stage 1→1.0" % tag,
                     True, manifest, at, ("mixed", 1), 1))

    def _forge(d, action):
        if action[0] == "rewrite":
            _, idx, field, value = action
            return lambda: _rr8_rewrite(d, idx, field, value)
        idx = action[1]  # 类型改写落在第 idx 行；另一行只改键序（规范字节不变）

        def _mixed():
            _rr8_unsort_line(d, 1 - idx)
            _rr8_rewrite(d, idx, "stage", 1.0)

        return _mixed

    names = {_RR8_GHOST: "幽灵片"}
    readings, bad = [], []
    for i, (label, pending, manifest, at, action, idx) in enumerate(rows):
        d = tmp_path / ("r2-%d" % i)
        d.mkdir()
        p, registered = _rr8_ledger(d, env0, pending, manifest)
        names[p.name] = "真片"
        r = _rr8_run(d, monkeypatch, sig, registered=registered,
                     forge=_forge(d, action), at=at)
        readings.append(_rr8_row_fmt(label, r, names))
        problems = []
        line = "第 %d 行" % (idx + 1)
        if r["out"][0] != "reject" or not re.search("已变化.*" + line,
                                                    r["out"][2]):
            problems.append("恢复须受控拒且给出首个差异行「%s」，实际 %s"
                            % (line, _rr8_short(r["out"], 150)))
        else:
            for side, text in (
                    ("盘上", r["external"].split(b"\n")[idx]),
                    ("已核视图", r["before"].split(b"\n")[idx])):
                if text.decode("utf-8") not in r["out"][2]:
                    problems.append("消息须给出%s一侧的规范行 %s"
                                    % (side, text.decode("utf-8")))
        if r["net"] != b"":
            problems.append("本进程净追加须 0 字节，实际 %r" % (r["net"],))
        if set(_rr8_release_shards(r["after"])) != set(
                _rr8_release_shards(r["external"])):
            problems.append("不得新增 release，实际 %s"
                            % (_rr8_release_shards(r["after"]),))
        if r["plan"] is not None and r["plan"]["completed"] != [0]:
            problems.append("对账完成键须保持 [0]，实际 %s"
                            % (r["plan"]["completed"],))
        if r["chain"][0] != "reject":
            problems.append("改写后的前缀下一次链核须拒，实际 %s"
                            % _rr8_short(r["chain"]))
        if problems:
            bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "父版红判别点（第六批 Q1·R2·逐行规范字节）：%d/%d 行不符合——\n%s\n"
            "逐行读数：\n%s" % (len(bad), len(rows), "\n".join(bad), table))


def test_rr8_prefix_same_count_rewrite_and_unparseable_lines(tmp_path,
                                                             monkeypatch):
    """rr8 测试缺口（第六批 Q1；⑧独审 §三(a) K6／K3／K4 入永久回归）：外部
    变化不再只是「多出一行」——
    - K6 **同行数改写**：首行 intent 的 keys `[0]→[0,5]`、末行 attest 的
      sha256 改写（行数不变）→写前核对受控拒、消息给出首个不同的行（第 1 行／
      第 2 行）、零追加；
    - K3 **撕裂行**（半行、无换行）、K4 **非 UTF-8 字节**→写前核对给**受控**
      异常（RuntimeError——解析错误已包装）、零追加。
    这两条分支在基线 5cc4e1d5 已正确（父版即绿），由变异 M11「只比行数」、
    M13「撤去解析错误包装」分别打红。有清单、无清单各一行。"""
    import re
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    torn = b'{"kind": "release", "shard": "shard-S-3'  # 撕裂的半行：无换行
    bad_utf8 = b"\xff\xfe\x00\n"                      # 非 UTF-8 字节（独占一行）

    def _rw(idx, field, value):
        return lambda d: (lambda: _rr8_rewrite(d, idx, field, value))

    def _raw(raw):
        return lambda d: (lambda: _rr8_append_raw(d, raw))

    # （标签, 外部写者工厂, 拒点消息须命中, 下一次链核须命中）
    kinds = [
        ("K6 同行数改写·首行 intent keys [0]→[0,5]",
         _rw(0, "keys", [0, 5]), r"已变化.*第 1 行", "链断裂"),
        ("K6 同行数改写·末行 attest sha256",
         _rw(1, "sha256", "b" * 64), r"已变化.*第 2 行", "摘要不符"),
        ("K3 撕裂行（半行、无换行）", _raw(torn), "不可解析", None),
        ("K4 非 UTF-8 字节", _raw(bad_utf8), "不可解析", None)]
    names = {_RR8_GHOST: "幽灵片"}
    readings, bad = [], []
    n = 0
    for tag, manifest, at in _rr8_paths():
        for label, forge_of, pattern, chain_want in kinds:
            n += 1
            d = tmp_path / ("k-%d" % n)
            d.mkdir()
            p, registered = _rr8_ledger(d, env0, True, manifest)
            names[p.name] = "真片"
            r = _rr8_run(d, monkeypatch, sig, registered=registered,
                         forge=forge_of(d), at=at)
            readings.append(_rr8_row_fmt("%s·%s" % (tag, label), r, names, 120))
            problems = []
            if r["out"][0] != "reject" or not re.search(pattern, r["out"][2]):
                problems.append("写前核对须受控拒且消息命中 /%s/，实际 %s"
                                % (pattern, _rr8_short(r["out"], 120)))
            if r["after"] != r["external"]:
                problems.append("须零追加（检查点等于外部变化后的字节），实际"
                                "新增 %s" % (_rr8_added(r["after"], r["external"]),))
            if chain_want and (r["chain"][0] != "reject"
                               or chain_want not in r["chain"][2]):
                problems.append("下一次链核须拒「%s」，实际 %s"
                                % (chain_want, _rr8_short(r["chain"])))
            if problems:
                bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "写前核对（同行数改写／撕裂行／非 UTF-8）：%d/%d 行不符合——\n%s\n"
            "逐行读数：\n%s" % (len(bad), len(readings), "\n".join(bad), table))


def test_rr8_old_snapshot_noncanonical_bytes_recoverable(tmp_path, monkeypatch):
    """codex 第六批 Q1·R2 正对照（两版一致，钉住不回退）：旧写者留下的非规范
    检查点快照——键序反转、分隔空白、空行、LF／CRLF 行尾、四者俱全——解析体
    不变，恢复照常可补发布：首次 +1 条规范字节的 release（`prev` 接在视图末行
    解析体的规范字节哈希上）、**原前缀字节原样保留**、下一次链核通过、同身份
    重试 +0。两种形态各验：静态旧快照（恢复之前已在盘）与核后只改格式的重写
    （写前核对放行——比较的是规范字节，不是原始字节）。有清单、无清单各一行。"""
    from t234 import run_fixed
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    readings, bad = [], []
    n = 0
    for tag, manifest, at in _rr8_paths():
        for style in ("keys", "space", "blank", "crlf", "all", "核后只改格式"):
            n += 1
            d = tmp_path / ("old-%d" % n)
            d.mkdir()
            p, registered = _rr8_ledger(d, env0, True, manifest)
            cp = d / run_fixed.CHECKPOINT_FILE
            if style == "核后只改格式":
                forge, point = (lambda: _rr8_restyle(d, "all")), at
                label = "%s·%s（四者俱全）" % (tag, style)
            else:
                was, objs = cp.read_bytes(), run_fixed._read_lines(
                    d, run_fixed.CHECKPOINT_FILE)
                raw = _rr8_restyle(d, style)
                # 前提自证：字节确有变化、解析体不变
                assert raw != was and run_fixed._read_lines(
                    d, run_fixed.CHECKPOINT_FILE) == objs
                forge, point = None, None
                label = "%s·静态旧快照·%s" % (tag, style)
            r = _rr8_run(d, monkeypatch, sig, registered=registered,
                         forge=forge, at=point)
            base = r["external"]
            readings.append(_rr8_row_fmt(label, r, {p.name: "真片"}, 60))
            problems = []
            if r["out"][0] != "accept":
                problems.append("旧快照须可恢复（接受），实际 %s"
                                % _rr8_short(r["out"]))
            added = _rr8_added(r["after"], base)
            if added is None or added[0] != 1 or added[2] != ["release"]:
                problems.append("须恰追加 1 条 release，实际 %s" % (added,))
            elif not r["after"].startswith(base):
                problems.append("原前缀字节须原样保留")
            else:
                line = r["after"][len(base):]
                obj = json.loads(line)
                last = [ln for ln in _rr8_lines(base) if isinstance(ln, dict)][-1]
                if line != run_fixed._canonical_line(obj) + b"\n":
                    problems.append("追加行须为规范字节＋显式 LF，实际 %r" % line)
                if obj["shard"] != p.name or obj["prev"] != hashlib.sha256(
                        run_fixed._canonical_line(last)).hexdigest():
                    problems.append("追加的 release 须为真片、prev 接在视图末行"
                                    "解析体的规范字节哈希上，实际 %s" % (obj,))
            if r["chain"][0] != "accept":
                problems.append("下一次链核应通过，实际 %s" % _rr8_short(r["chain"]))
            run_fixed._resume_checkpoint(d, ["S-3"], "rid", sig)  # 重试
            if cp.read_bytes() != r["after"]:
                problems.append("重试不是 +0")
            if problems:
                bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "正对照（旧快照的非规范字节仍可恢复、原前缀字节保留）：%d/%d 行"
            "不符合——\n%s\n逐行读数：\n%s"
            % (len(bad), len(readings), "\n".join(bad), table))


def test_rr8_first_chain_verify_bad_line_contract_zero_write(tmp_path,
                                                             monkeypatch):
    """codex 第六批 Q1「初次验链遇坏行」的既有异常契约（单列、只钉不裁）：
    盘面在首次 `_verify_checkpoint_chain` **之前**已撕裂（半行、无换行）或含
    非法 UTF-8 字节——两个真实恢复入口分别抛 `JSONDecodeError`、
    `UnicodeDecodeError`（`ValueError` 子类，不是受控的 RuntimeError），检查点
    逐字节不变（零写入）。与「验链通过之后盘面才变」的写前受控拒绝
    （`test_rr8_prefix_same_count_rewrite_and_unparseable_lines` 的 K3／K4）
    是两回事；日后统一首次验链的异常类型时，以两个入口各自的错误与零写入
    作验收。"""
    monkeypatch.setattr(runner, "run_identity", lambda: _BIND14_COMMIT)
    sig = _bind14_signature()
    env0 = runner.run_scenario_rep("S-3", 0)
    bads = [
        ("撕裂行（半行、无换行）",
         b'{"kind": "release", "shard": "shard-S-3', "JSONDecodeError"),
        ("非 UTF-8 字节", b"\xff\xfe\x00\n", "UnicodeDecodeError")]
    readings, bad = [], []
    n = 0
    for tag, manifest, _at in _rr8_paths():
        for label, raw, exc_name in bads:
            n += 1
            d = tmp_path / ("first-%d" % n)
            d.mkdir()
            _rr8_ledger(d, env0, True, manifest)
            _rr8_append_raw(d, raw)  # 恢复之前盘面已坏：首次验链即遇
            r = _rr8_run(d, monkeypatch, sig)
            readings.append(
                "%s·初次验链·%s：恢复 %s｜检查点 %d 行逐字节不变（本进程净追加 "
                "%d 字节）" % (tag, label, _rr8_short(r["out"], 90),
                                r["before"].count(b"\n"), len(r["net"] or b"")))
            problems = []
            if r["out"][:2] != ("uncontrolled", exc_name):
                problems.append("既有契约：须抛 %s（不受控的异常类型），实际 %s"
                                % (exc_name, _rr8_short(r["out"], 90)))
            if r["after"] != r["before"]:
                problems.append("须零写入，实际检查点被改写")
            if problems:
                bad.append("  %s" % "；".join(problems))
    table = "\n".join(readings)
    print(table)
    if bad:
        pytest.fail(
            "初次验链遇坏行的既有异常契约：%d/%d 行不符合——\n%s\n逐行读数：\n%s"
            % (len(bad), len(readings), "\n".join(bad), table))
