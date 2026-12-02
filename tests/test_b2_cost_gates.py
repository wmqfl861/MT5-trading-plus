"""T259-G2：构建器 B2 截止门的钉测（docs/research/b2-cost-wiring-t259-t260-2026-12-02.md §1）。

裁决：docs/reviews/2026-12-02-hline-check-codex-ruling.md「一、T256 的 G2」。
--b2 --bound-ms 必经截止检查：先核水位再读任何月分区 tick 行；恰等上界 / 越界片 /
缺水位在读行、建缓存前拒绝；污染根整根退回；两 flag 拆一即拒、通用调用不变。
全部合成 tick（临时目录，save_ticks 落月分区库），不读真实数据，不联网。
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
BOUND_MS = 1698105600000           # 2023-10-24T00:00:00Z（留出段首根）
PRICE = 2000.0

SYM = "XAUUSD"


def _load_script(name: str, tag: str):
    spec = importlib.util.spec_from_file_location(f"{name[:-3]}_{tag}",
                                                  REPO / "scripts" / name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _minute_ticks(first_ms: int, last_ms: int, *, step_ms: int = 60_000,
                  spread: float = 0.26) -> pd.DataFrame:
    """合成双边 tick：每 step_ms 一笔，bid/ask 恒定（构建只需覆盖与水位）。"""
    ms = np.arange(first_ms, last_ms + 1, step_ms, dtype="int64")
    return pd.DataFrame({
        "time_msc": ms,
        "bid": np.full(len(ms), PRICE - spread / 2),
        "ask": np.full(len(ms), PRICE + spread / 2),
        "last": np.zeros(len(ms)),
        "volume": np.zeros(len(ms)),
        "flags": np.zeros(len(ms), dtype="int64"),
    })


def _write_ticks(root: Path, first_ms: int, last_ms: int, symbol: str = SYM) -> None:
    from mt5data.ticks import save_ticks
    save_ticks(str(root), symbol, _minute_ticks(first_ms, last_ms),
               server="synthetic", login=0)


class TestG2BuilderCutoff:
    """scripts/build_cost_model.py 的 B2 必经截止检查：--b2 --bound-ms。"""

    def test_b2_build_passes_one_ms_under_bound(self, tmp_path, monkeypatch):
        """边界正例：last_msc = 上界 − 1 ms → 放行并写缓存；--b2 必须配
        --bound-ms（操作单的 B2 调用无法绕过截止参数）。"""
        bcm = _load_script("build_cost_model.py", "g2")
        from mt5data.ticks import save_ticks
        grid = _minute_ticks(BOUND_MS - 3 * 3600_000, BOUND_MS - 3_600_000)
        last = grid.iloc[[0]].copy()
        last["time_msc"] = [BOUND_MS - 1]          # 末笔恰差 1 ms
        save_ticks(str(tmp_path), SYM,
                   pd.concat([grid, last], ignore_index=True),
                   server="synthetic", login=0)
        out = tmp_path / "costs" / "spread_model.json"
        monkeypatch.setattr(sys, "argv", [
            "build_cost_model.py", "--data-root", str(tmp_path),
            "--symbols", SYM, "--b2", "--bound-ms", str(BOUND_MS),
            "--out", str(out)])
        rc = bcm.main()
        assert rc == 0
        assert out.exists()
        doc = json.loads(out.read_text(encoding="utf-8"))
        assert doc["watermarks"][SYM]["last_msc"] == BOUND_MS - 1

    def test_b2_build_rejects_last_tick_exactly_at_bound(self, tmp_path,
                                                         monkeypatch):
        """恰等上界（last_msc == bound）→ 在读行情行、建缓存前拒绝；
        已存在的缓存文件一个字节不动（覆盖被拒）。"""
        bcm = _load_script("build_cost_model.py", "g2")
        _write_ticks(tmp_path, BOUND_MS - 3600_000, BOUND_MS)
        out = tmp_path / "costs" / "spread_model.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text('{"sentinel": true}', encoding="utf-8")
        before = out.read_bytes()
        with pytest.raises(ValueError, match="上界"):
            bcm.build_cost_models(str(tmp_path), [SYM], b2_bound_ms=BOUND_MS,
                                  out_path=str(out))
        assert out.read_bytes() == before          # 未创建/覆盖缓存
        monkeypatch.setattr(sys, "argv", [
            "build_cost_model.py", "--data-root", str(tmp_path),
            "--symbols", SYM, "--b2", "--bound-ms", str(BOUND_MS),
            "--out", str(out)])
        assert bcm.main() == 1

    def test_b2_build_rejects_2026_partition_before_reading_rows(
            self, tmp_path, monkeypatch):
        """越界片（2023 主件 + 2026 片）→ 拒绝发生在读任何月分区 tick 行
        之前：把 load_ticks 换成哨兵（被调即炸），拒收信息是水位越界而非
        读行错误；缓存未被创建。"""
        bcm = _load_script("build_cost_model.py", "g2")
        from mt5data.ticks import save_ticks
        both = pd.concat([_minute_ticks(BOUND_MS - 2 * 3600_000,
                                        BOUND_MS - 60_000),
                          _minute_ticks(1767225600000, 1767571200000)],
                         ignore_index=True)
        save_ticks(str(tmp_path), SYM, both, server="synthetic", login=0)

        def _no_rows(*a, **k):
            raise AssertionError("B2 截止门必须先核水位——不得读任何 tick 行")

        monkeypatch.setattr(bcm, "load_ticks", _no_rows)
        out = tmp_path / "costs" / "spread_model.json"
        with pytest.raises(ValueError, match="不早于|越界|上界"):
            bcm.build_cost_models(str(tmp_path), [SYM], b2_bound_ms=BOUND_MS,
                                  out_path=str(out))
        assert not out.exists()

    def test_b2_build_rejects_missing_watermark(self, tmp_path, monkeypatch):
        """缺水位（无任何月分区）→ 拒绝（不静默放行，也不退回通用路径）。"""
        bcm = _load_script("build_cost_model.py", "g2")
        (tmp_path / "ticks" / SYM).mkdir(parents=True)   # 目录在、分区缺
        with pytest.raises(ValueError, match="水位"):
            bcm.build_cost_models(str(tmp_path), [SYM], b2_bound_ms=BOUND_MS)
        monkeypatch.setattr(sys, "argv", [
            "build_cost_model.py", "--data-root", str(tmp_path),
            "--symbols", SYM, "--b2", "--bound-ms", str(BOUND_MS)])
        assert bcm.main() == 1

    def test_b2_flag_and_bound_ms_are_inseparable(self, tmp_path, monkeypatch):
        """--b2 必填 --bound-ms、--bound-ms 不能脱离 --b2：操作单的 B2 调用
        无法省略截止；通用调用（无两 flag）行为不变。"""
        bcm = _load_script("build_cost_model.py", "g2")
        _write_ticks(tmp_path, BOUND_MS - 3600_000, BOUND_MS - 1)
        monkeypatch.setattr(sys, "argv", [
            "build_cost_model.py", "--data-root", str(tmp_path),
            "--symbols", SYM, "--b2"])
        assert bcm.main() == 1                    # 缺 --bound-ms
        monkeypatch.setattr(sys, "argv", [
            "build_cost_model.py", "--data-root", str(tmp_path),
            "--symbols", SYM, "--bound-ms", str(BOUND_MS)])
        assert bcm.main() == 1                    # 缺 --b2
        # 通用调用（无 --b2 / --bound-ms）不变：照常构建
        monkeypatch.setattr(sys, "argv", [
            "build_cost_model.py", "--data-root", str(tmp_path),
            "--symbols", SYM])
        assert bcm.main() == 0

    def test_b2_build_rejects_whole_root_without_trimming(self, tmp_path):
        """污染根整根退回：品种甲合格、品种乙越界 → 整次构建中止，
        不裁掉末段继续（乙的越界分区不能被悄悄丢掉）。"""
        bcm = _load_script("build_cost_model.py", "g2")
        _write_ticks(tmp_path, BOUND_MS - 3600_000, BOUND_MS - 1, "AAAUSD")
        _write_ticks(tmp_path, BOUND_MS - 3600_000, BOUND_MS + 60_000, "BBBUSD")
        out = tmp_path / "costs" / "spread_model.json"
        with pytest.raises(ValueError, match="BBBUSD"):
            bcm.build_cost_models(str(tmp_path), ["AAAUSD", "BBBUSD"],
                                  b2_bound_ms=BOUND_MS, out_path=str(out))
        assert not out.exists()


