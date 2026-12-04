# 2026-12-04 · D127 N-4：`_require_binary64` 对 `int` 子类的无损往返检查（`d127-n4-int-subclass` @ `6861235`，提交链 `c6d5526` → `16d6105` → `6861235`）· GLM-5.4／max 独立评审（D62，固定 SHA）——**签出；无阻断项**

- **评审人**：D62 独立评审（ZCode 执行子代理）。**未参与该实现**——实现者是主会话（D45）。本评审人只读被审提交，全部测试、探针、变异在 `%TEMP%\<自建目录>` 的独立克隆（`git clone --no-hardlinks`）里进行；克隆内的写入只有变异施加与复原、检出红测提交本身、本记录及其提交。
- **评审模型与思考等级**：GLM-5.4／max。依据是本会话运行环境的自述与项目规则 D129；评审人在会话内无法独立核验后端实际模型，由主会话以实际请求或用量记录核验本任务时段。
- **脱敏会话标识**：`n4rev-192044…`（运行环境未向本会话提供代理标识；取自建临时目录名的随机后缀，供主会话对照派发记录）。
- **UTC 时段（系统时钟）**：2026-12-04T19:20:39Z 起（读任务书、核对分支顶与提交链）至本记录入库。最后一次非入库卫生的 pytest 读数取于 20:03:44Z（用例收集），十文件整文件读数取于 19:24:41Z 与 19:53:13–19:58:03Z，入库卫生内容扫描取于 19:59:09Z，本记录的入库卫生测试读数见第十一节；评审止于交件报告，交件的 UTC 时刻记在该报告里。
- **基线与被审提交**：基线 main `9e3432923b1797344016c5b57154392eae8db631`（克隆后 `git merge-base main d127-n4-int-subclass` 即此）；被审 `c6d5526`（红测，只改 `tests/test_prob_d61_whitelist.py`，+99／−6）→ `16d6105`（修复，只改 `src/mt5quant/prob/model_v2.py`，+16／−8）→ `6861235`（说明，只改 `docs/research/d127-b2-bound-2026-12-03.md`，+14）。线性三提交，`c6d5526` 的父提交即 `9e34329`。克隆检出后 `git rev-parse HEAD` = `6861235c13d19dfca5b0011855be13eb759b3460`。提交时刻 17:30:19Z、17:34:03Z、17:34:04Z。
- **改动面（`9e34329..6861235`）**：3 个文件，+129／−14。`src/` 只动 `model_v2.py`；区间差异不含 T217 钉死文件与 `config/gates.toml`；`git diff --check` 无空白错误；三个文件入库 blob 内无 CR。
- **被审文件指纹**：`model_v2.py` 基线 blob `f74435f7`、修后 blob `82f18320`（克隆按 `core.autocrlf=true` 检出后 SHA-256 基线 `584139f5…`、修后 `77068e92…`）；测试文件 blob `48a2b361`（红测提交与顶相同，基线 `3653285`；检出态 SHA-256 `20424c2f…`）；说明文档 blob `2d987383`。八支变异施加后都以 `git checkout -- <单文件>` 复原，并核 SHA-256 回到 `77068e92…`。
- **依据**：codex 2026-12-04 第六批裁决 `docs/reviews/2026-12-04-d129-batch6-codex-ruling.md` Q2 的「N-4　生产端 `int` 子类」一行；第五批裁决 `docs/reviews/2026-12-04-d129-batch5-codex-ruling.md` Q3 的第 2、5 项；出处评审 `docs/reviews/2026-12-04-t236c-contract-shape-review-glm54.md` N-4 与 B-1 修复独审 `docs/reviews/2026-12-04-d127-b1-overflow-review-glm54.md` 的非阻断 2、5；实现说明 `docs/research/d127-b2-bound-2026-12-03.md` §10；评审任务书（`%TEMP%` 下文件）。
- **分支 CI**：任务书载「分支 CI #773 成功」。本评审不联网，未核验，未据它下任何结论。

## 一、结论

**一句话结论。** 签出。修复恰好落在第六批裁决 Q2 的 N-4：只改 `_require_binary64`——先拒 `bool`，整数及其子类按 `int.__int__(value)` 取到的内建本值走同一套有限、无损往返检查，有损与溢出的子类本值不再被舍入接受；直接父红复现（整文件 5 败 101 过），修后白名单文件 106 过、十份引用与守卫文件 1223 过 3 跳。评审人自设探针 272 条在父版与修后版上逐条对比：内建输入 74 条（整数 43、浮点 15、`bool` 2、非数 11、`float` 子类 3）的接受判定、返回位串与消息全文逐字相同；子类输入 101 条里 37 条由「接受并舍入」或「借 `__float__` 改道成 7.0」变为按本值拒（其中 2 条因子类重写的 `__repr__` 抛错而逸出 `RuntimeError`）或返回本值的位串，其余 64 条不变；文件装载 22 条与并入回归 4 条两版逐字相同。任务书点名的四支变异里 M1、M3、M4 被杀，**M2 存活**（已提交测试只用了不重写任何方法的子类），评审人自加的 M5、M6 也存活，三支都由评审人自设的重写子类探针杀。并入的永久回归在去掉 G 上界分支后失败、在去掉 L 上界分支后仍过。无阻断项。

非阻断 7 项（第十节）。其中两项需要订正：**N-1** 是修复引入的一处边缘回退——`float` 子类重写 `__float__` 并抛 `OverflowError`／`ValueError` 时，父版收为 `ModelSchemaError`，修后这两个异常从 `float(value)` 逸出，与提交说明和 §10 的「`float` 路径不变」不符；**N-2** 是 M2、M6 存活所示的测试强度缺口——文档串声称「子类不得借自身的转换或比较改道」，但没有任何已提交用例钉住它。

| 维度 | 结论 |
| --- | --- |
| **Spec** | 相符：裁决 N-4 的八句与并入的第五批 Q3 第 2、5 项逐条落证（第二、四、五节）。另核「`float` 路径是否不变」：内建 `float` 不变；`__float__` 抛 `OverflowError`／`ValueError` 的 `float` 子类由受控拒变为异常逸出（N-1）。 |
| **Quality** | 通过：父红复现；修后全绿；M1、M3、M4 与并入回归的 MG 被杀；M2、M5、M6 存活（均由自设探针杀，N-2）。 |
| **阻断项** | **无。** |

## 二、Spec（对照裁决原文逐句）

裁决第 1 句「另立 D45 小提交，由主会话写」：独立分支，三个提交的作者与提交者都是 `zcode-main`，红测提交说明标「D45」，提交者与任务书所载实现者一致。

