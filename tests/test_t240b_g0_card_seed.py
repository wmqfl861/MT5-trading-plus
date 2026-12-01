"""T240-B：正式 `bt` 的两处 G0 调用传 `card_id = card.id`——落账种子对上
``crc32(card.id)``。

裁决（docs/reviews/2026-12-01-b2-a1-prereview-codex-ruling.md A 节
"T238、probes_effective、G0 种子"行）：正式 `bt gate` 的显式 G0
（scripts/bt.py）与 V3 的缺省补算（``_v3_gate_evaluate`` 里
``g0_result`` 为 None 时自己 ``run_g0``）此前都省略 ``card_id``——每张
正式卡都取 ``DEFAULT_G0_SEED = 0``，而不是各自卡的种子。接线后：

- (a) ``bt gate --gates G0`` 落账的 G0 记录 ``seed == crc32(card.id)``、
  ``probes_run == min(100, probes_available)``（父提交上 seed 恒 0 → 红）；
- (b) ``_v3_gate_evaluate`` 缺省补算的 G0 也以 ``crc32(card.id)`` 为种子
  （父提交上补算不传 card_id → 红）；
- 对照：同一张卡两次运行的 G0 记录逐字节一致（同卡同种子可复现），
  不同卡号的种子不同（不再共用 0）。

数据与台账全部合成（tests.test_validation_gates 的 ramp 数据根 / 临时
sqlite 台账），不读任何真实行情。
"""
import importlib.util
import json
import zlib
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from mt5quant.research.ledger import Ledger

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "bt.py"


