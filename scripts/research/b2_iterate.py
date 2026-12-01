"""B2 迭代线的目标 H1 命令：首轮协议（裁决三 D/E/G；裁决五）——单进程，只读开发视图。

用法（在仓库根目录执行；数据根、台账、汇总都走参数，脚本里没有本机路径）：

    # 真实运行（开轮之后；正式台账由主会话操作，这里只经适配层占位）
    python -B scripts/research/b2_iterate.py --mode real --data-root <冻结的开发视图目录> \
        --frozen-view <冻结的开发视图目录>/freeze.json \
        --round-id R# --official-ledger <正式台账> --card-map <名额→卡号 json> --out <汇总 json>

    # 合成彩排（D67）：同一命令，数据根是带 synthetic.json 标记的合成沙盒库，台账是影子
    # JSONL 或沙盒里的临时正式库
    python -B scripts/research/b2_iterate.py --mode rehearsal --data-root <合成沙盒库> \
        --round-id <彩排轮次号> --shadow-ledger <影子台账 jsonl> --out <汇总 json> [--rehearse-all-slots]

约束（机器保证；评审 RR2、裁决五第 10 项）：
- 没有"读留出段"的开关：装载只走 data.load_dev_view；留出段只能由独立保管方持
  台账领取凭证读（data.load_holdout），本命令不提供那条路径；
- 真实入口（--mode real，缺省）拒绝影子台账、拒绝 --rehearse-all-slots、拒绝带合成标记的库，
  **强制带 --frozen-view**（冻结件必须位于 --data-root 内；运行前核实际要读的视图：
  parquet 字节 SHA、meta 缺口端点 SHA、各工件哈希——T241-b A-5），
  各项都在打开台账 / 读任何数据之前拒绝；彩排入口只接受带标记的合成库，指向正式台账须显式
  加 --allow-official-in-rehearsal（评审 TS2）；
- 预算从台账读（首轮 8），没有 --max-trials；研究上界钉在 data.EXPECTED_CUTOFF；
- 点差输入的 tick 水位不早于留出段首根即拒绝装载；
- 同一条命令重跑：已完成的名额重算核对（不占额度），崩溃的名额续跑，failed 终态拒绝；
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

WHO = "research subagent (b2-iterate)"
ACTOR = "b2-iterate"


def git_version(repo_root: str) -> dict:
    """{branch, commit, dirty}；dirty 只看已跟踪文件（评审 S2：未跟踪的输出文件不算脏）。"""
    def run(*args):
        return subprocess.run(["git", "-C", repo_root, *args], capture_output=True,
                              text=True, check=False).stdout.strip()
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"),
            "commit": run("rev-parse", "HEAD"),
            "dirty": bool(run("status", "--porcelain", "--untracked-files=no"))}


def precheck(args, data_root: str | None = None) -> None:
    """打开任何台账、读任何数据之前的入口检查（真实入口的三项拒绝与库标记在这里先挡住）。
    data_root 给出时连合成标记一起核对，使彩排入口对无标记的库在打开台账之前就拒绝。"""
    if bool(args.official_ledger) == bool(args.shadow_ledger):
        raise SystemExit("必须且只能给一个台账：--official-ledger <path> 或 --shadow-ledger <path>")
    if args.mode == "real":
        if args.shadow_ledger:
            raise SystemExit("真实入口只走正式台账（--official-ledger）——拒绝影子台账模式")
        if args.rehearse_all_slots:
            raise SystemExit("真实入口拒绝 --rehearse-all-slots（强制全槽只是彩排开关）")
        if not args.card_map:
            raise SystemExit("真实入口必须给 --card-map（名额→卡号/版本）")
    if args.probes < 100:
        raise SystemExit("G0 窗口探针数不得少于 100（裁决三 E）")
    if args.mode == "rehearsal" and args.official_ledger and not getattr(
            args, "allow_official_in_rehearsal", False):
        raise SystemExit("彩排模式指向正式台账须显式加 --allow-official-in-rehearsal（评审 TS2）——拒绝")
    if data_root is not None:
        from mt5quant.research.iterate.data import is_synthetic
        marked = is_synthetic(data_root)
        if args.mode == "real" and marked:
            raise SystemExit("真实入口拒绝带 synthetic.json 标记的合成库")
        if args.mode == "rehearsal" and not marked:
            raise SystemExit("彩排模式只接受带 synthetic.json 标记的合成库——拒绝")
    if args.mode == "real" and not getattr(args, "frozen_view", None):
        raise SystemExit("真实入口必须带 --frozen-view <冻结件>（T241-b A-5：冻结件必须位于 "
                         "--data-root 内，运行前核实际要读的视图）——拒绝")


def open_ledger(args):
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
    ap.add_argument("--mode", choices=("real", "rehearsal"), default="real",
                    help="real（缺省）= 正式台账 + 真实研究库；rehearsal = 合成沙盒库")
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
    ap.add_argument("--allow-official-in-rehearsal", action="store_true",
                    help="仅彩排：允许 --mode rehearsal 指向正式台账（沙盒里的临时正式库走适配层用；"
                         "防止把彩排误指到生产库——评审 TS2）")
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="H1")
    ap.add_argument("--frozen-view", default=None,
                    help="freeze.json 路径（T241）：读行情、占位之前核对视图/缺口清单/"
                         "逐折表指纹，不符即拒绝")
    args = ap.parse_args(argv)
    precheck(args, data_root=args.data_root)
    from mt5quant.research.iterate.runner import SESSIONS_PATH, run_round1

    card_map = None
    if args.card_map:
        with open(args.card_map, encoding="utf-8") as f:
            card_map = {k: tuple(v) for k, v in json.load(f).items()}
    ledger = open_ledger(args)
    try:
        run_round1(data_root=args.data_root, ledger=ledger, sessions_path=str(SESSIONS_PATH),
                   out_path=args.out, git=git_version(REPO_ROOT), symbol=args.symbol,
                   timeframe=args.timeframe, probes=args.probes,
                   rehearse_all=args.rehearse_all_slots, card_map=card_map, mode=args.mode,
                   allow_official_in_rehearsal=args.allow_official_in_rehearsal,
                   frozen_view=args.frozen_view)
    finally:
        if hasattr(ledger, "close"):
            ledger.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