| # | 裁决原文 | 读数 | 相符 |
| --- | --- | --- | --- |
| 1 | 在 `model_v2._require_binary64` 先拒 `bool` | 修后第 223 行先 `isinstance(value, bool)`。`True`／`False` 在校验器、`PlanBook` 端点、内存模型 `lower_gross` 三处都抛「须为有限 binary64 数（拒 bool／字符串／null／容器），收到 True」，父版相同。去掉先拒 `bool` 的 M3 两败（第六节）。 | 相符 |
| 2 | 对整数及其子类按内建整数本值执行同一有限、无损往返检查 | `number = int.__int__(value)` → `float(number)`（`OverflowError`／`ValueError` 转受控拒）→ `math.isfinite` → `Fraction(result) != number`。`int.__int__` 对子类实例返回精确 `int`（探针 `type(int.__int__(P(5))).__name__ == "int"`）。子类重写 `__int__`／`__float__`／`__eq__`／`__ne__`／`__index__`／六个富比较／`numerator`-`denominator` 的 101 条用例全部按本值判定，重写的 `__int__` 被调用 0 次（第七节）。对内建整数，这条分支的读数与父版逐字相同。 | 相符 |
| 3 | 用普通 Python 子类的 `2**53+1`、`2**53+3` 和负值取直接父红 | `_MyInt` 不重写任何方法。四个参数例与生产入口一例在父版 `Failed: DID NOT RAISE ModelSchemaError`（第三节）。 | 相符 |
| 4 | 修后须抛点名字段的 `ModelSchemaError` | 消息 `f"{name} 的整数须能无损转为 binary64，收到 {value!r}"`，`name` 由调用方给出：`支持契约 'win' 下端`、`estimator.per_cell[0].d61.lower_gross`、`estimator.per_cell[0].d61.frozen['center']`、`全局支持下端 a（support.bounds 下端的最小值）`（第七节）。 | 相符 |
| 5 | 可精确的 `2**53+2`、`2**54` 及其子类应收，核返回 `float` 位串，另验 `bool` 与溢出 | 第四节第 3、4 行。 | 相符 |
| 6 | 至少从生产 `PlanBook`／`check_support` 的端点和一个实际使用该校验器的内存模型字段到达 | `test_int_subclass_reaches_the_validator_from_production_entries` 覆盖两端点入口与 `lower_gross`；评审探针另核 `frozen` 四键与 `a` 两条到达路径（第四节第 5 行）。 | 相符 |
| 7 | 普通 JSON 不能表达子类，文件装载用合法三形态和既有整数规则作兼容回归 | 代码层面相符：评审探针 22 条文件装载两版逐字相同（第四节第 6 行）。已提交的兼容回归用例实际是直存两例加仅四键一例、端点全为浮点写法，与其 docstring 的「整数端点」「三种形态」不符（N-3）。 | 相符，附非阻断 |
| 8 | 改动限于无损校验器及其测试，不把 `b_max` 等原经 `_require_finite` 的字段改口径 | `16d6105` 的唯一 hunk 在 `def _require_binary64`。`_require_finite` 两版同：`_require_finite(P(2**53+1))` 两版都返回 `9007199254740992.0`；内存模型 `win` 上端为有损子类或内建有损整数两版都接受；文件里上端写 `2**53+1` 两版都装载（舍入口径照旧）。 | 相符 |
| 9 | 并入：第五批 Q3 第 2 项（仅 G 越界的文件例）与第 5 项（`_self_consistent` 的下端） | 第五节。 | 相符 |

**任务书加核的「`float` 路径是否不变」**：内建 `float` 15 条（含 `-0.0`、次正规、`DBL_MAX`、`inf`、`nan`）两版逐字相同；不重写 `__float__` 的 `float` 子类、重写后返回 `float` 或 `inf` 的子类、抛 `RuntimeError` 或返回非 `float` 的子类，两版相同；**重写 `__float__` 并抛 `OverflowError`／`ValueError` 的 `float` 子类**：父版抛 `ModelSchemaError`（「…的整数无法转为有限 binary64（溢出），收到 1.0」），修后逸出 `OverflowError`／`ValueError`，`PlanBook` 端点同。原因是父版的 `try` 包住全部数值输入的 `float(value)`，修后只包整数分支。记为 N-1。

## 三、直接父红与修后读数

- **搭法**：`git checkout --detach c6d5526`。其父即 `9e34329`；`model_v2.py` blob `f74435f7` 与 main 相同；相对 main 只多测试文件的改动。跑完切回分支，核两个受控文件 SHA-256 回到原值。
- **用例数（仅收集）**：基线版测试文件 91 例，被审版 106 例——新增 6 个函数 15 例（有损 4、可精确 7、`bool`／溢出／非数 1、生产入口 1、文件兼容 1、仅 G 越界文件例 1）。任务书转述的「其余 14 过」与本读数不符：新增 15 例里父版 5 败 10 过，既有 91 例全过；§10 原文只列了 5 败与「在父版即过」的四类，没有给过例数。
- **父红读数**：整文件 **5 败 101 过**（pytest 5.55 秒，19:24:02–19:24:09Z，等锁 0）。5 败：
  - `test_int_subclass_lossy_values_are_rejected_naming_the_field[9007199254740993]`、`[…9007199254740995]`、`[-9007199254740993]`、`[-9007199254740995]`——第 627 行 `with pytest.raises(ModelSchemaError, match="无损")`，`Failed: DID NOT RAISE ModelSchemaError`（循环先测子类再测内建，内建的照拒，败在子类）。
  - `test_int_subclass_reaches_the_validator_from_production_entries`——第 654 行 `pr.PlanBook(support=contract)`，`DID NOT RAISE`。
- **修后读数**：顶 `6861235` 上整文件 **106 过**（pytest 5.04 秒，19:24:34–19:24:41Z，等锁 0）。

## 四、验收点逐项

| # | 验收点 | 读数（评审探针，A＝父版 `9e34329`，B＝修后 `6861235`） |
| --- | --- | --- |
| 1 | 有损子类抛点名字段的 `ModelSchemaError` 并带原值 | `P(2**53+1)`：A 接受 `4340000000000000`（即 `2**53`），B 拒「探针字段 的整数须能无损转为 binary64，收到 9007199254740993」；`-(2**53+1)`、`2**53+3` 及负值同。`PlanBook`／`check_support` 的 `win`、`loss` 下端与 `win` 上端：A 接受，B 拒「支持契约 'win' 下端 … 收到 9007199254740993」。内存模型 `lower_gross`：A 接受，B 拒「estimator.per_cell[0].d61.lower_gross …」。`frozen.center`：A 接受（舍入后四键仍自洽），B 拒并点名 `frozen['center']`；`mean_w`／`guard`／`radius`：两版都拒，A 拒于下游「8 字节不同」，B 拒于无损并点名字段。 |
| 2 | 溢出照拒 | `P(10**400)`、`_MyInt(10**400)` 两版都拒「…的整数无法转为有限 binary64（溢出）」，消息带 401 位原值。借 `__float__` 改道的 `OvFloat(10**400)`、`All(10**400)`：A 接受 `7.0`，B 拒（溢出）。 |
| 3 | 可精确的 `2**53+2`、`2**54` 及其子类应收，返回内建 `float`、位串与内建转换相同 | `P(2**53+2)` → `4340000000000001`，`P(2**54)` → `4350000000000000`，`P(-(2**53+2))` → `c3400000000000001`，与内建整数的读数逐位相同，返回类型 `float`。重写 `__float__` 返回 `7.0` 的 `OvFloat(2**53+2)`：A 给 `7.0`，B 给 `4340000000000001`。`PlanBook(support={"win": (P(2**53+2), 1e30), …})` 两版都接受，`book.support["win"][0]` 是内建 `float`。 |
| 4 | `bool` 与非数照拒 | `True`／`False`、`nan`、`inf`、`-inf`、`"3"`、`None`、`[3]`、`3+0j`：两版逐字相同。 |
| 5 | 从生产 `PlanBook`／`check_support` 的端点与内存模型字段到达 | 已提交用例覆盖 `PlanBook`、`check_support`、`lower_gross`。评审探针加两条：`frozen` 四键（B 拒并点名 `frozen['<键>']`）；`a`——三个结局下端都抬高、`win` 下端为 `P(2**53+1)`、`lower_gross = 2**53+2` 的内存模型：A 接受，B 拒「全局支持下端 a 须可精确表示为有限 binary64（核的输入要求）：全局支持下端 a（support.bounds 下端的最小值） 的整数须能无损转为 binary64，收到 9007199254740993」。已提交用例没有从 `validate_model_v2` 入口走到 `a` 的子类例。 |
| 6 | 文件装载的兼容回归（普通 JSON 的整数端点与整数 `lower_gross`，三种形态） | 22 条两版全记录相同（判定、消息、文件 SHA-256、字节数）。正例 11 条两版都装载：整数端点 `[-2, 4]`／`[-2, 1]` 下的直存浮点 `lower_gross`、仅四键、双写（浮点四键 `L = G = -1.25`，及核导出四键）；整数 `lower_gross = 0` 的直存、整数四键 `{center: 1, mean_w: 1, guard: 0, radius: 1}`（`L = G = 0`）的仅四键与双写；上端 `2**53` 下直存 `lower_gross = 2**53`；四键 `radius = 2**53`；三个下端与 `lower_gross` 都是 `2**53+2`；直存 `lower_gross = 4`（恰在上端）。负例 10 条两版消息逐字相同：`lower_gross = 2**53+1` 与 `-(2**53)-1` 拒（无损）；`lower_gross = 10**400` 拒（溢出，含支持上下端取 `±(2**1024-2**971)` 的宽支持一例）；下端最小值 `2**53+1` 拒（点名 `a`，仅四键同）；下端 `10**400` 拒于 `_require_finite`（先于本校验器）；四键 `radius = 2**53+1`、`center = 10**400` 拒；`lower_gross = 5` 超范围拒（范围检查未变）。对照 1 条：上端写 `2**53+1`，两版都装载。每个文件的 `expected_sha256` 都按落盘字节计算，错哈希对照都抛 `ModelIntegrityError`。 |
| 7 | 既有整数规则未变 | 内建整数 43 条两版逐字相同：`2**53` 收 `4340000000000000`；`2**53+1` 拒（无损）；`10**400` 拒（溢出）；另 `2**54-2` 收、`2**54-1` 拒、`10**23` 拒、`(2**1024-2**971)` 收、其加 1 拒（无损）、其加 `2**970` 拒（溢出）、`10**308` 拒（无损）、`10**309` 拒（溢出）。文件路径上 `2**53` 收、`2**53+1` 拒、`10**400` 溢出三条两版相同（上一行）。 |

