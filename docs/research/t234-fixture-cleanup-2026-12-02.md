# T234 清理实验：pytest 残留来自哪一层、三种结束方式的实测与夹具修复（2026-12-02）

T234 窄任务（codex 12-02 归因裁决 §四 之 (ii)）：在交易角色已停放的安全环境里，
核清 pytest 残留来自哪一层，验收测试清理行为。对象：`<t234工作树>`（分支
`t234-impl`，实验起点 `3a42985`）。所有 pytest 经互斥包装 `<TEMP>\zc-disk\pytest_one.py`
前台串行运行；本任务未结束任何非自己启动的进程（全程只做只读进程查询；
TaskStop 仅用于本任务自己的后台实验任务）。

## 1. 归属判据（机械可执行）

**判据（三条同时满足才算"本任务的"）：**

1. **命令行路径**：进程命令行（`Win32_Process.CommandLine`）含本任务工作树
   的路径（如 `...\<工作树名>`）、或本任务本次建出的临时目录路径
   （`%TEMP%\t234-clean-*`、`%TEMP%\t234-probe-*`）、或当前互斥包装路径；
2. **父链回溯**：从该进程沿 `ParentProcessId` 逐级上溯，父链能到达本任务
   自己的 shell/包装进程（本次运行由谁发起）；
3. **映像与命令行形态**：映像是已知解释器或 git（`python.exe`/`git.exe`），
   且命令行含 `pytest`/`pytest_one.py`/`git worktree` 等本次动作特征。

**只满足 1 而不满足 2 的（典型：父已死的孤儿解释器）标记为"疑似本任务
残留"——只记录、上报主会话，不得自行结束。** 映像名、CPU、裸 PID 一律
不作归属依据（实测：本机 python.exe 有四种来源——主工作区 venv 启动器、
base 解释器、系统 Python、别的代理的同构进程；且 PID 会复用：本任务实验
期间观测到同一个 PID 在 30 分钟内先属于一个 bash、后属于另一代理的
python）。

实战样例（实验期间同屏出现的三组进程，按判据逐条归属）：

| 进程链（父→子） | 命令行特征 | 判定 |
| --- | --- | --- |
| bash → venv启动器 → base解释器(pytest_one) → venv启动器 → base解释器(pytest, 本任务测试文件) | 含本工作树测试文件名 | 本任务的 |
| bash → venv启动器 → base解释器(pytest_one) → venv启动器 → base解释器(pytest, 别的测试文件) | 含其他工作树的测试文件名 | 别人的（并行代理） |
| 孤儿 python.exe，命令行含 `%TEMP%\t234-clean-*` | 父已死 | 疑似本任务残留——上报不杀 |

## 2. 一次 T234 测试运行期间，与本任务相关的进程有哪些（实测）

用测试内探针抓 `Get-CimInstance Win32_Process` 快照（只读），同一时刻机器上
另有并行代理的 pytest 在场。本任务一条 `pytest_one.py` 命令的完整进程链为
**四层 python.exe**：

```
bash（本任务 shell）
└─ python.exe  <主工作区>\.venv\Scripts\python.exe   <TEMP>\zc-disk\pytest_one.py …   ← venv 启动器
   └─ python.exe  <用户目录>\py312\tools\python.exe   <TEMP>\zc-disk\pytest_one.py …   ← 真解释器（跑包装）
      └─ python.exe  <主工作区>\.venv\Scripts\python.exe   -m pytest <用例> …            ← venv 启动器
         └─ python.exe  <用户目录>\py312\tools\python.exe   -m pytest <用例> …            ← pytest 主进程（真解释器）
```

要点：

- **venv 的 `python.exe` 是启动器**：`pyvenv.cfg` 的 `home` 指向
  `<用户目录>\py312\tools`，启动器 spawn 同命令行的 base 解释器作为子进程。
  每一层"用 venv 解释器起子进程"都产生一对启动器+解释器，故一条包装命令
  是两对（4 个 python.exe）。启动器等子进程退出并转发退出码，同生共死。
- **测试体内再起子进程仍成对**：pytest 主进程里 `sys.executable` 解析为 venv
  启动器路径，探针用 `subprocess.Popen([sys.executable, …])` + `wait()` 起的
  孙进程又是一对（启动器→解释器）。探针实测：起孙进程期间进程表净增 2 个
  python.exe，`wait()` 后两个都消失。
- **短命子进程**：夹具建/清工作树的 `git worktree add/remove/prune`、
  `git rev-parse`、`git cat-file`、`git status`（`run_identity()` 内）都是同步
  `subprocess.run` 的短命 git 进程，快照窗口外即消失；全仓库 T234 相关代码
  （六个模块 + 六个测试文件 + 包装）**没有任何 `Popen`/后台/不等待的子进程**
  （静态核查 + 探针快照双重确认）。
