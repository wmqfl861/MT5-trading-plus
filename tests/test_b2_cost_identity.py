"""T261 + T262：B2 成本身份与复用帧口径（2026-12-02 裁决「二、T257 的八条建议」
①⑤⑥ + 独立评审留给 T261 的两条非阻断观察；D118 路径）。

- ① reserve 前强校验：复用路径的成本串/冻结摘要（模型+水位 SHA）必须来自
  **本次实际装配**并与编排器 ``identity["cost"]`` 相等——错冻结件（换一份
  自洽快照）硬拒绝、不退回新占位继续跑（占位用量不变、runs/gates 无新增行）；
  ``--costs zero`` 的复用形态（runs 列记编排器成本而 metrics 记 zero-v0）
  废除；三处相等（编排器身份串 = gate ``runs.cost_model_version`` = metrics
  执行串）；有成交记录的 Ask 腿实扣**非零**点差（逐笔可复算的成交证明）。
- ⑤ 正式 B2 gate 复用路径（R247 形态）拒 ``--costs zero``（非复用路径的
  显式 --b2 拒零钉测在 tests/test_b2_cost_assembly.py）；零模式零新增占位、
  零运行、零关卡。
- 3a①：B2 共用装载链不拒**负 p90**（评审观察）——任一有效桶 p90 < 0 即拒装、
  零写入；3a②：--b2 下显式非零 --commission 不再被三零装配静默归零，显式
  拒绝（「B2 基准三零，不接受显式非零成本参数」），零占位/零运行/零关卡。
- ⑥ 复用核对的帧口径：编排器（开发侧）与 gate（复用核对）共用同一套——
  开发上界、qualified_start、规范化与同窗口缺口清单；gate 的计算、数据摘要
  与记录的首末时间对应同一批 bar。含 2014–2016 稀疏前缀的库与 2019 起无
  前缀库都让同一张封存卡沿用原 reservation_id；改合格窗内一根价格、改一处
  有效缺口、改实际截止点都检出实质差异、不沿用旧键。

全部合成输入（pytest tmp_path + 合成研究库 + 临时正式样式台账）；不读真实
行情/锁箱/留出段/生产台账；不连终端；不联网。复用正例/反向检出的夹具借
tests/test_iterate_cards_b2.py 的 T247 形态（同一套编排器算法）。
"""
import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from tests.test_b2_entry_costs import (
    _c910_dir,
    _candidate_run_args,
    _ledger_rows,
    _load_script,
    _prescreen_root,
    _uniform_payload,
    _write_freeze_file,
)
from tests.test_iterate_cards_b2 import (
    PAST,
    REPO,
    _insert_history,
    _t247_orch_identity,
    _t247_orch_payload,
    _t247_registered_card,
    _t247_reservations,
    _t247_round_file,
    _t247_run_orchestrator,
)
from tests.test_iterate_round1 import make_store
from tests.test_research_bt_script import load_bt, patch_card_git
from mt5quant.research import cards as cards_mod
from mt5quant.research.ledger import Ledger

SYM = "XAUUSD"
PRICE = 2000.0
BUY_HOLD = "mt5quant.strategies.library.buy_hold:BuyHold"
ER24 = "mt5quant.research.iterate.strategies:Er24Router"
HOLDOUT_START_ISO = "2023-10-24T00:00:00"


# ---------------------------------------------------------------- 夹具

def _fx(tmp_path, monkeypatch, *, start="2019-01-01", history=True):
    """T261/T262 夹具（T247 形态、起点可指定）：合成库 + 轮次 R247（候选
    C910、预算 8）+ 已登记 H008-v1 + 正式样式台账（C910 pass 预筛绑定完整
    原件 sha；history=True 时另插 227 行历史快照）。"""
    store = make_store(tmp_path / "store", start=start)
    cards_dir = _t247_registered_card(tmp_path)
    cands_dir = tmp_path / "candidates"
    cands_dir.mkdir(exist_ok=True)
    (cands_dir / "C910.toml").write_bytes(
        (REPO / "research" / "candidates" / "C910.toml").read_bytes())
    rdir, rsha = _t247_round_file(tmp_path)
    ledger_path = tmp_path / "official.sqlite"
    with Ledger(str(ledger_path), create=True) as led:
        led.record_round_open(
            round_id="R247", candidates=["C910"], trial_budget=8,
            lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
            advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C910": {}},
            toml_sha256=rsha, git_commit="1" * 40)
        led.record_candidate_check("C910", decision="pass", result={
            "decision": "pass",
            "candidate_sha256": hashlib.sha256(
                (cands_dir / "C910.toml").read_bytes()).hexdigest(),
            "checks": {"power": {"years_detail": {"XAUUSD/H1": 4.0}}}})
        if history:
            _insert_history(led)
    monkeypatch.setattr(cards_mod, "committed_at",
                        lambda path, runner=None: PAST)
    monkeypatch.setattr(cards_mod, "worktree_clean",
                        lambda path, runner=None: True)
    return {"store": store, "cards": cards_dir, "rounds": rdir,
            "ledger": ledger_path, "card": cards_dir / "H008-v1.toml"}