## 五、并入的永久回归（第五批 Q3 第 2、5 项）

**第 2 项（仅 G 越界的文件例）。** `test_g_only_overflow_via_normal_json_file_names_guard_and_exact_excess` 在合法直存模型的普通 JSON 对象里换成双写（`lower_gross = lower`，`frozen` 四键），落盘后经 `load_model_v2`，`expected_sha256 = hashlib.sha256(data).hexdigest()` 即落盘字节。评审探针重现该构造（修后版，文件 3180 字节，SHA-256 `e997f3b5…`）：

- 消息以 `estimator.per_cell[0].d61：frozen.guard 与按四键复得的保护下界 G ` 起头，全文 473 字符，尾部 `… 高于最大上端 -1.6e+308（超出 <309 位整数>/1（精确值，超出 binary64））；须落在 [全局支持下端 a, 最大上端] [-1.7e+308, -1.6e+308] 内`——字段归属是 `frozen.guard`，不点名 `lower_gross`；精确差等于标准库 `Fraction(guard) - Fraction(HUGE_TOP)`，`float()` 抛 `OverflowError`，分母恒为 1（与第五批第 1 项的登记一致）；区间先 `a` 后上端（第四批第 4 项要求核对的三点）。
- **双写的 `lower_gross` 先过位等**：把 `lower_gross` 抬一 ulp，拒因变成「lower_gross (-1.6999999999999997e+308) 与按四键复得的毛下界 (-1.7e+308) 8 字节不同」；原例没有走这条。
- **确实到达 G 上界分支**：去掉 G 上界分支（MG）该例在第 696 行 `DID NOT RAISE`；去掉 L 上界分支（ML）该例仍过（第六节）。
- 断言钉住的三处：`startswith(记录位置 + "：frozen.guard 与按四键复得的保护下界 G ")`、精确差全文、`"lower_gross 与" not in msg`。

**第 5 项（`_self_consistent` 的下端）。** 夹具签名改为 `_self_consistent(center, mean_w, radius, a=-1.5)`，函数体用 `Fraction(a)`；普通例沿用默认值，极值例四处显式传 `a=HUGE_BOTTOM`（既有溢出例 `test_excess_beyond_binary64_is_a_schema_error_naming_the_exact_excess` 的 `L`、`G` 两个 case，既有文件例，新增的仅 G 越界文件例）。读数：

- 旧夹具（下端写死 −1.5）下，仅 G 越界的双写样本过不了 `lower_gross` 位等——`lower_gross = -1.5` 对复得的 `-1.7e+308`，「8 字节不同」；新夹具给 `lower = -1.7e+308 = a`，先过位等，再到 G 分支。这正是第 5 项要的效果。
- **原溢出用例读数不变**：`L` 例（`_self_consistent(1e308, 1e308, 0.25, a)`）的仅四键与双写消息在 `a = -1.5` 与 `a = HUGE_BOTTOM` 下逐字相同；`G` 例的仅四键消息两种 `a` 下逐字相同（已提交的 `G` 例只走仅四键）。两条被改动的既有用例（`test_excess_beyond_binary64_is_a_schema_error_naming_the_exact_excess`、`test_excess_beyond_binary64_via_normal_json_file_is_a_schema_error`）在修后版都过，期望串未动。

## 六、变异（就地施加于顶 `6861235`，每次跑 `tests/test_prob_d61_whitelist.py` 整文件，另跑评审探针）

| 支 | 改动 | 已提交测试 | 命中断言与两侧实值 | 自设探针 |
| --- | --- | --- | --- | --- |
| M1 | `if isinstance(value, int):` → `if type(value) is int:` | **6 败 100 过**（5.42 秒） | 第 627 行 `DID NOT RAISE` 四例（子类的 `2**53+1`、`2**53+3` 及负值被接受并舍入）；第 645 行 `mv._require_binary64(_MyInt(10**400), "x")` 逸出 `OverflowError: int too large to convert to float`（子类改走 `float` 路径，那里没有 `try`）；第 654 行 `PlanBook(...)` `DID NOT RAISE` | 逸出的异常由修后版的 5 条增至 17 条：子类溢出本值改走没有 `try` 的 `float` 路径，`OverflowError` 不再被收 |
| M2 | `number = int.__int__(value)` → `number = int(value)` | **106 过，存活**（5.11 秒） | 无 | 35 条变化，全部是重写 `__int__` 的三类子类（`OvInt` 返回 5、`OvIntAdj` 返回本值减 1、`All`）：`OvInt(2**53+1)` 与 `OvInt(10**400)` 被接受为 `5.0`，子类 `__int__` 被调用 1 次；`OvIntAdj(2**53+1)` 被接受为 `4340000000000000`；`PlanBook`／`check_support`／`lower_gross`／`a` 四条入口同样被接受 |
| M3 | 去掉 `or isinstance(value, bool)` | **2 败 104 过**（5.64 秒） | 第 644 行（新例）`DID NOT RAISE`——`True`、`False` 被接受为 `1.0`、`0.0`；第 299 行（既有 `test_frozen_values_must_be_finite_binary64[True-center]`）`DID NOT RAISE` | — |
| M4 | `if Fraction(result) != number:` → `if abs(number) > 2**53:` | **6 败 100 过**（6.54 秒） | 第 312 行（既有 `test_lossless_json_integers_are_accepted_as_binary64[9007199254740994]`）`ModelSchemaError: estimator.per_cell[0].d61.frozen['radius'] 的整数须能无损转为 binary64，收到 9007199254740994`；第 636 行四例（`2**53+2`、`2**54` 及负值）`ModelSchemaError: x 的整数须能无损转为 binary64，收到 9007199254740994`；第 659 行 `ModelSchemaError: 支持契约 'win' 下端 的整数须能无损转为 binary64，收到 9007199254740994` | — |
| M5（自加） | `result = float(number)` → `result = float(value)` | **106 过，存活**（5.12 秒） | 无 | 20 条变化：重写 `__float__` 的两类子类（`OvFloat`、`All`）可精确本值被误拒（`OvFloat(2**53+2)` 拒「…收到 9007199254740994」），溢出本值的拒因由溢出变成无损；`PlanBook`／`check_support`／`lower_gross` 三条入口同。无损比较仍对本值，坏值没有被放过，方向是误拒 |
| M6（自加） | `Fraction(result) != number` → `Fraction(result) != value` | **106 过，存活**（5.06 秒） | 无 | `Ev(2**53+1)`（重写 `numerator` 为本值减 1、`denominator` 为 1）被接受为 `4340000000000000`——有损本值借属性重写绕过；`Ev` 的其余本值被误拒 |
| MG（自加） | `if Fraction(guard_exact) > b_max:` → `if False and …` | **4 败 102 过**（5.29 秒） | 并入的永久回归在第 696 行 `DID NOT RAISE`；另三条既有用例（`test_four_key_only_record_above_max_upper_bound_is_rejected`、`test_upper_bound_messages_pin_position_amount_and_interval`、`test_excess_beyond_binary64_is_a_schema_error_naming_the_exact_excess`）失败 | — |
| ML（自加，对照） | `if Fraction(lower_exact) > b_max:` → `if False and …` | **4 败 102 过**（5.25 秒） | 永久回归**不在**失败列表里；失败的是两条双写上界例与两条消息例 | — |

