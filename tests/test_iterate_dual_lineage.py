"""T242：双谱系声明（组合候选 continues_families = ["H002","H005"]）的沙盒用例
（裁决 2026-12-01 评审员点 5；CI #581 后声明走新顶层键、旧单串 continues_family
兼容，解析只在 cards——candidates.py 是 T217 钉死文件）：

- 跨族重复：同一身份（八元键）同时出现在声明族内/外的卡里 → 并集只计一次
  （声明族内的重复是评审建议①的变异补刀：逐族相加必红）；
- 跨轮重复：同一身份在两个轮次里各有成功行 → 跨轮集合只计一次；
- 空声明 / 漏一族：真实入口在读数与占位之前拒绝（与冻结规格检查同一位点）；
- 旧单串兼容：ledger、official、bt 四处对单串声明行为逐位不变；装载器
  （钉死）保持 str 字段，新键在放宽裁决前被它拒绝（事实钉）；
- B2 编排器与正式 bt 的 V3 从同一声明得到相同的组成与双 N（断言两路相等；
  前提=交集为 0；交集非零时 primary_test_n 回报 intersection 使差异可审计，
  评审建议④）；
- B2 CLI：多候选同声明放行、不同声明在碰台账之前 SystemExit（评审必改）；
- 对账工具（mode=ro）在合成台账上逐身份列阅览者="未知"、并集与排除项；
  连接只读性钉住（评审建议③）。

全部用合成台账 / 临时正式库，不读任何真实行情、不写正式台账。"""
import json
import hashlib
import sqlite3
from datetime import datetime, timezone

import pytest

from mt5quant.research.candidates import CandidateError, load_candidate
from mt5quant.research.iterate.identity_recon import (
    READER_UNKNOWN, collect, markdown_report, open_ledger_ro)
from mt5quant.research.iterate.official import OfficialTrialLedger
from mt5quant.research.iterate import runner
from mt5quant.research.ledger import Ledger

ROUND = "R-B2-TEST"
GIT = {"branch": "test", "commit": "0" * 40, "dirty": False}
SESSIONS = str(runner.SESSIONS_PATH)


def record(led, run_n=1, *, card_id="H002-v1", error=None, created_utc=None,
           symbol="XAUUSD", round_id=None, actor="test", data_sha="a" * 64):
    """一条 runs 行（metrics 由 record_run 包装为 {"ok":…}，与正式路径一致）。"""
    return led.record_run(
        card_id=card_id, card_version=1,
        strategy="mt5quant.strategies.library.buy_hold:BuyHold",
        params={"run": run_n}, symbol=symbol, timeframe="H1",
        data_first="2018-01-01T00:00:00", data_last="2022-12-31T23:00:00",
        data_sha256=data_sha, engine_version="A-1.1",
        cost_model_version="spread-v1", gates_hash="",
        metrics=None if error else {"net_profit": 1.0, "sharpe": 0.5},
        error=error, actor=actor, created_utc=created_utc, round_id=round_id)


T = datetime(2026, 11, 1, tzinfo=timezone.utc)


# --------------------------------------------------------------- 跨族重复

def test_cross_family_duplicate_identity_counted_once(tmp_path):
    """同一身份（同八元键）的行同时挂在 H002 与 H007 谱系的卡下 →
    双谱系（含第三族）lineage 并集只计一次；再加一条 H005 独有身份 → 2。"""
    led = Ledger(tmp_path / "l.sqlite")
    record(led, run_n=1, card_id="H002-v1")            # 身份 X（H002 谱系）
    record(led, run_n=1, card_id="H007-v1")            # 同一身份 X（H007 谱系）
    record(led, run_n=2, card_id="H005-v1")            # 身份 Y（H005 谱系）
    n_union = led.lineage_n_dedup(["H002", "H005"])
    assert n_union == 2                                # X 跨族重复只计一次
    assert led.lineage_n_dedup("H002") == 1            # 旧单串语义不变
    assert led.lineage_n_dedup(["H007"]) == 1
    keys = led.lineage_rounds_key_sets(["H002", "H005"])
    assert len(keys["lineage"]) == 2 and len(keys["rounds"]) == 0
    assert len(keys["union"]) == 2
    led.close()


