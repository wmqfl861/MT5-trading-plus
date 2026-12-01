"""T242：历史身份逐项对账（只读正式台账；裁决 2026-12-01 B 节第 3 行、评审员点 5）。

用法（在仓库根目录执行；台账走参数，输出走参数，脚本里没有本机路径）：

    python -B scripts/research/b2_identity_recon.py --ledger <正式台账> \
        [--families H002,H005] [--out-json docs/research/b2/identity-recon-<日期>.json] \
        [--out-md docs/research/b2-identity-reconciliation-<日期>.md]

边界：
- 台账以 ``mode=ro`` 打开（只读 URI，绝不迁移、绝不写入）；本命令不读行情、
  不算收益、不新算任何指标值（指标只列台账已有的名字）；
- 去重键复用 ``Ledger`` 的同一实现（``_row_dedup_key`` / ``research_key_sets``），
  与正式 N、B2 编排器、bt 共用同一语义；
- 披露里的 438/97/142 是运行行数，不直接代入 N——N 由本工具按去重键重算；
- 输出不写本机绝对路径（Markdown/JSON 只带台账文件名与 sha256）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

DEFAULT_FAMILIES = "H002,H005"     # 本轮组合候选的冻结双谱系（C910.toml 同一声明）


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="B2 历史身份逐项对账（mode=ro，只读）")
    ap.add_argument("--ledger", required=True, help="正式研究台账（只读打开）")
    ap.add_argument("--families", default=DEFAULT_FAMILIES,
                    help=f"组合候选声明的谱系（逗号分隔；缺省 {DEFAULT_FAMILIES}）")
    ap.add_argument("--out-json", default=None, help="输出 JSON（缺省 docs/research/b2/ 下按日期命名）")
    ap.add_argument("--out-md", default=None, help="输出 Markdown（缺省 docs/research/ 下按日期命名）")
    args = ap.parse_args(argv)

    from mt5quant.research.iterate.identity_recon import (
        collect, markdown_report, open_ledger_ro, sha256_file)

    fams = tuple(f.strip() for f in args.families.split(",") if f.strip())
    if not fams:
        raise SystemExit("✗ --families 为空——组合候选的谱系声明不能为空（裁决点 5）")

    today = datetime.now(timezone.utc).date().isoformat()
    out_json = args.out_json or os.path.join(
        REPO_ROOT, "docs", "research", "b2", f"identity-recon-{today}.json")
    out_md = args.out_md or os.path.join(
        REPO_ROOT, "docs", "research", f"b2-identity-reconciliation-{today}.md")

    ledger_name = os.path.basename(args.ledger)
    digest_before = sha256_file(args.ledger)   # 读前快照哈希（独立评审建议③）
    conn = open_ledger_ro(args.ledger)
    try:
        payload = collect(conn, families=fams)
    finally:
        conn.close()
    digest_after = sha256_file(args.ledger)
    if digest_after != digest_before:
        raise SystemExit("✗ 台账在读期间发生变化（读前/读后 sha256 不一致）"
                         "——证据与快照不符，拒绝出具对账")
    digest = digest_before                     # 报告哈希 = 实际所读的快照
    payload["meta"]["ledger_file"] = ledger_name
    payload["meta"]["ledger_sha256"] = digest
    # 既往披露的**已报告**数字（对照用，不参与任何计算；来源：
    # docs/ops/phase-f-log.md §24、b2-exposure-disclosure-2026-11-30.md §2）
    disclosure = {"research_rows": 438, "H002_rows": 97, "H005_rows": 142}

    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    with open(out_md, "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown_report(payload, ledger_name=ledger_name,
                                ledger_sha256=digest, disclosure=disclosure))

    c, u = payload["counts"], payload["lineage_union"]
    print(f"✓ 对账完成（mode=ro）：runs {c['rows_by_class']}；"
          f"成功研究身份 {c['success_identities']}（去重后）")
    print(f"  双谱系并集（{'、'.join(u['declared_families'])}）："
          f"跨轮 {u['cross_round_identities']} ∪ 谱系轮外 "
          f"{u['lineage_outside_identities']} → 本轮外起点 N = "
          f"{u['union_n_outside_round']}（两族交集 {u['family_intersection']}，"
          f"谱系∩轮次 {u['lineage_rounds_intersection']}）")
    print(f"  JSON：{os.path.relpath(out_json, REPO_ROOT)}")
    print(f"  Markdown：{os.path.relpath(out_md, REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
