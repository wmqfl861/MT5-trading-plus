"""B2 物理开发视图工具（T241；裁决 A1 预审 B 节第 2 步、评审员点 3、C 节 T241 行；
T241-b = codex 2026-12-01 裁决 A-0/A-3/A-4/A-5/A-7）。

子命令按顺序执行，产物都落在同一个视图目录（仓库之外；正式的构建与冻结由
主会话做，这里不含任何本机路径）：

    # 1) 物理截断视图：只读源库 [2017-01-01, 2023-10-24) 的 bar（谓词下推，
    #    留出段/锁箱段一行都不落成 DataFrame），写 bars/XAUUSD/H1/{data.parquet, meta.json} + view.json
    python -B scripts/research/b2_dev_view.py build --source-root <隔离研究库> --out <视图目录>

    # 2) 交易日历：从视图数据推导显式 UTC 网格规则（周末/每日休市/节假日/提前收盘，
    #    冬夏时制分开），写 calendar/XAUUSD-H1.json；--calendar-signing <签认件 json>
    #    把签认条目并入 provenance.manual_confirmed（A-7；格式见报告 §9）
    python -B scripts/research/b2_dev_view.py grid --view-dir <视图目录> [--calendar-signing <json>]

    # 3) 双向核差：缺 bar / 多出 bar / 重复 bar / 正常休市，写 gaps/known_gaps.json
    #    （规范化缺口清单 + SHA）与 gaps/diff-export.json（独立复核可比），并回填视图 meta
    python -B scripts/research/b2_dev_view.py diff --view-dir <视图目录>

    # 4) 逐折覆盖表：24/6/6 折的训练/预热/测试范围、各段 bar 数、缺口与复位位置、
    #    实际有效折数与 OOS 年数、A-5 逐槽标记（各槽实际回看；只数 bar，不算收益、不跑策略），
    #    写 folds/coverage.json
    python -B scripts/research/b2_dev_view.py folds --view-dir <视图目录>

    # 5) 冻结：freeze.json（视图/清单/日历/逐折表指纹 + A-0 声明 + 来源身份 + reconciliation
    #    附件 + 工具 blob + UTC 时刻）。正式冻结要求日历已签认；未签认的草稿须显式
    #    --allow-unsigned-draft；--calendar-signing 须与 grid 注入的同一份
    python -B scripts/research/b2_dev_view.py freeze --view-dir <视图目录> \
        [--calendar-signing <json>] [--allow-unsigned-draft]

    # 6) A-4：把独立复核的对账附件（逐日签名表 + 分歧清单，脱敏后）写入
    #    gaps/reconciliation-attachment.json（freeze 存在即哈希并核验）
    python -B scripts/research/b2_dev_view.py attach-reconciliation \
        --view-dir <视图目录> --payload <对账附件载荷 json>

之后 b2_iterate.py 用 --data-root <视图目录> --frozen-view <视图目录>/freeze.json 运行
（--mode real 强制带 --frozen-view），任何指纹不符在读行情、占位之前拒绝。
"""
from __future__ import annotations

import argparse
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

TOOL_RELPATHS = (
    "scripts/research/b2_dev_view.py",
    "src/mt5quant/research/iterate/devview.py",
    "src/mt5quant/research/iterate/devview_calendar.py",
    "src/mt5quant/research/iterate/devview_diff.py",
    "src/mt5quant/research/iterate/devview_folds.py",
    "src/mt5quant/research/iterate/devview_freeze.py",
    "src/mt5quant/research/iterate/devview_signing.py",
)


def _view_times(view_dir: str, symbol: str, timeframe: str):
    import pyarrow.parquet as pq

    from mt5quant.research.iterate.devview import bars_path
    frame = pq.read_table(bars_path(view_dir, symbol, timeframe), columns=["time"]).to_pandas()
    if len(frame) == 0:
        raise SystemExit("视图里没有 bar——先跑 build")
    return frame["time"]


def cmd_build(args) -> None:
    from mt5quant.research.iterate.devview import build_view
    s = build_view(args.source_root, args.out, args.symbol, args.timeframe)
    print(f"build：{s['rows']} 根 [{s['first_time']} → {s['last_time']}]；"
          f"内容 sha256 {s['content_sha256'][:16]}…；来源身份键 "
          f"{sorted(s['source_identity'])}")