def test_cross_family_duplicate_within_declared_families(tmp_path):
    """评审建议①（变异 b2 的补刀）：重复身份挂在**声明族内部**（H002×
    H005，两族都在声明里）→ 并集只计一次——把 lineage_n_dedup 改成逐族
    相加的实现在这里必红（原用例的重复挂在 H002×H007，H007 不在声明族，
    逐族相加不敏）。"""
    led = Ledger(tmp_path / "l.sqlite")
    record(led, run_n=1, card_id="H002-v1")            # 身份 X（H002）
    record(led, run_n=1, card_id="H005-v2")            # 同键 X（H005，声明族内）
    record(led, run_n=2, card_id="H007-v1")            # 身份 Y（声明外，不计）
    assert led.lineage_n_dedup(["H002", "H005"]) == 1  # 并集；逐族相加会得 2
    assert led.lineage_n_dedup(["H002"]) == 1
    assert led.lineage_n_dedup(["H005"]) == 1
    keys = led.lineage_rounds_key_sets(["H002", "H005"])
    assert len(keys["lineage"]) == 1 and len(keys["union"]) == 1
    n = led.primary_test_n(["H002", "H005"])
    assert n["lineage_n_dedup"] == 1 and n["n"] == n["project_n_dedup_rounds"] + 1
    led.close()


def test_primary_test_n_union_matches_official_on_straddle(tmp_path):
    """codex B-3（阻断项）：同键跨轮内/轮外（交集非零）时，正式
    primary_test_n 与 B2 编排器的 primary_n_outside_round 共用
    primary_composition 这一个组成实现——两路的组成、并集 N 与交集逐项
    相等（相加实现会在 n=2 上暴露，并集=1；4ed9e3d 前的相加口径被裁决
    取代）。"""
    led = Ledger(tmp_path / "l.sqlite")
    record(led, run_n=1, card_id="H002-v1", round_id="R1")   # 身份 X（轮内）
    record(led, run_n=1, card_id="H002-v1")                  # 同键 X 的轮外历史
    n = led.primary_test_n(["H002", "H005"])
    assert n["project_n_dedup_rounds"] == 1 and n["lineage_n_dedup"] == 1
    assert n["lineage_rounds_intersection"] == 1     # X 同键跨轮内/轮外
    assert n["n"] == 1                               # 并集：相加会被交集掩盖成 2
    comp = led.primary_composition(["H002", "H005"])
    assert comp["n"] == n["n"] and comp["lineage_rounds_intersection"] == 1
    led.close()


def test_ledger_connection_is_pinned_read_only(tmp_path):
    """评审建议③：对账连接必须 mode=ro——URI 构造钉死必须含 mode=ro，
    行为上连接拒绝写（attempt to write a readonly database）。注：PRAGMA
    query_only 对 mode=ro 连接返回 0（它是连接级开关，不反映 VFS 只读
    态，实测），不能用作判定——所以钉 URI 与写拒绝两道。"""
    path = tmp_path / "l.sqlite"
    with Ledger(path) as led:
        record(led)
    from mt5quant.research.iterate.identity_recon import _ro_uri
    assert "mode=ro" in _ro_uri(path)
    conn = open_ledger_ro(path)
    try:
        assert int(conn.execute("PRAGMA query_only").fetchone()[0]) == 0
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE _ro_probe(x)")
    finally:
        conn.close()


def test_cross_round_identity_counted_once_and_intersection(tmp_path):
    """同一身份在 R1、R2 两个轮次各有成功行 → 跨轮集合计 1；同身份另有
    轮外谱系历史 → 谱系∩轮次=1、并集=各成分之和−交集（裁决点 5）。"""
    led = Ledger(tmp_path / "l.sqlite")
    record(led, run_n=1, card_id="H002-v1", round_id="R1")     # 身份 X（轮内）
    record(led, run_n=1, card_id="H002-v2", round_id="R2")     # 同一身份 X（另一轮）
    record(led, run_n=1, card_id="H002-v1")                    # 身份 X 的轮外历史
    record(led, run_n=2, card_id="H005-v1", round_id="R1")     # 身份 Y（轮内）
    keys = led.lineage_rounds_key_sets(["H002", "H005"])
    assert len(keys["rounds"]) == 2                    # X、Y（跨轮重复 X 只计一次）
    assert len(keys["lineage"]) == 1                   # X 的轮外历史
    assert keys["intersection"] == keys["rounds"] & keys["lineage"]
    assert len(keys["intersection"]) == 1              # X 同时在轮内与轮外
    assert len(keys["union"]) == 2                     # 并集 = 2 + 1 − 1
    led.close()


