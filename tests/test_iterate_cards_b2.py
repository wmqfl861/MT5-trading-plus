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


# ================================================== T247：跨入口接线（裁决
# 2026-12-02 合入前置 1/2 + 问题 4 选 (a)；全部合成库 / 临时台账，沙盒语义）

_ROUND_T247_TOML = _ROUND_TOML.replace('id = "R244"', 'id = "R247"')


def _t247_round_file(tmp_path) -> tuple[Path, str]:
    """轮次文件（round 形如 R+数字）与其整件 sha256（H-08 冻结快照核对用）。"""
    rdir = tmp_path / "rounds"
    rdir.mkdir(exist_ok=True)
    (rdir / "R247.toml").write_text(_ROUND_T247_TOML, encoding="utf-8")
    return rdir, hashlib.sha256((rdir / "R247.toml").read_bytes()).hexdigest()


def _t247_registered_card(tmp_path) -> Path:
    """已登记真卡：仓库 H008-v1 模板补 round/candidate（模拟 A1 批准后登记）。"""
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir(exist_ok=True)
    body = (CARDS_DIR / "H008-v1.toml").read_text(encoding="utf-8").replace(
        'selection_rule = "single_spec"',
        'selection_rule = "single_spec"\nround = "R247"\ncandidate = "C910"')
    (cards_dir / "H008-v1.toml").write_text(body, encoding="utf-8")
    return cards_dir


def _insert_history(led, *, n_rounds_other=2, n_h002=90, n_h005=135) -> None:
    """历史快照行（T242/codex B-3 的已裁读数：轮外并集 227 = 跨轮 2
    （H101，他轮）∪ H002 90 ∪ H005 135，交集 0）——只经 Ledger.record_run
    写入合成行，逐行 data_sha256 不同 = 不同八元键身份。"""
    common = dict(card_version=1, strategy="mt5quant.strategies.library.buy_hold:BuyHold",
                  symbol="XAUUSD", timeframe="H1", data_first="", data_last="",
                  engine_version="t247-history", cost_model_version="v", gates_hash="",
                  metrics={"ok": 1, "sharpe": 1.0}, actor="s", run_class="research")
    for i in range(n_rounds_other):                      # 跨轮（他轮，非本轮）
        led.record_run(card_id="H101-v1", params={"k": i},
                       data_sha256=f"{i:02d}" + "a" * 62, round_id="R-OTHER", **common)
    for i in range(n_h002):                              # H002 轮外历史
        led.record_run(card_id="H002-v1", params={"k": i},
                       data_sha256="h2" + f"{i:03d}".zfill(60), round_id=None, **common)
    for i in range(n_h005):                              # H005 轮外历史
        led.record_run(card_id="H005-v1", params={"k": i},
                       data_sha256="h5" + f"{i:03d}".zfill(60), round_id=None, **common)


def _t247_fixture(tmp_path, monkeypatch, *, history=True):
    """T247 夹具：合成库 + 轮次 R247（候选 C910，预算 8）+ 已登记 H008-v1
    + 正式样式台账（历史快照 227 行 + C910 pass 预筛绑定完整原件 sha）。"""
    store = make_store(tmp_path / "store")
    cards_dir = _t247_registered_card(tmp_path)
    cands_dir = tmp_path / "candidates"
    cands_dir.mkdir(exist_ok=True)
    (cands_dir / "C910.toml").write_bytes(
        (REPO / "research" / "candidates" / "C910.toml").read_bytes())
    rdir, rsha = _t247_round_file(tmp_path)
    ledger_path = tmp_path / "official.sqlite"
    with Ledger(str(ledger_path), create=True) as led:
        led.record_round_open(
            round_id="R247", candidates=["C910"], trial_budget=8, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="pre-written",
            close_rule="budget", approved_by="pytest", evaluation={"C910": {}},
            toml_sha256=rsha, git_commit="1" * 40)
        led.record_candidate_check("C910", decision="pass", result={
            "decision": "pass",
            "candidate_sha256": hashlib.sha256(
                (cands_dir / "C910.toml").read_bytes()).hexdigest(),
            # 运行时覆盖对照的夹具基线：合成库实际 ~4.8 年（同 T244 用例）
            "checks": {"power": {"years_detail": {"XAUUSD/H1": 4.0}}}})
        if history:
            _insert_history(led)
    monkeypatch.setattr(cards_mod, "committed_at",
                        lambda path, runner=None: PAST)
    monkeypatch.setattr(cards_mod, "worktree_clean",
                        lambda path, runner=None: True)
    return {"store": store, "cards": cards_dir, "cands": cands_dir,
            "rounds": rdir, "ledger": ledger_path,
            "card": cards_dir / "H008-v1.toml"}