def cmd_grid(args) -> None:
    from mt5quant.research.iterate.devview import (
        VIEW_END,
        VIEW_START,
        artifact_path,
        meta_path,
        read_json,
        sha256_json,
        write_json,
    )
    from mt5quant.research.iterate.devview_calendar import derive_calendar, effective_h1_span
    times = _view_times(args.view_dir, args.symbol, args.timeframe)
    cal = derive_calendar(times)
    if args.calendar_signing:                      # A-7：签认件并入 provenance（进工件哈希）
        from mt5quant.research.iterate.devview_signing import (
            apply_reclassifications,
            apply_signing,
            load_signing,
            signing_digests,
            validate_reclassifications,
        )
        with open(args.calendar_signing, "rb") as f:
            raw = f.read()
        payload = load_signing(args.calendar_signing)
        apply_signing(cal, payload, signing_digests(payload, raw))
        recls = validate_reclassifications(payload.get("reclassifications"),
                                           payload["signings"],
                                           window_start=VIEW_START, window_end=VIEW_END)
        rec = apply_reclassifications(cal, recls, payload["signings"], list(times))
        manual = len(payload["signings"])
        recls_n = len(rec["applied"])
    else:
        manual = 0                                 # 未签认：manual_confirmed 保持为空
        recls_n = 0
    span = effective_h1_span(cal)                  # A-0 显式声明，回填视图 meta 与 view.json
    vj_path = artifact_path(args.view_dir, "view.json")
    vj = read_json(vj_path)
    vj.update(span)
    write_json(vj_path, vj)
    vm = read_json(meta_path(args.view_dir, args.symbol, args.timeframe))
    vm.update(span)
    write_json(meta_path(args.view_dir, args.symbol, args.timeframe), vm)
    rel = ["calendar", f"{args.symbol}-{args.timeframe}.json"]
    write_json(artifact_path(args.view_dir, *rel), cal)
    r = cal["rules"]
    print(f"grid：日线级段 {len(r['daily_grade']['segments'])}；每日休市段 "
          f"{len(r['daily_break_utc_hour_segments'])}（fallback "
          f"est {r['fallback']['daily_break_utc_hour.est']} / edt "
          f"{r['fallback']['daily_break_utc_hour.edt']}）；周五末根段 "
          f"{len(r['friday_last_bar_utc_segments'])}；周日微盘段 "
          f"{len(r['sunday_session_utc_segments'])}；节假日 {len(r['holidays'])} 天、"
          f"提前收盘 {len(r['early_closes'])} 天；公告关闭段 "
          f"{len(r.get('announced_closures', []))}；effective_h1_start={span['effective_h1_start']}、"
          f"transition_start={span['transition_start']}；签认条目 {manual}、改列 {recls_n} 条；"
          f"日历 sha256 {sha256_json(cal)[:16]}…")