**读法。** M1、M3、M4 与 MG 被杀，说明裁决点名的四个性质（子类同拒、先拒 `bool`、可精确大整数可收、仅 G 越界经文件到达 G 分支）都有已提交用例钉住。M2、M5、M6 存活，说明「按**内建**本值」这半句没有钉：已提交的 `_MyInt` 不重写任何方法，`int.__int__(value)`、`float(number)`、`!= number` 三处写法各自换成较弱写法后 CI 不会红。M2、M6 存活的后果是坏值被接受，M5 是误拒（N-2）。

## 七、自设探针

不是 pytest：单进程脚本，未经互斥包装；开头 `sys.modules["MetaTrader5"] = None`。父版源码取自 `git archive main src`（导出件），修后版用克隆工作树；同一份探针各跑一次（19:33:27–19:33:30Z，各约 2 秒），输出按 `(组, 用例)` 对齐比较。272 条：元数据 2、校验器直接调用 178、生产入口与内存模型 66、文件装载 22、并入回归 4。

**子类探针（校验器直接调用，101 条）。** 自设子类：`P`（不重写）；`OvInt`（`__int__` 返回 5 并计数）、`OvIntAdj`（返回本值减 1）；`OvFloat`（`__float__` 返回 `7.0`）；`OvEq`（`__eq__`／`__ne__` 恒等）；`OvIndex`（`__index__` 返回 5）；`OvCmp`（六个富比较恒真）；`All`（以上全有）；`Ev`（`numerator` 为本值减 1、`denominator` 为 1）；`LiarRepr`（`__repr__` 返回 `"1"`）；`RaisingRepr`（`__repr__` 抛 `RuntimeError`）；`IntEnum` 成员。各取 `0`、`1`、`2**53`、`2**53+1`、`2**53+2`、`2**54`、`-(2**53+1)`、`-(2**53+2)`、`10**400`。

- 修后版：凡本值有损或溢出，一律拒并点名探针字段、消息带 `repr` 原值；凡本值可精确，返回内建 `float`，位串等于内建转换。重写 `__int__` 的 `OvInt` 在修后版被调用 0 次。
- 父版：`P`、`OvInt`、`OvIntAdj`、`OvEq`、`OvIndex`、`OvCmp`、`Ev`、`IntEnum` 的有损本值被接受并舍入（N-4 所述）；`OvFloat`、`All` 的**任何**本值（含 `10**400`）都被接受为 `7.0`——父版这道口子比 N-4 描述的更宽，子类重写 `__float__` 可让溢出本值改道；修后一并封住。
- 重写 `__repr__` 的两类（修后读数，范围外，N-6）：`LiarRepr(2**53+1)` 拒，消息写「收到 1」（判定不受影响，「原值」文本是子类自述）；`RaisingRepr(2**53+1)` 拒因不是 `ModelSchemaError`，逸出 `RuntimeError`（父版对有损子类是接受，所以这是修后才会走到的输入）。

**`float` 路径（18 条：内建 `float` 5、`float` 子类 9，另 4 条是重写 `__float__` 并抛错的 `int` 子类对照）。** 见第二节末。`float` 相关 14 条里差异只有两行：`__float__` 抛 `OverflowError`／`ValueError` 的 `float` 子类，父版受控拒，修后逸出；4 条 `int` 子类对照里，父版把子类抛的错收成「溢出」拒，修后按本值（`5` 收 `5.0`，`2**53+1` 拒无损，`10**400` 拒溢出）。

**`__class__` 伪装与超长整数（两版一致，范围外，N-6）。** 非 `int` 对象以类属性 `__class__ = int` 可骗过 `isinstance`（探针实测为 `True`；给实例赋 `__class__ = int` 抛 `TypeError`），随后父版 `float()`、修后 `int.__int__` 各抛 `TypeError`——两版都逸出，修后文案不同。`10**5000` 在错误路径上 `repr` 抛 `ValueError`（4300 位上限，上下文是 `OverflowError`），两版相同。

**调用方一侧（范围外，N-5）。** `_require_finite` 仍对 `int` 子类走 `float(value)`：`_require_finite(OvFloat(10**400))` 两版都返回 `7.0`；内存模型 `win` 上端为该子类两版都接受。按裁决第 8 句本次不改口径，登记。

## 八、D125 引用清单与整文件读数

`rg -l -F -- '_require_binary64' tests/ src/ scripts/` 命中三个文件：`src/mt5quant/prob/model_v2.py`（定义与 `_validate_d61` 的三处调用，第 218、641、649、666 行）、`src/mt5quant/prob/plan_rows.py`（第 27 行导入，第 126、127 行调用）、`tests/test_prob_d61_whitelist.py`（第 628、636、645 行 `mv._require_binary64`）。§10 所写「只命中 `model_v2.py` 与 `plan_rows.py`……测试侧无直接引用」与实际读数不符（N-4）；任务书给的十文件清单已含该测试文件，实跑不受影响。

顶 `6861235`，经互斥包装前台串行，`-p no:cacheprovider`、不写字节码、`--basetemp` 指向自建目录：

| # | 文件 | 读数 | UTC | pytest 用时 | 等锁 |
| --- | --- | --- | --- | --- | --- |
| 1 | `tests/test_prob_d61_whitelist.py` | 106 过 | 19:24:34–19:24:41Z | 5.04 秒 | 0 |
| 2 | `tests/test_prob_plan_rows.py` | 168 过 | 19:53:13–19:54:27Z（与 3、4 同一次调用） | 2.97 秒（三文件合计） | 约 71 秒 |
| 3 | `tests/test_prob_model_v2.py` | 110 过 | 同上 | 同上 | 同上 |
| 4 | `tests/test_prob_day_cost.py` | 196 过 | 同上 | 同上 | 同上 |
| 5 | `tests/test_t237_4_acceptance.py` | 48 过 | 19:54:43–19:57:18Z（与 6 同一次调用） | 153.80 秒（两文件合计） | 0 |
| 6 | `tests/test_t78_model_loading.py` | 191 过 | 同上 | 同上 | 同上 |
| 7 | `tests/test_opp_id_writer_switch.py` | 10 过 | 19:57:30–19:58:03Z（与 8、9、10 同一次调用） | 31.28 秒（四文件合计） | 0 |
| 8 | `tests/test_t236_sparse.py` | 351 过 | 同上 | 同上 | 同上 |
| 9 | `tests/test_repo_hygiene.py` | 11 过 | 同上 | 同上 | 同上 |
| 10 | `tests/test_t217_static_gate.py` | 32 过 3 跳 | 同上 | 同上 | 同上 |

