"""机会串分类的双端共用预期表装载器（codex 2026-12-03 裁决 Q5 ①；D127 补充 S1）。

`tests/fixtures/opp_id_classify_vectors.json` 是生产端 `src/mt5quant/prob/opportunity_id.py`
与研究所参考实现 `scripts/research/t236/sparse.py` 的同名函数 `classify_opportunity_id`
共用的唯一预期表。这里只负责读表与解析占位符：各端测试用自己的规范 v1 向量解析
`${V1}` 等占位符，再把自己的 `classify_opportunity_id` 交给 `check_vectors` 逐条核对。
"""
from __future__ import annotations

import json
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "fixtures" / "opp_id_classify_vectors.json"


def resolve(value: str, canonical_id: str) -> str:
    """把向量里的占位符换成该端自己算出的规范值。"""
    hexpart = canonical_id.rsplit(":", 1)[-1]
    if len(hexpart) != 64:
        raise ValueError(f"规范 v1 机会 ID 的哈希段须为 64 位，收到 {canonical_id!r}")
    for token, text in (("${V1}", canonical_id),
                        ("${HEX_UPPER}", hexpart.upper()),
                        ("${HEX63}", hexpart[:-1]),
                        ("${HEX65}", hexpart + "0"),
                        ("${NONHEX64}", "g" * 64),
                        ("${HEX}", hexpart)):
        value = value.replace(token, text)
    if "${" in value:
        raise ValueError(f"向量里有未定义的占位符：{value!r}")
    return value


def load_vectors(canonical_id: str) -> list[tuple[str, str, str]]:
    """→ `[(id, 解析后的输入串, 预期)]`，预期 ∈ {"v1", "legacy", "reject"}。"""
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    seen: set[str] = set()
    out = []
    for row in table["vectors"]:
        if row["id"] in seen:
            raise ValueError(f"预期表里 id 重复：{row['id']}")
        seen.add(row["id"])
        if row["expect"] not in ("v1", "legacy", "reject"):
            raise ValueError(f"预期表的预期值非法：{row}")
        out.append((row["id"], resolve(row["input"], canonical_id), row["expect"]))
    return out


def outcome(classify, value) -> tuple[str, str]:
    """跑一端的 `classify_opportunity_id`，把结果或拒绝归一成 `("v1"|"legacy"|"reject", 附加信息)`。"""
    try:
        kind, kept = classify(value)
    except ValueError as e:
        return ("reject", type(e).__name__)
    return (kind, kept)


def check_vectors(classify, canonical_id: str, *, label: str) -> list[str]:
    """逐条核对一端的分类函数；返回不符项的说明（空表 = 全部相符）。"""
    bad = []
    for vid, value, expect in load_vectors(canonical_id):
        kind, kept = outcome(classify, value)
        if expect == "v1" and kind != "v1":
            bad.append(f"{vid}：预期 v1，{label} 得 {kind} {kept!r}")
        elif expect == "legacy" and (kind != "legacy" or kept != value):
            bad.append(f"{vid}：预期 legacy 原值保留，{label} 得 {kind} {kept!r}")
        elif expect == "reject" and kind != "reject":
            bad.append(f"{vid}：预期拒绝，{label} 得 {kind} {kept!r}")
    return bad