def cmd_diff(args) -> None:
    import pandas as pd

    from mt5data.quality import write_known_gaps
    from mt5quant.research.iterate.data import HOLDOUT_START
    from mt5quant.research.iterate.devview import (
        artifact_path,
        meta_path,
        read_json,
        sha256_json,
        utc_now_iso,
        write_json,
    )
    from mt5quant.research.iterate.devview_calendar import expand_grid
    from mt5quant.research.iterate.devview_diff import diff_grid, fold_slices_from_times
    from mt5quant.research.iterate.walkforward import ENGINE_WARMUP_BARS

    times = _view_times(args.view_dir, args.symbol, args.timeframe)
    cal = read_json(artifact_path(args.view_dir, "calendar",
                                  f"{args.symbol}-{args.timeframe}.json"))
    payload = diff_grid(expand_grid(cal), times, cal, view_end=pd.Timestamp(HOLDOUT_START),
                        fold_slices=fold_slices_from_times(times, warmup_bars=ENGINE_WARMUP_BARS))
    payload.update({"symbol": args.symbol, "timeframe": args.timeframe.upper(),
                    "derived_at_utc": utc_now_iso()})
    gaps_payload = {k: payload[k] for k in ("schema", "symbol", "timeframe", "domain",
                                            "counts", "gap_counts_by_cause", "gaps",
                                            "known_gaps", "normal_closure_counts_by_cause")}
    # 注意：进哈希的工件保持确定性（不含生成时刻）——同一天数据重跑得到同一 sha；
    write_json(artifact_path(args.view_dir, "gaps", "known_gaps.json"), gaps_payload)
    write_json(artifact_path(args.view_dir, "gaps", "diff-export.json"), payload)
    entries = payload["known_gaps"]
    # meta 的 known_gaps 必须与新清单**精确相等**（write_known_gaps 只增改不删——
    # 改列后缩减的缺口（如公告关闭/节假日改列）必须从 meta 移除，先清键再重写）
    vm = read_json(meta_path(args.view_dir, args.symbol, args.timeframe))
    if "known_gaps" in vm:
        del vm["known_gaps"]
        write_json(meta_path(args.view_dir, args.symbol, args.timeframe), vm)
    if entries:      # write_known_gaps 拒绝空清单：空清单时 meta 保持无键
        write_known_gaps(args.view_dir, args.symbol, args.timeframe, entries)
    else:            # 显式核对该键确为空（不是忘了写）
        assert read_json(meta_path(args.view_dir, args.symbol, args.timeframe)).get(
            "known_gaps", []) == [], "meta 里已有 known_gaps，与新清单为空矛盾"
    c = payload["counts"]
    print(f"diff：网格 {c['grid_expected_bars']} / 实际 {c['data_actual_bars']}；缺 bar "
          f"{c['missing_bars']}（{c['missing_runs']} 段）、多出 {c['extra_bars']}、重复 "
          f"{c['duplicate_bars']}、正常休市 {c['normal_closure_bars']} 根；登记缺口 "
          f"{len(payload['gaps'])} 段（按因 {payload['gap_counts_by_cause']}）；清单 sha256 "
          f"{sha256_json(gaps_payload)[:16]}…")


def cmd_folds(args) -> None:
    from mt5quant.research.iterate import round1 as proto
    from mt5quant.research.iterate.devview import artifact_path, read_json, write_json
    from mt5quant.research.iterate.devview_folds import fold_coverage
    from mt5quant.research.iterate.walkforward import run_lookback
    times = _view_times(args.view_dir, args.symbol, args.timeframe)
    gaps = read_json(artifact_path(args.view_dir, "gaps", "known_gaps.json"))["gaps"]
    slots = [{"slot_id": s.slot_id, "lookback_bars": run_lookback(s.make())}
             for s in proto.SLOTS if s.strategy_cls is not None]      # A-5：各槽实际回看
    payload = fold_coverage(times, gaps, slots=slots)
    payload["symbol"] = args.symbol
    payload["timeframe"] = args.timeframe.upper()
    payload["slots_skipped"] = [s.slot_id for s in proto.SLOTS if s.strategy_cls is None]
    write_json(artifact_path(args.view_dir, "folds", "coverage.json"), payload)
    s = payload["summary"]
    print(f"folds：有效折 {s['n_folds_effective']}；样本外 {s['oos_years_calendar']:.2f} 年"
          f"（日历口径）/ {s['oos_years_bars']:.2f} 年（bar 口径）；含缺口折 "
          f"{s['folds_with_gaps']}；残段 {s['residual_tail']}；逐槽标记 "
          f"{len(payload.get('slot_marks', {}))} 槽")


def cmd_freeze(args) -> None:
    from mt5quant.research.iterate.devview import artifact_path, read_json, write_json
    from mt5quant.research.iterate.devview_freeze import make_freeze
    if args.calendar_signing:                      # 签认件须与 grid 注入的同一份（A-7）
        from mt5quant.research.iterate.devview_signing import load_signing, signing_digests
        payload = load_signing(args.calendar_signing)
        with open(args.calendar_signing, "rb") as f:
            digest = signing_digests(payload, f.read())
        cal = read_json(artifact_path(args.view_dir, "calendar",
                                      f"{args.symbol}-{args.timeframe}.json"))
        if cal.get("provenance", {}).get("calendar_signing", {}).get(
                "payload_sha256") != digest["payload_sha256"]:
            raise SystemExit("签认件与日历工件里的凭据摘要不符（grid 未用这份签认件或未重跑 grid）"
                             "——拒绝")
    payload = make_freeze(args.view_dir, args.symbol, args.timeframe, repo_root=REPO_ROOT,
                          tool_relpaths=TOOL_RELPATHS,
                          allow_unsigned_draft=args.allow_unsigned_draft)
    write_json(artifact_path(args.view_dir, "freeze.json"), payload)
    print(f"freeze：视图 {payload['view']['content_sha256'][:16]}…；缺口清单 "
          f"{payload['gaps']['sha256'][:16]}…（{payload['gaps']['count']} 段）；日历 "
          f"{payload['calendar']['sha256'][:16]}…；逐折表 {payload['folds']['sha256'][:16]}…；"
          f"签认条目 {payload['calendar']['manual_confirmed_count']}"
          f"（{'未签认草稿' if payload['calendar']['unsigned_draft'] else '正式'}）；"
          f"reconciliation {'有' if payload.get('reconciliation') else '无'}；"
          f"冻结时刻 {payload['freeze_utc']}")


