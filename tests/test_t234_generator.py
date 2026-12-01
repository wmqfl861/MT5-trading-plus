"""T234 纯合成预研：种子、状态链、结局生成与情景表的确定性用例（方案 v4 §2.1、§2.4、§2.5、§3.3、§4.4）。

- 种子示例：P28、假设 1、rep 0、`permutation` 流的前 16 字节
  `a6976197bca499e4bfe59f57719f968c`（第五份裁定、第六份裁决第 6 项）。
- 链：i.i.d. 档 P(0→1)=r、P(1→0)=1−r；持续档 P(1→0)=1/5、
  P(0→1)=r/[5(1−r)]；ATR 换档 .05、平稳各半。
- C1：两条相互独立的块 10、κ=.5 潜过程（边际 .25）；赢率 .40+.05×热。
- C2：低档 .40、高档 .45；每个触发日距离 2 处放一个错档日。
- A-2：三项独立标准正态、端点复用、两小时各 .25（日率 .4375）。
- 固定 339 对几何用 rep=-1 生成状态、月内同 ATR 档。

统计断言全部用固定种子的确定性数组（先在实现上核对一次边界），不写
时序敏感的测试。
"""
import sys
from pathlib import Path

import numpy as np

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import calendar as t234cal  # noqa: E402
from t234 import generator as gen  # noqa: E402
from t234 import runner as runner  # noqa: E402


# ---------------------------------------------------------- 种子


def test_seed_example_bytes():
    key = gen.seed_key(
        block="P", scenario="P28", hypothesis_id=1, rep=0, stream="permutation"
    )
    assert key == [20261201, "t234-a4-synth-01", "P", "P28", 1, 0, "permutation", -1]
    canonical = gen.canonical_key_bytes(key)
    assert canonical == b'[20261201,"t234-a4-synth-01","P","P28",1,0,"permutation",-1]'
    assert gen.seed_int(key) == int.from_bytes(
        bytes.fromhex("a6976197bca499e4bfe59f57719f968c"), "big"
    )


def test_seed_example_rng_first_draw_is_deterministic():
    """同键两次取 PCG64 流，首若干个均匀数逐位相同；异键不同。"""
    key = gen.seed_key(
        block="P", scenario="P28", hypothesis_id=1, rep=0, stream="permutation"
    )
    a = np.random.Generator(np.random.PCG64(gen.seed_int(key))).random(8)
    b = np.random.Generator(np.random.PCG64(gen.seed_int(key))).random(8)
    assert np.array_equal(a, b)
    key2 = gen.seed_key(
        block="P", scenario="P28", hypothesis_id=1, rep=1, stream="permutation"
    )
    c = np.random.Generator(np.random.PCG64(gen.seed_int(key2))).random(8)
    assert not np.array_equal(a, c)


def test_rng_for_scenario_stream():
    """gen.rng(...) 一站式入口：同 (scenario, rep, stream) 同流。"""
    r1 = gen.rng("P28", hypothesis_id=1, rep=0, stream="permutation")
    r2 = gen.rng("P28", hypothesis_id=1, rep=0, stream="permutation")
    assert np.array_equal(r1.random(4), r2.random(4))
    r3 = gen.rng("P28", hypothesis_id=1, rep=0, stream="truth")
    assert not np.array_equal(r1.random(4), r3.random(4))
    # A-2 的小时分量进键尾
    r4 = gen.rng("A2-1000", hypothesis_id=1, rep=0, stream="situation", hour=13)
    r5 = gen.rng("A2-1000", hypothesis_id=1, rep=0, stream="situation", hour=17)
    assert not np.array_equal(r4.random(4), r5.random(4))


# ---------------------------------------------------------- 状态链