- 六个 T234 测试文件里起子进程的位置全集：
  `test_t234_runner.py` 的 `clean_checkout` 夹具（worktree add/remove/prune）、
  `test_manifest_and_family_run_from_non_repo_cwd`（`sys.executable -B -c` 起
  python 子进程，同步等待）、`test_run_identity_clean_tree`（`git rev-parse`）、
  `test_t234_stats.py::test_holm_hash_matches_prob_mode_source`（`git cat-file`）。

## 3. 三种结束方式的实测

每次运行后按同一清单检查：① 进程表（命令行含本工作树/本次临时目录的
python/git）；② `git worktree list` 是否有 `%TEMP%` 下 detached 树；③
`%TEMP%` 下本次前缀目录；④ 互斥锁目录。

### (a) 正常完成——**零残留**

经包装前台跑 5 个用例（探针 2 + 真实 `clean_checkout` 用例 3），5 passed，
37.11 秒。运行后：进程表无本任务进程（仅并行代理的在场）；`git worktree
list` 无新增 `%TEMP%` 树；探针工作树目录已删；锁已释放。

### (b) 用例失败（`-x` 早停）——**零残留，teardown 仍执行**

探针用例人为 `assert False` + `-x`：1 failed，4.22 秒。探针记录显示夹具
teardown 在失败后照常运行（remove rc=0、prune rc=0），工作树与目录全部
回收，无进程残留。结论：**失败路径不产生残留**。

### (c) 取消（TaskStop 工具停本任务自己的后台任务）——**进程零残留，但工作树与锁残留**

后台任务跑探针长睡眠用例（`time.sleep(240)` + 夹具建好工作树），运行中
快照确认四层链在场后用 TaskStop 停掉。结果：

- **进程**：TaskStop 后 t+3s/t+10s/t+25s 三次快照——四个 python 全部消失，
  **无孤儿解释器**。宿主对后台任务的终止是全树覆盖（taskkill /T 语义），
  从 bash 到深层解释器一并回收。
- **工作树**：夹具 `finally` 完全没机会执行——`%TEMP%` 下本次工作树目录
  残留，且 `git worktree list` 仍显示该 detached 树（元数据+目录都在）。
  按本次确切路径 `git worktree remove --force <确切路径>` + 目录删除后回收
  （本任务建出之物按确切路径清理，实测演练成功）。
- **互斥锁**：`pytest_one.py` 的锁目录（`<TEMP>\zc-pytest.lock`，`owner.txt`
  记着已死的包装解释器 PID）残留。锁的自动回收条件是"陈旧超 60 分钟且无
  pytest 进程"——刚被杀的锁会把**下一次包装运行卡住最多 60 分钟**。本次
  实测后按确切路径删除该目录（本任务子进程所建）解锁。

### (d) 补充：pytest 自身超时硬退出（faulthandler）——**进程退出正常，工作树残留**

本机无 `pytest-timeout` 插件（`importlib` 探测为 False）。pytest 9.1.1 内置
faulthandler 提供 `faulthandler_timeout` + `faulthandler_exit_on_timeout`
（后者置真时超时走 `faulthandler.dump_traceback_later(…, exit=True)`，即
`os._exit(1)`）。实测：3 秒超时后进程 dump 全线程栈并以退出码 1 硬退，
进程链正常折叠（启动器转发退出码后退出）、锁正常释放（`pytest_one.py` 的
`finally` 在子进程死后仍运行），**但 `os._exit` 跳过 pytest 卸夹具——
工作树残留与 (c) 完全同款**（元数据+目录都在，按确切路径清理回收）。

### 汇总

| 结束方式 | python 进程残留 | 工作树残留 | 锁残留 |
| --- | --- | --- | --- |
| (a) 正常完成 | 无 | 无 | 无（正常释放） |
| (b) 失败 `-x` | 无 | 无 | 无（正常释放） |
| (c) TaskStop 取消 | 无（全树覆盖） | **有**（元数据+目录） | **有**（死锁最长 60 分钟） |
| (d) faulthandler 超时硬退出 | 无 | **有**（元数据+目录） | 无（包装 finally 仍跑） |

## 4. 残留来自哪一层（逐层判定）