def cmd_attach_reconciliation(args) -> None:
    """A-4：把独立复核的逐日签名表与两网格分歧清单（脱敏后）作为冻结附件写入视图目录
    （gaps/reconciliation-attachment.json；freeze 存在即哈希并核验）。"""
    from mt5quant.research.iterate.devview import artifact_path, read_json, sha256_json, write_json
    payload = read_json(args.payload)
    if not isinstance(payload, dict) or payload.get("schema") != 1 \
            or not isinstance(payload.get("review"), dict) \
            or not isinstance(payload.get("day_table"), (dict, list)) \
            or not isinstance(payload.get("divergences"), (dict, list)):
        raise SystemExit("对账附件载荷须含 schema=1、review、day_table、divergences——拒绝")
    # 不加时间戳：附件进哈希，保持确定性（同载荷重跑同 sha；复核日期在 review 字段里）
    write_json(artifact_path(args.view_dir, "gaps", "reconciliation-attachment.json"), payload)
    print(f"attach-reconciliation：day_table {len(payload['day_table'])} 日、分歧 "
          f"{len(payload['divergences'])} 条；附件 sha256 {sha256_json(payload)[:16]}…")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="B2 物理开发视图（T241）：build/grid/diff/folds/freeze")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--symbol", default="XAUUSD")
        p.add_argument("--timeframe", default="H1")

    b = sub.add_parser("build", help="物理截断视图（只取 [2017-01-01, 2023-10-24)）")
    b.add_argument("--source-root", required=True, help="隔离研究库根（只读）")
    b.add_argument("--out", required=True, help="视图输出目录（必须是新目录）")
    common(b)
    b.set_defaults(fn=cmd_build)
    for name, help_ in (("grid", "交易日历（显式规则 + 推导）"),
                        ("diff", "双向核差（缺/多/重复/正常休市）"),
                        ("folds", "逐折覆盖表（只数 bar；含 A-5 逐槽标记）"),
                        ("freeze", "冻结指纹 + 工具 blob")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--view-dir", required=True, help="视图目录（build 的 --out）")
        common(p)
        p.set_defaults(fn={"grid": cmd_grid, "diff": cmd_diff, "folds": cmd_folds,
                           "freeze": cmd_freeze}[name])
    sub.choices["grid"].add_argument(
        "--calendar-signing", default=None,
        help="A-7 签认件 JSON（格式见 docs/research/t241-dev-view-2026-12-01.md §11）；"
             "给出则并入 provenance.manual_confirmed 并随日历工件哈希")
    fz = sub.choices["freeze"]
    fz.add_argument("--calendar-signing", default=None,
                    help="签认件 JSON：须与 grid 注入的同一份（校验日历工件里的凭据摘要）")
    fz.add_argument("--allow-unsigned-draft", action="store_true",
                    help="未签认的草稿冻结显式放行（正式冻结必须已签认——A-7）")
    ra = sub.add_parser("attach-reconciliation",
                        help="A-4：独立复核对账附件（逐日签名表 + 分歧清单）写入视图目录")
    ra.add_argument("--view-dir", required=True, help="视图目录")
    ra.add_argument("--payload", required=True, help="对账附件载荷 JSON（脱敏后）")
    common(ra)
    ra.set_defaults(fn=cmd_attach_reconciliation)
    args = ap.parse_args(argv)
    args.fn(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
