"""T244：七张 H 卡模板、一一映射与正式 bt 关卡接线的沙盒用例（裁决 2026-12-01
B 节第 5 行 / C 节 T244；开轮前九步清单第 5 步）。

- 卡模板装载（附录 A v2 模式）与一一映射：``validate_card_map`` 覆盖全部 7 个
  可评估名额；每个名额映射的卡 id/版本一致、绑定策略与名额策略类一致、
  single_spec 恰 1 个网格点、round/candidate 留空（真卡在 A1 批准后、算收益前
  登记——模板阶段不登记）；
- 正式卡号的 G0 种子：``g0_seed(card.id) == zlib.crc32(card.id)``（显式 G0 与
  V3 缺省补算共用这一来源；种子不是 DEFAULT_G0_SEED=0）；
- G3 单点不择阈值：single_spec 卡的 gate 参数选择恒等采用登记单点（不引入
  网格选择自由度；网格 ≠1 组 fail-closed 拒绝）；
- 七卡入口 C910 冻结谱系守卫（T242-b 评审建议新增用例）：经正式 ``bt gate``
  的 ``_h_declared`` 七卡路径跑一张映射到 C910 的卡——组合候选的缺族/多族
  声明在**读行情、占位之前**拒绝（零 runs 足迹）；合法声明通过并绑定完整
  原件 sha（含 continues_families 的整份 TOML，H-08 预筛内容绑定）；
- 真实映射端到端：正式适配层上用仓库真实 card-map 跑 run_round1——runs 行
  带真实卡号 H008-v1..H014-v1；同一条命令重放重算核对一致、不占额度。

全部合成库 / 临时台账，不读任何真实行情、不写正式台账。"""
import hashlib
import json
import sqlite3
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mt5quant.research.iterate import runner
from mt5quant.research.iterate.official import OfficialTrialLedger
from mt5quant.research.ledger import Ledger
from mt5quant.research import cards as cards_mod
from mt5quant.research.cards import family_of, load_card
from mt5quant.research.iterate.runner import validate_card_map
from mt5quant.validation.lookahead import DEFAULT_G0_SEED, g0_seed

from tests.test_iterate_round1 import GIT, REH, SESSIONS, make_store, open_round
from tests.test_research_bt_script import load_bt

REPO = Path(__file__).resolve().parents[1]
CARDS_DIR = REPO / "research" / "cards"
CARD_MAP_JSON = CARDS_DIR / "b2-round1-card-map.json"
PAST = datetime(2026, 1, 1, tzinfo=timezone.utc)

# 名额 →（卡号，版本，绑定策略引用，[params] 期望）
EXPECTED = {
    "route_er035": ("H008-v1", 1,
                    "mt5quant.research.iterate.strategies:Er24Router",
                    {"er_threshold": (0.35,)}),
    "route_er050": ("H009-v1", 1,
                    "mt5quant.research.iterate.strategies:Er24Router",
                    {"er_threshold": (0.50,)}),
    "trend_only": ("H010-v1", 1,
                   "mt5quant.research.iterate.strategies:DonchianTrend", {}),
    "range_only": ("H011-v1", 1,
                   "mt5quant.research.iterate.strategies:RangeMeanRevert", {}),
    "no_route": ("H012-v1", 1,
                 "mt5quant.research.iterate.strategies:NoRouteMerge", {}),
    "buy_hold": ("H013-v1", 1,
                 "mt5quant.strategies.library.buy_hold:BuyHold", {}),
    "hist_mean_baseline": ("H014-v1", 1,
                           "mt5quant.research.iterate.strategies:HistMeanBaseline", {}),
}


# ------------------------------------------------------------------ 模板与映射