def load_bt():
    spec = importlib.util.spec_from_file_location("bt_script_t240b",
                                                  SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DONCHIAN = ("mt5quant.strategies.library.b1_donchian_breakout"
            ":DonchianBreakout")


def _card_body(cid):
    """正式样式卡（策略绑定 + 网格），id 参数化（H801/H802）。"""
    return f"""\
id = "{cid}"
version = 1
strategy = "{DONCHIAN}"
symbols = ["XAUUSD"]
timeframe = "H1"
session = "全时段"
phenomenon = "趋势延续"
mechanism = "突破后动量"
should_fail_when = "区间市"
falsified_if = "样本内净利为负"
graveyard_checked = []

[rules]
entry = "N 日通道突破"
exit = "短通道反向"
stop = "ATR 止损（引擎）"

[params]
entry_days = [10]
exit_days = [2]

[expected]
trades_per_year = "20"
win_rate = "40%+"
payoff_ratio = "2+"
"""


def _gate_g0(mod, tmp_path, monkeypatch, cid, ledger_name):
    """对合成数据根上的一张正式样式卡跑 ``bt gate --gates G0``（显式
    --params，无轮次），返回台账 gates 表 G0 行的 details_json 原文。"""
    from tests.test_validation_gates import patch_card_git, ramp_data_root
    root, _, _ = ramp_data_root(tmp_path / f"root-{cid}-{ledger_name}",
                                n=1800)
    cards_dir = tmp_path / f"cards-{cid}-{ledger_name}"
    cards_dir.mkdir()
    (cards_dir / f"{cid}.toml").write_text(_card_body(cid), encoding="utf-8")
    patch_card_git(monkeypatch, mod)
    ledger_path = tmp_path / ledger_name
    with Ledger(ledger_path) as led:            # 预建空台账（无任何运行）
        pass
    rc = mod.main(["gate", "--card", cid, "--cards-dir", str(cards_dir),
                   "--data-root", str(root), "--ledger", str(ledger_path),
                   "--strategy", DONCHIAN, "--costs", "zero",
                   "--gates", "G0",
                   "--params", '{"entry_days": 10, "exit_days": 2}',
                   "--allow-no-round", "--allow-unbounded-data"])
    assert rc == 0, f"gate 应正常跑完（G0 干净）——卡 {cid}"
    with Ledger(ledger_path) as led:
        rows = led.conn.execute(
            "SELECT details_json FROM gates WHERE gate='G0'").fetchall()
    assert len(rows) == 1, "一次 gate 运行恰落一条 G0 关卡记录"
    return rows[0]["details_json"]


def test_gate_g0_records_card_seed_and_probe_coverage(tmp_path, monkeypatch):
    """(a) 显式 G0：落账 ``seed == crc32(card.id)``、
    ``probes_run == min(100, probes_available)``——每张正式卡用各自卡的
    种子，不再共用 DEFAULT_G0_SEED=0（父提交上 seed 恒 0 → 红）。
    可用位置数按策略声明的 lookback 现算（唐奇安声明 1704 → 1800 根合成
    数据只有 97 个可用位置，实跑数如实少报且恰为 min）。"""
    from mt5quant.strategies.library.b1_donchian_breakout import \
        DonchianBreakout
    mod = load_bt()
    det = json.loads(_gate_g0(mod, tmp_path, monkeypatch, "H801", "l-a.sqlite"))
    expect = zlib.crc32("H801".encode("utf-8"))
    assert det["seed"] == expect, det["seed"]
    assert det["probes"] == 100                 # 缺省探针数（--probes 缺省）
    lookback = int(DonchianBreakout().required_data.lookback_bars)
    assert det["probes_available"] == 1800 - (lookback - 1)
    assert det["probes_run"] == min(100, det["probes_available"])


def test_v3_gate_evaluate_default_g0_uses_card_seed(tmp_path, monkeypatch):
    """(b) V3 缺省补算：``_v3_gate_evaluate`` 在 ``g0_result=None`` 时自己
    补算的 G0 也以 ``crc32(card.id)`` 为种子（父提交上补算不传 card_id、
    取 0 → 红）。事件分支夹具与 T112 同构；补算经真实 run_g0 执行
    （包裹记录，不替换实现）。"""
    from mt5quant.validation import events as ev
    from tests.test_t112_research_inputs import (FixedCosts, OneTrade, event,
                                                 event_bars, side_rule)
    mod = load_bt()
    bars = pd.concat([event_bars(), event_bars().assign(
        time=pd.to_datetime(["2024-03-29 15:00", "2024-03-29 16:00"]),
        open=[100., 90.], close=[100., 90.])], ignore_index=True)
    events = [event(), event("2024-03-29 15:00", "mar")]
    costs_zero = FixedCosts()
    monkeypatch.setattr(mod, "_v3_n_composition", lambda *a: {"n": 1})
    monkeypatch.setattr(ev, "v3_event_diagnostics", lambda *a, **k: {})

    def fake_randomization(bars_, events_, *, side_fn, **kwargs):
        # T112 同构：随机化参照用确定性假体（本测只看 G0 补算的种子）
        frame = ev.event_returns(bars_, events_, side_fn=side_fn,
                                 costs=costs_zero, symbol="X",
                                 contract_size=1.)
        return dict(p_value=.5, n_events=len(frame),
                    observed_mean=float(frame.gross.mean()), null_mean=0.)

    monkeypatch.setattr(ev, "randomization_test", fake_randomization)
    observed = {}

    real_run_g0 = mod.vlook.run_g0

    def spy_run_g0(strategy, bars_, params, **kw):
        res = real_run_g0(strategy, bars_, params, **kw)
        observed["card_id"] = kw.get("card_id")
        observed["seed"] = res["seed"]
        observed["passed"] = bool(res["passed"])
        return res

    monkeypatch.setattr(mod.vlook, "run_g0", spy_run_g0)
    cfg, _ = mod.vgate.load_gates()
    st = OneTrade()
    spec = mod.vrob.BacktestSpec(strategy=st, symbol="X", timeframe="H1",
                                 contract_size=1., volume_lots=1.)
    fn = side_rule()
    with Ledger(tmp_path / "v3.sqlite") as led:
        result = mod._v3_gate_evaluate(
            led, SimpleNamespace(id="H900"), cfg=cfg,
            ctx={"mode": "event", "kind": "london_fix", "sims": 2,
                 "draws_min": 2, "side_rule": "mtd_sign",
                 "event_setup": (events,
                                 pd.bdate_range("2024-01-01",
                                                "2024-03-31"), fn)},
            cards_dir=tmp_path, strategy=st, spec=spec, bars=bars,
            costs=FixedCosts(), params={},
            base=SimpleNamespace(trades=pd.DataFrame()), summary={},
            contract_size=1., symbol="X", combos=[], g0_result=None,
            g3_result=None, data_sha="s", seed=0, known_gaps=[])
    assert observed["card_id"] == "H900", observed
    assert observed["seed"] == zlib.crc32("H900".encode("utf-8")), observed
    # 补算结果真进了判决链（OneTrade 逐位定参信号本就不是窗口不变的，
    # G0 的 passed 是什么不断言，只断言判决链与补算结果一致）
    assert result["checks"]["G0"]["passed"] == observed["passed"]
    assert result["veto"]["G0"] == observed["passed"]


def test_gate_g0_same_card_byte_identical_and_cards_differ(tmp_path,
                                                           monkeypatch):
    """对照：同一张卡两次运行的 G0 记录逐字节一致（同卡同种子 → 探针
    位置可复现）；不同卡号的种子不同（各自 crc32，不再共用 0）。"""
    mod = load_bt()
    a1 = _gate_g0(mod, tmp_path, monkeypatch, "H801", "l-r1.sqlite")
    a2 = _gate_g0(mod, tmp_path, monkeypatch, "H801", "l-r2.sqlite")
    b = _gate_g0(mod, tmp_path, monkeypatch, "H802", "l-b.sqlite")
    assert a1 == a2, "同卡两次运行的 G0 details 须逐字节一致"
    det_a, det_b = json.loads(a1), json.loads(b)
    assert det_b["seed"] != det_a["seed"]
    assert det_a["seed"] == zlib.crc32("H801".encode("utf-8"))
    assert det_b["seed"] == zlib.crc32("H802".encode("utf-8"))
