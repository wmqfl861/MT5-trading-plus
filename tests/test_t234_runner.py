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
    poisoned["family"]["rejected_ids"] = []            # 族级完整 Holm 未拒 h1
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


def test_merge_rejects_extra_reps_beyond_expected(tmp_path):
    """S3（评审）：合并拒绝 expected 之外的越界 rep。"""
    recs, paths = _write_two_shards(tmp_path)  # rep 0..3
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

@pytest.fixture(scope="session")
def clean_checkout():
    """从当前 HEAD 建一个**真正干净**的临时 detached 工作树（teardown 时
    force remove + prune）。run_identity()/_module_hashes() 都在调用时读
    `t234stats.REPO_ROOT`——测试里 monkeypatch 指到本检出即可与仓库内
    逐位一致，且不受宿主工作树未跟踪文件（如 CI 的 pytest-output.txt）
    影响。"""
    import subprocess
    import tempfile

    repo_root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="t234-clean-") as td:
        subprocess.run(["git", "worktree", "add", "--detach", td, "HEAD"],
                       capture_output=True, check=True, cwd=str(repo_root))
        try:
            yield Path(td)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", td],
                           capture_output=True, check=True, cwd=str(repo_root))
            subprocess.run(["git", "worktree", "prune"],
                           capture_output=True, check=True, cwd=str(repo_root))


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
    CRLF 检出与 LF 检出协议逐字段一致，分片互相续算不误拒。"""
    _write_two_shards(tmp_path)
    protocol = runner.default_protocol()
    # "LF 检出视角"：工作树（CRLF）字节按 LF 归一后哈希 == blob 哈希
    lf_hashes = {}
    for name in ("calendar", "generator", "matcher", "stats", "gates", "runner"):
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
    """B（固定样本）：S-3、S-4 无追加路径——stage2 直接拒绝。"""
    with pytest.raises(ValueError):
        runner.fill_missing(Path(tempfile.gettempdir()), "S-3", stage=2,
                            missing=[500])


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
    from t234 import stats as t234stats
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


def test_resume_plan_reconciles_manifest(tmp_path):
    """B（受控版本变化）：续算前与原 manifest 对账——方案/Holm 哈希不符
    即 ProtocolMismatchError；一致则放行。"""
    _write_two_shards(tmp_path)
    good = {"plan_sha256": runner.t234stats.git_blob_sha256(
        runner.PLAN_REL_PATH.as_posix()),
        "holm_source_sha256": runner.t234stats.holm_source_sha256(),
        "protocol": runner.default_protocol()}
    with pytest.raises(runner.ProtocolMismatchError):
        runner.resume_plan(tmp_path, "S-3", stage=1,
                           expected_reps=list(range(4)),
                           manifest={**good, "plan_sha256": "0" * 64})
    plan = runner.resume_plan(tmp_path, "S-3", stage=1,
                              expected_reps=list(range(4)), manifest=good)
    assert plan["missing"] == []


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
                           records={0: out})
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