| 候选层 | 判定 | 证据 |
| --- | --- | --- |
| 夹具的 `subprocess.run`（同步建/清） | **不是残留源**——同步等待，正常完成/失败路径都清干净（(a)(b) 实测） | (a)(b) 零残留；静态核查无 Popen |
| pytest 主进程的子进程 | **不是残留源**——探针孙进程 `wait()` 后净回收；git 短命进程随调用结束 | 探针快照 |
| venv 启动器→解释器两层结构 | **不是残留源**（在本次实测里）——启动器等子进程、转发退出码，同生共死；TaskStop/超时/正常退出下都整对消失 | 四层链在三种结束方式下的回收实测 |
| 后台任务被宿主 taskkill /T 的树覆盖 | **覆盖完整，不产生孤儿**——(c) 实测 t+3s 四层全灭 | (c) 三次快照 |
| "TaskStop 后启动器先死、解释器成孤儿" | **本次未复现**——/T 从树根整体遍历，深层解释器不存活。理论竞态仍存在（树枚举与杀之间的窗口），故判据保留"孤儿=上报"通道，但实测中未出现 | (c) 实测 |
| **teardown 未执行（进程被强停/硬退出）** | **模式 1 = 主要残留源**——(c)(d) 实测：`finally` 不跑，元数据+目录残留 | (c)(d) 实测 + 今晨残留现场同款 |
| **teardown 内 remove 失败且 check=True** | **模式 2 = 次要残留源**——Windows 文件占用时 remove 返回 255/128 且元数据已被 git 先删，旧夹具抛 `CalledProcessError`，prune 与目录兜底被跳过 | 探针实测 remove_locked rc=255、重试 rc=128、prune 无效 |

**今晨残留现场归因**：`%TEMP%\t234-clean-2sj88zu3`（05:43:59 建立，检出
`d49b4b6`，早于实验起点 `3a42985` 的历史时点）在 `git worktree list` 中仍在
（元数据+目录都在）——与模式 1 同款，即"某次运行被强停/超时硬退，夹具
teardown 未执行"。另发现 `%TEMP%` 下大量非本次实验的临时目录残留
（`t234-b4-*` ×16、`t234-iso9-*` ×31、`t234-iso-*` ×1 等，为更早的 T234 相关
运行所留）。**本任务未清理任何非本任务所建的残留**（清单见 §8，交主会话）。

## 5. 夹具修复（红测前置 → 修复 → 绿测）

### 修复内容（`tests/test_t234_runner.py`，只动测试/夹具，六模块源码一字未动）

1. 新增 `_force_remove_temp_worktree(repo_root, td)`：按**本次确切路径**执行
   remove --force → prune → 目录兜底 `rmtree`；每步失败**不抛**、逐步留痕
   `[(步骤名, 退出码, 诊断尾), …]`（针对模式 2）；
2. `clean_checkout` 夹具 teardown 改调该函数，只在清理不彻底时
   `warnings.warn` 告警，绝不在 teardown 抛异常（不再用
   `TemporaryDirectory` 上下文兜底删除，改 `mkdtemp` + 辅助函数兜底）；
3. 模式 1（进程被强停）进程内代码无法自救——辅以 §7 运行手册的收尾
   检查（按确切路径清理是文件/git 元数据操作，不是结束进程）。

### 红绿证据

- **红**（修复前代码跑判别文件 `tests/test_t234_fixture_cleanup.py`，
  提交 `430cf17`）：
  `1 failed, 1 passed, 1 error in 4.65s`。判别 1 用真实失败注入（测试体
  持有工作树内文件 `locked-by-test.txt` 的写句柄不关，session 结束夹具
  teardown 时 remove 真失败）——旧夹具 teardown 抛出完整栈可查的
  `subprocess.CalledProcessError: Command '['git', 'worktree', 'remove',
  '--force', '<TEMP>\\t234-clean-…']' returned non-zero exit status 255.`，
  随后 `TemporaryDirectory._rmtree` 连锁失败（prune 被跳过）→ pytest 记
  session teardown ERROR（挂在最后一个引用夹具的用例上）；判别 2 报
  ImportError（辅助函数不存在）。判别 1 的测试体本身无断言、pass 属设计
  使然，判别点全在 teardown。红跑自身留下的孤儿目录与死元数据已按确切
  路径清理（git prune + 删目录）。
- **绿**（修复后，提交 `8be8607`）：
  判别文件 + 真实 `clean_checkout` 用例 4 个 + `test_t234_stats.py` 全文件 =
  `31 passed, 1 warning in 25.78s`，退出码 0。**同一锁注入场景**下 teardown
  不再 ERROR：warning 显示 remove 的 255 被逐步留痕
  `[('worktree_remove', 255, '…Invalid argument…'), ('dir_delete', 1,
  '目录兜底删除失败（仍被占用？）')]`（prune rc=0 已完成，故未入列表），
  目录兜底删除因句柄仍在本进程手里失败、按设计只告警不抛——进程退出
  后句柄释放，目录可按确切路径删除。红（teardown ERROR）→ 绿（teardown
  走完 + 告警留痕）对照成立。