def test_primary_n_outside_round_union_on_official_adapter(tmp_path):
    """正式适配层 primary_n_outside_round：并集语义（不含本轮），并把声明
    原样返回；同一库同一声明下与 Ledger.lineage_rounds_key_sets 一致。"""
    from tests.test_iterate_round1 import open_round
    path = tmp_path / "l.sqlite"
    open_round(path, round_id="R-B2")
    with Ledger(path) as led:
        record(led, run_n=1, card_id="H002-v1", round_id="R0")   # 轮内（别轮）
        record(led, run_n=1, card_id="H002-v2")                  # H002 轮外
        record(led, run_n=2, card_id="H005-v1")                  # H005 轮外
        record(led, run_n=1, card_id="H005-v2")                  # 同身份重复行
        record(led, run_n=3, card_id="H999-v1")                  # 其余历史（不计）
    with OfficialTrialLedger(str(path), round_id="R-B2", sandbox=True) as ad:
        out = ad.primary_n_outside_round(["H002", "H005"])
    assert out["project_n_dedup_rounds"] == 1          # R0 的 X（本轮 R-B2 无行）
    assert out["lineage_n_dedup"] == 2                 # H002+H005 轮外（重复行去重）
    assert out["lineage_rounds_intersection"] == 1     # X：轮内（R0）+ H002 轮外历史
    assert out["n"] == 2                               # 并集 = 1 + 2 − 1（旧的逐成分相加会报 3）
    assert out["continues_families"] == ["H002", "H005"]
    with Ledger(path) as led:
        assert led.primary_test_n(["H002", "H005"])["lineage_n_dedup"] == 2


# ------------------------------------------------- 空声明 / 漏一族 fail-closed

def test_frozen_lineage_check_rejects_empty_partial_and_extra():
    """真实入口的冻结双谱系检查（与冻结规格同一位点）：空声明、漏一族、
    多一族、重复与非法元素都在读数之前拒绝；顺序无关、合法声明通过。"""
    with pytest.raises(Exception, match="空|谱系"):
        runner.check_frozen_lineage(None)
    with pytest.raises(Exception, match="漏"):
        runner.check_frozen_lineage(("H002",))
    with pytest.raises(Exception, match="漏"):
        runner.check_frozen_lineage(("H005",))
    with pytest.raises(Exception, match="多"):
        runner.check_frozen_lineage(("H002", "H005", "H007"))
    with pytest.raises(Exception, match="重复"):
        runner.check_frozen_lineage(("H002", "H002", "H005"))
    assert runner.check_frozen_lineage(("H005", "H002")) == ("H005", "H002")
    assert runner.check_frozen_lineage("H002,H005".split(",")) == ("H002", "H005")


class _ForbiddenLedger:
    """任何方法被调用即失败——证明拒绝发生在台账被碰之前。"""

    def __getattr__(self, name):
        raise AssertionError(f"拒绝之前不得触碰台账（{name} 被调用）")


def test_real_entry_refuses_partial_lineage_before_any_touch(tmp_path):
    """mode=real 且漏一族 → ProtocolError，发生在读数据/占位之前
    （data_root 不存在也无所谓——根本没走到装载）。"""
    with pytest.raises(Exception, match="漏.*H005|冻结的双谱系"):
        runner.run_round1(data_root=str(tmp_path / "不存在"), ledger=_ForbiddenLedger(),
                          sessions_path=SESSIONS, git=GIT, mode="real",
                          continues_families=("H002",))


# --------------------------------------------------------------- 旧单串兼容