合计 **1223 过 3 跳**，与实现者所报相同。3 跳都在 `tests/test_t217_static_gate.py:97`（本机开发环境没有装 ruff）。十份之外未跑；未跑任务书排除的两个文件。

## 九、质量与入库卫生

- **文档串与注释**：`_require_binary64` 文档串（「整数及其子类……按内建整数本值做同一检查——子类不得借自身的转换或比较改道」）与代码一致，第七节 101 条子类用例支持。`_self_consistent`、生产入口例、仅 G 越界文件例的 docstring 与代码一致。**不符一处**：`test_integer_rules_from_json_files_are_unchanged` 的 docstring 写「普通 JSON 的整数端点与整数 `lower_gross`（无损、在范围内）照常从文件装载，三种形态都收」，实际三个 record 是直存（`lower_gross` 为核返回的浮点）、仅四键、直存（`lower_gross = 0`）——没有双写，`DEFAULT_LIKE` 的端点在 JSON 里是 `-2.0`、`4.0`、`1.0`，整数 `lower_gross` 只有一例（N-3）。
- **§10 与代码**：改动描述、父红 5 败、修后 1223 过 3 跳、并入回归的描述逐项复现。不符两处：rg 读数（上节，N-4）；「`float` 路径不变」对 `__float__` 抛 `OverflowError`／`ValueError` 的 `float` 子类不成立（N-1）。§10 的 pytest 用时写 185.82 秒，本评审四次调用的 pytest 报告用时合计 193.09 秒。
- **提交说明**：三份说明逐句对照各自的 diff，只写了 diff 里有的东西与读数；16d6105 的「`float` 路径……口径不变」同 N-1。
- **入库卫生内容扫描（19:59:09Z）**：对区间内三份提交说明全文、区间合并 diff、三份改动文件在顶 `6861235` 的全文，扫描盘符绝对路径、UNC、URL、IPv4／IPv6 形状、家目录、本机主机名与账号名的专项匹配、账号词、「服务器：值」形状、邮箱、工作区目录名、会话标识、令牌形状、长不透明串、`localhost`。形状命中 84 处，逐条甄别：邮箱 2 处是 `@pytest.mark.parametrize` 装饰器；长串 82 处是分隔线注释、测试函数名、仓库内文档路径。**实质命中 0。**
- **`tests/test_repo_hygiene.py`**：见第十一节对本记录的读数。

## 十、阻断项与非阻断项

**阻断项：无。** 会构成阻断的判别条件逐条为否：修后对任一有损整数子类（`2**53+1`、`2**53+3` 及负值）不抛点名字段的 `ModelSchemaError`（否，探针全部拒）；修后拒绝或改写任一可精确表示的整数及其子类（否）；修后接受 `bool` 或溢出整数（否）；修后对内建整数／浮点的接受判定、返回位串或消息与父版有出入（否，74 条逐字相同）；文件装载两版读数有出入（否，22 条逐字相同）；经 `_require_finite` 的字段口径有变（否）；M1、M3、M4 任一存活（否）；并入的永久回归在去掉 G 上界分支后仍过（否）。

**非阻断项（不阻断签出）：**

| # | 观察 | 证据 | 建议与不阻断的理由 |
| --- | --- | --- | --- |
| N-1 | **修复引入的边缘回退，与「`float` 路径不变」不符**：`float` 子类重写 `__float__` 并抛 `OverflowError`／`ValueError` 时，父版收为 `ModelSchemaError`，修后异常逸出 | 第七节 `float` 路径 18 条；判别条件：`_require_binary64(F(1.0), "x")`（`F.__float__` 抛 `OverflowError`）在 `16d6105` 抛 `OverflowError`、在 `9e34329` 抛 `ModelSchemaError` | 不列为阻断：方向仍是拒绝，fail-closed 未破；触发要调用方自己构造这样的 `float` 子类，普通 JSON 与常见数值类型都到不了；内建 `float` 逐位不变。订正只需把 `float` 路径的 `float(value)` 也放回 `try`（或让 `try` 覆盖两条路径）并补一例；订正前建议 §10 把这句收窄为「内建 `float` 路径不变」。**这一项是本次修复新带来的，建议优先处理。** |
| N-2 | **测试强度**：M2、M6（坏值被接受的方向）与 M5（误拒方向）存活；文档串「子类不得借自身的转换或比较改道」没有回归钉 | 第六节 | 裁决原文指定用「普通 Python 子类」取红，已提交用例逐项照办，故不阻断。建议并入下一次该测试文件变更：一个重写 `__int__`（返回 5）、`__float__`（返回 `7.0`）、`numerator`／`denominator` 的子类，断言有损与溢出本值被拒、可精确本值的返回位串等于内建转换、重写的 `__int__` 调用计数为 0；可顺带加一条从 `validate_model_v2` 走到 `a` 的子类例 |
| N-3 | **文档串与覆盖**：文件兼容回归用例的 docstring 写「整数端点」「三种形态」「整数 `lower_gross`」，实际端点全是浮点写法、形态是直存两例加仅四键一例（无双写）、整数 `lower_gross` 只有一例；裁决第 7 句的「合法三形态」在该用例里缺双写 | 第九节；第四节第 6 行 | 代码层面三形态、整数端点、整数 `lower_gross` 的文件装载经评审探针 22 条证实两版逐字相同，缺口只在已提交用例的覆盖面与措辞。建议补一个双写 record（如 `lower_gross = 0` 加整数四键 `L = G = 0`）并把端点改成整数写法，或把 docstring 改成如实的表述 |
| N-4 | **说明勘误**：§10 写 `rg -l -F -- '_require_binary64' tests/ src/ scripts/`「只命中 `model_v2.py` 与 `plan_rows.py`……测试侧无直接引用（新例经 `mv._require_binary64`）」，实际命中三个文件，含 `tests/test_prob_d61_whitelist.py` 第 628、636、645 行 | 第八节 | 一句勘误。D125 清单与实跑文件不受影响 |
| N-5 | **范围外，按裁决保留**：`_require_finite` 路径对 `int` 子类仍走 `float(value)`，子类重写 `__float__` 可把溢出本值改道——`_require_finite(OvFloat(10**400))` 两版都返回 `7.0`；内存模型 `win` 上端为该子类两版都接受 | 第七节 | 裁决第 8 句明文不改 `b_max` 等字段的口径，本次不动。与第六批 N-6（契约端点出口把 `float` 子类归一）同一主题，登记供裁量 |
| N-6 | **范围外，两版一致或修后才会走到**：错误消息用 `repr(value)`，取子类自述——谎报的 `__repr__` 让「原值」失真（判定不受影响）；抛错的 `__repr__` 让有损／溢出子类的拒因逸出 `RuntimeError`；`10**5000` 这类超 4300 位的整数在错误路径上 `repr` 抛 `ValueError`；非 `int` 对象借 `__class__` 属性骗过 `isinstance` 后抛 `TypeError`（父版 `float()` 抛，修后 `int.__int__` 抛）；`float` 子类重写 `__float__` 仍可改道（`float` 路径） | 第七节 | 都要调用方自己构造对象，JSON 到不了。若将来再动这个校验器，消息可改用 `number`（精确整数）代替 `value!r` |
| N-7 | **说明里的自述与本机条件**：§10 与任务书里的实际模型、时段、「分支 CI #773 成功」本评审无法核验；本机没有 ruff，守卫里依赖它的 3 例跳过 | — | 由主会话以实际请求或用量记录、CI 记录核对 |

## 十一、过程偏离自报、未做、越限声明