def _t247_gate_argv(fx, *, gates="G0,G3,V3", store=None):
    # T261-⑤（2026-12-02 裁决⑤）：正式 B2 gate 两路径拒 --costs zero——
    # 复用路径（本夹具）与显式 --b2 的非复用路径都只认 B2 装配；历史 R247
    # 证据（零成本形态）保持原样入档，新运行按 --b2 --costs auto。
    return ["gate", "--card", str(fx["card"]),
            "--strategy", "mt5quant.research.iterate.strategies:Er24Router",
            "--gates", gates, "--cards-dir", str(fx["cards"]),
            "--data-root", str(store or fx["store"]), "--ledger", str(fx["ledger"]),
            "--volume-lots", "0.01", "--costs", "auto", "--b2",
            "--end", "2023-10-23 23:00:00"]


def _t247_run_orchestrator(fx):
    """编排器（正式适配层 sandbox=True）在 R247 上跑完整七名额（真实映射）。"""
    real_map = {k: tuple(v) for k, v in json.loads(
        CARD_MAP_JSON.read_text(encoding="utf-8")).items()}
    kw = dict(data_root=fx["store"], sessions_path=SESSIONS, out_path=None,
              log=lambda *_: None, git=GIT, rehearse_all=True,
              card_map=real_map, continues_families=("H002", "H005"), **REH)
    with OfficialTrialLedger(str(fx["ledger"]), round_id="R247", sandbox=True) as ad:
        return runner.run_round1(ledger=ad, **kw)


def _t247_reservations(path) -> list[dict]:
    """trial_reservations 全部行（按 reservation_id 升序）。"""
    conn = sqlite3.connect(str(path))
    try:
        return [dict(zip(("reservation_id", "round_id", "trial_key", "stage",
                          "created_utc", "updated_utc"), r))
                for r in conn.execute(
                    "SELECT reservation_id, round_id, trial_key, stage,"
                    " created_utc, updated_utc FROM trial_reservations"
                    " ORDER BY reservation_id")]
    finally:
        conn.close()


def _t247_orch_payload(path, card_id="H008-v1"):
    """编排器为本卡写下的最新成功 runs 行的 payload（identity + trial_key）。"""
    conn = sqlite3.connect(str(path))
    try:
        rows = conn.execute(
            "SELECT metrics_json FROM runs WHERE round_id='R247' AND card_id=?"
            " AND json_extract(metrics_json,'$.ok')=1 ORDER BY run_id",
            (card_id,)).fetchall()
    finally:
        conn.close()
    for raw in reversed(rows):
        payload = json.loads(raw[0]).get("metrics") or {}
        if isinstance(payload.get("identity"), dict) and payload.get("trial_key"):
            return payload
    return None


def _t247_orch_identity(store, slot_id="route_er035"):
    """编排器算法复算的试次身份（official.code_fingerprint + dev 视图数据
    摘要 + spread 成本串 + 规范化缺口清单 sha → round1.trial_identity）——
    与编排器在库上实际算出的身份逐字段同源。"""
    import os
    import pandas as pd
    from mt5quant.backtest.report import data_sha256
    from mt5quant.research.iterate import round1 as proto
    from mt5quant.research.iterate import runner as b2runner
    from mt5quant.research.iterate.data import (HOLDOUT_START, load_dev_view,
                                                qualified_start)
    from mt5quant.research.iterate.devview import gaps_list_sha256
    from mt5quant.research.iterate.evaluator import cost_version as b2_cost
    from mt5quant.research.iterate.official import code_fingerprint
    from mt5quant.research.iterate.spread_input import load_spread_model
    view = load_dev_view(store, "XAUUSD", "H1", expect_synthetic=True)
    times_all = pd.to_datetime(view.bars["time"])
    q_start, _q = qualified_start(times_all)
    bars = view.bars[times_all >= q_start].reset_index(drop=True)
    gaps = b2runner.load_known_gaps(store, "XAUUSD", "H1",
                                    pd.to_datetime(bars["time"]))
    _m, sp_info = load_spread_model(os.path.join(store, "costs", "spread_model.json"),
                                    "XAUUSD", bound=HOLDOUT_START)
    return proto.trial_identity(
        proto.SLOT_BY_ID[slot_id], strategy_sha=code_fingerprint(REPO),
        data_sha256=data_sha256(bars), cost_version=b2_cost(sp_info),
        gaps_sha256=gaps_list_sha256(gaps))


