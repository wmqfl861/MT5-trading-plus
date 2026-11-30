"""B2 迭代线：由试次台账（JSONL）复现报告里的表（只读台账，不碰行情、不算新数字）。

用法（仓库根目录）：

    python -B scripts/research/b2_report_tables.py \
        --ledger docs/research/b2/trials-2026-11-30.jsonl \
        --summary docs/research/b2/round1-2026-11-30.json \
        [--summary docs/research/b2/round1-lev3-2026-11-30.json ...]

输出 Markdown 到 stdout：数据与窗口、状态画像、单一策略、状态策略、逐年收益、
多重检验、成本影响、按汇总文件顺序的变体对照。

**这些数字只是既往探索的记录，不是证据**（研究线裁决三、四）：探索轮用的点差模型的
tick 水位在锁箱期之后，成本口径是"中间价两边各半"，都与裁决不符；全部数字是样本内的
既往暴露（披露见 docs/research/b2-exposure-disclosure-2026-11-30.md）。本脚本只读台账与
汇总 JSON，不碰行情，不算任何新数字。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict

BASELINE = "single:ma_cross(fast=5,slow=15)"
BUYHOLD = "single:buy_hold()[full]"


def read_ledger(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def pct(x, nd=1):
    return "—" if x is None else f"{x * 100:+.{nd}f}%"


def num(x, nd=2):
    return "—" if x is None else f"{x:+.{nd}f}"


def metric_row(tid: str, m: dict, sens: dict | None = None) -> str:
    wr = "—" if m.get("win_rate") is None else f"{m['win_rate'] * 100:.0f}%"
    cells = [f"`{tid}`", pct(m["total_return"]), num(m["sharpe"]), pct(m["max_drawdown"]),
             f"{m['mean_exposure'] * 100:.0f}%", f"{m['turnover_annual']:.1f}",
             pct(m["spread_cost_annual"]), pct(m["gross_return_before_cost"]),
             str(m["trades"]), wr,
             "—" if m.get("avg_bars_held") is None else f"{m['avg_bars_held']:.0f}"]
    if sens is not None:
        for name in ("median_spread", "slippage_0.1x_p90", "spread_x1.5"):
            p = sens.get(name) or {}
            cells.append(f"{pct(p.get('total_return'))} / {num(p.get('sharpe'))}")
    return "| " + " | ".join(cells) + " |"


HEAD = ["试次", "净值", "夏普", "最大回撤", "平均敞口", "换手/年", "点差/年", "费前收益",
        "笔数", "胜率", "均持 bar"]
SENS_HEAD = ["中位点差", "加滑点", "点差 ×1.5"]


def table(trials: dict[str, dict], ids: list[str], title: str, with_sens: bool) -> None:
    print(f"\n**{title}**\n")
    head = HEAD + (SENS_HEAD if with_sens else [])
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for tid in ids:
        t = trials.get(tid)
        if t is None:
            continue
        print(metric_row(tid, t["metrics"], t.get("sensitivity") if with_sens else None))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--summary", action="append", default=[])
    args = ap.parse_args(argv)
    rows = read_ledger(args.ledger)
    trials_all = [r for r in rows if r["kind"] == "trial"]
    variants = list(OrderedDict.fromkeys(r.get("variant", "main") for r in trials_all))
    main_trials = {r["trial_id"]: r for r in trials_all if r.get("variant", "main") == variants[0]}
    first = next(iter(main_trials.values()))
    dq = first["data_qualification"]
    print("**数据与窗口**\n")
    print("- 开发段（隔离研究库）首根→末根："
          f"{first['dev_data_sha256'][:14]}…；H1 资格起点 {first['dev_start_effective'][:10]}，"
          f"使用 {first['dev_rows']} 根；剔除年份 {dq['excluded_years']}")
    print("- 逐年 bar 数：" + "，".join(f"{k}={v}" for k, v in dq["bars_per_year"].items()))
    print("- 成本口径：" + json.dumps(first["cost"], ensure_ascii=False))
    print("- 滚动窗：")
    for w in first["windows"]:
        print(f"  - 测试 {w['year']}：训练 {w['train'][0][:10]} → {w['train'][1][:10]}"
              f"（{w['train_bars']} 根），测试 {w['test'][0][:10]} → {w['test'][1][:10]}"
              f"（{w['test_bars']} 根）")
    print(f"- 滚动测试跨度（开发段内；样本内）：{first['oos_span'][0][:10]} → {first['oos_span'][1][:10]}")
    print(f"- 试次行数（按 variant）："
          + "，".join(f"{v}={sum(1 for r in trials_all if r.get('variant', 'main') == v)}"
                      for v in variants))

    for path in args.summary:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
        if s.get("variant", "main") != variants[0]:
            continue
        print("\n**状态画像（开发段 2017 起；前瞻统计为描述性，样本内）**\n")
        print("| 模型 | 状态数 | 切换次数 | 每 bar 切换率 | 未出标签占比 |")
        print("|---|---|---|---|---|")
        for name, info in s["regimes"].items():
            d = info["diagnostics"]
            print(f"| {name} | {len(info['model']['states'])} | {d['switches']} | "
                  f"{(d['switch_rate'] or 0) * 100:.2f}% | "
                  f"{d['unlabeled_share'] * 100:.1f}% |")
        print()
        print("| 模型 | 状态 | 占比 | 平均持续 bar | 前瞻 24 bar 均值 | 前瞻 24 bar 标准差 | 自转移率 |")
        print("|---|---|---|---|---|---|---|")
        for name, info in s["regimes"].items():
            d = info["diagnostics"]
            for st in info["model"]["states"]:
                fw = d["forward"][st]
                ar = d["avg_run_bars"][st]
                print(f"| {name} | {st} | {d['occupancy'][st] * 100:.1f}% | "
                      f"{'—' if ar is None else f'{ar:.1f}'} | {fw['mean'] * 1e4:+.1f} bp | "
                      f"{fw['std'] * 1e4:.0f} bp | {d['transitions'][st][st] * 100:.1f}% |")

    singles = [k for k in main_trials if k.startswith("single:")]
    policies = [k for k in main_trials if k.startswith("policy:")]
    table(main_trials, [BASELINE, BUYHOLD] + [k for k in singles if k not in (BASELINE, BUYHOLD)],
          "单一策略一直跑（开发段内的滚动测试跨度；探索口径：中间价各半、p90；右侧三列为敏感性）", True)
    table(main_trials, policies, "状态 → 策略（同一滚动测试跨度、同一探索口径）", True)

    print("\n**逐年收益（同一滚动测试跨度；2023 年到 10-23；样本内）**\n")
    keys = [BASELINE, BUYHOLD] + singles[:0] + [
        k for k in singles if k not in (BASELINE, BUYHOLD)] + policies
    years = list(next(iter(main_trials.values()))["metrics"]["yearly"])
    print("| 试次 | " + " | ".join(years) + " | 逐年好于基线 |")
    print("|---|" + "---|" * (len(years) + 1))
    base_y = main_trials[BASELINE]["metrics"]["yearly"]
    for k in keys:
        y = main_trials[k]["metrics"]["yearly"]
        better = sum(1 for yy in years if y[yy] > base_y[yy])
        print(f"| `{k}` | " + " | ".join(pct(y[yy]) for yy in years) + f" | {better}/{len(years)} |")

    for path in args.summary:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
        mt = s["multiple_testing"]
        print(f"\n**多重检验（variant = {s.get('variant', 'main')}；N = {mt['n_trials']}，"
              f"N_eff = {mt['n_eff']:.1f}，滚动测试 {mt['n_oos_bars']} 根）——诊断，不是判决**\n")
        print("| 试次 | 每 bar 夏普 | PSR(0) | DSR(N, V₀) | DSR(N, V_emp) | DSR(N_eff, V_emp) |")
        print("|---|---|---|---|---|---|")
        order = sorted(mt["per_trial"].items(), key=lambda kv: -(kv[1]["psr0"] or 0))
        for k, v in order[:12]:
            print(f"| `{k}` | {v['sharpe_per_bar']:.5f} | {v['psr0']:.3f} | "
                  f"{v['dsr_v0']:.3f} | {v['dsr_emp']:.3f} | {v['dsr_emp_neff']:.3f} |")
        rest = [k for k, _ in order[12:]]
        if rest:
            print(f"\n（其余 {len(rest)} 个试次的 PSR(0) 均低于上表最后一行；最大值 "
                  f"{max((v['psr0'] or 0) for _, v in order[12:]):.3f}）")

    print("\n**成本影响（按族；开发段内的滚动测试跨度；探索口径）**\n")
    print("| 族 | 配置数 | 费前收益均值 | 点差合计均值 | 点差/费前 | 换手/年均值 | 净值均值 | ×1.5 点差后净值均值 |")
    print("|---|---|---|---|---|---|---|---|")
    fams: dict[str, list] = {}
    for k in singles:
        fams.setdefault(main_trials[k]["config"].get("family", "?"), []).append(k)
    for fam, ks in sorted(fams.items()):
        ms = [main_trials[k]["metrics"] for k in ks]
        sens = [main_trials[k]["sensitivity"]["spread_x1.5"]["total_return"] for k in ks]
        gross = sum(m["gross_return_before_cost"] for m in ms) / len(ms)
        cost = sum(m["spread_cost_total"] for m in ms) / len(ms)
        print(f"| {fam} | {len(ks)} | {pct(gross)} | {pct(cost)} | "
              f"{'—' if gross <= 0 else f'{cost / gross * 100:.0f}%'} | "
              f"{sum(m['turnover_annual'] for m in ms) / len(ms):.1f} | "
              f"{pct(sum(m['total_return'] for m in ms) / len(ms))} | "
              f"{pct(sum(sens) / len(sens))} |")

    if len(variants) > 1:
        by_variant: dict[str, dict[str, dict]] = {v: {} for v in variants}
        for r in trials_all:
            by_variant[r.get("variant", "main")][r["trial_id"]] = r
        print("\n**变体对照（同一试次在不同成本/仓位口径下）**\n")
        head = ["试次"] + [f"{v}：净值 / 夏普 / 回撤 / 触顶占比" for v in variants]
        print("| " + " | ".join(head) + " |")
        print("|---|" + "---|" * (len(head) - 1))
        for k in main_trials:
            cells = []
            for v in variants:
                t = by_variant[v].get(k)
                if t is None:
                    cells.append("—")
                    continue
                m = t["metrics"]
                cap = m.get("capped_share")
                cells.append(f"{pct(m['total_return'])} / {num(m['sharpe'])} / "
                             f"{pct(m['max_drawdown'])} / "
                             f"{'—' if cap is None else f'{cap * 100:.0f}%'}")
            print(f"| `{k}` | " + " | ".join(cells) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
