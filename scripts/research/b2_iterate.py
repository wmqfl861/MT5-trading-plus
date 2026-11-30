"""B2 迭代线的目标 H1 命令：首轮协议（裁决三 D/E/G）——单进程，只读开发视图。

用法（在仓库根目录执行；数据根、台账、汇总都走参数，脚本里没有本机路径）：

    # 真实运行（开轮之后；正式台账由主会话操作，这里只经适配层占位）
    python -B scripts/research/b2_iterate.py --data-root <隔离研究库 data_research> \
        --round-id R# --official-ledger <正式台账> --card-map <名额→卡号 json> --out <汇总 json>

    # 合成彩排（D67）：同一命令，数据根是合成沙盒库，台账是影子 JSONL 或沙盒里的临时正式库
    python -B scripts/research/b2_iterate.py --data-root <合成沙盒库> \
        --round-id <彩排轮次号> --shadow-ledger <影子台账 jsonl> --out <汇总 json> [--rehearse-all-slots]

约束（机器保证）：
- 没有"读留出段"的开关：装载只走 data.load_dev_view；留出段只能由独立保管方持
  台账领取凭证读（data.load_holdout），本命令不提供那条路径；
- 预算从台账读（首轮 8），没有 --max-trials；研究上界钉在 data.EXPECTED_CUTOFF；
- 点差输入的 tick 水位不早于留出段首根即拒绝装载；
- 不 import MetaTrader5、不连终端、不改 config/、不写 G5。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

WHO = "research subagent (b2-iteration)"
ACTOR = "b2-iterate"


def git_version(repo_root: str) -> dict:
    """{branch, commit, dirty}；dirty 只看已跟踪文件（评审 S2：未跟踪的输出文件不算脏）。"""
    def run(*args):
        return subprocess.run(["git", "-C", repo_root, *args], capture_output=True,
                              text=True, check=False).stdout.strip()
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"),
            "commit": run("rev-parse", "HEAD"),
            "dirty": bool(run("status", "--porcelain", "--untracked-files=no"))}


def open_ledger(args):
    if bool(args.official_ledger) == bool(args.shadow_ledger):
        raise SystemExit("必须且只能给一个台账：--official-ledger <path> 或 --shadow-ledger <path>")
    if args.official_ledger:
        from mt5quant.research.iterate.official import OfficialTrialLedger
        return OfficialTrialLedger(args.official_ledger, round_id=args.round_id, actor=ACTOR,
                                   create=False)
    from mt5quant.research.iterate.ledger import ShadowTrialLedger
    return ShadowTrialLedger(args.shadow_ledger, round_id=args.round_id,
                             max_trials=None if os.path.exists(args.shadow_ledger) else 8,
                             actor=ACTOR)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="B2 迭代线：首轮协议（只读开发视图）")
    ap.add_argument("--data-root", required=True, help="隔离研究库（或彩排的合成沙盒库）")
    ap.add_argument("--round-id", required=True, help="已开启的轮次号（正式）或影子台账的轮次号")
    ap.add_argument("--official-ledger", default=None, help="正式台账路径（经适配层 reserve_trial）")
    ap.add_argument("--shadow-ledger", default=None, help="影子 JSONL 台账（只用于彩排/测试）")
    ap.add_argument("--card-map", default=None,
                    help="正式台账必填：{名额 slot_id: [卡号, 版本]} 的 JSON 文件")
    ap.add_argument("--out", default=None, help="汇总 JSON")
    ap.add_argument("--probes", type=int, default=100, help="G0 窗口探针数（裁决：至少 100）")
    ap.add_argument("--rehearse-all-slots", action="store_true",
                    help="仅彩排：不论首规格是否达标都评估改进规格，以走完全部名额的路径")
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="H1")
    args = ap.parse_args(argv)
    from mt5quant.research.iterate.runner import SESSIONS_PATH, run_round1

    card_map = None
    if args.card_map:
        with open(args.card_map, encoding="utf-8") as f:
            card_map = {k: tuple(v) for k, v in json.load(f).items()}
    if args.probes < 100:
        raise SystemExit("G0 窗口探针数不得少于 100（裁决三 E）")
    ledger = open_ledger(args)
    try:
        run_round1(data_root=args.data_root, ledger=ledger, sessions_path=str(SESSIONS_PATH),
                   out_path=args.out, git=git_version(REPO_ROOT), symbol=args.symbol,
                   timeframe=args.timeframe, probes=args.probes,
                   rehearse_all=args.rehearse_all_slots, card_map=card_map)
    finally:
        if hasattr(ledger, "close"):
            ledger.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