def test_chain_transition_probabilities_frozen_values():
    assert gen.chain_transitions(0.10, 1) == (0.10, 0.90)
    assert gen.chain_transitions(0.25, 1) == (0.25, 0.75)
    assert gen.chain_transitions(0.50, 1) == (0.50, 0.50)
    p01, p10 = gen.chain_transitions(0.10, 5)
    assert abs(p01 - 0.10 / (5 * 0.90)) < 1e-15 and p10 == 0.20
    p01, p10 = gen.chain_transitions(0.25, 5)
    assert abs(p01 - 1.0 / 15.0) < 1e-15 and p10 == 0.20
    p01, p10 = gen.chain_transitions(0.50, 5)
    assert p01 == 0.20 and p10 == 0.20


def test_iid_chain_marginal_and_determinism():
    flags1 = gen.situation_chain(4010, 0.25, 1, gen.rng("N0-1000", 1, 0, "situation"))
    flags2 = gen.situation_chain(4010, 0.25, 1, gen.rng("N0-1000", 1, 0, "situation"))
    assert np.array_equal(flags1, flags2)
    assert flags1.sum() / 4010 == gen.situation_chain(
        4010, 0.25, 1, gen.rng("N0-1000", 1, 0, "situation")
    ).sum() / 4010
    frac = float(flags1.mean())
    assert 0.22 < frac < 0.28  # 固定种子下核对一次


def test_persistent_chain_p10_and_stationary_start():
    n = 20010
    # N4-1000-r50-ls5：r=.50、L_s=5 → P(0→1)=P(1→0)=.2，平稳边际 .5
    flags = gen.situation_chain(n, 0.50, 5, gen.rng("N4-1000-r50-ls5", 1, 0, "situation"))
    ones = flags == 1
    p10 = float((flags[1:][ones[:-1]] == 0).mean())
    assert 0.15 < p10 < 0.25  # P(1→0) = 1/5
    frac = float(flags.mean())
    assert 0.45 < frac < 0.55  # 平稳边际 r
    p01_emp = float((flags[1:][flags[:-1] == 0] == 1).mean())
    assert abs(p01_emp - 0.20) < 0.02  # r/[5(1−r)] = .20（r=.5）


def test_atr_chain_switch_rate_and_marginal():
    band = gen.atr_chain(20010, gen.rng("N0-1000", 1, 0, "atr"))
    switch = float((band[1:] != band[:-1]).mean())
    assert 0.03 < switch < 0.07  # P(换档) = .05
    frac = float(band.mean())
    assert 0.45 < frac < 0.55  # 平稳各半


# ---------------------------------------------------------- 注入档结局


def test_ar_stationary_start_unit_variance():
    """修5（审核①裁决第 5 项）：AR 首日取标准正态——平稳边缘方差 1
    （原实现首日方差 25/24、4/3 撤销）。"""
    z5 = gen.truth_latents(40000, "ar5", gen.rng("N1-1000-ar5", 1, 0, "truth"))
    assert abs(float(z5[:4000].var()) - 1.0) < 0.08  # 旧值 4/3 ≈ 1.333 会红
    z2 = gen.truth_latents(40000, "ar2", gen.rng("N1-1000-ar2", 1, 0, "truth"))
    assert abs(float(z2[:4000].var()) - 1.0) < 0.08  # 旧值 25/24 ≈ 1.042


def test_truth_latents_structures_correlations():
    n = 20010
    z_d0 = gen.truth_latents(n, "d0", gen.rng("N0-1000", 1, 0, "truth"))
    z_ar2 = gen.truth_latents(n, "ar2", gen.rng("N1-1000-ar2", 1, 0, "truth"))
    z_ar5 = gen.truth_latents(n, "ar5", gen.rng("N1-1000-ar5", 1, 0, "truth"))
    z_b10 = gen.truth_latents(n, "b10", gen.rng("N2-1000-b10", 1, 0, "truth"))

    def corr(x, k):
        x0, x1 = x[:-k] - x[:-k].mean(), x[k:] - x[k:].mean()
        return float((x0 * x1).mean() / (x0.std() * x1.std()))

    assert abs(corr(z_d0, 1)) < 0.05
    assert abs(corr(z_ar2, 1) - 0.20) < 0.04
    assert abs(corr(z_ar5, 1) - 0.50) < 0.04
    # D2：块潜变量 κ=.5 → 相关 ≈ .5×(1−1/L)^k
    assert abs(corr(z_b10, 1) - 0.5 * 0.9) < 0.04
    assert abs(corr(z_b10, 5) - 0.5 * 0.9**5) < 0.03