_C700_BODY = """
id = "C700"
title = "旧单串声明（T85 形态）"
mechanism_class = "trend"
status = "registered"
symbols = ["XAUUSD"]
holding = "H1"
continues_family = "H012"
mechanism = "m"
[literature]
original = ["O (2026). X."]
replications = []
rebuttals = []
search_log = "s"
published_effect = "p"
expected_effect = "e"
[declared]
events_per_year = 12
gross_return_per_event = 0.001
window_bars = 4
entry_hour_ny = 8
exit_hour_ny = 16
overnight_nights = 0.0
expected_sharpe = 0.2
"""


def test_single_string_declaration_compatible_everywhere(tmp_path):
    """旧单串声明兼容（CI #581 后）：ledger/official/bt 对单串行为逐位
    不变；钉死的装载器（candidates.py，T217 验收快照）保持 str 字段语义
    （其行为由 test_research_candidates.py 钉）——双谱系列表走新顶层键
    continues_families，由 cards.continues_families_from_toml 解析
    （消费者直接读原始 TOML，不经装载器）。"""
    from mt5quant.research.cards import continues_families_from_toml
    led = Ledger(tmp_path / "l.sqlite")
    record(led, card_id="H012-v1")
    record(led, card_id="H012-v2")             # 同身份（同参数）的另一次运行
    assert led.lineage_n_dedup("H012") == led.lineage_n_dedup(["H012"]) == 1
    n1 = led.primary_test_n("H012")
    n2 = led.primary_test_n(["H012"])
    assert n1 == n2 and n1["continues_family"] == "H012"
    assert n1["continues_families"] == ["H012"]
    assert n1["lineage_rounds_intersection"] == 0
    led.close()
    # 原始 TOML 读法：只给旧单串 = 旧语义（单族）；都不给 = 全新机制
    assert continues_families_from_toml({"continues_family": "H012"}) == ("H012",)
    assert continues_families_from_toml({}) == ()
    # 钉死的装载器对旧单串照常装载（str 字段，逐位不变）
    p = tmp_path / "C700.toml"
    p.write_text(_C700_BODY, encoding="utf-8")
    assert load_candidate(p).continues_family == "H012"


def test_continues_families_key_with_legacy_consistency_rule():
    """CI #581 改法：新顶层键 continues_families（列表）承载双谱系声明，
    解析只在 cards（不在 T217 钉死清单）做一遍；与旧单串同给时单串必须
    是列表元素之一，否则拒绝（两处声明打架 = 登记写错，fail-closed）。"""
    from mt5quant.research.cards import continues_families_from_toml as f
    assert f({"continues_families": ["H002", "H005"]}) == ("H002", "H005")
    assert f({"continues_families": ["H002", "H005"],
              "continues_family": "H002"}) == ("H002", "H005")
    with pytest.raises(ValueError, match="不在 continues_families"):
        f({"continues_families": ["H002", "H005"], "continues_family": "H007"})
    with pytest.raises(ValueError, match="谱系 id 字符串"):
        f({"continues_families": ["H002", "H005"],
           "continues_family": ["H002"]})
    with pytest.raises(ValueError, match="空列表"):
        f({"continues_families": []})
    with pytest.raises(ValueError, match="continues_families"):
        f({"continues_families": ["H002-v1"]})
    with pytest.raises(ValueError, match="重复"):
        f({"continues_families": ["H002", "H002"]})


def test_pinned_loader_rejects_unknown_top_level_key(tmp_path):
    """CI #581 事实钉：candidates.py 是 T217 验收快照钉死的五个研究侧文件
    之一（规范化文本 sha256 fb788db8…），其装载器按 _TOP_KEYS 白名单拒
    未知顶层字段——continues_families 在放宽裁决前会被 load_candidate
    拒绝（协调者要求的核点已实证：顶层也拒；本测试把当前行为钉成可见
    证据，待装载器裁决；四处消费者直接读原始 TOML，不经此路径）。"""
    p = tmp_path / "C701.toml"
    p.write_text(_C700_BODY.replace(
        'id = "C700"', 'id = "C701"').replace(
        'continues_family = "H012"',
        'continues_family = "H002"\ncontinues_families = ["H002", "H005"]'),
        encoding="utf-8")
    with pytest.raises(CandidateError, match="未知顶层字段.*continues_families"):
        load_candidate(p)
    # 去掉新键即恢复可装载（旧单串语义）
    p.write_text(_C700_BODY.replace('id = "C700"', 'id = "C701"'),
                 encoding="utf-8")
    assert load_candidate(p).continues_family == "H012"


