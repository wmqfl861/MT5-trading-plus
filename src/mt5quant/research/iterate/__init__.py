"""B2 迭代线：市场状态预测 × 策略库 的迭代基础设施（研究侧；不是关卡）。

- data          开发视图 / 留出段领取 / 锁箱永不读（钉住研究上界；留出段持台账凭证才能读）
- ledger        影子 JSONL 台账（只用于合成彩排与测试；预算落盘；领取一次）
- official      正式台账适配层（真实历史上的运行经 reserve_trial；同库领取表）
- spread_input  点差输入的装载与水位核对（tick 水位须严格早于留出段首根）
- evaluator     A 层引擎 + 只算点差的成本装配（bar 即 Bid、Ask 腿全额 p90）
- features      状态特征（只用已收盘 bar；含 ER24 路由特征）
- regime        状态模型接口 + 首轮的 ER24 路由状态 + 探索期的规则式模型
- library       信号族（探索期；既往暴露）
- strategies    首轮预注册的策略类（唐奇安 20/4、均值回归 20/2σ、ER24 路由、无路由合并、历史均值基准）
- stats         绩效指标与多重检验诊断
- walkforward   冻结的 24/6/6 月窗 + 逐折运行（探索用的选择规则另列）
- round1        首轮协议（8 个名额、评估内容）
- runner        编排（先留痕、reserve → 评估 → 落结果）
- synthetic     合成研究库（D67 彩排与测试）

不改 engine_a / engine_b、costs/、config/、实盘代码、正式台账模块；不读主库 bar。
"""
from mt5quant.research.iterate import (
    data,
    evaluator,
    features,
    ledger,
    library,
    official,
    regime,
    round1,
    spread_input,
    stats,
    strategies,
    walkforward,
)

__all__ = ["data", "evaluator", "features", "ledger", "library", "official", "regime",
           "round1", "spread_input", "stats", "strategies", "walkforward"]