def test_truth_latents_blocks_cross_month():
    """D2 的共享簇应能跨月（4010 日日历上至少一个块跨月界）。"""
    cal = t234cal.calendar_from_n_days(4010)
    blocks = gen.block_ids(cal.n_days, 10, gen.rng("N2-1000-b10", 1, 0, "truth"))
    crosses = 0
    for b in np.unique(blocks):
        idx = np.flatnonzero(blocks == b)
        mks = {cal.month_key(int(i)) for i in idx}
        if len(mks) > 1:
            crosses += 1
    assert crosses > 0


def test_pair_diff_thresholding_matches_frozen_formula():
    """P(X=+1)=(π_d+Δp)/2、P(X=−1)=(π_d−Δp)/2、P(X=0)=1−π_d，按触发日潜变量阈值化。"""
    n = 4000
    z = gen.truth_latents(n, "d0", gen.rng("N0-200", 1, 0, "truth"))
    trig = np.arange(0, n, 2)  # 每隔一日取一个触发日
    x = gen.pair_diffs(z, trig, pi_d=0.10, delta_p=0.0)
    vals, cnts = np.unique(x, return_counts=True)
    freq = dict(zip(vals.tolist(), (cnts / cnts.sum()).tolist()))
    assert set(vals.tolist()) <= {-1, 0, 1}
    assert abs(freq[1] - 0.05) < 0.02
    assert abs(freq[-1] - 0.05) < 0.02
    assert abs(freq[0] - 0.90) < 0.02
    x2 = gen.pair_diffs(z, trig, pi_d=0.10, delta_p=0.05)
    assert abs(x2.mean() - 0.05) < 0.03  # E[X] = Δp


# ---------------------------------------------------------- C1（结局先行）


def test_c1_two_independent_block10_processes_marginal_25():
    cal = t234cal.calendar_from_n_days(4010)
    flags, hot = gen.c1_processes(cal.n_days, gen.rng("C1-1000", 1, 0, "situation"),
                                 gen.rng("C1-1000", 1, 0, "outcome"))
    assert flags.dtype == np.int8 and hot.dtype == np.int8
    fm, hm = float(flags.mean()), float(hot.mean())
    assert 0.22 < fm < 0.28 and 0.22 < hm < 0.28  # 边际 .25
    # 相互独立：同分布的独立二值过程一致率 ≈ .25² + .75² = .625
    agree = float((flags == hot).mean())
    assert 0.59 < agree < 0.66
    # 块 10 持续：1 的游程均值在 6–15 之间
    def mean_run(arr):
        runs, cur = [], 0
        for v in arr:
            if v == 1:
                cur += 1
            elif cur:
                runs.append(cur)
                cur = 0
        if cur:
            runs.append(cur)
        return float(np.mean(runs))

    # 块 10、κ=.5：阈值化后的 1 游程均值高于 i.i.d.（.25 边际下 ≈1.33）
    # 但被 κ=.5 折半，实测约 2—— persistence 可见即可
    assert 1.5 < mean_run(flags) < 3.5


def test_c1_win_rate_40_plus_05_hot():
    n = 4010
    _, hot = gen.c1_processes(n, gen.rng("C1-1000", 1, 0, "situation"),
                             gen.rng("C1-1000", 1, 0, "outcome"))
    wins = gen.c1_wins(hot, gen.rng("C1-1000", 1, 1, "outcome"))
    hot1, hot0 = hot == 1, hot == 0
    w1, w0 = float(wins[hot1].mean()), float(wins[hot0].mean())
    assert 0.40 < w1 < 0.52 and 0.34 < w0 < 0.46  # .45 vs .40
    assert w1 > w0


# ---------------------------------------------------------- C2（结局先行 + 错档日）