- **pytest**：全部经互斥包装、前台串行、一次一个进程，带 `-p no:cacheprovider`、不写字节码、`--basetemp` 指向自建目录。截至本行共 15 次：父红 1、修后整文件 1、十文件 3 次调用（第 1 份文件单独一次，另九份分三次调用，逐文件读数按输出的用例名统计）、变异 8、仅收集 1（比对基线版与被审版的用例数，收集不运行）、本记录暂存稿的入库卫生 1（下一条）。单次最长墙钟 182 秒（MG），pytest 报告用时最长 153.80 秒；等锁 10 次，最长约 3 分钟，照常等待。未跑全量，未跑任务书排除的两个文件。
- **本记录的入库卫生测试**：暂存稿（`git add` 后，卫生测试扫 `git ls-files`）跑 `tests/test_repo_hygiene.py` 11 过（10.66 秒，20:07:24–20:07:50Z，等锁约 15 秒）。写入本条后对定稿再跑一次，读数记在交件报告里。
- **探针与扫描不是 pytest**：两版探针各一次（各约 2 秒），`float` 路径探针两版各一次，变异体探针随各支各一次，兼容回归用例形态探针一次，卫生扫描一次（19:59:09Z）；都是单进程脚本，未经互斥包装，不加载真实 `MetaTrader5`（探针开头设 `sys.modules["MetaTrader5"] = None`）。探针临时文件写在系统临时目录下自建的子目录，用后即删。
- **作废与返工（只影响评审人自己的工具，不影响被审代码的读数）**：主探针三次因用例标签对超大整数调用 `repr`（4300 位上限）或标签重复而中断，改为位数标签加序号后重跑；`float` 路径探针首版对非浮点返回值打包位串而中断，修正后重跑；驱动脚本 `run_files.sh` 的逐文件跳过计数不识别 `SKIPPED [n]` 行格式，3 跳的归属改为从日志按路径核实。
- **直接父红的搭法**：检出红测提交 `c6d5526` 本身（其父即基线，源码 blob 与 main 相同），跑完切回分支并核两个受控文件的 SHA-256。
- **读数差异**：任务书转述「其余 14 过」，本评审读数是新增 15 例里父版 5 败 10 过（第三节）；§10 的 rg 读数与「`float` 路径不变」两处与实际不符（N-4、N-1）。
- **推送目标**：本分支推到克隆的 `origin`，即主会话给的工作区仓库（本地路径）；工作区仓库自己的 `origin` 是网络地址，按不联网的边界没有推到那里。
- **未做**：未用分支 CI；未核验实现者自述的模型与时段；未跑 D125 清单之外的间接引用文件；未对 numpy 等第三方数值类型做探针（它们不是 `int` 子类时走非数分支，是 `float` 子类时未重写 `__float__`，属第七节「内建组」的同一路径，但本评审没有实测）。
- **证据**：读数全部记在本记录；原始输出、探针与变异脚本在 `%TEMP%\<自建目录>`，交件后按任务书删除。
- **git**：克隆内只读命令加变异施加与 `git checkout -- <单文件>` 复原、一次 `git checkout --detach` 取直接父红、`git archive main src` 导出父版源码；写操作只有建分支 `d127-n4-int-subclass-review`、暂存本文件、`git commit --only -- <本文件>`（身份经单次 `-c` 传入）、`git push origin d127-n4-int-subclass-review`。不改 git 配置、不合并、不建 worktree、不 amend／rebase。
- **越限声明**：无。未连接终端，未 `import MetaTrader5`，未触碰计划任务、生产根、T217 钉死文件与 `config/gates.toml`，未结束任何进程。

---

## 十二、增量复核（订正提交 `de85563`／`65cdd84`／`7b24b70`）

- **评审人**：同一 D62 独立评审会话（主会话续派），**未参与该实现**，以上一节的七项非阻断为据。模型与思考等级同前（GLM-5.4／max，依据同前）。脱敏会话标识同前（`n4rev-192044…`；续派轮自建临时目录的随机后缀 `n4inc-2039…`）。以上各节正文未动。
- **UTC 时段（系统时钟）**：2026-12-04T20:39:30Z 起（读续派指令、克隆、核对分支顶）至本节入库。最后一次非入库卫生的 pytest 读数取于 21:09:59Z（变异 M3），入库卫生内容扫描取于 20:45:16Z，本节的入库卫生测试读数记在交件报告里。
- **被审 SHA**：分支 `d127-n4-int-subclass`，顶 `7b24b70c1961908ed265f9f6cbd6d8125ecdff44`（克隆检出后 `git rev-parse HEAD` 前 7 位 `7b24b70`），在上一轮审过的 `6861235` 之上四个提交：`cfbd99e`（上一轮独审记录，本文件 blob `29f0c071`）→ `de85563`（红测，只改 `tests/test_prob_d61_whitelist.py`，+62／−4）→ `65cdd84`（修复，只改 `src/mt5quant/prob/model_v2.py`，+5／−1）→ `7b24b70`（说明，只改 `docs/research/d127-b2-bound-2026-12-03.md`，+2）。提交时刻 20:12:30Z、20:21:31Z、20:25:10Z、20:25:10Z。`git merge-base main d127-n4-int-subclass` 仍是 `9e34329`；克隆时 main 已前移到 `3255535`（T234 恢复路径的合入），`git diff --name-only 9e34329 main` 与被审的四个文件零交集。
- **文件指纹**：`model_v2.py` blob `5774218a`（检出态 SHA-256 `7770d316…`；`6861235` 时 `77068e92…`）；测试文件 blob `4fa686f`（`6861235` 时 `48a2b361`）；说明文档 blob `bf8e077`。八支变异施加后都以 `git checkout -- <单文件>` 复原，并核 SHA-256 回到 `7770d316…`。
- **分支 CI**：续派指令载「#777 在跑」。本评审不联网，未核验，未据它下任何结论。

### 结论

**一句话结论。** 签出。订正恰好落在上一节的非阻断 N-1、N-2、N-3、N-4 上：`65cdd84` 只把 `float` 路径的 `float(value)` 放回 `try`（消息沿用原文），整数分支一行未动；直接父红 2 败（异常逸出）→ 修后全过。与上一轮读数逐条比较：重建的 272 条探针在基线版与上一轮修后版上重现上一轮的全部统计数字，上一轮修后版（`6861235`）与本轮修后版（`7b24b70`）272 条逐条相同；`float` 路径探针里只有「`float` 子类重写 `__float__` 并抛 `OverflowError`／`ValueError`」一类由逸出变回 `ModelSchemaError`，`float` 相关各段与基线版逐字相同。上一轮存活的 M2、M5 现在各由一支新例独立钉住；十文件 1229 过 3 跳；`INT_BOUNDS` 兼容回归确实经文件装载三种形态、端点是整数写法。无阻断项；非阻断 3 项（本节末）。

### （一）直接父红与修后

- **搭法**：`git checkout --detach de85563`。其父即 `cfbd99e`；`model_v2.py` blob `82f1832`、SHA-256 `77068e92…`，就是上一轮审过的修后版；测试文件 blob `4fa686f`。`65cdd84` 与它的差异只是 `float` 路径的 `try`（`git diff 6861235 7b24b70 -- src/mt5quant/prob/model_v2.py` 的 +5／−1 全在 `float` 路径），所以这次检出与「在顶上撤掉 `float` 路径的 `try`」等价，没有再单独施加那一支。
- **父红读数**：整文件 **2 败 110 过**（pytest 5.72 秒，21:06:51–21:06:58Z，等锁 0）。两败都是 `test_float_subclass_conversion_errors_stay_a_schema_error`：`[OverflowError]` 与 `[ValueError]`，第 724 行 `mv._require_binary64(given, "frozen['guard']")`，异常从 `model_v2.py:238`（`result = float(value)`）逸出——`E   OverflowError: float subclass refusing to convert` 与 `E   ValueError: float subclass refusing to convert`。其余 110 例在父版即过：四支重写子类例与改写后的兼容回归是钉现状。
- **修后读数**：顶 `7b24b70` 整文件 **112 过**（21:01:24–21:01:33Z，与另三份文件同一次调用）。
- **两条参数例各有判别力**：把 `float` 路径改成只收 `OverflowError`（M8），`[ValueError]` 一例败（第 724 行，`ValueError` 从 `model_v2.py:239` 逸出）。