def test_repo_card_map_covers_slots_and_cards_load():
    """一一映射：validate_card_map 覆盖全部 7 个可评估名额；每张卡按附录 A v2
    装载、id/版本/策略/单点网格与名额一致；round/candidate 留空（模板阶段）。"""
    card_map = {k: tuple(v) for k, v in json.loads(
        CARD_MAP_JSON.read_text(encoding="utf-8")).items()}
    out = validate_card_map(card_map)
    assert set(out) == set(EXPECTED)
    for slot, (cid, version) in out.items():
        want_cid, want_ver, want_strategy, want_params = EXPECTED[slot]
        assert (cid, version) == (want_cid, want_ver), slot
        card = load_card(str(CARDS_DIR / f"{cid}.toml"))
        assert card.id == cid and card.version == version
        assert card.strategy == want_strategy, slot        # 绑定策略 = 名额策略类
        assert card.selection_rule == "single_spec"
        assert len(card.param_grid()) == 1                 # single_spec：恰 1 点
        assert card.params == want_params, slot            # 路由槽只有该槽阈值
        assert card.round == "" and card.candidate == ""   # 真卡 A1 批准后登记
        assert card.family == family_of(cid)               # 新卡自带新谱系
        assert card.symbols == ("XAUUSD",) and card.timeframe == "H1"
        assert card.graveyard_checked                      # 暴露披露引用在卡上


def test_g0_seed_is_crc32_of_card_id_for_all_seven():
    """正式卡号种子（显式 G0 与 V3 缺省补算同源）：g0_seed = crc32(card.id)，
    且不是未给卡号时的缺省种子 0（T240-B 前的缺口）。"""
    for slot, (cid, _ver, _strategy, _params) in EXPECTED.items():
        seed = g0_seed(cid)
        assert seed == zlib.crc32(cid.encode("utf-8")), slot
        assert seed != DEFAULT_G0_SEED


def test_single_spec_gate_params_identity_adoption(tmp_path):
    """G3 单点不择阈值（选择层口径）：single_spec 卡的 gate 参数选择恒等采用
    登记单点（grid_points=1、无 auto/screen 比较）；网格 ≠1 组 fail-closed。"""
    mod = load_bt()
    card = load_card(str(CARDS_DIR / "H008-v1.toml"))
    params, selection = mod._gate_choose_params(
        None, card, type("A", (), {"params": None})(),
        symbol="XAUUSD", dsha="0" * 64, cost_version="spread-v1")
    assert params == {"er_threshold": 0.35}                # 恒等采用，不择阈值
    assert selection["rule"] == "single_spec"
    assert selection["grid_points"] == 1
    assert "selected_run_id" not in selection              # 无 screen 择参
    # 反例：同一 single_spec 卡改成两点网格 → 拒绝（fail-closed，不引入选择自由度）
    body = (CARDS_DIR / "H008-v1.toml").read_text(encoding="utf-8").replace(
        "er_threshold = [0.35]", "er_threshold = [0.35, 0.50]")
    (tmp_path / "H008-v1.toml").write_text(body, encoding="utf-8")
    two_point = load_card(str(tmp_path / "H008-v1.toml"))
    with pytest.raises(ValueError, match="网格"):
        mod._gate_choose_params(
            None, two_point, type("A", (), {"params": None})(),
            symbol="XAUUSD", dsha="0" * 64, cost_version="spread-v1")


# ------------------------------------------------- 七卡入口 C910 冻结谱系守卫

_ROUND_TOML = """\
id = "R244"
opened = "2026-12-02"
candidates = ["C910"]
trial_budget = 8
lockbox_uses_max = 1
dsr_trial_scope = "rounds_lineage"
advance_rule = "沙盒：按预注册顺序推进（合成库，T244 用例）"
close_rule = "沙盒：预算用尽或全部名额有结论即关"
approved_by = "pytest"

[evaluation]
C910 = { mode = "bar", primary = "dsr_v0" }
"""