def test_v3_default_g0_transcribes_actual_g0_into_checks(tmp_path, monkeypatch):
    """T247 第 0 项（裁决 2026-12-02 问题 4 选 (a)）：同一张卡显式 G0 一次、
    再走 G3,V3 缺省补算一次——V3 行 checks.G0 从**本次实际 G0 返回值**转录
    seed/probes/probes_run（父版只有 passed 位 → 红），两行三字段相等且等于
    实际返回值（种子 = crc32("H008-v1") = 1650622716）。无轮次显式通道。"""
    mod = load_bt()
    store = make_store(tmp_path / "store")
    ledger_path = tmp_path / "plain.sqlite"
    with Ledger(str(ledger_path), create=True):
        pass

    def _argv(gates):
        return ["gate", "--card", str(CARDS_DIR / "H008-v1.toml"),
                "--strategy", "mt5quant.research.iterate.strategies:Er24Router",
                "--gates", gates, "--cards-dir", str(CARDS_DIR),
                "--data-root", str(store), "--ledger", str(ledger_path),
                "--volume-lots", "0.01", "--costs", "zero",
                "--end", "2023-10-23 23:00:00",
                "--allow-no-round", "--allow-unbounded-data"]

    assert mod.main(_argv("G0")) == 0            # 显式 G0
    # V3 缺省补算 G0：对合成序列如实判决（V3 本身可过可不过，rc 相应为 0/1）
    assert mod.main(_argv("G3,V3")) in (0, 1)
    with Ledger(str(ledger_path)) as led:
        g0_rows = led.conn.execute(
            "SELECT details_json FROM gates WHERE gate='G0'").fetchall()
        v3_rows = led.conn.execute(
            "SELECT details_json FROM gates WHERE gate='V3'").fetchall()
    assert len(g0_rows) == 1 and len(v3_rows) == 1
    explicit = json.loads(g0_rows[0][0])
    check = json.loads(v3_rows[0][0])["checks"]["G0"]
    seed = zlib.crc32(b"H008-v1")
    assert seed == 1650622716
    # 三字段 = 实际 G0 返回值（显式行的台账 details 即 run_g0 返回原文）
    assert check["seed"] == explicit["seed"] == seed
    assert check["probes"] == explicit["probes"] == 100
    assert check["probes_run"] == explicit["probes_run"] == 100
    assert check["passed"] == explicit["passed"] is True


