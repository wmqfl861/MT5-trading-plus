# B2 迭代线第三轮评审（对 fc854eb）的探针存档：rehearse.py
# 原名：rr_rehearse3.py；来源：彩排 8 阶段重跑驱动
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""第三轮——在评审临时目录的沙盒里重跑 D67 彩排的 8 个阶段（不调用 main()，不往仓库里写报告）。
子进程经 PYTHONPATH 上的 sitecustomize 钩子记录每一次 sqlite 连接 / parquet 读取的路径。
用法（在被评审的工作树根目录）：python -B rr_rehearse3.py <评审临时目录>   （环境变量 PYTHONPATH 须含 <评审临时目录>/hook）"""
import json
import os
import sys
import time
from pathlib import Path

REPO = os.getcwd()
tmp = sys.argv[1]
sys.path.insert(0, os.path.join(REPO, "scripts", "research"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rrutil import Sandbox  # noqa: E402
import b2_rehearse as R  # noqa: E402

from mt5quant.research.iterate import round1 as proto  # noqa: E402

sbx = Sandbox(tmp, "rehearse")
sb = Path(sbx.path)
print("B2 第三轮评审 — D67 彩排 8 阶段在沙盒重跑（不写报告进库）")
print(f"   沙盒：系统临时目录下前缀 rehearse_ 的子目录；协议 {proto.PROTOCOL_VERSION}；预算 {proto.TRIAL_BUDGET}")
stages = (("fixture", lambda log: (log.update(R.stage_fixture(sb, 100)) or {"rc": 0})),
          ("continue_shadow", lambda log: R.stage_continue_shadow(sb, 100, log)),
          ("continue_official", lambda log: R.stage_continue_official(sb, 100, log)),
          ("sealed_official", lambda log: R.stage_sealed_official(sb, 100, log)),
          ("resume_replay", lambda log: R.stage_resume_replay(sb, 100, log)),
          ("real_entry_refusals", lambda log: R.stage_real_entry_refusals(sb, 100, log)),
          ("holdout_gate", lambda log: R.stage_holdout_gate(sb, log)),
          ("ledger_verify", lambda log: R.stage_verify(sb, log)))
passed = True
out = {}
stage_res = {}
try:
    for name, fn in stages:
        log = {}
        t0 = time.perf_counter()
        try:
            res = fn(log)
        except Exception as e:  # noqa: BLE001
            res = {"rc": 1, "seconds": round(time.perf_counter() - t0, 3)}
            log["error"] = f"{type(e).__name__}: {e}"
        res.setdefault("seconds", round(time.perf_counter() - t0, 3))
        res["name"], res["log"] = name, log
        out[name] = res
        stage_res[name] = res
        passed = passed and res["rc"] == 0
        checks = log.get("checks")
        n_ok = (sum(1 for v in checks.values() if v) if isinstance(checks, dict) else None)
        print(f"[{name}] rc={res['rc']} {res['seconds']:.1f}s" + (f"；检查 {n_ok}/{len(checks)} 项为真" if checks else "")
              + (f"；error {log['error'][:120]}" if log.get("error") else ""))
        if res["rc"] != 0:
            print("   ", json.dumps({k: v for k, v in log.items() if k != "argv"}, ensure_ascii=False)[:600])
            break
    for tag, key in (("shadow", "summary_shadow"), ("sealed", "summary_sealed")):
        p = sb / f"summary-{tag}.json"
        if p.exists():
            out[key] = json.loads(p.read_text(encoding="utf-8"))
    cont, seal = out.get("summary_shadow") or {}, out.get("summary_sealed") or {}
    print(f"继续路径：used {cont.get('ledger', {}).get('used')}/8，封存 {cont.get('decision', {}).get('sealed_routing_spec')}，"
          f"改进规格已评估 {cont.get('decision', {}).get('improvement_evaluated')}，G0 {[k for k, v in cont.get('slots', {}).items() if not v['g0']['passed']]} 不过")
    print(f"封存路径：used {seal.get('ledger', {}).get('used')}/8，封存 {seal.get('decision', {}).get('sealed_routing_spec')}，"
          f"改进规格已评估 {seal.get('decision', {}).get('improvement_evaluated')}，G0 {[k for k, v in seal.get('slots', {}).items() if not v['g0']['passed']]} 不过")
    print(f"折数：{(cont.get('windows') or {}).get('n_folds')}；末窗 {((cont.get('windows') or {}).get('list') or [{}])[-1].get('test_start', '')[:10]} → "
          f"{((cont.get('windows') or {}).get('list') or [{}])[-1].get('test_end', '')[:10]}")
    for key in ("resume_replay", "real_entry_refusals", "holdout_gate", "ledger_verify", "continue_official", "sealed_official", "continue_shadow"):
        ck = (out.get(key) or {}).get("log", {}).get("checks")
        if isinstance(ck, dict):
            bad = [k for k, v in ck.items() if not v]
            print(f"   {key} 的检查 {len(ck)} 项，不为真的：{bad if bad else '无'}")
    fp = (out.get("continue_shadow") or {}).get("log", {}).get("footprint")
    print(f"影子台账足迹 {fp}；领取数 {(out.get('continue_shadow') or {}).get('log', {}).get('holdout_claims')}")
finally:
    sbx.remove()
print(f"\nSUMMARY: {'pass' if passed and len(stage_res) == len(stages) else 'fail'}（{len(stage_res)}/{len(stages)} 阶段 rc 0：{passed}）")