# ------------------------------------- B2 编排器与正式 bt V3 从同一声明两路相等

_CARD = """\
id = "H802"
version = 1
symbols = ["XAUUSD"]
timeframe = "H1"
session = "全时段"
phenomenon = "B2 路由组合"
mechanism = "ER24 状态路由（趋势+震荡）"
should_fail_when = "两族都不成立"
falsified_if = "样本内净利为负"
graveyard_checked = []
round = "R1"
candidate = "C911"

[rules]
entry = "路由信号入场"
exit = "路由信号出场"
stop = "2×ATR"

[params]

[expected]
trades_per_year = "24"
win_rate = "40%"
payoff_ratio = "1.5"
"""


def _seed_lineage_ledger(path: str) -> None:
    """预置正式库：轮内（别轮 R0）+ H002/H005 轮外 + 跨族重复 + 其余历史。
    身份 Z（params {"run":3}）同时挂在 H002-v1 与 H005-v2 卡下——跨族重复。"""
    with Ledger(path) as led:
        record(led, run_n=1, card_id="H002-v1", round_id="R0")   # 跨轮身份 X
        record(led, run_n=2, card_id="H005-v1", round_id="R0")   # 跨轮身份 Y
        record(led, run_n=3, card_id="H002-v1")                  # 身份 Z（H002 轮外）
        record(led, run_n=4, card_id="H002-v3")                  # 身份 Z2（H002 轮外）
        record(led, run_n=5, card_id="H005-v1")                  # 身份 W（H005 轮外）
        record(led, run_n=3, card_id="H005-v2")                  # 身份 Z 再现（跨族重复）
        record(led, run_n=7, card_id="H999-v1")                  # 其余历史（只报告）