def test_sealed_card_reuses_orchestrator_reservation_and_formal_v3_double_n(
        tmp_path, monkeypatch, capsys):
    """T247 第 1+2 项端到端（同一沙盒轮次、同一台账）：编排器七名额跑完
    （占位 7、轮外并集 227）→ 封存卡 H008-v1 进入正式 `bt gate
    --gates G0,G3,V3`（**不带 --allow-no-round**）——沿用原 reservation_id、
    非 voided 用量不增加、正式关卡落账；正式 V3 行排除本轮成功行后按
    u=7 加回：判定列 523+7=530、披露列 301+7=308（+296/+74 两列双 DSR，
    以 +296 列判决），与编排器两列三路相等；重放后读数一致。"""
    mod = load_bt()
    fx = _t247_fixture(tmp_path, monkeypatch)
    summary = _t247_run_orchestrator(fx)
    # 编排器读数（三路相等的第一路）：起点 227、u=7、两列 530/308
    pe = summary["prior_exposure"]
    assert pe["formal_primary_n_outside_round"]["n"] == 227
    assert pe["this_round_non_voided"] == 7
    assert pe["n_trials_judgment"] == 530 and pe["n_trials_disclosure"] == 308
    with Ledger(str(fx["ledger"])) as led:
        comp_led = led.primary_composition(("H002", "H005"), exclude_round="R247")
    assert comp_led["n"] == 227                  # 三路相等的第二路（台账组成）
    orch_payload = _t247_orch_payload(fx["ledger"])
    assert orch_payload is not None and len(orch_payload["trial_key"]) == 64
    before = _t247_reservations(fx["ledger"])
    assert len(before) == 7 and all(r["stage"] == "completed" for r in before)
    orch_resv = [r for r in before if r["trial_key"] == orch_payload["trial_key"]]
    assert len(orch_resv) == 1
    # ---- 封存卡进入正式 bt gate（无 --allow-no-round）
    rc = mod.main(_t247_gate_argv(fx))
    assert rc in (0, 1)                          # V3 对合成序列如实判（可 1）
    out = capsys.readouterr().out
    assert "沿用编排器占位" in out
    after = _t247_reservations(fx["ledger"])
    assert after == before                       # 同一 reservation_id、零新增
    with Ledger(str(fx["ledger"])) as led:
        runs = led.conn.execute(
            "SELECT run_id, cost_model_version, strategy_sha, data_sha256,"
            " params_json FROM runs WHERE round_id='R247' AND card_id='H008-v1'"
            " ORDER BY run_id").fetchall()
        assert len(runs) == 2                    # 编排器 + 正式 gate 各一行
        orch_row, gate_row = runs
        # 复用路径的 runs 行与编排器行同一八元键身份（成本串/指纹/数据摘要一致）
        assert gate_row["cost_model_version"] == orch_row["cost_model_version"]
        assert gate_row["strategy_sha"] == orch_row["strategy_sha"]
        assert gate_row["data_sha256"] == orch_row["data_sha256"]
        assert json.loads(gate_row["params_json"]) == {"er_threshold": 0.35}
        g = led.conn.execute(
            "SELECT gate FROM gates WHERE run_id=?", (gate_row["run_id"],)).fetchall()
        assert {r[0] for r in g} >= {"G0", "G3", "V3"}    # 正式关卡落账
        det = json.loads(led.conn.execute(
            "SELECT details_json FROM gates WHERE run_id=? AND gate='V3'",
            (gate_row["run_id"],)).fetchone()[0])
    comp = det["n_composition"]
    # 三路相等的第三路（正式 V3 行）+ 双 N 双 DSR（T247 第 2 项）
    assert comp["n"] == 227 and comp["excluded_round"] == "R247"
    assert comp["this_round_non_voided_u"] == 7
    assert comp["n_increment_judgment"] == 296
    assert comp["n_increment_disclosure"] == 74
    assert comp["n_trials_judgment"] == 530      # 523 + u
    assert comp["n_trials_disclosure"] == 308    # 301 + u
    assert det["primary"]["n_trials"] == 530     # 判定列 = +296 列
    assert det["primary_disclosure"]["n_trials"] == 308  # 披露列 DSR 落账
    assert det["n_eff"] == 530
    assert det["checks"]["G0"]["seed"] == zlib.crc32(b"H008-v1")
    assert det["checks"]["G0"]["probes"] == 100
    assert det["checks"]["G0"]["probes_run"] == 100
    # ---- 重放：同一条命令再跑一遍，读数一致、占位不增
    prob1 = det["primary"]["probability"]
    rc2 = mod.main(_t247_gate_argv(fx))
    assert rc2 in (0, 1)
    capsys.readouterr()
    assert _t247_reservations(fx["ledger"]) == before       # 仍 7、同 id
    with Ledger(str(fx["ledger"])) as led:
        rows = led.conn.execute(
            "SELECT run_id FROM runs WHERE round_id='R247' AND card_id='H008-v1'"
            " ORDER BY run_id").fetchall()
        assert len(rows) == 3
        det2 = json.loads(led.conn.execute(
            "SELECT details_json FROM gates WHERE run_id=? AND gate='V3'",
            (rows[-1][0],)).fetchone()[0])
    c2 = det2["n_composition"]
    assert (c2["n"], c2["this_round_non_voided_u"], c2["n_trials_judgment"],
            c2["n_trials_disclosure"]) == (227, 7, 530, 308)
    assert det2["primary"]["n_trials"] == 530
    assert det2["primary"]["probability"] == prob1          # 同输入逐位可复现
    assert det2["primary_disclosure"]["n_trials"] == 308


def test_cross_entry_identity_change_takes_new_placeholder(tmp_path, monkeypatch,
                                                           capsys):
    """反例（裁决：身份任一字段变化 → 新占位，不误复用）：同一轮次同一台账，
    编排器跑完后用**另一份数据**（不同起点的合成库）跑正式 gate——数据指纹
    变了，不复用编排器占位：按正式身份新建占位（非 voided 用量 7→8）。"""
    mod = load_bt()
    fx = _t247_fixture(tmp_path, monkeypatch)
    _t247_run_orchestrator(fx)
    before = _t247_reservations(fx["ledger"])
    assert len(before) == 7
    store2 = make_store(tmp_path / "store2", start="2019-02-01")
    rc = mod.main(_t247_gate_argv(fx, store=store2))
    assert rc in (0, 1)
    out = capsys.readouterr().out
    assert "身份不一致" in out and "新建占位" in out
    after = _t247_reservations(fx["ledger"])
    assert len(after) == 8                       # 新身份占新额度
    assert after[:7] == before                   # 原占位原样
    with Ledger(str(fx["ledger"])) as led:
        gate_rows = led.conn.execute(
            "SELECT cost_model_version FROM runs WHERE round_id='R247' AND"
            " card_id='H008-v1' ORDER BY run_id").fetchall()
    assert len(gate_rows) == 2
    # 正式身份自己的成本串（未复用）——B2 装配的 spread-only 串（T261-⑤：
    # --costs zero 已被正式 B2 gate 拒绝，不再产生 zero-v0 的新占位行）
    assert gate_rows[1][0].startswith("spread-only(")


