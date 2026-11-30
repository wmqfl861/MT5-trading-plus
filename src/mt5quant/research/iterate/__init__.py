"""B2 迭代线：市场状态预测 × 策略库 的迭代基础设施（研究侧探索，不是关卡）。

- data      隔离研究库装载与开发段 / 留出段 / 锁箱三段硬切（代码层拒绝越界）；
- ledger    JSONL 试次台账（不是正式台账；哈希链；trial 预算；留出访问留痕）；
- features  状态特征（只用已收盘 bar）；
- regime    规则式状态预测器（留 ML 接口）；
- library   策略库（6 族 25 组 + 买入持有参照）；
- evaluator 评估器（下一根开盘成交、买卖各半点差、bar 内止损止盈；成本只有点差）；
- stats     绩效指标与多重检验扣减（诊断）；
- walkforward 年度滚动评估与选择规则；
- runner    一轮的编排。

本包不改 engine_a / engine_b、costs、config/、实盘代码；不读主库 bar；不写正式台账。
"""
from mt5quant.research.iterate import (data, evaluator, features, ledger, library,
                                       regime, runner, stats, walkforward)

__all__ = ["data", "evaluator", "features", "ledger", "library", "regime",
           "runner", "stats", "walkforward"]