### （二）与上一轮读数逐条比较

- **重建**：上一轮的探针脚本与输出已随临时目录删除；本轮按上一轮最终版逐字重建 272 条探针与 `float` 路径探针。三份源码都加载顶 `7b24b70` 的测试文件（`de85563` 只动第 670 行以后，探针用到的辅助函数与常量未变）。
- **重建等价的证据**：基线版 `9e34329` 与上一轮修后版 `6861235`（`git archive` 导出件，`model_v2.py` 的 SHA-256 分别是 `584139f5…` 与 `77068e92…`，与上一节所载相同）上重跑——各版判定计数（基线 accept 186／reject 77／leak 3；上一轮修后 accept 135／reject 126／leak 5）与两版比较统计（same 202，即 meta 2、G1 137、G2 37、G3 22、G4 4；diff 70）与第七节的数字逐个相同。
- **272 条**：`6861235` 对 `7b24b70` **逐条相同**（判定、返回位串、异常类名、消息全文；内存地址归一后 0 差异；不归一时的 3 条差异只是 `object` 的 repr 地址）。这一组里没有「`float` 子类转换抛错」的用例，所以不出现那一类的变化。
- **`float` 路径探针**（上一轮 18 条加本轮两段）：
  - 上一轮 18 条里 `6861235` 对 `7b24b70` 的差异只有 2 行——`FRaiseOver(1.0)`、`FRaiseValue(1.0)` 由逸出 `OverflowError`／`ValueError` 变为 `ModelSchemaError`（「F 的整数无法转为有限 binary64（溢出），收到 1.0」），`PlanBook` 端点同；其余 16 行相同。
  - 红测取值（`1.5`、`-0.0`、`-2.0`）在校验器、`PlanBook` 端点、`check_support` 三个入口上同样由逸出变为受控拒，消息点名字段（`frozen['guard']`、`支持契约 'win' 下端`、`支持契约 'loss' 下端`）；存储值 `1.0` 而自述 `7.0` 的 `float` 子类与内建 `1.5`、`-0.0` 读数同上一轮。
  - 模型校验入口 `validate_model_v2`：`lower_gross`、`frozen.center` 为该子类时由逸出变为受控拒并点名（`estimator.per_cell[0].d61.lower_gross`、`estimator.per_cell[0].d61.frozen['center']`）。
  - 基线版 `9e34329` 对 `7b24b70`：`float` 相关各段逐字相同，原行为已恢复；差异只有 4 条 `int` 子类对照里的 3 行（`IRaiseFloat(5)`、`IRaiseValue(5)` 由「溢出」拒变为收 `5.0`；`IRaiseFloat(2**53+1)` 由「溢出」拒变为「无损」拒）——这是 N-4 修复按本值判定的预期效果，上一轮已记。

### （三）四支重写子类例的判别力

`test_int_subclass_overrides_cannot_bypass_the_builtin_value_check` 的四个参数例由 `_overriding_int_subclasses()` 给出：`ByFloat`（`__float__` 返回 `float(2**53)`）、`ByInt`（`__int__` 返回 `2**53`）、`ByIndex`（`__index__` 返回 `2**53`）、`ByEq`（`__eq__` 恒真）；每个都断言 `maker(2**53+1)` 抛 `ModelSchemaError`（`match="无损"`）、`maker(2**53+2)` 返回内建 `float` 且位串等于内建转换。就地施加于顶 `7b24b70`，每次跑整文件：

| 支 | 改动 | 已提交测试 | 命中断言与两侧实值 | 上一轮 |
| --- | --- | --- | --- | --- |
| M2 | `number = int.__int__(value)` → `number = int(value)` | **1 败 111 过**（5.04 秒，21:07:32–21:07:38Z） | `[ByInt]` 第 755 行 `with pytest.raises(ModelSchemaError, match="无损")`，`Failed: DID NOT RAISE ModelSchemaError`（`ByInt(2**53+1)` 借 `__int__` 自称 `2**53` 被接受） | 存活 |
| M5 | `result = float(number)` → `result = float(value)` | **1 败 111 过**（5.17 秒，21:07:48–21:07:54Z） | `[ByFloat]` 第 757 行 `out = mv._require_binary64(maker(2**53 + 2), "x")`，`ModelSchemaError: x 的整数须能无损转为 binary64，收到 9007199254740994`（`__float__` 自述 `2**53`，可精确本值被误拒） | 存活 |
| M8 | `float` 路径 `except (OverflowError, ValueError)` → `except OverflowError` | **1 败 111 过**（5.41 秒，21:08:18–21:08:25Z） | `[ValueError]` 第 724 行，`ValueError` 逸出 | 新 |
| M1 | `isinstance(value, int)` → `type(value) is int` | **9 败 103 过**（5.39 秒，21:08:26–21:08:32Z） | 原来的 5 例，加新四支各在第 755 行 `DID NOT RAISE` | 上一轮 6 败：子类溢出例这次被 `float` 路径的 `try` 收下，不再败 |
| M4 | `Fraction(result) != number` → `abs(number) > 2**53` | **10 败 102 过**（6.86 秒，21:08:44–21:08:52Z） | 原来的 6 例，加新四支各在第 757 行拒「x 的整数须能无损转为 binary64，收到 9007199254740994」 | 上一轮 6 败 |
| M3 | 去掉先拒 `bool` | **2 败 110 过**（5.36 秒，21:09:52–21:09:59Z） | 同上一轮（第 299 行、第 644 行 `DID NOT RAISE`） | 同 |
| M6 | `Fraction(result) != number` → `Fraction(result) != value` | **112 过，存活**（4.61 秒，21:08:53–21:08:59Z） | 无 | 存活 |
| M10 | `float` 路径的消息换成另一条受控消息（「须为有限 binary64 数，收到 …」，类型仍是 `ModelSchemaError`） | **112 过，存活**（4.97 秒，21:09:45–21:09:51Z） | 无 | 新 |

| 参数例 | M2 | M5 | M8 | M1 | M4 | M6 | M10 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `[ByFloat]` | 过 | **败** | 过 | 败 | 败 | 过 | 过 |
| `[ByInt]` | **败** | 过 | 过 | 败 | 败 | 过 | 过 |
| `[ByIndex]` | 过 | 过 | 过 | 败 | 败 | 过 | 过 |
| `[ByEq]` | 过 | 过 | 过 | 败 | 败 | 过 | 过 |
| `float` 子类 `[OverflowError]` | 过 | 过 | 过 | 过 | 过 | 过 | 过 |
| `float` 子类 `[ValueError]` | 过 | 过 | **败** | 过 | 过 | 过 | 过 |

**读法。** 续派指令点名的两支都打红了：M2（把 `int.__int__(value)` 换成 `int(value)`）由 `[ByInt]` 独立钉住，让子类 `__float__` 改道的 M5 由 `[ByFloat]` 独立钉住，各有专属的失败参数例。`[ByIndex]`、`[ByEq]` 随 M1、M4 一起败，但目前没有只有它们能杀的变异，属钉现状。M6 仍存活：M6 变异体上评审探针 `Ev(2**53+1)`（重写 `numerator` 为本值减 1、`denominator` 为 1）被接受为 `4340000000000000`，`Ev` 的其余 6 个本值被误拒；已提交的四支里没有这一类子类，`ByEq` 的 `__eq__` 不在 `Fraction.__eq__` 的比较路径上。

### （四）`INT_BOUNDS` 的兼容回归

`test_integer_rules_from_json_files_are_unchanged` 改用 `INT_BOUNDS = {"win": (-2, 4), "loss": (-2, 4), "time": (-2, 1)}`（与 `DEFAULT_LIKE` 同值、整数写法），核结果也按 `INT_BOUNDS` 取。评审探针重现它的三个 record，落盘后经 `load_model_v2`：