def test_cross_entry_voided_reservation_revives_under_existing_rules(
        tmp_path, monkeypatch, capsys):
    """voided 的占位经复用路径按**既有台账规则**复活（同 reservation_id，
    预算可过）：夹具直接构造编排器形状的成功行与占位（started→voided），
    正式 gate 用同一库复算出同一身份 → reserve 原键 → 复活并走完阶段机。"""
    mod = load_bt()
    fx = _t247_fixture(tmp_path, monkeypatch, history=False)
    ident = _t247_orch_identity(fx["store"])
    key = ident["trial_key"]
    with Ledger(str(fx["ledger"])) as led:
        led.record_run(
            card_id="H008-v1", card_version=1,
            strategy="mt5quant.research.iterate.strategies:Er24Router",
            params={"er_threshold": 0.35}, symbol="XAUUSD", timeframe="H1",
            data_first="", data_last="", data_sha256=ident["identity"]["data_sha256"],
            engine_version="b2-iterate", cost_model_version=ident["identity"]["cost"],
            gates_hash="", metrics={"identity": dict(ident["identity"]),
                                    "trial_key": key},
            actor="b2-iterate", strategy_sha=ident["identity"]["strategy_sha"],
            round_id="R247", run_class="research")
        resv = led.reserve_trial("R247", key, actor="b2-iterate")
        led.advance_trial_stage(int(resv["reservation_id"]), "voided")
    rc = mod.main(_t247_gate_argv(fx))
    assert rc in (0, 1)
    out = capsys.readouterr().out
    assert "沿用编排器占位" in out
    rows = _t247_reservations(fx["ledger"])
    assert len(rows) == 1
    assert rows[0]["reservation_id"] == int(resv["reservation_id"])   # 同一行
    assert rows[0]["trial_key"] == key and rows[0]["stage"] == "completed"


def test_cross_entry_budget_full_rejects_with_zero_writes(tmp_path, monkeypatch,
                                                          capsys):
    """预算满 → 拒绝且零写入（经复用路径：voided 占位复活需过预算检查，
    本轮 8/8 已满 → 复活被拒，不执行也不记 runs/gates）。"""
    mod = load_bt()
    fx = _t247_fixture(tmp_path, monkeypatch, history=False)
    ident = _t247_orch_identity(fx["store"])
    key = ident["trial_key"]
    with Ledger(str(fx["ledger"])) as led:
        led.record_run(
            card_id="H008-v1", card_version=1,
            strategy="mt5quant.research.iterate.strategies:Er24Router",
            params={"er_threshold": 0.35}, symbol="XAUUSD", timeframe="H1",
            data_first="", data_last="", data_sha256=ident["identity"]["data_sha256"],
            engine_version="b2-iterate", cost_model_version=ident["identity"]["cost"],
            gates_hash="", metrics={"identity": dict(ident["identity"]),
                                    "trial_key": key},
            actor="b2-iterate", strategy_sha=ident["identity"]["strategy_sha"],
            round_id="R247", run_class="research")
        resv = led.reserve_trial("R247", key, actor="b2-iterate")
        led.advance_trial_stage(int(resv["reservation_id"]), "voided")
        for i in range(8):                       # 预算 8 占满（其他身份）
            r = led.reserve_trial("R247", f"dummy-{i:02d}", actor="b2-iterate")
            led.advance_trial_stage(int(r["reservation_id"]), "reached_primary")
    runs_before = gates_before = None
    with Ledger(str(fx["ledger"])) as led:
        runs_before = led.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        gates_before = led.conn.execute("SELECT COUNT(*) FROM gates").fetchone()[0]
    rc = mod.main(_t247_gate_argv(fx))
    assert rc == 1
    out = capsys.readouterr().out
    assert "预算已满" in out
    with Ledger(str(fx["ledger"])) as led:
        assert led.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] \
            == runs_before                        # 零写入
        assert led.conn.execute("SELECT COUNT(*) FROM gates").fetchone()[0] \
            == gates_before
    stages = _t247_reservations(fx["ledger"])
    assert sorted(r["stage"] for r in stages).count("voided") == 1   # 未复活