def test_c2_forced_decoy_at_distance_two():
    """C2 故意放入错档日：触发日按升序在距离 2 处认领候选日（claim-once），
    被认领日与触发日异档且保证稳定（认领掩码与逐触发认领映射一致性）。"""
    cal = t234cal.calendar_from_n_days(810)
    flags = gen.situation_chain(cal.n_days, 0.25, 1, gen.rng("C2-200", 1, 0, "situation"))
    band = gen.atr_chain(cal.n_days, gen.rng("C2-200", 1, 0, "atr"))
    band2, claimed, claim_of, eligible = gen.c2_force_decoys(flags, band)
    n_decoy = 0
    for t in np.flatnonzero(flags == 1):
        t = int(t)
        c = int(claim_of[t])
        if c >= 0:
            assert band2[c] != band2[t]  # 认领日是错档日
            assert claimed[c] and abs(c - t) == 2 and flags[c] == 0
            n_decoy += 1
    assert n_decoy > 150  # 约 200 个触发日，绝大多数在距离 2 处有错档日
    # 裁决二：可加断言 claimed ≤ triggers（不能把 triggers ≤ eligible 设为硬门）
    assert n_decoy <= int(flags.sum())
    # 裁决二：合法候选总数 ≥ 认领数 ≥ 0（认领数 = 有认领的触发日数）
    assert eligible >= n_decoy >= 0
    # 赢率只随（错档后的）档变：低 .40、高 .45（两端日期同公式）
    wins = gen.c2_wins(band2, gen.rng("C2-200", 1, 0, "outcome"))
    assert abs(float(wins[band2 == 0].mean()) - 0.40) < 0.05
    assert abs(float(wins[band2 == 1].mean()) - 0.45) < 0.05


# ---------------------------------------------------------- A-2（诊断）


def test_a2_trigger_flags_per_hour_and_day_rate():
    n = 2296
    f13 = gen.a2_trigger_flags(n, gen.rng("A2-1000", 1, 0, "situation", hour=13))
    f17 = gen.a2_trigger_flags(n, gen.rng("A2-1000", 1, 0, "situation", hour=17))
    assert 0.22 < float(f13.mean()) < 0.28
    assert 0.22 < float(f17.mean()) < 0.28
    day = ((f13 == 1) | (f17 == 1)).mean()
    assert abs(float(day) - 0.4375) < 0.03


def test_a2_endpoint_reuse_same_value_any_role():
    n = 2296
    comp = gen.a2_components(n, gen.rng("A2-1000", 1, 0, "outcome"))
    v1 = gen.a2_endpoint_latent(comp, 100, 13)
    v2 = gen.a2_endpoint_latent(comp, 100, 13)
    assert v1 == v2  # 同一（日期,小时）任何角色同一取值
    assert gen.a2_endpoint_latent(comp, 100, 17) != gen.a2_endpoint_latent(comp, 100, 13)
    # 方差分解：端点潜量 = √.5·B + .5·E_date + .5·E_date,hour
    man = (np.sqrt(0.5) * comp["block"][100] + 0.5 * comp["date"][100]
           + 0.5 * comp["dh13"][100])
    assert abs(v1 - man) < 1e-15


def test_a2_win_label_40_margin():
    comp = gen.a2_components(2296, gen.rng("A2-1000", 1, 0, "outcome"))
    wins13 = gen.a2_wins(comp, 13, 2296)
    assert 0.36 < float(wins13.mean()) < 0.44  # 边际 .40


# ---------------------------------------------------------- 固定 339 对几何


def test_fixed_geometry_state_rep_minus1():
    cal = t234cal.fixed_geometry_calendar()
    s1 = gen.fixed_geometry_state(cal, gen.fixed_geometry_atr_rng())
    s2 = gen.fixed_geometry_state(cal, gen.fixed_geometry_atr_rng())
    assert np.array_equal(s1["flags"], s2["flags"])
    assert np.array_equal(s1["band"], s2["band"])
    assert int(s1["flags"].sum()) == 339
    # 月内全部交易日同 ATR 档
    month = None
    cur_band = None
    for i, d in enumerate(cal.dates):
        mk = (d.year, d.month)
        if mk != month:
            month, cur_band = mk, s1["band"][i]
        assert s1["band"][i] == cur_band


