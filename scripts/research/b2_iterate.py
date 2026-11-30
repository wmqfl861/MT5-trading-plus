"""B2 迭代线：跑一轮（单进程；只读隔离研究库；只读开发段）。

用法（在仓库根目录执行；数据根、台账、汇总都走参数，脚本里没有本机路径）：

    python -B scripts/research/b2_iterate.py --data-root <隔离研究库 data_research> \
        --ledger docs/research/b2/trials-2026-11-30.jsonl \
        --out docs/research/b2/round1-2026-11-30.json

约束：
- 不传 --include-holdout：本脚本**没有**读留出段的开关（留出段只能经
  mt5quant.research.iterate.data.load_segments 显式开关 + 台账留痕读取）；
- 数据装载在代码层按 lockbox.json / meta.source_cutoff 截断并断言；
- 台账第一行是 observed_in_sample（"看过就算看过"），之后才是 trial 行；
  trial 行数上限 200，超出即拒绝；
- 不 import MetaTrader5、不连终端、不写正式台账、不改任何配置。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

WHO = "research subagent (b2-iteration)"


def git_version(repo_root: str) -> dict:
    """{branch, commit, dirty}：代码版本进台账的 observed_in_sample 记录。"""
    def run(*args):
        return subprocess.run(["git", "-C", repo_root, *args], capture_output=True,
                              text=True, check=False).stdout.strip()
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"),
            "commit": run("rev-parse", "HEAD"),
            "dirty": bool(run("status", "--porcelain"))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="B2 迭代线：跑一轮")
    ap.add_argument("--data-root", required=True, help="隔离研究库（data_research）")
    ap.add_argument("--ledger", required=True, help="JSONL 试次台账（工作树内）")
    ap.add_argument("--out", default=None, help="汇总 JSON（工作树内）")
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="H1")
    ap.add_argument("--train-years", type=int, default=3)
    ap.add_argument("--risk-frac", type=float, default=0.005)
    ap.add_argument("--max-leverage", type=float, default=1.0,
                    help="名义敞口上限（倍）；敏感性用 3")
    ap.add_argument("--max-trials", type=int, default=200)
    ap.add_argument("--variant", default="main",
                    help="行标签：main 或敏感性名（如 max_leverage_3）")
    args = ap.parse_args(argv)
    from mt5quant.research.iterate.runner import run_round

    run_round(
        data_root=args.data_root, ledger_path=args.ledger,
        sessions_path=os.path.join(REPO_ROOT, "config", "sessions.toml"),
        git=git_version(REPO_ROOT), who=WHO, symbol=args.symbol,
        timeframe=args.timeframe, train_years=args.train_years,
        risk_frac=args.risk_frac, max_leverage=args.max_leverage,
        max_trials=args.max_trials, out_path=args.out, variant=args.variant)
    return 0


if __name__ == "__main__":
    sys.exit(main())