def test_b2_and_bt_v3_same_composition_and_dual_n(tmp_path, monkeypatch):
    """同一声明 ["H002","H005"]：正式适配层（B2 起点不含本轮）与 bt 的
    _v3_n_composition（primary_test_n）在同一台账状态下组成与 N 逐项相等；
    编排器把声明传进起点后，双 N = 起点 + 74/296 + 本轮占位（两路断言）。"""
    from tests.test_iterate_round1 import CARD_MAP, REH, make_store, open_round

    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    _seed_lineage_ledger(str(path))
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    (cards_dir / "H802.toml").write_text(_CARD, encoding="utf-8")
    cdir = tmp_path / "candidates"
    cdir.mkdir()
    (cdir / "C911.toml").write_text(
        'continues_family = "H002"\n'            # 旧单串（须为列表元素之一）
        'continues_families = ["H002","H005"]\n', encoding="utf-8")

    from mt5quant.research.cards import load_card
    from tests.test_research_bt_script import load_bt
    bt_module = load_bt()

    with Ledger(path) as led:
        card = load_card(str(cards_dir / "H802.toml"))
        comp = bt_module._v3_n_composition(led, card, cards_dir)
        assert comp["continues_families"] == ["H002", "H005"]
        assert comp["project_n_dedup_rounds"] == 2       # R0 的 X、Y
        assert comp["lineage_n_dedup"] == 3              # Z、Z2、W（Z 的跨族重复计一）
        assert comp["n"] == comp["project_n_dedup_rounds"] + comp["lineage_n_dedup"]
        assert comp["pre_round_other_n_dedup"] == 1      # H999（只报告）
        assert comp["lineage_rounds_intersection"] == 0  # 评审建议④：前提——无跨集身份
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        out = ad.primary_n_outside_round(["H002", "H005"])
        assert out["continues_families"] == comp["continues_families"]
        assert out["project_n_dedup_rounds"] == comp["project_n_dedup_rounds"]
        assert out["lineage_n_dedup"] == comp["lineage_n_dedup"]
        # 评审建议④：两路相等的前提是交集为 0（该库无同键跨轮内/轮外的
        # 身份）；交集非零时的差异由 test_primary_test_n_reports_
        # intersection_on_straddle 量化（n − 交集 = 并集）
        assert out["lineage_rounds_intersection"] == 0 == comp["lineage_rounds_intersection"]
        assert out["n"] == comp["n"]                     # 轮未写行 → 两路相等
        summary = runner.run_round1(
            data_root=root, ledger=ad, sessions_path=SESSIONS,
            out_path=None, log=lambda *_: None, git=GIT, rehearse_all=True,
            card_map=CARD_MAP, continues_families=("H002", "H005"), **REH)
    pe = summary["prior_exposure"]
    assert pe["continues_families"] == ["H002", "H005"]
    assert pe["formal_primary_n_outside_round"] == {
        "n": comp["n"], "project_n_dedup_rounds": comp["project_n_dedup_rounds"],
        "lineage_n_dedup": comp["lineage_n_dedup"]}
    used = summary["ledger"]["used"]
    # codex B-3 两列 N：判定列 = 并集 + 296 + u；披露列 = 并集 + 74 + u
    assert pe["n_trials_judgment"] == comp["n"] + 296 + used
    assert pe["n_trials_disclosure"] == comp["n"] + 74 + used
    d = summary["slots"]["route_er035"]["diagnostic"]
    assert d["n_trials_judgment"] == pe["n_trials_judgment"]
    assert d["n_trials_disclosure"] == pe["n_trials_disclosure"]
    assert d["formal_primary_n_outside_round"] == comp["n"]
    # 重放：同一条命令重算核对（组成、两列 N、两列 DSR 逐项相同）
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        replay = runner.run_round1(
            data_root=root, ledger=ad, sessions_path=SESSIONS,
            out_path=None, log=lambda *_: None, git=GIT, rehearse_all=True,
            card_map=CARD_MAP, continues_families=("H002", "H005"), **REH)
    pre = lambda x: {k: v for k, v in x["prior_exposure"].items()
                     if k != "this_round_dedup_runs_at_start"}  # noqa: E731
    assert pre(replay) == pre(summary)   # 起点字段剔除：重放开始时本轮 run 已在库
    dj = replay["slots"]["route_er035"]["diagnostic"]
    assert (dj["n_trials_judgment"], dj["n_trials_disclosure"]) ==         (d["n_trials_judgment"], d["n_trials_disclosure"])
    assert dj["dsr_v0_judgment"] == d["dsr_v0_judgment"]
    assert dj["dsr_v0_disclosure"] == d["dsr_v0_disclosure"]
    # 正式组成（含本轮 7 条 run 的身份）= 起点 + u；两列 N 由同一组成推出
    with Ledger(str(path)) as led:
        comp_after = bt_module._v3_n_composition(led, card, cards_dir)
    assert comp_after["n"] == comp["n"] + used
    assert pe["n_trials_judgment"] == comp_after["n"] + 296
    assert pe["n_trials_disclosure"] == comp_after["n"] + 74


def test_resume_replay_share_composition_and_two_n_columns(
        tmp_path, monkeypatch):
    """codex B-3 沙盒（续跑 + 重放）：崩溃中断（第一槽关卡前）→ 续跑补齐
    → 再重放——三遍的组成、两列 N（N_j/N_d）与两列 DSR 逐项相同；交集
    非零的组成等价由 straddle 用例覆盖。"""
    from tests.test_iterate_round1 import CARD_MAP, REH, make_store, open_round
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    real_gate = OfficialTrialLedger.record_gate
    state = {"n": 0}

    def crash_gate(self, run_id, gate, passed, details):
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("crash before gate call 1")
        return real_gate(self, run_id, gate, passed, details)

    kw = dict(data_root=root, sessions_path=SESSIONS, log=lambda *_: None,
              git=GIT, rehearse_all=True, card_map=CARD_MAP,
              continues_families=("H002", "H005"), **REH)
    monkeypatch.setattr(OfficialTrialLedger, "record_gate", crash_gate)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        with pytest.raises(RuntimeError, match="crash before gate"):
            runner.run_round1(ledger=ad, **kw)
    monkeypatch.setattr(OfficialTrialLedger, "record_gate", real_gate)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        resumed = runner.run_round1(ledger=ad, **kw)
        replay = runner.run_round1(ledger=ad, **kw)
    pe_r, pe_p = replay["prior_exposure"], resumed["prior_exposure"]
    assert pe_r["n_trials_judgment"] == pe_p["n_trials_judgment"]
    assert pe_r["n_trials_disclosure"] == pe_p["n_trials_disclosure"]
    assert pe_r["formal_primary_n_outside_round"] ==         pe_p["formal_primary_n_outside_round"]
    dj = replay["slots"]["route_er035"]["diagnostic"]
    dp = resumed["slots"]["route_er035"]["diagnostic"]
    assert (dj["dsr_v0_judgment"], dj["dsr_v0_disclosure"]) ==         (dp["dsr_v0_judgment"], dp["dsr_v0_disclosure"])
    # 与共享组成函数一致：N_j = 并集 + 296 + u、N_d = 并集 + 74 + u
    n_union = pe_r["formal_primary_n_outside_round"]["n"] + pe_r["this_round_non_voided"]
    assert pe_r["n_trials_judgment"] == n_union + 296
    assert pe_r["n_trials_disclosure"] == n_union + 74


