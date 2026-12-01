"""B2 领取表的库外锚工具 CLI（T243-a；裁决 docs/reviews/2026-12-01-t243-claims-anchor
-codex-ruling.md 第 5 节的接口约定）。生产 0–5 步的命令形态与断言见该裁决与
docs/research/t243-claims-anchor-<日期>.md。

模式（互斥）：
  --create-empty --backup <pre>            备份镜像 → <pre>.pre.json → mode=rw 事务内建空表
  --check-empty [--pre <pre>.pre.json]     独立 mode=ro 复核空表（11 列、两键、目录 SQL、
                                           空摘要；给 --pre 再核三链/PRAGMA/实例凭据）
  --init --ledger-anchor <la> --anchor <ba> --custodian-dir <dir>
                                           领取初锚（仅一次；在 <la> 追加 ``>`` 审计注记）
  --verify --anchor <ba> [--expected-tip <hash>] [--custodian-dir <dir>]
                                           核历史/核现状/核三链/实例凭据；退出码
                                           0=通过，1=损坏/不符，4=未决（保管域有待办）
  --anchor-claim / --anchor-release / --anchor-finish --anchor <ba> --custodian-dir <dir>
                                           状态锚动作：登记待办 → 生产适配层动作 →
                                           封存快照 → 落锚 → 持久确认；中断后重跑同一
                                           命令即对账+补证

标签纪律：``--host-label`` 受控标签（不是主机名）；``--path-label``/``--ledger-anchor
-label``/``--anchor-label`` 受控相对路径标签（缺省取相对仓库根的 posix 路径；不在仓库
根下必须显式给，绝不让本机绝对路径进锚文件或 git）。

行数说明（D71）：本 CLI 约 250 行——七个互斥模式各一段、参数装配与退出码映射；
拆开会让"命令形态"与裁决第 5 节的对照散在多处。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from mt5quant.research.iterate import claims_anchor as ca          # noqa: E402
from mt5quant.research.iterate import claims_actions as cact       # noqa: E402
from mt5quant.research.iterate import claims_custody as cc         # noqa: E402
from mt5quant.research.iterate import claims_setup as csetup       # noqa: E402
from mt5quant.research.iterate import claims_verify as cv          # noqa: E402

E_OK, E_FAIL, E_PENDING = 0, 1, 4


def _label(path, explicit, what) -> str:
    if explicit:
        return ca.normalize_path_label(explicit)
    return ca.default_path_label(path, REPO_ROOT)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="b2_claims_anchor",
        description="B2 领取表的库外锚：建空表 / 独立复核 / 初锚 / 核验 / 状态锚"
                    "（T243-a；不打开行情，不懒建表，生产台账不经本工具之外的路上建表）")
    ap.add_argument("--ledger", required=True, help="生产/沙盒 SQLite 台账（已存在）")
    ap.add_argument("--host-label", help="受控主机标签（不是主机名；建表/初锚/核验/锚定需要）")
    ap.add_argument("--path-label", help="台账的受控相对路径标签（缺省取相对仓库根的 posix 路径）")
    ap.add_argument("--backup", metavar="PRE", help="--create-empty 的备份目标（尚不存在）")
    ap.add_argument("--pre", metavar="PREJSON", help="--check-empty 的建表前快照 JSON")
    ap.add_argument("--ledger-anchor", metavar="LA", help="--init 引用的 docs/ops 台账锚文件")
    ap.add_argument("--ledger-anchor-label", help="<la> 的受控路径标签（不在仓库根下必填）")
    ap.add_argument("--anchor", metavar="BA", help="领取锚文件（JSONL；--init/--verify/状态锚需要）")
    ap.add_argument("--anchor-label", help="<ba> 的受控路径标签（不在仓库根下必填）")
    ap.add_argument("--custodian-dir", metavar="DIR", help="独立保管域目录（建议生产库与工作树之外）")
    ap.add_argument("--create-empty", action="store_true", help="备份并建空表（只许新增领取表与自动索引）")
    ap.add_argument("--check-empty", action="store_true", help="独立只读复核空表")
    ap.add_argument("--init", action="store_true", help="写领取初锚（仅首次；二次初始化拒绝）")
    ap.add_argument("--verify", action="store_true", help="核历史/现状/三链/实例凭据（+待办）")
    ap.add_argument("--expected-tip", metavar="HASH", help="--verify 要求最新锚头等于该值（截短检测）")
    ap.add_argument("--anchor-claim", action="store_true", help="领取状态锚（先登记待办再动作）")
    ap.add_argument("--anchor-release", action="store_true", help="发放状态锚（一次性核销书面放行）")
    ap.add_argument("--anchor-finish", action="store_true", help="结算状态锚（released → revealed|failed）")
    ap.add_argument("--data-root", help="研究库根（--anchor-claim 计算固定身份与内容绑定）")
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="H1")
    ap.add_argument("--round-id", help="已开启的正式轮次（状态锚动作经生产适配层需要）")
    ap.add_argument("--purpose", default="")
    ap.add_argument("--claim-custodian", help="领取行的保管方（--anchor-claim）")
    ap.add_argument("--frozen-ref", help="冻结卡/规格引用（--anchor-claim）")
    ap.add_argument("--claim-id", help="凭证号（--anchor-release/--anchor-finish）")
    ap.add_argument("--release-ref", help="书面放行编号（--anchor-release；一次性核销）")
    ap.add_argument("--op-id", help="待办操作号（--custody-cancel）")
    ap.add_argument("--reason", help="撤销原因（--custody-cancel；非空）")
    ap.add_argument("--final-status", choices=("revealed", "failed"), help="终态（--anchor-finish）")
    ap.add_argument("--custody-cancel", action="store_true",
                    help="对账后撤销未执行的待办（--op-id --reason；已提交的差异不可撤销）")
    ap.add_argument("--allow-stale", action="store_true",
                    help="--init 豁免\"台账锚最近一组≠当前三表\"的新鲜度断言"
                         "（留痕：警告行 + 创世锚 evidence.allow_stale 参与哈希，须收录送签件）")
    args = ap.parse_args(argv)

    modes = [args.create_empty, args.check_empty, args.init, args.verify,
             args.anchor_claim, args.anchor_release, args.anchor_finish, args.custody_cancel]
    if sum(bool(m) for m in modes) != 1:
        print("✗ 恰好选一个模式：--create-empty / --check-empty / --init / --verify /"
              " --anchor-claim / --anchor-release / --anchor-finish")
        return E_FAIL
    try:
        if args.create_empty:
            return _create_empty(args)
        if args.check_empty:
            return _check_empty(args)
        return _anchor_modes(args)
    except ca.ClaimsAnchorError as e:
        print(f"✗ {e}")
        return E_FAIL
    except (FileNotFoundError, cc.CustodyError) as e:
        print(f"✗ {type(e).__name__}: {e}")
        return E_FAIL


def _labels(args):
    host = ca.normalize_host_label(args.host_label) if args.host_label else None
    path = _label(args.ledger, args.path_label, "--path-label")
    return host, path


def _create_empty(args) -> int:
    if not args.backup:
        print("✗ --create-empty 须同时给 --backup <pre>（尚不存在的受控备份目标）")
        return E_FAIL
    host, path = _labels(args)
    if not host:
        print("✗ --create-empty 须给 --host-label（受控主机标签）")
        return E_FAIL
    out = csetup.create_empty(args.ledger, args.backup, host_label=host, path_label=path)
    head = out["backup"]
    print(f"✓ 备份镜像 {head['label']}：sha256={head['sha256']} bytes={head['bytes']}"
          f"（{head['method']}，{head['utc']}）")
    print(f"  建表前快照：{out['pre_json']}"
          f"（runs={out['chains']['runs']['rows']} gates={out['chains']['gates']['rows']}"
          f" lockbox_uses={out['chains']['lockbox_uses']['rows']}，"
          f"user_version={out['pragmas']['user_version']}"
          f" application_id={out['pragmas']['application_id']}）")
    print(("✓ 空表续办完成（对上同一操作与原备份）" if out["resumed"]
           else "✓ b2_holdout_claims 空表已在事务内建成（原 _CLAIMS_DDL；11 列 + 两个自动索引）"))
    return E_OK


def _check_empty(args) -> int:
    host, path = _labels(args)
    if not host:
        print("✗ --check-empty 须给 --host-label（实例凭据比对）")
        return E_FAIL
    out = csetup.check_empty(args.ledger, args.pre, host_label=host, path_label=path)
    print(f"✓ 空表复核通过：表存在、COUNT=0、11 列与两键正确、目录 SQL 与同版本 :memory:"
          f" 参考一致、空摘要 {ca.EMPTY_ROWS_SHA256[:12]}…")
    print(f"  三链 runs={out['chains']['runs']['rows']} gates={out['chains']['gates']['rows']}"
          f" lockbox_uses={out['chains']['lockbox_uses']['rows']}；"
          f"user_version={out['pragmas']['user_version']}"
          f" application_id={out['pragmas']['application_id']}")
    if out["pre_note"]:
        print(f"  与建表前快照相符；{out['pre_note']}")
    return E_OK


def _anchor_modes(args) -> int:
    if not args.anchor:
        print("✗ --init / --verify / 状态锚动作须给 --anchor <ba>")
        return E_FAIL
    if not args.host_label:
        print("✗ 须给 --host-label（受控主机标签；实例凭据进锚）")
        return E_FAIL
    host, path = _labels(args)
    if args.verify:
        res = cv.verify(args.ledger, args.anchor, host_label=host, path_label=path,
                        expected_tip=args.expected_tip, custodian_dir=args.custodian_dir)
        for q in res.problems:
            print(f"  ✗ {q}")
        for p in res.pending:
            print(f"  ! 未决 {p}")
        for n in res.notes:
            print(f"  · {n}")
        if res.problems:
            print(f"✗ 领取锚核验失败（{len(res.problems)} 处损坏/不符，{len(res.pending)} 未决）")
            return E_FAIL
        if res.pending:
            print(f"! 领取锚核验：历史与现状的损坏项为零，但有 {len(res.pending)} 项未决"
                  "（对账与补证后重验）")
            return E_PENDING
        print(f"✓ 领取锚核验通过：{res.seq + 1} 条锚自链相接，当前领取表逐字段等于最新"
              f"状态锚（头 {str(res.tip)[:16]}…），三链前缀重放相符，实例凭据相符")
        return E_OK
    if not args.custodian_dir:
        print("✗ --init / 状态锚动作须给 --custodian-dir（独立保管域：待办日志 + 封存快照）")
        return E_FAIL
    if args.init:
        if not args.ledger_anchor:
            print("✗ --init 须给 --ledger-anchor <la>（互引的台账锚文件）")
            return E_FAIL
        out = csetup.init_genesis(args.ledger, args.ledger_anchor, args.anchor,
                              custodian_dir=args.custodian_dir, host_label=host,
                              path_label=path, allow_stale=args.allow_stale,
                              la_label=_label(args.ledger_anchor, args.ledger_anchor_label,
                                              "--ledger-anchor-label"),
                              ba_label=_label(args.anchor, args.anchor_label, "--anchor-label"))
        if out.get("note"):
            print(f"  {out['note']}")
        if not out.get("resumed") and not out.get("note"):
            print(f"✓ 领取初锚已写：seq=0、前驱全零、空行集与空摘要；引用台账锚组尾哈希"
                  f" {out['ledger_anchor_tip'][:16]}…")
            print(f"  初锚头 {out['anchor_hash']}（已在 <la> 追加 > 审计注记；原解析器忽略该行）")
            print("  下一步：--verify --expected-tip <初锚头> 送审自验")
        elif out.get("resumed"):
            print(f"✓ 初锚注记已补写（对账收编，未产生第二个创世锚）：头 {out['anchor_hash'][:16]}…")
        return E_OK
    ctx = cact.AnchorContext(args.ledger, args.anchor, args.custodian_dir,
                             host_label=host, path_label=path)
    if args.custody_cancel:
        if not (args.op_id and args.reason):
            print("✗ --custody-cancel 须给 --op-id --reason（非空原因，进审计日志）")
            return E_FAIL
        out = cact.cancel_pending(ctx, op_id=args.op_id, reason=args.reason)
        print(f"✓ 待办 {out['cancelled']}（{out['action']}）已对账撤销（原因入保管域日志）")
        return E_OK
    if args.anchor_claim:
        if not (args.data_root and args.round_id and args.claim_custodian and args.frozen_ref):
            print("✗ --anchor-claim 须给 --data-root --round-id --claim-custodian --frozen-ref")
            return E_FAIL
        out = cact.anchor_claim(ctx, data_root=args.data_root, symbol=args.symbol,
                              timeframe=args.timeframe, round_id=args.round_id,
                              purpose=args.purpose, custodian=args.claim_custodian,
                              frozen_ref=args.frozen_ref)
    elif args.anchor_release:
        if not (args.claim_id and args.release_ref and args.round_id):
            print("✗ --anchor-release 须给 --claim-id --release-ref --round-id（一次性核销）")
            return E_FAIL
        out = cact.anchor_release(ctx, claim_id=args.claim_id, release_ref=args.release_ref,
                                round_id=args.round_id)
    else:
        if not (args.claim_id and args.final_status and args.round_id):
            print("✗ --anchor-finish 须给 --claim-id --final-status --round-id")
            return E_FAIL
        out = cact.anchor_finish(ctx, claim_id=args.claim_id, final_status=args.final_status,
                               round_id=args.round_id)
    tag = "（中断续办：对账+补证）" if out.get("resumed") else ""
    print(f"✓ {out['action']} 状态锚已落{tag}：seq{out['anchor_seq']} 头 "
          f"{str(out['anchor_hash'])[:16]}…（claim_id={out['claim_id']}，"
          f"status={out['status']}；保管域已确认新头）")
    return E_OK


if __name__ == "__main__":
    sys.exit(main())