def _guard_fixture(tmp_path, families_toml_line: str) -> dict:
    """七卡入口夹具：临时卡（round/candidate 已填 = 模拟 A1 批准后的登记）、
    临时候选 C910（按用例给声明）、轮次文件、临时正式样式台账（轮次 + pass
    预筛行，绑定候选完整原件 sha）。"""
    card_body = (CARDS_DIR / "H008-v1.toml").read_text(encoding="utf-8").replace(
        'selection_rule = "single_spec"',
        'selection_rule = "single_spec"\nround = "R244"\ncandidate = "C910"')
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    (cards_dir / "H008-v1.toml").write_text(card_body, encoding="utf-8")
    cands_dir = tmp_path / "candidates"
    cands_dir.mkdir()
    raw = (REPO / "research" / "candidates" / "C910.toml").read_bytes()
    if families_toml_line is None:                     # 合法声明 = 仓库原件原文
        (cands_dir / "C910.toml").write_bytes(raw)
    else:                                              # 缺族 / 多族变体
        text = raw.decode("utf-8").replace(
            'continues_families = ["H002", "H005"]',
            families_toml_line)
        (cands_dir / "C910.toml").write_text(text, encoding="utf-8")
    rounds_dir = tmp_path / "rounds"
    rounds_dir.mkdir()
    (rounds_dir / "R244.toml").write_text(_ROUND_TOML, encoding="utf-8")
    ledger_path = tmp_path / "official.sqlite"
    sha = hashlib.sha256((rounds_dir / "R244.toml").read_bytes()).hexdigest()
    with Ledger(str(ledger_path), create=True) as led:
        led.record_round_open(
            round_id="R244", candidates=["C910"], trial_budget=8, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="pre-written",
            close_rule="budget", approved_by="pytest", evaluation={"C910": {}},
            toml_sha256=sha, git_commit="1" * 40)
        led.record_candidate_check("C910", decision="pass", result={
            "decision": "pass",
            "candidate_sha256": hashlib.sha256(
                (cands_dir / "C910.toml").read_bytes()).hexdigest(),
            # 运行时覆盖对照的夹具基线：合成库 --end 2023-10-23 实际 ~4.8 年
            "checks": {"power": {"years_detail": {"XAUUSD/H1": 4.0}}},
        })
    return {"cards": cards_dir, "cands": cands_dir, "ledger": ledger_path,
            "card": cards_dir / "H008-v1.toml", "c910": cands_dir / "C910.toml"}


def _gate_argv(fx, ledger, store):
    return ["gate", "--card", str(fx["card"]),
            "--strategy", "mt5quant.research.iterate.strategies:Er24Router",
            "--gates", "G0", "--cards-dir", str(fx["cards"]),
            "--data-root", str(store), "--ledger", str(ledger),
            "--volume-lots", "0.01", "--costs", "zero", "--end", "2023-10-23"]


@pytest.mark.parametrize("bad_line,expect_text", [
    ('continues_families = ["H002"]', "H005"),                 # 缺族
    ('continues_families = ["H002", "H005", "H006"]', "H006"),  # 多族
])
def test_seven_card_entry_c910_guard_rejects_before_market_data(
        tmp_path, monkeypatch, capsys, bad_line, expect_text):
    """缺族/多族声明经正式 bt gate 的七卡入口（_h_declared）在读行情、占位
    之前拒绝：零 runs 足迹（行情装载器被换成必炸替身也到不了它）。"""
    mod = load_bt()
    fx = _guard_fixture(tmp_path, bad_line)
    store = make_store(tmp_path / "store")
    monkeypatch.setattr(cards_mod, "committed_at",
                        lambda path, runner=None: PAST)
    monkeypatch.setattr(cards_mod, "worktree_clean",
                        lambda path, runner=None: True)

    def _must_not_read(*_a, **_k):
        raise AssertionError("读行情发生在 C910 冻结谱系守卫之后——守卫失效")
    monkeypatch.setattr(mod, "load_series", _must_not_read)
    rc = mod.main(_gate_argv(fx, fx["ledger"], store))
    assert rc == 1
    out = capsys.readouterr().out
    assert "≠ 冻结双谱系" in out and expect_text in out
    with Ledger(str(fx["ledger"])) as led:
        assert led.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0
        assert led.conn.execute(
            "SELECT COUNT(*) FROM trial_reservations").fetchone()[0] == 0