def test_fixed_geometry_shared_atr_state_across_conditions():
    """修8（审核①裁决）：四个固定几何条件共用**整份状态日历**——ATR 流键
    统一（GEOM/FIXED339，rep=-1），band 数组逐位相同、配对表 SHA 一致；
    旧的按情景取键（band 随情景漂移）撤销。"""
    cal = t234cal.fixed_geometry_calendar()
    bands = []
    for sid in ("P28", "N0-339", "N2-339-b3", "N2-339-b10"):
        state = gen.fixed_geometry_state(cal, gen.fixed_geometry_atr_rng())
        bands.append(state["band"])
        assert int(state["flags"].sum()) == 339
    assert all(np.array_equal(bands[0], b) for b in bands[1:])
    shas = {runner.run_scenario_rep(sid, 0)["pair_table_sha"]
            for sid in ("P28", "N0-339", "N2-339-b3", "N2-339-b10")}
    assert len(shas) == 1


def test_fixed_geometry_month_band_fingerprint():
    """第5项（审核①二轮）：68 枚公共 ATR 月档独立封存——按 2017-01 起、
    每月一枚 0/1 单字节（月序升序）的 SHA-256 与审核①二轮裁决给出的封存
    值逐位一致（编码相同）。"""
    import hashlib
    cal = t234cal.fixed_geometry_calendar()
    state = gen.fixed_geometry_state(cal, gen.fixed_geometry_atr_rng())
    month_starts = t234cal.fixed_geometry_marks(cal)["month_starts"]
    month_band = bytes(int(state["band"][s]) for s in month_starts[:-1])
    assert len(month_band) == 68
    assert hashlib.sha256(month_band).hexdigest() == (
        "d581c5c7bd26b76fcb7212839f6b18498d6b0baa44e98b1c119a5cec114cec85")


def test_c1_outcome_order_swap_bit_identical():
    """裁决一（C1，第7项修正）：**真正交换**"盲配"与"抽赢标签"的调用次序
    后配对表与 X 逐位相等——序 A 先抽赢标签后盲配、序 B 先盲配后抽赢标签
    （同键重建流；band 用 C1 的真实 ATR 链，非全零）。评审员已独立复验
    成立，本用例为仓内钉住版。"""
    import numpy as np
    from t234 import matcher as t234match

    cal = t234cal.calendar_from_n_days(810)
    n = cal.n_days

    def build():
        rng_sit = gen.rng("C1-200", 1, 0, "situation")
        rng_out = gen.rng("C1-200", 1, 0, "outcome")
        rng_atr = gen.rng("C1-200", 1, 0, "atr")
        flags, hot = gen.c1_processes(n, rng_sit, rng_out)
        band = gen.atr_chain(n, rng_atr)
        return flags, hot, band, rng_out

    # 序 A：先抽赢标签，后盲配
    flags_a, hot_a, band_a, rng_out_a = build()
    wins_a = gen.c1_wins(hot_a, rng_out_a)          # 结局先行
    view_a = gen.matcher_view({"flags": flags_a, "band": band_a})
    res_a = t234match.match_a1(view_a, cal)          # 盲配在后
    xs_a = [int(wins_a[p["t_idx"]]) - int(wins_a[p["c_idx"]])
            for p in res_a.retained]

    # 序 B：先盲配，后抽赢标签（同键重建流；唯一差异是 match 与 c1_wins 的先后）
    flags_b, hot_b, band_b, rng_out_b = build()
    view_b = gen.matcher_view({"flags": flags_b, "band": band_b})
    res_b = t234match.match_a1(view_b, cal)          # 盲配在前
    wins_b = gen.c1_wins(hot_b, rng_out_b)           # 结局在后
    xs_b = [int(wins_b[p["t_idx"]]) - int(wins_b[p["c_idx"]])
            for p in res_b.retained]

    assert [(p["t_idx"], p["c_idx"]) for p in res_a.retained] ==            [(p["t_idx"], p["c_idx"]) for p in res_b.retained]
    assert xs_a == xs_b
    assert np.array_equal(flags_a, flags_b)
    assert np.array_equal(band_a, band_b)
    assert t234match.pair_table_sha(res_a.pairs) == t234match.pair_table_sha(res_b.pairs)
    assert len(xs_a) > 50