def _gate_argv(fx, *, gates="G0", store=None, b2=True, end="2023-10-23 23:00:00"):
    """正式 gate 命令形态：b2=True 即 B2 模式（--b2 --costs auto）；b2=False
    即 R247 历史形态（--costs zero、无 --b2）——⑤ 的拒零用例走它。"""
    costs_args = ("--costs", "auto", "--b2") if b2 else ("--costs", "zero")
    return ["gate", "--card", str(fx["card"]), "--strategy", ER24,
            "--gates", gates, "--cards-dir", str(fx["cards"]),
            "--data-root", str(store or fx["store"]),
            "--ledger", str(fx["ledger"]), "--volume-lots", "0.01",
            *costs_args, "--end", end]


def _seed_orchestrator_identity(fx, *, stage="completed"):
    """手造编排器形状的成功 runs 行 + 占位（真实算法复算的身份，与
    tests/test_iterate_cards_b2.py 的 voided 复活用例同一造法）——免去整轮
    编排器运行，供拒绝/反向检出用例快速复用。返回 (identity, reservation_id)。"""
    ident = _t247_orch_identity(fx["store"])
    key = ident["trial_key"]
    with Ledger(str(fx["ledger"])) as led:
        led.record_run(
            card_id="H008-v1", card_version=1, strategy=ER24,
            params={"er_threshold": 0.35}, symbol=SYM, timeframe="H1",
            data_first="", data_last="",
            data_sha256=ident["identity"]["data_sha256"],
            engine_version="b2-iterate",
            cost_model_version=ident["identity"]["cost"], gates_hash="",
            metrics={"identity": dict(ident["identity"]), "trial_key": key},
            actor="b2-iterate", strategy_sha=ident["identity"]["strategy_sha"],
            round_id="R247", run_class="research")
        resv = led.reserve_trial("R247", key, actor="b2-iterate")
        if stage:
            rid_ = int(resv["reservation_id"])
            led.advance_trial_stage(rid_, "reached_primary")   # 阶段机方向
            led.advance_trial_stage(rid_, stage)
    return ident, int(resv["reservation_id"])


def _runs_gates_counts(ledger_path) -> tuple[int, int]:
    with Ledger(str(ledger_path)) as led:
        return (led.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
                led.conn.execute("SELECT COUNT(*) FROM gates").fetchone()[0])


def _swap_snapshot(store) -> None:
    """换成另一份**自洽**快照：全表统计 ×1.5、model_sha256 重算（水位不动
    → RS6 仍自洽、界内）——「错冻结件」的反例。"""
    from mt5quant.research.iterate.ledger import canonical_json
    p = Path(store) / "costs" / "spread_model.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    for st in doc["model"]["per_symbol"][SYM].values():
        for k in ("median", "p90", "p99"):
            st[k] = round(st[k] * 1.5, 12)
    doc["model_sha256"] = hashlib.sha256(
        canonical_json(doc["model"]).encode("utf-8")).hexdigest()
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                 encoding="utf-8")


def _series_dir(store) -> Path:
    return Path(store) / "bars" / SYM / "H1"


def _mutate_last_close(store) -> None:
    """改合格窗内一根价格：开发段最后一根 close +1.0（行数不变）。"""
    p = _series_dir(store) / "data.parquet"
    df = pd.read_parquet(p)
    t = pd.to_datetime(df["time"])
    dev = df.index[t < pd.Timestamp(HOLDOUT_START_ISO)]
    i = dev[-1]
    df.loc[i, "close"] = float(df.loc[i, "close"]) + 1.0
    df.loc[i, "high"] = max(float(df.loc[i, "high"]), float(df.loc[i, "close"]))
    df.to_parquet(p, index=False)