| record | 形态 | `lower_gross` | `frozen` | 文件里的端点 | 修后版 |
| --- | --- | --- | --- | --- | --- |
| `_d61(res, lower_gross=0)` | 直存 | `0`（整数） | `None` | `"bounds": {"win": [-2, 4], "loss": [-2, 4], "time": [-2, 1]}` | 装载，3000 字节 |
| `_d61(res, lower_gross=None, frozen=_frozen(res))` | 仅四键 | `None` | 核导出的四个浮点 | 同上 | 装载，3121 字节 |
| `_d61(res, frozen=_frozen(res))` | 双写 | 核返回的浮点 | 核导出的四个浮点 | 同上 | 装载，3135 字节 |

装载后三处端点的类型都是内建 `int`；`expected_sha256` 是落盘字节的哈希。基线版、上一轮修后版、本轮修后版三份源码上输出逐字相同。docstring（「普通 JSON 的整数端点与整数 `lower_gross`……三种形态都收」）现在与用例一致——上一节的 N-3 已订正。

### （五）说明、提交说明与入库卫生

- **`de85563`**：说明列的三类内容（N-1 的红测、重写子类例、兼容回归改写）与「父版 2 败」逐项对应 diff 与本节读数。
- **`65cdd84`**：说明的「`float` 路径放回 `try`」「收为点名字段的 `ModelSchemaError`（消息沿用原文）」「整数分支与内建 `float` 的结果不变」「1229 过 3 跳」「只改 `model_v2.py`」，逐项对应 diff、第（二）节与本节的十文件读数。行内注释与代码一致；`_require_binary64` 文档串未动。
- **`7b24b70`** 与 §10 订正段：直接父 2 败 ✔；并入的测试强度与兼容回归改写 ✔；rg 勘误——`rg -l -F -- '_require_binary64' tests/ src/ scripts/` 命中 `model_v2.py`、`plan_rows.py`、`tests/test_prob_d61_whitelist.py` 三个文件，测试文件里现在是第 628、636、645、724、727、756、757 行 ✔；1229 过 3 跳 ✔；范围外两项（上一节 N-5、N-6）登记送裁 ✔；订正时刻「20:25 UTC」与提交时刻相符。§10 原有的不实句（rg 读数）以追加勘误处理、原文保留。一处措辞出入：订正段写「两支测试强度用例」，diff 里是两个新测试函数共 6 例，其中 `float` 子类两例是 N-1 的红测；按「两个函数」读可以成立，不如提交说明精确。
- **入库卫生内容扫描（20:45:16Z）**：对象是三份提交说明全文、`cfbd99e..7b24b70` 合并 diff、三份改动文件在顶的全文；形状同上一节，另加仓库卫生测试自己的五种形状。形状命中 84 处——邮箱 2 处是 `@pytest.mark.parametrize` 装饰器，长串 82 处是分隔线注释、测试函数名、仓库内文档路径。**实质命中 0。** `git diff --check` 无空白错误；三个 blob 内无 CR。
- **十文件读数**（顶 `7b24b70`，经互斥包装前台串行）：第 1 份文件与第 2–4 份同一次调用 586 过（7.93 秒，21:01:24–21:01:33Z，等锁 0）；第 5、6 份一次调用 239 过（155.38 秒，21:01:43–21:04:20Z，等锁 0）；第 7–10 份一次调用 404 过 3 跳（31.86 秒，21:06:02–21:06:36Z，发起前等锁 90 秒）。逐文件：`test_prob_d61_whitelist.py` 112、`test_prob_plan_rows.py` 168、`test_prob_model_v2.py` 110、`test_prob_day_cost.py` 196、`test_t237_4_acceptance.py` 48、`test_t78_model_loading.py` 191、`test_opp_id_writer_switch.py` 10、`test_t236_sparse.py` 351、`test_repo_hygiene.py` 11、`test_t217_static_gate.py` 32 过 3 跳（ruff 未装）。合计 **1229 过 3 跳**，与主会话所报相同。

### 阻断项与非阻断项

**阻断项：无。** 会构成阻断的判别条件逐条为否：两条 `float` 子类例在 `cfbd99e` 上不红（否，2 败、异常逸出）；修后内建 `float` 与整数分支的读数与上一轮有出入（否，272 条逐条相同，`float` 相关与基线版逐字相同）；M2 或让子类 `__float__` 改道的变异仍存活（否，M2、M5 各 1 败）；兼容回归没有经文件装载三种形态或端点不是整数（否）；§10 订正或提交说明与代码不符（否）；入库内容有敏感信息（否）。

**非阻断项（不阻断签出）：**

| # | 观察 | 证据 | 建议 |
| --- | --- | --- | --- |
| I-1 | **上一节 N-2 的残留**：M6 存活——「与子类实例直接比较」的弱写法仍无回归钉；`[ByIndex]`、`[ByEq]` 两支目前是钉现状 | 本节（三）的 M6 行与探针读数 | 补一支重写 `numerator`／`denominator` 的子类例即可钉住；可与 `ByEq` 并列 |
| I-2 | N-1 的红测只断言异常类型，没有钉消息文本与字段名（M10 存活）；「点名字段」「消息沿用原文」是代码事实，没有测试钉 | 本节（三）的 M10 行 | 可给 `pytest.raises` 加 `match`，并断言字段名在消息里 |
| I-3 | **范围外，三版相同**：`float` 子类重写 `__float__` 抛 `RuntimeError` 或返回非 `float` 时仍逸出；`support.bounds` 端点走 `_require_finite` 而不是本校验器，该路径对子类抛的 `ValueError` 收为消息只有原异常文本的 `ModelSchemaError`（不带字段名） | 第（二）节的模型入口读数；返回非 `float` 一类见上一节第七节 | 属上一节 N-5 的范围（`_require_finite` 口径按裁决不改），登记 |

### 过程自报

- **pytest 共 13 次**（含本节入库卫生 1 次）：十文件 3 次、直接父红 1 次、变异 8 次、入库卫生 1 次。全部经互斥包装、前台串行、一次一个进程。等锁：为发起而做的只读轮询两次共 885 秒——第一次 450 秒未果退出（20:46–20:53Z），第二次 435 秒后发起（20:54–21:01Z；另一会话从 20:38:53Z 持有约 22 分钟），另 90 秒与 15 秒；包装内部等锁 0。单次最长墙钟 157 秒。
- **后台轮询**：起初开过一个只读的后台轮询（只查锁目录，不跑 pytest），随即用所属任务的 TaskStop 停掉，改用前台轮询。
- **返工（只影响评审人自己的工具）**：施加脚本补 M10 条目时一次把转义写坏（脚本语法错误），两次 `mut.sh` 调用在施加步骤中止、没有跑 pytest、受控文件未动；重写脚本后重跑。比较脚本的内存地址归一开关与首版不同，本节的比较结果以归一后的口径为准，另附不归一的数字。
- **未做**：没有单独施加「撤掉 `float` 路径 `try`」的变异（以检出 `de85563` 代替，二者等价）；没有施加 M9；没有跑十文件之外的文件；没有核验分支 CI 与主会话的自述时段。
- **git**：克隆内只读命令、变异施加与复原、一次 `git checkout --detach de85563`、`git archive` 导出基线版与上一轮修后版源码；写操作只有建分支 `d127-n4-int-subclass-review-inc`、暂存本文件、`git commit --only -- <本文件>`（身份经单次 `-c` 传入）、推送该分支。不改 git 配置、不合并、不建 worktree、不 amend／rebase。
- **越限声明**：无。未连接终端，未 `import MetaTrader5`，未触碰计划任务、生产根、T217 钉死文件与 `config/gates.toml`，未结束任何不是自己启动的进程。