# ---------------------------------------------------------- 情景表（73 条件）


def test_scenario_registry_counts_73():
    specs = gen.SCENARIOS
    neg = [s for s in specs.values() if s.role == "neg"]
    pos = [s for s in specs.values() if s.block == "P"]
    diag = [s for s in specs.values() if s.role == "diagnostic"]
    assert len(neg) == 44
    assert len(pos) == 28
    assert sum(s.h for s in pos) == 73
    assert len(diag) == 1
    assert len(specs) == 73


def test_scenario_registry_key_rows():
    s28 = gen.SCENARIOS["P28"]
    assert s28.planned_n == 339 and s28.delta_p == 0.02 and s28.role == "must"
    assert s28.fixed_geometry is True
    assert gen.SCENARIOS["P1"].role == "power_insufficient"
    assert gen.SCENARIOS["P8"].planned_n == 201 and gen.SCENARIOS["P8"].role == "report_only"
    assert gen.SCENARIOS["P24"].planned_n == 1015 and gen.SCENARIOS["P24"].structure == "ar2"
    assert gen.SCENARIOS["P25"].structure == "b3"
    assert gen.SCENARIOS["S-3"].r == 0.50 and gen.SCENARIOS["S-6"].r == 0.50
    assert gen.SCENARIOS["P7"].role == "report_only"
    assert gen.SCENARIOS["P27"].role == "report_only"
    h12 = gen.SCENARIOS["H12-1000-b10"]
    assert h12.h == 12 and h12.delta_p == 0.0
    c1 = gen.SCENARIOS["C1-200"]
    assert c1.outcome_mode == "outcome_first" and c1.l_s is None  # L_s 不适用
    n2 = gen.SCENARIOS["N2-339-b10"]
    assert n2.fixed_geometry is True and n2.structure == "b10"


def test_truth_isolation_view():
    """估计端视图只含 flags/band（A-1）；结局字段不外泄。"""
    cal = t234cal.calendar_from_n_days(810)
    state = gen.build_state(
        gen.SCENARIOS["N0-200"], cal, 0,
        {"situation": gen.rng("N0-200", 1, 0, "situation"),
         "atr": gen.rng("N0-200", 1, 0, "atr"),
         "truth": gen.rng("N0-200", 1, 0, "truth")},
    )
    view = gen.matcher_view(state)
    assert set(view.keys()) == {"flags", "band"}
    assert "truth" not in view and "outcomes" not in view and "wins" not in view
    # 视图与完整状态的 flags/band 一致
    assert np.array_equal(view["flags"], state["flags"])
    assert np.array_equal(view["band"], state["band"])


def test_same_key_same_state_out_of_order_replay():
    """同 (scenario, rep) 两次生成逐位相同；rep 顺序不影响各自的值。"""
    cal = t234cal.calendar_from_n_days(810)
    streams = lambda rep: {  # noqa: E731
        "situation": gen.rng("N0-200", 1, rep, "situation"),
        "atr": gen.rng("N0-200", 1, rep, "atr"),
        "truth": gen.rng("N0-200", 1, rep, "truth"),
    }
    a = gen.build_state(gen.SCENARIOS["N0-200"], cal, 0, streams(0))
    b = gen.build_state(gen.SCENARIOS["N0-200"], cal, 0, streams(0))
    c = gen.build_state(gen.SCENARIOS["N0-200"], cal, 1, streams(1))
    assert np.array_equal(a["flags"], b["flags"])
    assert not np.array_equal(a["flags"], c["flags"])