def test_b2_cli_reads_the_declaration_from_the_cards(tmp_path):
    """真实入口从卡表读声明（不在命令行复写）：两卡指向同一组合候选 →
    双谱系；卡文件缺失 / 候选未声明 → 打开台账之前 SystemExit。"""
    import os
    from scripts.research.b2_iterate import declared_families_from_card_map
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    (cards_dir / "H802.toml").write_text(
        _CARD.replace('candidate = "C911"', 'candidate = "C910"'),
        encoding="utf-8")      # 指向仓库里真实的组合候选登记 C910
    card_map = {"route_er035": ("H802", 1), "trend_only": ("H802", 1)}
    # 真实的组合候选登记（本仓库 research/candidates/C910.toml）
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    repo_cands = os.path.join(repo_root, "research", "candidates")
    fams = declared_families_from_card_map(card_map, cards_dir, repo_cands)
    assert fams == ("H002", "H005")
    (cards_dir / "H803.toml").write_text(
        _CARD.replace("H802", "H803"), encoding="utf-8")
    with pytest.raises(SystemExit, match="不存在"):
        declared_families_from_card_map({"s": ("H804", 1)}, cards_dir, repo_cands)
    cdir2 = tmp_path / "cands2"
    cdir2.mkdir()
    (cdir2 / "C911.toml").write_text("id = \"C911\"\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        declared_families_from_card_map({"s": ("H802", 1)}, cards_dir, cdir2)


def test_b2_cli_multiple_candidates_same_declaration_pass(tmp_path):
    """评审必改（反逻辑修复的放行侧）：不同候选声明**相同**谱系 → 放行，
    返回该声明（4ed9e3d 的实现会在这里误报冲突）。"""
    from scripts.research.b2_iterate import declared_families_from_card_map
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    (cards_dir / "H802.toml").write_text(_CARD, encoding="utf-8")
    (cards_dir / "H803.toml").write_text(
        _CARD.replace("H802", "H803").replace(
            'candidate = "C911"', 'candidate = "C912"'), encoding="utf-8")
    cands = tmp_path / "cands"
    cands.mkdir()
    (cands / "C911.toml").write_text(
        'id = "C911"\ncontinues_families = ["H002", "H005"]\n', encoding="utf-8")
    (cands / "C912.toml").write_text(
        'id = "C912"\ncontinues_families = ["H002", "H005"]\n', encoding="utf-8")
    card_map = {"route_er035": ("H802", 1), "trend_only": ("H803", 1)}
    fams = declared_families_from_card_map(card_map, cards_dir, cands)
    assert fams == ("H002", "H005")


def test_b2_cli_conflicting_declarations_refused_before_ledger(tmp_path):
    """评审必改（反逻辑修复的拒绝侧）：不同候选声明**不同**谱系 → 在打开
    台账之前 SystemExit（main() 里本辅助先于 open_ledger 调用，且辅助本身
    不接触台账——拒绝消息是声明冲突、列候选 id 与'+'.join(声明)，不再把
    候选 id 当元组拆成单字）。"""
    from scripts.research.b2_iterate import declared_families_from_card_map
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    (cards_dir / "H802.toml").write_text(_CARD, encoding="utf-8")
    (cards_dir / "H803.toml").write_text(
        _CARD.replace("H802", "H803").replace(
            'candidate = "C911"', 'candidate = "C912"'), encoding="utf-8")
    cands = tmp_path / "cands"
    cands.mkdir()
    (cands / "C911.toml").write_text(
        'id = "C911"\ncontinues_families = ["H002", "H005"]\n', encoding="utf-8")
    (cands / "C912.toml").write_text(
        'id = "C912"\ncontinues_families = ["H002"]\n', encoding="utf-8")
    card_map = {"route_er035": ("H802", 1), "trend_only": ("H803", 1)}
    with pytest.raises(SystemExit,
                       match="声明冲突.*H002 ← C912；H002\\+H005 ← C911"):
        declared_families_from_card_map(card_map, cards_dir, cands)


# --------------------------------------------------------------- 对账工具（mode=ro）

def test_identity_recon_collect_on_synthetic_ledger(tmp_path):
    """对账工具在合成台账上：逐身份列阅览者="未知"、指标名取自行内、
    并集与排除项分列；mode=ro 全程不改文件（前后 sha256 一致）。"""
    path = tmp_path / "l.sqlite"
    with Ledger(path) as led:
        record(led, run_n=1, card_id="H002-v1")                  # 身份 1（H002）
        record(led, run_n=1, card_id="H002-v3")                  # 同身份（跨版本卡）
        record(led, run_n=2, card_id="H005-v1", round_id="R1")   # 身份 2（H005，轮内）
        record(led, run_n=3, card_id="H007-v1", error="boom")    # 研究失败行
        record(led, run_n=4, card_id="H002-v1", actor="calibration")
        record(led, run_n=5, card_id="H001-v1", actor="ops")
        record(led, run_n=6, card_id="H001-v1", actor="migration")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    conn = open_ledger_ro(path)
    assert isinstance(conn, sqlite3.Connection)
    payload = collect(conn, families=("H002", "H005"))
    conn.close()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before   # 只读
    assert payload["counts"]["rows_by_class"] == {
        "research": 4, "calibration": 1, "ops": 1, "migration": 1}
    assert payload["counts"]["research_rows_ok"] == 3
    assert payload["counts"]["research_rows_failed"] == 1
    idents = payload["identities"]
    assert payload["counts"]["success_identities"] == len(idents) == 2
    first = idents[0]
    assert first["families"] == ["H002"] and first["n_runs"] == 2
    assert first["run_ids"] == [1, 2]                  # 跨版本卡同身份合并
    assert first["readers"] == [READER_UNKNOWN]        # 阅览者显式"未知"
    assert "sharpe" in first["metrics_names"] and "net_profit" in first["metrics_names"]
    assert first["run_class"] == "research"
    assert first["data_sha256_prefix"] == "a" * 12
    assert first["data_first"] == "2018-01-01T00:00:00"
    second = idents[1]
    assert second["families"] == ["H005"] and second["round_ids"] == ["R1"]
    u = payload["lineage_union"]
    assert u["cross_round_identities"] == 1            # R1 里的 H005 身份
    assert u["lineage_outside_identities"] == 1        # H002 轮外身份
    assert u["union_n_outside_round"] == 2
    assert u["family_intersection"] == 0
    x = payload["excluded"]
    assert x["calibration_rows"] == 1 and x["ops_rows"] == 1
    assert x["migration_rows"] == 1
    assert x["research_failed_rows_exposed_but_not_counted"] == 1
    assert payload["counts"]["cost_model_versions"] == {"spread-v1": 2}
    assert payload["counts"]["cost_model_versions_distinct"] == 1
    md = markdown_report(payload, ledger_name="l.sqlite", ledger_sha256="d" * 64)
    assert "mode=ro" in md and "未知" in md and "并集 N（本轮外起点）= 2" in md
    assert "d" * 12 in md and READER_UNKNOWN in md
    assert str(tmp_path) not in md                     # 不写本机绝对路径
    json.dumps(payload, ensure_ascii=False)            # JSON 可序列化


def test_identity_recon_requires_existing_file(tmp_path):
    with pytest.raises(SystemExit, match="只读"):
        open_ledger_ro(tmp_path / "missing.sqlite")
