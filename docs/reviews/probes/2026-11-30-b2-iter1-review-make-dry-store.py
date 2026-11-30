"""合成研究库（不含任何真实行情）：供 repro_run.py --dry 演练驱动。用法：
    python -B make_dry_store.py <目标目录>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.getcwd(), "src"))
from mt5quant.costs.spread import SpreadModel, SpreadStat  # noqa: E402
from mt5quant.research.iterate.ledger import canonical_json  # noqa: E402

root = sys.argv[1]
cutoff = pd.Timestamp("2015-01-01T00:00:00")
times = pd.date_range("2010-01-01", cutoff, freq="h", inclusive="left")
times = times[times.dayofweek < 5]
rng = np.random.default_rng(7)
close = 1200.0 * np.exp(np.cumsum(rng.normal(0.00001, 0.0018, len(times))))
open_ = np.concatenate(([close[0]], close[:-1]))
bars = pd.DataFrame({"time": times, "open": open_,
                     "high": np.maximum(open_, close) * 1.0008,
                     "low": np.minimum(open_, close) * 0.9998, "close": close})
d = os.path.join(root, "bars", "XAUUSD", "H1")
os.makedirs(d, exist_ok=True)
bars.to_parquet(os.path.join(d, "data.parquet"), index=False)
with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
    json.dump({"symbol": "XAUUSD", "timeframe": "H1", "rows": len(bars),
               "first_time": times[0].isoformat(), "last_closed_time": times[-1].isoformat(),
               "source_cutoff": cutoff.isoformat()}, f)
hours = {h: SpreadStat(median=4.2e-5, p90=5e-5, p99=6e-5, n=1000, n_days=200)
         for h in range(24) if h != 17}
payload = SpreadModel({"XAUUSD": hours}, {"XAUUSD": 4.2e-5}).to_dict()
os.makedirs(os.path.join(root, "costs"), exist_ok=True)
with open(os.path.join(root, "costs", "spread_model.json"), "w", encoding="utf-8") as f:
    json.dump({"version": 2, "mode": "relative", "model": payload,
               "model_sha256": hashlib.sha256(canonical_json(payload).encode()).hexdigest(),
               "watermarks": {}}, f)
print("synthetic store rows", len(bars))