def _mutate_gap(store) -> None:
    """改一处有效缺口：meta known_gaps 在合格窗内加一段已知缺口。"""
    mp = _series_dir(store) / "meta.json"
    meta = json.loads(mp.read_text(encoding="utf-8"))
    meta["known_gaps"] = [{
        "start": "2019-06-05T00:00:00", "end": "2019-06-06T00:00:00",
        "reason": "t262 reverse check"}]
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                  encoding="utf-8")


def _mutate_cutoff(store) -> None:
    """改实际截止点：去掉开发段最后一根 bar（实际数据终点前移），meta.rows
    同步（页脚行数一致——让差异落在数据摘要上，不是撕裂文件上）。"""
    p = _series_dir(store) / "data.parquet"
    df = pd.read_parquet(p)
    t = pd.to_datetime(df["time"])
    dev = df.index[t < pd.Timestamp(HOLDOUT_START_ISO)]
    df = df.drop(index=dev[-1]).reset_index(drop=True)
    df.to_parquet(p, index=False)
    mp = _series_dir(store) / "meta.json"
    meta = json.loads(mp.read_text(encoding="utf-8"))
    meta["rows"] = int(len(df))
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                  encoding="utf-8")


# ---------------------------------------------- T261-3a①：负 p90 拒装

class TestT261NegativeP90:
    """B2 共用装载链（编排器与四个入口同享）此前不拒负 p90（评审非阻断
    观察①）：任一**有效桶** p90 < 0 即拒装、零写入；负值点差是负成本，
    fail-closed。"""

    def test_negative_valid_bucket_p90_refuses_assembly(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.spread_input import (
            SpreadInputError, load_spread_model)
        from mt5quant.research.iterate.data import HOLDOUT_START
        from mt5quant.research.iterate.evaluator import build_costs
        payload, wm = _uniform_payload(valid_p90=4.0e-5)
        payload["per_symbol"][SYM]["10"]["p90"] = -2.0e-5     # 有效桶（210 天）
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        with pytest.raises(SpreadInputError, match="负"):
            assemble_b2_costs(str(store), [SYM])
        model, _info = load_spread_model(
            str(store / "costs" / "spread_model.json"), SYM, bound=HOLDOUT_START)
        with pytest.raises(SpreadInputError, match="负"):
            build_costs(model, SYM)                           # 编排器同一判据

    def test_negative_p90_prescreen_rejects_with_zero_writes(
            self, tmp_path, capsys):
        """预筛入口（--b2-freeze）遇负 p90 → 装配拒绝发生在写预筛 JSON、
        追加 candidate_checks 之前（零写入）。"""
        payload, wm = _uniform_payload(valid_p90=4.0e-5)
        payload["per_symbol"][SYM]["10"]["p90"] = -2.0e-5
        store = _prescreen_root(tmp_path, payload=payload, watermarks=wm)
        freeze = _write_freeze_file(tmp_path, store)
        _c910_dir(tmp_path)
        mod = _load_script("bt.py", "t261neg")
        rc = mod.main(_candidate_run_args(
            tmp_path, store, extra=["--b2-freeze", str(freeze)]))
        assert rc == 1
        assert "负" in capsys.readouterr().out
        assert not (tmp_path / "candidates" / "C910.precheck.json").exists()
        ledger = tmp_path / "led.sqlite"
        assert not ledger.exists() or _ledger_rows(ledger) == 0


# --------------------------------- T261-3a②：显式非零成本参数拒绝

class TestT261ExplicitCostParams:
    """--b2 下显式非零 --commission 此前被三零装配静默归零（评审非阻断
    观察②）：改为显式拒绝——「B2 基准三零，不接受显式非零成本参数」，
    零占位、零运行、零关卡；显式 0 与缺省同口径。"""

    @staticmethod
    def _gate_argv(tmp_path, cards_dir, store, extra):
        return ["gate", "--card", "H099", "--cards-dir", str(cards_dir),
                "--data-root", str(store),
                "--ledger", str(tmp_path / "led.sqlite"),
                "--strategy", BUY_HOLD, "--gates", "G0", "--costs", "auto",
                "--b2", "--volume-lots", "0.01", "--params", "{}",
                "--allow-unbounded-data", "--allow-no-round", *extra]

    def test_b2_gate_explicit_commission_rejected(
            self, tmp_path, monkeypatch, capsys):
        from tests.test_research_bt_script import write_card
        mod = _load_script("bt.py", "t261comm")
        store = _prescreen_root(tmp_path)
        cards_dir = write_card(tmp_path)
        patch_card_git(monkeypatch, mod)
        rc = mod.main(self._gate_argv(tmp_path, cards_dir, store,
                                      ("--commission", "5.0")))
        assert rc == 1
        assert "不接受显式非零成本参数" in capsys.readouterr().out
        with Ledger(str(tmp_path / "led.sqlite")) as led:
            assert led.conn.execute(
                "SELECT COUNT(*) FROM runs").fetchone()[0] == 0
            assert led.conn.execute(
                "SELECT COUNT(*) FROM gates").fetchone()[0] == 0
            assert led.conn.execute(
                "SELECT COUNT(*) FROM trial_reservations").fetchone()[0] == 0

    def test_b2_gate_zero_commission_still_passes(
            self, tmp_path, monkeypatch, capsys):
        """显式 --commission 0 与缺省同口径（照常运行）。"""
        from tests.test_research_bt_script import write_card
        mod = _load_script("bt.py", "t261comm0")
        store = _prescreen_root(tmp_path)
        cards_dir = write_card(tmp_path)
        patch_card_git(monkeypatch, mod)
        rc = mod.main(self._gate_argv(tmp_path, cards_dir, store,
                                      ("--commission", "0")))
        assert rc in (0, 1)
        assert "不接受显式非零成本参数" not in capsys.readouterr().out
        with Ledger(str(tmp_path / "led.sqlite")) as led:
            assert led.conn.execute(
                "SELECT COUNT(*) FROM runs").fetchone()[0] == 1

    def test_b2_prescreen_explicit_commission_rejected(self, tmp_path, capsys):
        """预筛（--b2-freeze）同判：显式非零 --commission 拒签、零写入。"""
        store = _prescreen_root(tmp_path)
        freeze = _write_freeze_file(tmp_path, store)
        _c910_dir(tmp_path)
        mod = _load_script("bt.py", "t261comm2")
        rc = mod.main(_candidate_run_args(
            tmp_path, store, extra=["--b2-freeze", str(freeze),
                                    "--commission", "5.0"]))
        assert rc == 1
        assert "不接受显式非零成本参数" in capsys.readouterr().out
        assert not (tmp_path / "candidates" / "C910.precheck.json").exists()
        ledger = tmp_path / "led.sqlite"
        assert not ledger.exists() or _ledger_rows(ledger) == 0


# ------------------------------- T261-①：Ask 腿实扣点差的成交证明

class TestT261AskLegProof:
    """有成交的记录里 Ask 腿实扣**非零**点差（①）：逐笔复算 Ask 腿
    （多头=入场 bar、空头=出场 bar）按成交 bar 纽约小时的有效 p90 ×
    该腿成交基准价 × 手数 × 合约大小，与成交记录的 spread_cost 相等且非零。"""

    def _run_engine(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import assemble_b2_costs
        from mt5quant.research.iterate.evaluator import (
            fixed_signals, make_spec, run)
        from mt5quant.strategies.base import ExitRules
        per = assemble_b2_costs(str(_prescreen_root(tmp_path)), [SYM])
        costs = per[SYM]["costs"]
        times = pd.date_range("2023-06-01 11:00", periods=12, freq="h")
        bars = pd.DataFrame({"time": times, "open": PRICE,
                             "high": PRICE + 0.5, "low": PRICE - 0.5,
                             "close": PRICE, "tick_volume": 1, "spread": 0,
                             "real_volume": 0})
        sig = [1, 1, 1, -1, -1, -1, -1, -1, 0, 0, 0, 0]
        spec = make_spec(None, symbol=SYM, timeframe="H1",
                         contract_size=100.0, volume_lots=0.01,
                         initial_capital=10_000.0, session_policy=None)
        res = run(spec, bars, costs, strategy=fixed_signals(sig, ExitRules()))
        return bars, costs, res

    def test_ask_leg_proof_passes_on_real_fills(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import (
            assert_ask_leg_spread_charged)
        bars, costs, res = self._run_engine(tmp_path)
        assert len(res.trades) == 2                     # 多头 Ask 入 + 空头 Ask 出
        assert_ask_leg_spread_charged(bars, res.trades, costs, SYM,
                                      contract_size=100.0)

    def test_ask_leg_proof_rejects_zeroed_and_falsified_fills(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import (
            assert_ask_leg_spread_charged)
        bars, costs, res = self._run_engine(tmp_path)
        zeroed = res.trades.copy()
        zeroed.loc[zeroed.index[0], "spread_cost"] = 0.0
        with pytest.raises(ValueError, match="Ask 腿"):
            assert_ask_leg_spread_charged(bars, zeroed, costs, SYM,
                                          contract_size=100.0)
        falsified = res.trades.copy()
        falsified.loc[falsified.index[1], "spread_cost"] = \
            float(falsified.loc[falsified.index[1], "spread_cost"]) * 0.5
        with pytest.raises(ValueError, match="Ask 腿"):
            assert_ask_leg_spread_charged(bars, falsified, costs, SYM,
                                          contract_size=100.0)

    def test_ask_leg_proof_silent_when_no_fills(self, tmp_path):
        from mt5quant.research.iterate.b2_entry import (
            assert_ask_leg_spread_charged)
        bars, costs, res = self._run_engine(tmp_path)
        empty = res.trades.iloc[0:0]                    # 无成交记录 → 不核
        assert len(empty) == 0
        assert_ask_leg_spread_charged(bars, empty, costs, SYM,
                                      contract_size=100.0)


# --------------------------- T261-①⑤：复用路径强校验与拒零

class TestT261ReusePath:
    """复用路径（R247 形态：同台账、同封存卡沿用原 reservation_id）的
    reserve 前强校验：--costs zero 拒、错冻结件拒——占位用量不变、runs/gates
    无新增行；不能退回新占位继续跑。"""

    def test_b2_reuse_path_rejects_costs_zero_before_reserve(
            self, tmp_path, monkeypatch, capsys):
        """R247 形态（--costs zero、无 --b2、台账里有编排器占位）→ 拒绝；
        零新增占位、零运行、零关卡（T247 点 2 的「列=身份、metrics=执行」
        形态废除）。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, history=False)
        ident, rid = _seed_orchestrator_identity(fx)
        before = _t247_reservations(fx["ledger"])
        runs_before, gates_before = _runs_gates_counts(fx["ledger"])
        rc = mod.main(_gate_argv(fx, b2=False))          # R247 形态
        out = capsys.readouterr().out
        assert rc == 1
        assert "拒零" in out
        assert "沿用编排器占位" not in out
        assert _t247_reservations(fx["ledger"]) == before
        assert _runs_gates_counts(fx["ledger"]) == (runs_before, gates_before)
        assert ident["trial_key"] == before[0]["trial_key"]
        assert rid == before[0]["reservation_id"]

    def test_b2_reuse_wrong_snapshot_rejected_before_reserve(
            self, tmp_path, monkeypatch, capsys):
        """错冻结件（换一份自洽快照）→ 成本/冻结摘要与编排器身份不符 →
        硬拒绝：不占新位、不写 runs/gates（不能退回新占位继续跑）。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, history=False)
        _ident, rid = _seed_orchestrator_identity(fx)
        _swap_snapshot(fx["store"])
        runs_before, gates_before = _runs_gates_counts(fx["ledger"])
        rc = mod.main(_gate_argv(fx))
        out = capsys.readouterr().out
        assert rc == 1
        assert "成本" in out and "拒绝" in out
        assert "新建占位" not in out
        rows = _t247_reservations(fx["ledger"])
        assert len(rows) == 1 and rows[0]["reservation_id"] == rid
        assert _runs_gates_counts(fx["ledger"]) == (runs_before, gates_before)

    def test_b2_gate_wrong_slippage_rejected_zero_writes(
            self, tmp_path, monkeypatch, capsys):
        """错误滑点（显式 --spread-fraction 0.2 冒充基准）在占位与写
        runs/gates 之前拒绝（T260-③ 行为的零写入钉测）。"""
        from tests.test_research_bt_script import write_card
        mod = _load_script("bt.py", "t261slip")
        store = _prescreen_root(tmp_path)
        cards_dir = write_card(tmp_path)
        patch_card_git(monkeypatch, mod)
        argv = ["gate", "--card", "H099", "--cards-dir", str(cards_dir),
                "--data-root", str(store),
                "--ledger", str(tmp_path / "led.sqlite"),
                "--strategy", BUY_HOLD, "--gates", "G0", "--costs", "auto",
                "--b2", "--spread-fraction", "0.2", "--volume-lots", "0.01",
                "--params", "{}", "--allow-unbounded-data", "--allow-no-round"]
        rc = mod.main(argv)
        assert rc == 1
        assert "基准" in capsys.readouterr().out
        with Ledger(str(tmp_path / "led.sqlite")) as led:
            assert led.conn.execute(
                "SELECT COUNT(*) FROM runs").fetchone()[0] == 0
            assert led.conn.execute(
                "SELECT COUNT(*) FROM gates").fetchone()[0] == 0
            assert led.conn.execute(
                "SELECT COUNT(*) FROM trial_reservations").fetchone()[0] == 0


# ------------------------------- T262-⑥：复用核对的帧口径

class TestT262ReuseFrame:
    """编排器（开发侧）与 gate（复用核对）共用同一套帧口径：开发上界、
    qualified_start、规范化与同窗口缺口清单；gate 的计算、数据摘要与记录的
    首末时间对应同一批 bar。"""

    def test_b2_reuse_sparse_prefix_library_7_to_7(
            self, tmp_path, monkeypatch, capsys):
        """含 2014–2016 稀疏前缀的库（T257 附带发现：两帧 41,148 vs 40,365）
        ——复用核对改用编排器帧口径后，同一张封存卡沿用原 reservation_id、
        用量 7→7；gate runs 行的成本串/数据摘要/首末时间与编排器行同源
        （三处相等 + 同一批 bar）。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, start="2014-01-01")
        summary = _t247_run_orchestrator(fx)
        assert summary["prior_exposure"]["this_round_non_voided"] == 7
        orch_payload = _t247_orch_payload(fx["ledger"])
        assert orch_payload is not None
        with Ledger(str(fx["ledger"])) as led:
            orch_row = led.conn.execute(
                "SELECT run_id, cost_model_version, data_sha256, data_first,"
                " data_last FROM runs WHERE round_id='R247' AND card_id='H008-v1'"
                " AND json_extract(metrics_json,'$.ok')=1 ORDER BY run_id"
                " LIMIT 1").fetchone()
        assert orch_row["data_first"][:4] == "2017"     # 资格起点年（非 2014）
        before = _t247_reservations(fx["ledger"])
        assert len(before) == 7 and all(r["stage"] == "completed" for r in before)
        rc = mod.main(_gate_argv(fx, gates="G0"))
        out = capsys.readouterr().out
        assert rc in (0, 1)
        assert "沿用编排器占位" in out
        assert _t247_reservations(fx["ledger"]) == before          # 7→7、同 id
        with Ledger(str(fx["ledger"])) as led:
            gate_row = led.conn.execute(
                "SELECT run_id, cost_model_version, data_sha256, data_first,"
                " data_last, metrics_json FROM runs WHERE round_id='R247' AND"
                " card_id='H008-v1' ORDER BY run_id DESC LIMIT 1").fetchone()
        assert gate_row["run_id"] != orch_row["run_id"]
        # 三处相等：编排器身份串 = runs 列 = metrics 执行串
        assert orch_payload["identity"]["cost"] \
            == gate_row["cost_model_version"] == orch_row["cost_model_version"]
        metrics = (json.loads(gate_row["metrics_json"]) or {}).get("metrics") or {}
        assert metrics["cost_model_version"] == gate_row["cost_model_version"]
        assert int(metrics.get("trade_count") or 0) > 0
        # 同一批 bar：数据摘要与首末时间 = 编排器开发视图（资格起点过滤后）
        assert gate_row["data_sha256"] == orch_row["data_sha256"]
        assert gate_row["data_first"] == orch_row["data_first"]
        assert gate_row["data_last"] == orch_row["data_last"]
        assert gate_row["data_first"][:4] == "2017"                # 非 2014 帧二
        assert "2014" not in gate_row["data_first"]

    def test_b2_reuse_2019_library_frame_is_dev_view_end_independent(
            self, tmp_path, monkeypatch, capsys):
        """2019 起无前缀库（T247 跨入口夹具）：复用成立；且帧口径钉在
        编排器开发视图——换一个 --end 截止点**不**改变复用核对用的帧与
        身份（同库仍沿用原占位；父版按 gate 装载帧现算会被 --end 改变）。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, history=False)
        ident, rid = _seed_orchestrator_identity(fx)
        rc1 = mod.main(_gate_argv(fx, gates="G0"))
        out1 = capsys.readouterr().out
        assert rc1 in (0, 1)
        assert "沿用编排器占位" in out1
        after1 = _t247_reservations(fx["ledger"])
        assert len(after1) == 1 and after1[0]["reservation_id"] == rid
        with Ledger(str(fx["ledger"])) as led:
            row1 = led.conn.execute(
                "SELECT data_sha256, data_first, data_last FROM runs WHERE"
                " round_id='R247' AND card_id='H008-v1' ORDER BY run_id"
                " DESC LIMIT 1").fetchone()
        assert row1["data_sha256"] == ident["identity"]["data_sha256"]
        rc2 = mod.main(_gate_argv(fx, gates="G0", end="2023-10-20 23:00:00"))
        out2 = capsys.readouterr().out
        assert rc2 in (0, 1)
        assert "沿用编排器占位" in out2
        assert "新建占位" not in out2
        assert _t247_reservations(fx["ledger"]) == after1
        with Ledger(str(fx["ledger"])) as led:
            row2 = led.conn.execute(
                "SELECT data_sha256, data_first, data_last FROM runs WHERE"
                " round_id='R247' AND card_id='H008-v1' ORDER BY run_id"
                " DESC LIMIT 1").fetchone()
        assert row2["data_sha256"] == row1["data_sha256"]
        assert row2["data_first"] == row1["data_first"]            # 同一批 bar
        assert row2["data_last"] == row1["data_last"]

    def test_b2_reuse_detects_price_change_in_qualified_window(
            self, tmp_path, monkeypatch, capsys):
        """反向必检一：改合格窗内一根价格 → 检出实质差异、不沿用旧键
        （按现有规则走新占位）。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, history=False)
        ident, _rid = _seed_orchestrator_identity(fx)
        _mutate_last_close(fx["store"])
        rc = mod.main(_gate_argv(fx, gates="G0"))
        out = capsys.readouterr().out
        assert rc in (0, 1)
        assert "身份不一致" in out and "新建占位" in out
        assert "沿用编排器占位" not in out
        rows = _t247_reservations(fx["ledger"])
        assert len(rows) == 2
        assert rows[0]["trial_key"] == ident["trial_key"]          # 旧键原样

    def test_b2_reuse_detects_gap_change(self, tmp_path, monkeypatch, capsys):
        """反向必检二：改一处有效缺口（合格窗内 known_gaps）→ 同拒。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, history=False)
        ident, _rid = _seed_orchestrator_identity(fx)
        _mutate_gap(fx["store"])
        rc = mod.main(_gate_argv(fx, gates="G0"))
        out = capsys.readouterr().out
        assert rc in (0, 1)
        assert "身份不一致" in out and "新建占位" in out
        rows = _t247_reservations(fx["ledger"])
        assert len(rows) == 2
        assert rows[0]["trial_key"] == ident["trial_key"]

    def test_b2_reuse_detects_cutoff_change(self, tmp_path, monkeypatch, capsys):
        """反向必检三：改实际截止点（开发段最后一根 bar 移除）→ 同拒。"""
        mod = load_bt()
        fx = _fx(tmp_path, monkeypatch, history=False)
        ident, _rid = _seed_orchestrator_identity(fx)
        _mutate_cutoff(fx["store"])
        rc = mod.main(_gate_argv(fx, gates="G0"))
        out = capsys.readouterr().out
        assert rc in (0, 1)
        assert "身份不一致" in out and "新建占位" in out
        rows = _t247_reservations(fx["ledger"])
        assert len(rows) == 2
        assert rows[0]["trial_key"] == ident["trial_key"]