## 6. 测试计数（本任务实际运行）

| 运行 | 内容 | 结果 |
| --- | --- | --- |
| 实验 A | 探针 2 用例 + 真实夹具用例 3 | 5 passed，37.11s |
| 实验 B | 探针失败用例 `-x` | 1 failed（人为），4.22s |
| 红测（修复前，`430cf17`） | 判别文件 2 用例 | 1 failed + 1 passed + 1 error（teardown `CalledProcessError` rc=255），4.65s |
| 绿测（修复后，`8be8607`） | 判别文件 2 + 真实夹具用例 4 + `test_t234_stats.py` 全文件 | 31 passed + 1 warning（teardown 走完、remove 255 留痕告警），25.78s |
| 实验 C/D | TaskStop 取消、faulthandler 超时 | 进程退出码 1（超时硬退），残留已按确切路径清理 |

`test_t234_runner.py` 全文件（144 用例）本任务未整跑——按 §7 手册分段执行
即可，实验已覆盖其夹具相关路径。

## 7. 给第十一轮实现者的分段串行前台运行手册

**铁律**：pytest 只经 `<TEMP>\zc-disk\pytest_one.py` 前台运行（一次一个、串行、
不后台、单次 ≤30 分钟）；**绝不用 Get-Process / 裸 PID / 映像名清理任何进程**；
停自己后台任务只用 TaskStop。

1. **分段建议**（单文件单跑，互相独立）：
   - `test_t234_calendar.py` / `test_t234_generator.py` / `test_t234_matcher.py`
     各自约 1–3 分钟；
   - `test_t234_stats.py` 全文件约 30 秒–2 分钟；
   - `test_t234_gates.py` 约 2–5 分钟；
   - `test_t234_runner.py` 全文件约 14 分钟（≤30 分钟上限内可单跑；更稳妥
     按类分两段：分片/续算/合并段 与 manifest/夹具段）。
2. **每次运行结束（无论正常/失败/被停）都做同一收尾检查**（全部只读或
   文件操作）：
   - `git worktree list`：`%TEMP%` 下有无 detached 树；
   - 列 `%TEMP%` 下本次前缀目录（`t234-clean-*` 等）；
   - 若锁目录在（`<TEMP>\zc-pytest.lock`）且其 `owner.txt` 的 PID 已死：
     删除该目录（解锁，文件操作）；
   - **有残留工作树时按确切路径清理**：
     `git worktree remove --force <本次确切路径>`；若报 "is not a working
     tree"（元数据已不在）直接删目录；最后 `git worktree prune`。
     **只清自己本次建出的路径**；别人的/历史残留记下上报主会话。
3. **禁止的"清理"**：`taskkill`、`Stop-Process`、`kill`、按映像名/CPU/裸 PID
   结束任何进程。python 进程层面：正常结束方式下已实测零残留，不需要也
   不允许进程清理。
4. 超时防护：运行前确认单次预计时长 ≤30 分钟；无法估计的大组合拆段。
   faulthandler 超时硬退出（`-o faulthandler_timeout=… -o
   faulthandler_exit_on_timeout=true`）可作看门狗，但注意它会跳过夹具
   teardown——用了就**必须**做第 2 步收尾检查。

## 8. 移交主会话的遗留清单（非本任务所建，未清理、未结束任何相关进程）

- `%TEMP%\t234-clean-2sj88zu3`：今晨 05:43 残留 detached 工作树（检出
  `d49b4b6`），模式 1 现场证据；
- `%TEMP%\t222-r2\parent-3303b29`：更早的 detached 工作树残留；
- `%TEMP%\t234-b4-*` ×16、`%TEMP%\t234-iso9-*` ×31、`%TEMP%\t234-iso-*` ×1：
  更早 T234 相关运行的临时目录；
- 以上清理方式同 §7 第 2 步（git/文件操作），由主会话决定是否处置。

## 9. 合规声明

本任务：未结束任何非自己启动的进程（进程层面只做只读查询；TaskStop 仅
停本任务自己的两个后台等待/实验任务；残留工作树与死锁目录均为本任务
实验所建，按确切路径用 git/文件操作清理）；未 pip install、未 import
MetaTrader5、未动计划任务、未访问生产根、未推送/合并/改 git 配置；未改
T217 钉死五文件、签件 v2、方案 v4、Holm 宿主、六个 T234 模块源码；仓库
文件不含本机绝对路径（本文一律用 `<主工作区>`/`<用户目录>`/`%TEMP%` 占位）。