def test_seven_card_entry_valid_declaration_passes_and_binds_raw_sha(
        tmp_path, monkeypatch):
    """合法声明（仓库 C910 原文，continues_families = ["H002","H005"]）经同一
    七卡入口通过：装载器外读法取到双谱系与完整原件 sha，gate 落 run + G0
    （种子 = crc32(card.id)），轮次占位在计算之前、预筛内容绑定候选原件。"""
    mod = load_bt()
    fx = _guard_fixture(tmp_path, None)
    store = make_store(tmp_path / "store")
    monkeypatch.setattr(cards_mod, "committed_at",
                        lambda path, runner=None: PAST)
    monkeypatch.setattr(cards_mod, "worktree_clean",
                        lambda path, runner=None: True)
    # 装载器外读法（不经钉死的 candidates.py）：声明与完整原件 sha 直读可核
    candidate, lineage, sha = mod._load_candidate_with_lineage(fx["c910"])
    assert candidate.id == "C910"
    assert tuple(sorted(lineage)) == ("H002", "H005")
    assert sha == hashlib.sha256(fx["c910"].read_bytes()).hexdigest()
    rc = mod.main(_gate_argv(fx, fx["ledger"], store))
    assert rc == 0
    with Ledger(str(fx["ledger"])) as led:
        runs = led.conn.execute("SELECT card_id, params_json FROM runs").fetchall()
        assert len(runs) == 1 and runs[0]["card_id"] == "H008-v1"
        assert json.loads(runs[0]["params_json"]) == {"er_threshold": 0.35}
        g0 = led.conn.execute(
            "SELECT passed, details_json FROM gates WHERE gate='G0'").fetchone()
        assert g0 is not None and g0["passed"] == 1
        det = json.loads(g0["details_json"])
        assert det["seed"] == zlib.crc32(b"H008-v1")
        assert det["probes"] == 100 and det["probes_run"] == 100
        res = led.conn.execute(
            "SELECT stage, COUNT(*) FROM trial_reservations GROUP BY stage").fetchall()
        assert dict((r[0], r[1]) for r in res) == {"completed": 1}   # 占位走完阶段机
        last = led.candidate_checks("C910")[-1]
        binding = json.loads(last["result_json"])["candidate_sha256"]
        assert binding == sha                              # 完整原件 sha 绑定（H-08）


# -------------------------------------------------- 真实映射的编排器端到端

def test_real_card_map_flows_through_official_runs(tmp_path):
    """仓库真实 card-map（H008-v1..H014-v1）在正式适配层上端到端：runs 行带
    真实卡号、7 名额占位与三条诊断关卡齐全；同一条命令重放重算核对一致、
    不新增占位/run/名额。"""
    real_map = {k: tuple(v) for k, v in json.loads(
        CARD_MAP_JSON.read_text(encoding="utf-8")).items()}
    root = make_store(tmp_path / "store")
    path = tmp_path / "official.sqlite"
    open_round(path)
    kw = dict(data_root=root, sessions_path=SESSIONS, out_path=None,
              log=lambda *_: None, git=GIT, rehearse_all=True,
              card_map=real_map, continues_families=("H002", "H005"), **REH)
    with OfficialTrialLedger(str(path), round_id="R-B2-TEST", sandbox=True) as ad:
        summary = runner.run_round1(ledger=ad, **kw)
        first = _reservation_ids(path)
        assert _run_rows(path) == \
            [EXPECTED[s][0] for s in ("no_route", "route_er035", "route_er050",
                                      "trend_only", "range_only", "buy_hold",
                                      "hist_mean_baseline")]
        assert summary["ledger"]["used"] == 7
        assert summary["ledger"]["resumed_slots"] == []
        fp = _reservation_stages(path)
        assert fp == {"completed": 7}                      # 7 名额占位走完阶段机
        gates_n = gates_row_count(path)
        replay = runner.run_round1(ledger=ad, **kw)
    assert replay["ledger"]["replayed_slots"] and not replay["ledger"]["resumed_slots"]
    assert replay["ledger"]["used"] == 7
    assert first == _reservation_ids(path)                 # 占位原样复用、无新占位
    assert gates_n == gates_row_count(path)                # 关卡不重写、无新增


def _reservation_ids(path) -> list[int]:
    conn = sqlite3.connect(str(path))
    try:
        return [r[0] for r in conn.execute(
            "SELECT reservation_id FROM trial_reservations ORDER BY reservation_id")]
    finally:
        conn.close()


def _reservation_stages(path) -> dict:
    conn = sqlite3.connect(str(path))
    try:
        return dict(conn.execute(
            "SELECT stage, COUNT(*) FROM trial_reservations GROUP BY stage").fetchall())
    finally:
        conn.close()


def _run_rows(path) -> list[str]:
    conn = sqlite3.connect(str(path))
    try:
        return [r[0] for r in conn.execute(
            "SELECT card_id FROM runs ORDER BY run_id")]
    finally:
        conn.close()


def gates_row_count(path) -> int:
    """gates 行数（重放不得重写/新增）。"""
    conn = sqlite3.connect(str(path))
    try:
        return int(conn.execute("SELECT COUNT(*) FROM gates").fetchone()[0])
    finally:
        conn.close()
