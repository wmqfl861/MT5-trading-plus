<#
.SYNOPSIS
    阶段 F 演练启动（T45/T49 + T51/T52/T55，蓝图 §5 F 行与 §7）——两种互斥模式。

.DESCRIPTION
    -Mode PaperSoak（影子盘延长观察；语义与 T45 原版一致）：
        每配置一个 --paper 运行器（真终端行情 + PaperBroker 影子券商，
        绝不连真实下单通道），一个风控 --loop、一个对账 --loop（均
        --paper-state 聚合读全部 state-<magic>.json）。用于 D′ 之后的
        延长观察；**不产生经纪商成交滑点证据**，其证据不被 demo_check
        --accept 采信（验收按 R10/C-1 要求 mode=="Demo" 的运行窗与真实
        成交证据）——单独跑它不能通过阶段 F 验收。

    -Mode Demo（MT5 模拟盘，蓝图阶段 F 正式口径）：
        运行器不带 --paper——真实 demo 账户成交路径（下单经 MT5 网关，
        网关保险丝只放行 trade_mode=DEMO 的账户）；配置必须固定
        volume_lots=0.01 且无 risk_fraction——判定走 scripts/
        config_check.py 调 LiveConfig 真解析器按**实际加载值**比对
        （文本行匹配可被注释/多行字符串/表作用域欺骗，R9-I2）；
        启动前跑 **DEMO 保险丝与网关预检**（只读 dry 检查：连接终端、
        读账户状态核对 trade_mode=0、按解析出的品种各读一笔报价——绝不下单；
        多行 Python 源码一律写临时 .py 文件后按文件路径调用——PS5.1
        原生传参会剥引号损坏内联源码，R9-I1）。风控/对账直连终端
        （--gw-config），不用 --paper-state。

    配置身份（T224）：两种模式都先用 scripts/config_check.py（LiveConfig 真
        解析器，和运行器读配置用的是同一个 mt5live.config.load）解析每一个
        策略配置，magic、symbol、timeframe 取解析结果——magic 唯一性、报价
        检查、角色参数、登记、就绪核对、运行窗都只用这一份。脚本不再自己从
        TOML 文本里取值：正则读合法 TOML `magic = 902_501` 会读成 902，单引号
        的 `symbol = 'XAUUSD'` 读不到品种，而角色进程读的是 902501 和 XAUUSD。
        解析不了的配置（语法错、装载不了）→ 不启动任何进程。

    风控配置的身份（T224）：拉起任何角色之前核对 -RiskConfig——它必须就是部署
        树（脚本所在的仓库）里的 config\risk.toml，并且内容和部署树 HEAD 跟踪的
        那一份一致：编号取 git ls-tree HEAD，工作副本按同一口径算（函数
        Assert-RiskConfigIdentity）。工作副本是 blob 的字节，或者只是检出时把 LF
        统一换成了 CRLF，才算同一份（口径同 scripts/t111b_prepare.py）。不一致
        就拒绝启动：明确的错误、exit 1、零角色。-Mode PaperSoak 一样核对（整
        交易日也要用对的那一份），-PrecheckOnly 照常跑到这一步。核对通过时打印
        这份文件实际字节的 sha256 和 HEAD blob 的编号，部署记录照录。
        config/risk-demo.toml 也合法，但日亏限额 0.5 美元（risk.toml 是 500
        美元），拿它启动会在首轮触发 halt 和全平（O21-7）；现场给传入的文件
        现算一个哈希，证明不了它就是发布时选定的那一份。

    全新启动前机器验空（T225）：实例锁内、首个角色启动之前先判定这次是不是"全新
        启动"——<DataDir>\live 里没有登记（instances.json 不存在或没有条目），并且
        本次配置的每个 magic 都没有待恢复的执行日志条目
        （execution-journal-<magic>.jsonl 里没有还没有终态的 pending / sent / unknown、
        没有撕裂行；口径同执行器的 _journal_refresh）。已有登记或未决执行的是恢复 /
        重启路径，照旧走原来的流程：不做下面两项——那些路径上账户里有仓是正常的，
        未决执行的核对和平仓减仓都要保留。执行日志整个读不出来的是另一种情形：判
        不了是不是全新启动，拒绝启动并点名那个文件（按恢复路径放过去，等于下面两项
        都不做）。全新启动才做：
          · 账户验空（Demo）：DEMO 保险丝在同一次网关预检里再查全品种持仓明细和
            活动挂单明细（gw.account.positions() / pending_orders()，只读、不下单），
            按 magic 分组，本次配置的每个 magic 各自核对张数。按手册交接全账户应当
            是空的：有任何一张（本配置 magic 的——多空相抵的也不算空、别的 magic 的、
            挂单，在不在本次配置的品种上都算）就拒绝启动并列出；查询失败、返回 None、
            读不出来也拒绝（fail-closed）。
            离线 -SkipGatewayCheck 连不了终端，只能报告"账户未查"，不算通过；
          · 残留控制文件（两种模式）：新 live 目录里有 instances.json 的条目、
            halt.json、halt-risk-veto.json、killSwitch、全局或分 magic 的 pause 文件、
            对账阻断 reconcile-block-<magic>.json、不在本次配置里的 magic 的心跳文件
            heartbeat-<magic>.json 和旧版单文件 heartbeat.json（风控每一轮都读，没有人
            再更新的那一份会让新的风控第一轮就写 halt.json）、活动的全平指令
            commands\flatten.json（读不出的也算——执行器把读不出的指令当成要全平）、
            全平确认残件 commands\flatten.ack-* 的任何一项，或者 live 目录读不出来，
            就拒绝启动并列出，由维护流程处置后再启动。
        任一不满足都是 exit 1、零角色。-PrecheckOnly 照常做这两项（它是正式启动的
        预演）。

    宣布部署完成之前的最终核对（T226）：拿到 PID、登记成功、四个角色都能工作，是三个不同的
        时刻。T222 逐个核对只保证"起下一个角色之前，前面的角色完成了那一轮"；最后一个角色
        （对账）起来之后，过去就直接写运行窗。现在四个角色都起来之后，在 instances.lock 内对
        登记的全部角色（本次新起的和因存活而跳过的）再核对一遍，每秒一次、上限同
        -ReadinessTimeoutSec，口径同 scripts/live_supervisor.py 认角色身份的那一套：
          · 进程树：启动器 PID 还在、创建时刻和登记的相差不超过 1 秒、命令行和登记的 argv
            一致；它的后代里只有系统自己的 conhost 和 Python 解释器（解释器的命令行首项是
            自己的映像、其余各项和登记的一致），别的东西（terminal64.exe 之类）一律算不对；
          · 心跳：T222 的就绪核对原样再用（新鲜、runner_alive 为真、不早于登记的启动时刻、
            写心跳的 pid 在登记的树里、运行器不是还在等终端的那一轮、风控带 risk_cycle_ok），
            另外心跳里的 deployment_sha 必须就是本次部署的；
          · 对账：心跳带 reconcile_clean=true（scripts/live_reconcile.py 的成功轮），并且本次
            配置的每个 magic 的 expected-<magic>.json 都读得出——对账只对读到的意图判 clean，
            少一个文件它不会报错；
        到上限还有没通过的：逐个点名角色和那一条，启动失败（exit 1）。每个角色各自通过之后，
        再对全部角色整查一遍（同一张进程表、同一刻），这一遍也全过才算通过。

    启动阶段的失败怎么处置（T226；第一个角色启动之后的任何失败——运行器或风控没就绪、最终
        核对没过、写登记失败、证据留存失败）：不停任何进程（现场保留）；写 <DataDir>\live\killSwitch
        ——风控下一轮写 halt.json，开仓腿被拒，平仓、减仓、全平照常可用（这次一个角色都没起就不写）；
        登记不动，已启动的角色按登记里的 PID 和创建时刻可追踪，输出里逐个列出；运行窗
        （run-manifest.json）里不留这次启动的记录（已经追加的那一条撤掉），它不能作正式窗口的
        锚点；退出码 1，输出写明"现场已保留，按维护流程处置"。启动成功而 live\killSwitch 或
        live\halt.json 还在（上一次失败的启动留下的、还没处置）时打一行 [!]：部署其实停着。

    登记（instances.json）和运行窗（run-manifest.json）原子替换（T226）：同一目录下先写唯一的
        临时文件（名字带 PID 和随机后缀）、刷盘，再用 MoveFileEx 一步换上——任何时刻读它们的
        人看到的要么是完整的旧内容、要么是完整的新内容，写到一半崩溃不留半截文件。目标正被
        别人打开着时稍候重试（10 次 × 0.3 秒），重试耗尽按启动失败处置。

    唯一的部署完成时刻（T226）：最终核对通过之后只取一次高精度 UTC（含小数秒），原串写进
        运行窗这次启动的 started_utc 和启动器清单的 started_utc，最后打印一行
        deploy_completed_utc=<原串> 供部署记录照录（两处不再是各取各的时钟；运行窗过去是整秒，
        照录它的话启动器清单的时刻会晚于完成时刻，formal_descriptor.py 就筛不出锚点）。

    无 -Mode 拒绝裸跑（-Stop 例外）——两种模式的成交路径、手数口径与
    验收边界完全不同，不允许缺省猜测。

    生命周期（T110，单实例）：实例登记在 <DataDir>/live/instances.json。
    固定部署的检测、停止复用 live_supervisor.py 的 verified_tree：完整
    SHA/目录/参数、PID 创建时间及全部父子关系核验。不可读 PID、存活孤儿
    worker、身份不符均拒绝，不当作缺失后补起。旧无固定身份登记的补缺和
    -Stop 已禁用，保留登记供维护窗口迁移。检测→启动→登记→run-manifest
    追加在 instances.lock 独占段内完成（FileShare.None，与 supervisor
    共用）。pids.txt 只是追加式启动历史，不参与存活检测。

    运行窗登记（R10/C-1）：<DataDir>/live/run-manifest.json——
    schema_version/mode/magics/account_hint 描述当前运行；runs **追加式**
    记录每次启动（含恢复重启，kind=start|restart，重启不清窗）。
    读取失败或 JSON 损坏 → fail-closed 拒绝启动。

    启动前检查：点差模型缓存存在、研究库缓存副本存在、合约快照存在、
    会话配置存在、磁盘剩余空间足够、风控配置就是部署树 HEAD 跟踪的
    config/risk.toml、配置目录非空且每个配置经真解析器装载、magic 唯一；
    Demo 模式另加：每配置实际加载 volume_lots=0.01 且无 risk_fraction、
    DEMO 保险丝与网关预检。任一不满足 → 不启动任何进程（exit 1）。

    启动顺序：先全部运行器（写出 expected-<magic>.json / 心跳 / paper
    状态），再风控（fail-closed：风控先于运行器启动会把心跳缺失写成
    halt.json），最后对账。顺序不变，固定的等待换成逐个核对（T222）：起完
    运行器，本次配置里的每个 magic 都完成一轮才起风控——心跳新鲜、
    runner_alive 为真、不是还在等交易终端的那种心跳（last_error 不是
    waiting_for_terminal）、时刻不早于登记的启动时刻、写心跳的 pid 属于登记的
    启动器的进程树；起完风控，等它的心跳带上 risk_cycle_ok（本轮已成功读取
    账户并完成风控检查）才起对账。每秒查一次，各有上限（缺省 45 秒，见
    -ReadinessTimeoutSec）。任一超时就报启动失败：输出里点名没有就绪的 magic
    或角色，非零退出，不停任何进程（保留现场），这次启动不写运行窗、不算成功。
    全新启动的运行器自己也会在第一次策略决策之前等风控完成一轮账户检查，最多
    60 秒；到期之后风控就绪之前，开仓一律被风控闸门拒（scripts/live_runner.py）。
    以往全新部署的第一个网格点就是这样被风控闸门拒掉的（运维日志 11-30 条 §4）。

    检查（蓝图 §7）用 scripts/demo_check.py 两档口径：
        .venv/Scripts/python.exe scripts/demo_check.py --day 2026-11-10   # 日常
        .venv/Scripts/python.exe scripts/demo_check.py --summary          # 汇总
        .venv/Scripts/python.exe scripts/demo_check.py --accept           # 阶段 F 验收

.STOP / 恢复（R8-I6 + R9-I5：绝不满组重跑）
    停止方式一（killSwitch，先停开仓再停进程；演练项"一键停机"即此）：
        New-Item -ItemType File data/live/killSwitch
        # 风控进程下一轮写 data/live/halt.json（一键停机，不自动平仓），
        # 各执行器开仓腿随即被拒；确认后按方式二结束进程。

    停止方式二（T110）：先禁用 supervisor 计划任务并设置 killSwitch，
    再带启动时完全相同的 -DeploymentSha / DataDir / ConfigDir / PythonExe /
    GatewayConfig / RiskConfig / SessionsConfig / SpreadModel / LogDir 调 -Stop。
    它调用 live_supervisor.py --stop，先核验全部角色，再子先父后停止，
    不清空登记；身份不确定则拒绝。完整命令见 runbook §6.2/§6.3。

    恢复：人工完成对账与停机原因核验后，只补严格证明整树已退出的角色。
    固定部署重用同一组路径与 SHA；旧 PID/basename 登记不能自动迁移。
    禁止清登记后满组重跑，禁止仅杀 venv launcher。

    PaperSoak 角色死亡后的受支持恢复路径（T245，D118；细节见 .PARAMETER
    AdoptDeadRegistry）：本版起的登记带 verified_identity {tree_head,
    deployment_dir, data_dir, mode}（tree_head 是部署树 HEAD；deployment_sha 语义
    不变，保持空串），整棵树确证不在时归档旧登记（live\evidence\instances\
    retired-<utc>.json + sha256 + 原因）再全新启动，不需要开关；旧登记（没有
    verified_identity）走显式 -AdoptDeadRegistry "<原因>"，缺省不开（fail-closed，
    不自动收编）。收编/恢复都先按 T225 的全新启动口径核对残留控制文件：
    pause-<magic>.json 是残留（脚本不代删，按维护流程显式归档或移除并记录）；
    runner-<magic>.lock 是内核锁的残壳，不算残留。运行窗 kind 用 restart
    （demo_check 的 manifest.run 白名单只认 start|restart；收编续的是同一份窗）。

.PARAMETER Mode
    PaperSoak | Demo（必填；-Stop 时不需要）。
.PARAMETER Stop
    仅固定 Demo 部署：共用 supervisor 的完整树核验与停止；需要 killSwitch
    和完整固定部署路径参数，保留登记。不需要 -Mode。
.PARAMETER AdoptDeadRegistry
    T245：显式收编旧登记（只接受 -Mode PaperSoak；必须带原因，会照录进归档，
    如 -AdoptDeadRegistry "incident 2026-12-01: three roles dead"）。用于"全部
    登记角色已退出、原目录仍有旧登记（没有验证身份）"的受支持恢复路径：逐条核
    mode/data_dir/deployment_dir 与本次一致、runner 的 magic 在本次配置里、整棵树
    确证不在（缺席核验查全部三个角色种类，候选按 argv 里的角色脚本名认、幸存者按
    可核的 --data-dir 的最终路径判——展开 8.3 短名/盘符别名；命令行不可读的相关
    进程身份不可判即拒绝），全部通过才把整份 instances.json 原样归档到
    live\evidence\instances\retired-<utc>.json（+ sha256 + 原因；目标已存在则拒绝，
    绝不覆盖归档），再走 T225 的全新启动路径。收编要求登记存在且非空（T245-b）：
    缺失或空表都拒绝——那不是收编，是全新启动，绝不静默放行。缺省不开：不带开关时
    旧登记仍按现状拒绝（fail-closed，不自动收编）。Demo 拒绝这个开关：Demo 的恢复路径是
    -DeploymentSha + supervisor 的整树核验，收编对 Demo 无效——拒绝而不是忽略。
    本版起的 PaperSoak 登记带 verified_identity {tree_head, deployment_dir,
    data_dir, mode}（tree_head 是部署树 HEAD；deployment_sha 语义不变，保持空串）：
    这样的登记在角色死亡后再启动时走验证身份的恢复路径，不需要本开关。已有嵌套
    身份时，显式换代只能授权旧 tree_head——目录或模式自相矛盾仍拒绝（T245-b）。
.PARAMETER PrecheckOnly
    只做启动前检查 + 生命周期检测（含风控配置的身份核对、Demo 模式的
    DEMO 保险丝与网关预检 dry 检查），不启动任何进程、不写 pids.txt、
    不改登记文件。
.PARAMETER SkipGatewayCheck
    跳过 Demo 网关连通预检（不连终端），只保留保险丝源码语法/字节
    完整性检查（到达"等待网关"边界）。**必须与 -PrecheckOnly 同用**——
    不带 -PrecheckOnly 单独使用等于绕过 DEMO 保险丝的后门，直接拒绝
    启动（exit 1）。T225：全新启动的账户验空（持仓和挂单明细）也做不了，
    输出里报告"账户未查"——这一项不算通过；残留控制文件的核对不连终端，照常做。
.PARAMETER ConfigDir
    策略配置目录（每个 .toml 一个策略；缺省 data/demo-configs）。
.PARAMETER DataDir
    数据根（live 目录 = <DataDir>/live；缺省 data。实例登记、运行窗
    manifest 与 instances.lock 都在 <DataDir>/live 下——跨 LogDir 生效）。
.PARAMETER LogDir
    日志目录（缺省 data/demo；每次启动一个带时间戳的新日志文件，
    重启即新文件——demo_check 据此识别重启并要求上一份日志留有说明。
    pids.txt 在此目录，追加式历史日志）。
.PARAMETER RiskConfig
    风控配置 TOML（缺省 config/risk.toml）。必须是部署树里的 config/risk.toml
    本身（T224）：路径是 <部署树>\config\risk.toml，内容和部署树 HEAD 跟踪的
    那一份一致；risk-demo.toml、树外的副本都被拒绝——明确的错误、exit 1、
    零角色。PaperSoak 一样核对；-PrecheckOnly 也核对。核对通过时输出里打印
    这份文件实际字节的 sha256，照录进部署记录。
.PARAMETER SpreadModel
    点差模型缓存（缺省 data/costs/spread_model.json）。
.PARAMETER ResearchCache
    研究库缓存副本（缺省 data_research/costs/spread_model.json）。
.PARAMETER PythonExe
    Python 解释器（缺省 .venv/Scripts/python.exe，不存在时退回 python）。
.PARAMETER MinFreeGB
    磁盘剩余空间下限 GB（缺省 5）。
.PARAMETER ReadinessTimeoutSec
    等角色完成一轮的上限（秒，缺省 45；T222）。到上限仍没有就绪就报启动失败。
    缺省取 45 而不是 60：全新启动的运行器自己只等独立风控 60 秒，运行器那一段要是
    拖到接近 60 秒才齐，风控再起来、再完成第一轮，第一个运行器自己的 60 秒已经到了
    ——它走"到期"，在那之后风控就绪之前的开仓被风控闸门拒掉（手册 §1）。这 45 秒
    是全部运行器合计的（脚本依次拉起运行器，最早的那个已经用掉一部分时间），风控
    那一段另行计时；所以 15 秒只是名义上的余量。调小只是更早报失败；调大不会跳过
    核对，但调到 50 秒以上余量就更小甚至没有，要知道自己在做什么。最小 1。
    T226：四个角色都起来之后的最终核对（见 .DESCRIPTION）也是这个上限，另行计时。
#>
[CmdletBinding()]
param(
    [string]$Mode = "",
    [switch]$PrecheckOnly,
    [switch]$SkipGatewayCheck,
    [switch]$Stop,
    [string]$ConfigDir = "data/demo-configs",
    [string]$DataDir = "data",
    [string]$LogDir = "data/demo",
    [string]$RiskConfig = "config/risk.toml",
    [string]$SpreadModel = "data/costs/spread_model.json",
    [string]$ResearchCache = "data_research/costs/spread_model.json",
    [string]$PythonExe = ".venv/Scripts/python.exe",
    [string]$GatewayConfig = "",
    [string]$SessionsConfig = "config/sessions.toml",
    [string]$DeploymentSha = "",
    [string]$AdoptDeadRegistry = "",
    [double]$MinFreeGB = 5,
    [int]$ReadinessTimeoutSec = 45
)

# ---- 模式/开关校验（先于一切副作用；R8-I4 拒绝裸跑；T51 防后门） ----
if ($Stop) {
    if ($PSBoundParameters.ContainsKey("AdoptDeadRegistry")) {
        # T245：收编是启动路径的入口；停止流程核验并停止已登记的树，不收编、不归档任何登记。
        Write-Host "× -AdoptDeadRegistry 与 -Stop 互斥：停止流程核验并停止已登记的树，不收编、不归档任何登记。" -ForegroundColor Red
        exit 1
    }
    if ($PrecheckOnly) {
        Write-Host "× -Stop 与 -PrecheckOnly 互斥：停止就是停止，不是检查。" -ForegroundColor Red
        exit 1
    }
    if ($SkipGatewayCheck) {
        Write-Host "× -Stop 与 -SkipGatewayCheck 互斥：停止流程不涉及网关预检。" -ForegroundColor Red
        exit 1
    }
} else {
    if ([string]::IsNullOrWhiteSpace($Mode)) {
        Write-Host "× 缺少 -Mode（拒绝裸跑）：两种演练模式的成交路径、手数口径与验收边界不同，必须显式选择。" -ForegroundColor Red
        Write-Host ""
        Write-Host "  -Mode PaperSoak   影子盘延长观察（语义同原 T45 影子盘）：--paper 影子券商，"
        Write-Host "                     绝不连真实下单通道；不产生经纪商滑点证据，不能单独完成阶段 F 验收。"
        Write-Host "  -Mode Demo        MT5 模拟盘（蓝图阶段 F 正式口径）：真实 demo 账户成交路径，"
        Write-Host "                     固定 volume_lots=0.01（禁 risk_fraction）；启动前跑 DEMO 保险丝与网关预检。"
        Write-Host ""
        Write-Host "示例：powershell -ExecutionPolicy Bypass -File scripts/demo_run.ps1 -Mode Demo"
        Write-Host "停止：固定部署参数与 -Stop（先禁用 supervisor 并设置 killSwitch，见 runbook §6.3）"
        exit 1
    }
    if ($Mode -ne "PaperSoak" -and $Mode -ne "Demo") {
        Write-Host ("× 未知 -Mode '{0}'（只接受 PaperSoak / Demo）。" -f $Mode) -ForegroundColor Red
        Write-Host "  -Mode PaperSoak   影子盘延长观察（--paper 影子券商，不连真实下单通道）。"
        Write-Host "  -Mode Demo        MT5 模拟盘（真实 demo 账户成交路径，固定 0.01 手）。"
        exit 1
    }
    if ($SkipGatewayCheck -and -not $PrecheckOnly) {
        # T51：跳过网关预检只允许用于"不启动任何进程"的检查路径——
        # 否则等于给绕过 DEMO 保险丝留后门。
        Write-Host "× -SkipGatewayCheck requires -PrecheckOnly：跳过网关预检只允许配合 -PrecheckOnly（只检查、不启动进程）。" -ForegroundColor Red
        Write-Host "  实际启动（不带 -PrecheckOnly）必须完整执行 DEMO 保险丝与网关预检——这是 Demo 模式的强制边界。" -ForegroundColor Red
        exit 1
    }
    if ($PSBoundParameters.ContainsKey("AdoptDeadRegistry")) {
        # T245：收编是 PaperSoak 的受支持恢复路径（角色已死、原目录仍有旧登记）的显式入口。
        # Demo 不开放：Demo 有更强的固定部署恢复路径（-DeploymentSha + supervisor 的整树核验），
        # 给 Demo 放开收编等于提供绕过最强身份核对的路径——拒绝而不是忽略（fail-closed）。
        if ($Mode -ne "PaperSoak") {
            Write-Host "× -AdoptDeadRegistry 只接受 -Mode PaperSoak：Demo 的恢复路径是 -DeploymentSha + supervisor 的整树核验（T110/T226），收编开关对 Demo 无效——拒绝而不是忽略（fail-closed）。" -ForegroundColor Red
            exit 1
        }
        if (-not [string]::IsNullOrWhiteSpace($DeploymentSha)) {
            Write-Host "× -AdoptDeadRegistry 与 -DeploymentSha 互斥：PaperSoak 拒收 -DeploymentSha，收编也不接受它。" -ForegroundColor Red
            exit 1
        }
        if ([string]::IsNullOrWhiteSpace($AdoptDeadRegistry)) {
            Write-Host "× -AdoptDeadRegistry 必须带原因（例：-AdoptDeadRegistry 'incident 2026-12-01: three roles dead, registry is legacy'）：收编会把整份 instances.json 原样归档，原因要照录进归档记录。" -ForegroundColor Red
            exit 1
        }
    }
}

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

# T222：等待上限只接受 ≥ 1 的整数——它只能让启动更早报失败，不能让核对失效。
if ($ReadinessTimeoutSec -lt 1) {
    Write-Host ("× -ReadinessTimeoutSec 必须是不小于 1 的整数（收到 {0}）：它只是等待角色完成一轮的上限，不能用它跳过核对。" -f $ReadinessTimeoutSec) -ForegroundColor Red
    exit 1
}

function Resolve-RepoPath([string]$p) {
    if ([System.IO.Path]::IsPathRooted($p)) { return $p }
    return (Join-Path $RepoRoot $p)
}

$failures = @()
function Assert-Ok([bool]$cond, [string]$message) {
    if ($cond) {
        Write-Host ("  [OK] " + $message)
    } else {
        Write-Host ("  [X]  " + $message) -ForegroundColor Red
        $script:failures += $message
    }
}

$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$script:PyFileExit = 0

# ---- T226：登记和运行窗的原子替换 ----
# 登记是已启动角色身份的唯一记录，运行窗是验收运行的记录；两者都是整文件重写的。以往写到一半崩溃、
# 磁盘满、进程被结束，留下的是半截文件（下一次启动读到的是 "instances.json invalid"），恰好在读的人
# （supervisor、demo_check、人工）读到的也是半截。现在同一目录下先写一个唯一的临时文件（名字带 PID 和
# 8 位随机，口径同 src/mt5gw/snapshot.py 的 write_json_atomic）、刷盘，再用 MoveFileEx(REPLACE_EXISTING)
# 一步换上：任何时刻打开这两个文件，读到的要么是完整的旧内容、要么是完整的新内容。目标正被别人打开着
# （没有共享删除的句柄）时这一步被拒，和 Python 那一侧一样稍候重试（10 次 × 0.3 秒）；重试耗尽就清掉
# 自己的临时文件、上抛，调用方按启动失败处置。
# MoveFileEx 和 CommandLineToArgvW 经一段 C# 声明调用：PS 5.1 的 [IO.File] 没有"原子地替换已存在的文件"
# ——File.Replace 不接受空的备份名，File.Move 不覆盖已存在的目标。
if (-not ("Mt5DemoNative" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class Mt5DemoNative {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool MoveFileEx(string existingName, string newName, int flags);
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CommandLineToArgvW(string commandLine, out int count);
    [DllImport("kernel32.dll")]
    private static extern IntPtr LocalFree(IntPtr handle);
    // T245-b: the final path of a directory (expands 8.3 short names, resolves subst /
    // mapped drive letters, strips the \\?\ prefix). Opened read-only (desired access 0
    // with FILE_FLAG_BACKUP_SEMANTICS); the caller closes the handle.
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateFileW(string fileName, uint desiredAccess, uint shareMode,
        IntPtr securityAttributes, uint creationDisposition, uint flagsAndAttributes, IntPtr templateFile);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern uint GetFinalPathNameByHandleW(IntPtr handle,
        System.Text.StringBuilder buffer, uint bufferLength, uint flags);
    [DllImport("kernel32.dll")]
    public static extern bool CloseHandle(IntPtr handle);
    // Split a command line into argv the way Windows itself does (the same function the
    // supervisor's WindowsProcesses.snapshot uses).
    public static string[] SplitCommandLine(string commandLine) {
        int count;
        IntPtr array = CommandLineToArgvW(commandLine, out count);
        if (array == IntPtr.Zero) throw new ArgumentException("CommandLineToArgvW failed");
        try {
            string[] result = new string[count];
            for (int i = 0; i < count; i++)
                result[i] = Marshal.PtrToStringUni(Marshal.ReadIntPtr(array, i * IntPtr.Size));
            return result;
        } finally { LocalFree(array); }
    }
}
"@
}

function Write-TextAtomic([string]$path, [string]$text) {
    # $text 以 UTF-8 无 BOM 原子地落到 $path（见上）。失败时临时文件已清掉，异常上抛。
    $tmp = "{0}.{1}.{2}.tmp" -f $path, $PID, [guid]::NewGuid().ToString("N").Substring(0, 8)
    try {
        $bytes = $script:Utf8NoBom.GetBytes($text)
        $stream = New-Object IO.FileStream($tmp, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try {
            $stream.Write($bytes, 0, $bytes.Length)
            $stream.Flush($true)                  # 落盘再替换：掉电不留半截
        } finally { $stream.Close() }
        $moved = $false
        for ($attempt = 0; $attempt -lt 10 -and -not $moved; $attempt++) {
            # 1 = MOVEFILE_REPLACE_EXISTING，8 = MOVEFILE_WRITE_THROUGH
            $moved = [Mt5DemoNative]::MoveFileEx($tmp, $path, 9)
            if (-not $moved -and $attempt -lt 9) { Start-Sleep -Milliseconds 300 }
        }
        if (-not $moved) {
            throw ("原子替换失败（MoveFileEx，Win32 错误 {0}）：{1} 正被别的句柄占着，或者目标目录不可写。" -f [Runtime.InteropServices.Marshal]::GetLastWin32Error(), $path)
        }
    } catch {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        throw
    }
}

function Write-InstancesFile([string]$path, [array]$entries) {
    # 登记表整文件重写（调用方都在 instances.lock 临界区内；死项已被剔除），经原子替换落盘
    # （T226，Write-TextAtomic）。UTF-8 无 BOM，便于 demo_check 等工具直接 json.load。
    $obj = [ordered]@{ schema_version = 1; instances = @($entries) }
    Write-TextAtomic $path (($obj | ConvertTo-Json -Depth 5) + "`n")
}

function Invoke-VerifiedLifecycle([string]$action) {
    if ($DeploymentSha -notmatch '^[0-9a-f]{40}$') {
        throw "verified-tree-required: fixed DeploymentSha and explicit paths are required; legacy PID-only stop/replacement is disabled"
    }
    $lifecyclePython = Resolve-RepoPath $PythonExe
    if (-not (Test-Path -LiteralPath $lifecyclePython -PathType Leaf)) {
        throw "verified-tree-required: explicit PythonExe is missing"
    }
    $gatewayPath = $GatewayConfig
    if ([string]::IsNullOrWhiteSpace($gatewayPath)) {
        $gatewayPath = "config.json"
        if (-not (Test-Path (Resolve-RepoPath $gatewayPath)) -and (Test-Path (Resolve-RepoPath "gateway.json"))) {
            $gatewayPath = "gateway.json"
        }
    }
    $lifecycleArgs = @(
        "-u", (Join-Path $RepoRoot "scripts/live_supervisor.py"),
        "--directory", $RepoRoot, "--sha", $DeploymentSha,
        "--data-dir", (Resolve-RepoPath $DataDir),
        "--config-dir", (Resolve-RepoPath $ConfigDir),
        "--python", $lifecyclePython,
        "--gateway-config", (Resolve-RepoPath $gatewayPath),
        "--risk-config", (Resolve-RepoPath $RiskConfig),
        "--sessions-config", (Resolve-RepoPath $SessionsConfig),
        "--spread-model", (Resolve-RepoPath $SpreadModel),
        "--log-dir", (Resolve-RepoPath $LogDir), ("--" + $action)
    )
    $raw = & $lifecyclePython @lifecycleArgs
    $code = $LASTEXITCODE
    try { $result = ($raw -join "`n") | ConvertFrom-Json } catch { $result = $null }
    if ($code -ne 0 -or $null -eq $result -or $result.refused) {
        throw ("verified-tree-required: " + ($raw -join "`n"))
    }
    return $result
}

function Invoke-PythonFile([string]$source, [string[]]$pyArgs) {
    # T51/R9-I1：多行 Python 源码绝不作内联参数传给原生进程（PS5.1
    # 原生传参剥双引号，源码必坏）；写 $env:TEMP 随机名 .py（UTF-8 无
    # BOM）后按文件路径调用；try/finally 清理含失败路径。stdout 原样
    # 透传（赋值调用时即捕获），退出码存 $script:PyFileExit。
    $f = Join-Path ([IO.Path]::GetTempPath()) ("mt5demo-" + [guid]::NewGuid().ToString("N") + ".py")
    [IO.File]::WriteAllText($f, $source, $script:Utf8NoBom)
    try {
        & $script:PythonExeAbs $f @pyArgs
        $script:PyFileExit = $LASTEXITCODE
    } catch {
        $script:PyFileExit = 1
    } finally {
        Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue
    }
}

# ---- T224：风控配置的身份 ----
# 发布时选定的风控配置是部署树（脚本所在的仓库）里受跟踪的 config/risk.toml，日亏限额 500 美元；
# config/risk-demo.toml 也合法，限额 0.5 美元，只用于全平演练，拿它启动会在首轮触发 halt 和全平
# （O21-7）。现场给传入的文件现算一个哈希证明不了它是发布时选定的那一份——要和部署树 HEAD 里的
# blob 对上。比对口径同 scripts/t111b_prepare.py 对三个入口脚本的做法：不调用 git 的 clean/smudge
# 过滤器，结论不随 core.autocrlf 变。
#   工作副本的字节就是 blob 的字节 —— 同一份；
#   工作副本是不含 NUL 的合法 UTF-8、每一行都以 CRLF 结尾（检出时把 LF 统一换成 CRLF 的那一种），
#   还原成 LF 之后就是 blob —— 同一份；
#   内容有任何差别、混合行尾、单独的 CR —— 不是同一份。
# HEAD 那一份只用 git ls-tree 取编号（ASCII，经 PowerShell 的文本管道无损；blob 的内容不经过
# 管道，不受代码页影响）；工作副本的 git blob 编号在这里现算：sha1("blob " + 字节数 + NUL + 字节)。
# 核对不了（git 不在、不是 git 仓库、HEAD 里没有跟踪它、文件读不出）一律按核对未通过处理。

function Get-GitBlobId([byte[]]$bytes) {
    $header = [Text.Encoding]::ASCII.GetBytes("blob " + $bytes.Length + [char]0)
    $all = New-Object byte[] ($header.Length + $bytes.Length)
    [Array]::Copy($header, 0, $all, 0, $header.Length)
    [Array]::Copy($bytes, 0, $all, $header.Length, $bytes.Length)
    $sha1 = [Security.Cryptography.SHA1]::Create()
    try {
        return ([BitConverter]::ToString($sha1.ComputeHash($all)) -replace "-", "").ToLowerInvariant()
    } finally { $sha1.Dispose() }
}

function Get-Sha256Hex([byte[]]$bytes) {
    $sha256 = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha256.ComputeHash($bytes)) -replace "-", "").ToLowerInvariant()
    } finally { $sha256.Dispose() }
}

function Test-Utf8TextWithoutNul([byte[]]$raw) {
    if ([Array]::IndexOf($raw, [byte]0) -ge 0) { return $false }
    $strict = New-Object System.Text.UTF8Encoding($false, $true)
    try { [void]$strict.GetString($raw); return $true } catch { return $false }
}

function ConvertTo-LfIfUniformCrlf([byte[]]$raw) {
    # $raw 的每一行都以 CRLF 结尾（没有单独的 CR、也没有单独的 LF）时，返回把 CRLF 换成 LF
    # 之后的字节；否则返回 $null。逐字节做，不经文本解码——BOM 和非 ASCII 的字节原样保留。
    $lf = New-Object System.Collections.Generic.List[byte]
    $sawCrlf = $false
    for ($i = 0; $i -lt $raw.Length; $i++) {
        $b = $raw[$i]
        if ($b -eq 13) {
            if ($i + 1 -ge $raw.Length -or $raw[$i + 1] -ne 10) { return $null }
            $sawCrlf = $true
        } elseif ($b -eq 10) {
            if ($i -eq 0 -or $raw[$i - 1] -ne 13) { return $null }
            $lf.Add($b)
        } else {
            $lf.Add($b)
        }
    }
    if (-not $sawCrlf) { return $null }
    return ,$lf.ToArray()
}

function Assert-RiskConfigIdentity([string]$givenPath) {
    # $givenPath：-RiskConfig 解析后的绝对路径。核对通过：打印一行 [OK]（带文件 sha256 和 HEAD
    # blob），返回 $true。核对不了或不一致：打印 [X] 并记入失败项（调用方随即以 1 退出、零角色），
    # 返回 $false。
    $publishedRel = "config/risk.toml"
    $givenFull = $null
    $publishedFull = $null
    try {
        $givenFull = [IO.Path]::GetFullPath($givenPath)
        $publishedFull = [IO.Path]::GetFullPath((Join-Path $RepoRoot "config\risk.toml"))
    } catch { }
    if ([string]::IsNullOrWhiteSpace($givenFull) -or [string]::IsNullOrWhiteSpace($publishedFull)) {
        Assert-Ok $false ("风控配置身份核对未通过（risk-config-identity unverifiable）：-RiskConfig 的路径（{0}）或部署树的路径算不出规范的绝对路径。" -f $givenPath)
        return $false
    }
    if (-not [string]::Equals($givenFull, $publishedFull, [StringComparison]::OrdinalIgnoreCase)) {
        Assert-Ok $false ("风控配置身份核对未通过（risk-config-identity path）：-RiskConfig 必须就是部署树里的 {0}——收到 '{1}'，应是 '{2}'。risk-demo.toml（日亏限额 0.5 美元，只用于全平演练）和树外的副本都不能拿来启动：正式的那一份日亏限额 500 美元，换成 0.5 美元的会在首轮触发 halt 和全平（O21-7）。拒绝启动，不启动任何进程。" -f $publishedRel, $givenFull, $publishedFull)
        return $false
    }
    $raw = $null
    try { $raw = [IO.File]::ReadAllBytes($givenFull) } catch { }
    if ($null -eq $raw) {
        Assert-Ok $false ("风控配置身份核对未通过（risk-config-identity unverifiable）：{0} 读不出来。" -f $givenFull)
        return $false
    }
    $fileSha256 = Get-Sha256Hex $raw
    $treeLines = $null
    try {
        $treeLines = @(& git -C $RepoRoot ls-tree HEAD -- $publishedRel)
        if ($LASTEXITCODE -ne 0) { $treeLines = $null }
    } catch { $treeLines = $null }
    if ($null -eq $treeLines) {
        Assert-Ok $false ("风控配置身份核对未通过（risk-config-identity unverifiable）：读不到部署树 HEAD 里跟踪的 {0}（git -C <部署树> ls-tree HEAD -- {0} 没有成功：git 不在 PATH 里，或者脚本所在的目录不是 git 仓库）。发布时选定的那一份核对不了，就不启动。" -f $publishedRel)
        return $false
    }
    $headBlob = ""
    if ($treeLines.Count -eq 1) {
        $columns = ([string]$treeLines[0]).Split("`t")
        $meta = $columns[0].Split(" ")
        if ($columns.Length -eq 2 -and $meta.Length -eq 3 -and $meta[1] -eq "blob" -and
            $meta[0] -in @("100644", "100755") -and $columns[1] -eq $publishedRel) { $headBlob = $meta[2] }
    }
    if ([string]::IsNullOrWhiteSpace($headBlob)) {
        Assert-Ok $false ("风控配置身份核对未通过（risk-config-identity not-at-head）：部署树 HEAD 里没有把 {0} 当作普通文件跟踪（git ls-tree HEAD 的输出：{1}）。发布时选定的那一份核对不了，就不启动。" -f $publishedRel, ($treeLines -join " | "))
        return $false
    }
    $candidates = @((Get-GitBlobId $raw))
    $lf = ConvertTo-LfIfUniformCrlf $raw
    if ($null -ne $lf -and (Test-Utf8TextWithoutNul $raw)) { $candidates += (Get-GitBlobId $lf) }
    if ($candidates -contains $headBlob) {
        Write-Host ("  [OK] 风控配置身份核对（risk-config-identity）：-RiskConfig 就是部署树里的 {0}，内容和 HEAD 跟踪的那一份一致（HEAD blob {1}；文件 sha256={2}）——这个 sha256 照录进部署记录" -f $publishedRel, $headBlob, $fileSha256)
        return $true
    }
    Assert-Ok $false ("风控配置身份核对未通过（risk-config-identity content）：{0} 的工作副本和部署树 HEAD 跟踪的那一份不一致（文件 sha256={1}；HEAD blob {2}）。只有检出时的行尾转换（统一的 CRLF 对 LF 的 blob）算同一份，改过内容、混合行尾都不算。把它恢复成跟踪的那一份再来；拒绝启动，不启动任何进程。" -f $publishedRel, $fileSha256, $headBlob)
    return $false
}

# ---- T222：逐个核对角色完成一轮（取代固定的 Start-Sleep） ----
# 一个角色算"完成一轮"：心跳文件读得出；runner_alive 为真；心跳时刻新鲜，并且不早于
# 登记里那个启动器的启动时刻（留 2 秒容差）；写心跳的 pid 属于登记的启动器的进程树
# （启动器 pid 及其全部子孙——登记的是 venv 启动器，心跳是它起的解释器写的；子进程的
# 创建时刻早于父进程的链接是父 PID 被复用之前留下的，不算）。风控另要求心跳带
# risk_cycle_ok = true：本轮已成功读取账户并完成风控检查（等终端、断线降级、取数失败的
# 轮次写出来的心跳也新鲜，但不算就绪）。运行器另要求不是还在等交易终端时写的心跳
# （scripts/live_runner.py 的 wait_for_gateway 每轮也写 runner_alive 为真的心跳，只是
# last_error 是 waiting_for_terminal——那一轮没有走完）。进程表读不出来就是核对不了，
# 按未就绪处理。上限缺省 45 秒，比运行器自己的 60 秒短（见 -ReadinessTimeoutSec）。

function Get-RegistryEntry([string]$Kind, $MagicVal) {
    foreach ($e in $script:RegistryKept) {
        if ([string]$e.kind -ne $Kind) { continue }
        if ($Kind -eq "runner" -and [int]$e.magic -ne [int]$MagicVal) { continue }
        return $e
    }
    return $null
}

function Get-ProcessTable {
    # 进程表：@{ <pid> = @{ parent = <父 pid>; created = <创建时刻>; cmd = <命令行>; exe = <映像路径> } }；
    # 取不出来返回 $null。T222 的 Test-PidInTree 只看 parent / created；cmd / exe 是 T226 最终核对用的。
    try {
        $table = @{}
        foreach ($row in @(Get-CimInstance Win32_Process -ErrorAction Stop)) {
            $table[[int]$row.ProcessId] = @{ parent = [int]$row.ParentProcessId; created = $row.CreationDate;
                cmd = [string]$row.CommandLine; exe = [string]$row.ExecutablePath }
        }
        return $table
    } catch { return $null }
}

function Test-PidInTree($Table, [int]$Root, [DateTimeOffset]$RootStarted, [int]$Member) {
    # $Member 是 $Root 自己或它的子孙才算。$Root 的创建时刻要和登记的启动时刻对得上
    # （相差不超过 1 秒）：对不上就是那个 PID 上已经是别的进程。
    $rootRow = $Table[$Root]
    if ($null -eq $rootRow -or $null -eq $rootRow.created) { return $false }
    $rootCreated = ([DateTime]$rootRow.created).ToUniversalTime()
    if ([math]::Abs(($rootCreated - $RootStarted.UtcDateTime).TotalSeconds) -gt 1) { return $false }
    $children = @{}
    foreach ($procId in @($Table.Keys)) {
        $row = $Table[$procId]
        $parentRow = $Table[[int]$row.parent]
        if ($null -eq $parentRow -or $null -eq $row.created -or $null -eq $parentRow.created) { continue }
        if (([DateTime]$row.created) -lt ([DateTime]$parentRow.created)) { continue }
        $parent = [int]$row.parent
        if (-not $children.ContainsKey($parent)) { $children[$parent] = New-Object System.Collections.ArrayList }
        [void]$children[$parent].Add($procId)
    }
    $seen = @($Root)
    $queue = New-Object System.Collections.Generic.Queue[int]
    $queue.Enqueue($Root)
    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        if ($current -eq $Member) { return $true }
        if ($children.ContainsKey($current)) {
            foreach ($kid in $children[$current]) {
                if ($seen -notcontains $kid) { $seen += $kid; $queue.Enqueue([int]$kid) }
            }
        }
    }
    return $false
}

function Get-RoleReadiness([string]$Kind, $Entry, [string]$LiveDir, [ref]$Table) {
    # 返回空字符串 = 就绪；否则是没就绪的原因（写进启动失败的输出里）。进程表只在
    # 心跳其余各项都过了之后才取（一次 CIM 查询要一两秒），同一轮里几个角色共用一份。
    if ($null -eq $Entry) { return "no registry entry" }
    $key = if ($Kind -eq "runner") { [string]$Entry.magic } else { $Kind }
    $path = Join-Path $LiveDir ("heartbeat-{0}.json" -f $key)
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return "heartbeat missing" }
    try { $doc = Get-Content -Raw -Encoding UTF8 -LiteralPath $path | ConvertFrom-Json } catch { return "heartbeat unreadable" }
    if (-not ($doc.runner_alive -is [bool] -and $doc.runner_alive)) { return "runner_alive is not true" }
    # 运行器还在等交易终端时写的心跳也是 runner_alive 为真、很新，可那一轮没有走完，不算完成一轮
    if ($Kind -eq "runner" -and [string]$doc.last_error -eq "waiting_for_terminal") { return "runner still waiting for the terminal" }
    $ts = [DateTimeOffset]::MinValue
    if (-not [DateTimeOffset]::TryParse([string]$doc.ts, [Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::None, [ref]$ts)) { return "heartbeat ts unreadable" }
    $age = ((Get-Date).ToUniversalTime() - $ts.UtcDateTime).TotalSeconds
    if ($age -lt -2 -or $age -gt 120) { return ("heartbeat not fresh (age {0:N1}s)" -f $age) }
    $started = [DateTimeOffset]::MinValue
    if (-not [DateTimeOffset]::TryParse([string]$Entry.started_utc, [Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::None, [ref]$started)) { return "registry started_utc unreadable" }
    if (($ts.UtcDateTime - $started.UtcDateTime).TotalSeconds -lt -2) { return "heartbeat predates the launcher start" }
    if ($Kind -eq "risk" -and -not ($doc.risk_cycle_ok -is [bool] -and $doc.risk_cycle_ok)) { return "risk cycle not completed" }
    $writer = 0
    if (-not [int]::TryParse([string]$doc.pid, [ref]$writer) -or $writer -le 0) { return "heartbeat pid missing" }
    $launcher = 0
    if (-not [int]::TryParse([string]$Entry.pid, [ref]$launcher) -or $launcher -le 0) { return "registry launcher pid missing" }
    if ($null -eq $Table.Value) { $Table.Value = Get-ProcessTable }
    if ($null -eq $Table.Value) { return "process table unavailable" }
    if (-not (Test-PidInTree $Table.Value $launcher $started $writer)) { return "heartbeat pid not in the launcher process tree" }
    return ""
}

function Wait-RolesReady([string]$Stage, $Roles, [string]$LiveDir) {
    # $Roles：@( @{ kind = "runner" | "risk"; key = <magic 或 "risk">; entry = <登记项> } … )。
    # 每秒查一次；全部就绪返回 $true。到上限还没齐：逐个点名没就绪的角色，返回 $false
    # ——调用方以非零退出，不停任何进程（保留现场）。
    $pending = @($Roles)
    $limit = $ReadinessTimeoutSec
    $deadline = ((Get-Date).ToUniversalTime()).AddSeconds($limit)
    Write-Host ("等待{0}完成一轮（每秒核对一次，上限 {1} 秒）……" -f $Stage, $limit)
    $table = $null
    while ($pending.Count -gt 0) {
        $table = $null
        $still = New-Object System.Collections.ArrayList
        foreach ($role in $pending) {
            $label = if ($role.kind -eq "runner") { "{0} {1}" -f $role.kind, $role.key } else { $role.kind }
            $reason = Get-RoleReadiness $role.kind $role.entry $LiveDir ([ref]$table)
            if ($reason -eq "") {
                Write-Host ("  [OK] role-ready {0}" -f $label)
            } else {
                [void]$still.Add($role)
            }
        }
        $pending = @($still)
        if ($pending.Count -eq 0) { return $true }
        if ((Get-Date).ToUniversalTime() -ge $deadline) { break }
        Start-Sleep -Seconds 1
    }
    foreach ($role in $pending) {
        $label = if ($role.kind -eq "runner") { "{0} {1}" -f $role.kind, $role.key } else { $role.kind }
        $reason = Get-RoleReadiness $role.kind $role.entry $LiveDir ([ref]$table)
        Write-Host ("× role-not-ready {0}：{1} 秒内没有完成一轮（{2}）——启动失败：不停止任何进程（保留现场），本次启动不计为成功。" -f $label, $limit, $reason) -ForegroundColor Red
    }
    return $false
}

# ---- T226：宣布部署完成之前的最终核对 ----
# 拿到 PID、登记成功、四个角色都能工作，是三个不同的时刻。T222 的逐个核对只保证"起下一个角色之前，前面的
# 角色完成了那一轮"；最后一个角色（对账）起来之后，过去就直接写运行窗。这里对登记的全部角色（本次新起的和
# 因存活而跳过的）在 instances.lock 内再核对一遍，口径同 scripts/live_supervisor.py 的 verified_tree 和
# supervise() 的健康判定——启动器宣布"完成"的状态，就是 supervisor 稍后认的状态：
#   · 进程树：启动器 PID 还在，创建时刻和登记的相差不超过 1 秒（对不上就是 PID 已被别的进程复用），命令行
#     和登记的 argv 一致；它的后代里，系统自己的 conhost（<SystemRoot>\System32\conhost.exe，下面没有别的
#     进程）不算，其余每一个都必须是 Python 映像、命令行首项是自己的映像、其余各项和登记的一致（venv 启动器
#     起的解释器就是这种形状）；别的东西（terminal64.exe 之类）一律算不对；子进程创建早于父进程的链接不算；
#   · 心跳（T222 的 Get-RoleReadiness 原样再用）：读得出、runner_alive 为真、新鲜、不早于登记的启动时刻、
#     写心跳的 pid 在登记的树里；运行器不是还在等终端的那一轮；风控带 risk_cycle_ok；另外心跳里的
#     deployment_sha 必须就是本次部署的；
#   · 对账：心跳带 reconcile_clean=true（scripts/live_reconcile.py 的成功轮），并且本次配置的每个 magic 的
#     expected-<magic>.json 都读得出、magic 对得上——对账只对读到的意图判 clean，少一个文件它不会报错。
# 每秒核对一次，上限同 -ReadinessTimeoutSec。到上限还有没通过的：逐个点名角色和那一条，启动失败。

function Get-ChildMap($Table) {
    # @{ <父 pid> = @(子 pid …) }。子进程的创建时刻早于父进程的链接不算：那是父 PID 被复用之前留下的
    $map = @{}
    foreach ($procId in @($Table.Keys)) {
        $row = $Table[$procId]
        $parentRow = $Table[[int]$row.parent]
        if ($null -eq $parentRow -or $null -eq $row.created -or $null -eq $parentRow.created) { continue }
        if (([DateTime]$row.created) -lt ([DateTime]$parentRow.created)) { continue }
        $parent = [int]$row.parent
        if (-not $map.ContainsKey($parent)) { $map[$parent] = New-Object System.Collections.ArrayList }
        [void]$map[$parent].Add([int]$procId)
    }
    return $map
}

function Split-CommandLine([string]$commandLine) {
    # 进程的命令行 → argv（string[]）；空的或拆不了的返回 $null
    if ([string]::IsNullOrWhiteSpace($commandLine)) { return $null }
    try { return ,([Mt5DemoNative]::SplitCommandLine($commandLine)) } catch { return $null }
}

function Test-SameArgv($actual, [object[]]$expected, [bool]$skipFirst) {
    # 口径同 live_supervisor._argv_matches：各项要么逐字相等（区分大小写——PowerShell 的 -eq 对字符串不分
    # 大小写，所以用 -ceq），要么都是绝对路径、规范之后相等（忽略大小写，同那边的 canonical）。
    # $skipFirst：解释器的命令行首项是它自己的映像路径，可以和登记的首项（启动器的路径）不同。
    if ($null -eq $actual) { return $false }
    $left = @($actual)
    if ($left.Count -ne $expected.Count) { return $false }
    for ($i = 0; $i -lt $expected.Count; $i++) {
        if ($skipFirst -and $i -eq 0) { continue }
        $a = [string]$left[$i]
        $b = [string]$expected[$i]
        if ($a -ceq $b) { continue }
        $samePath = $false
        try {
            if ([IO.Path]::IsPathRooted($a) -and [IO.Path]::IsPathRooted($b)) {
                $samePath = [string]::Equals([IO.Path]::GetFullPath($a), [IO.Path]::GetFullPath($b),
                    [StringComparison]::OrdinalIgnoreCase)
            }
        } catch { }
        if (-not $samePath) { return $false }
    }
    return $true
}

function Test-ConsoleLeaf([int]$ProcId, $Row, $Table) {
    # 系统自己的 conhost（映像是 <SystemRoot>\System32\conhost.exe）而且下面没有别的进程——supervisor 的
    # _console_leaf。别的后代一律不算：一个不被核对的进程既不进结果，也不能被当成登记的角色
    $root = [string]$env:SystemRoot
    if ([string]::IsNullOrWhiteSpace($root) -or [string]::IsNullOrWhiteSpace([string]$Row.exe)) { return $false }
    $same = $false
    try {
        $same = [string]::Equals([IO.Path]::GetFullPath([string]$Row.exe),
            [IO.Path]::GetFullPath((Join-Path $root "System32\conhost.exe")), [StringComparison]::OrdinalIgnoreCase)
    } catch { }
    if (-not $same) { return $false }
    foreach ($otherId in @($Table.Keys)) {
        $other = $Table[$otherId]
        if ([int]$other.parent -ne $ProcId -or $otherId -eq $ProcId -or
            $null -eq $other.created -or $null -eq $Row.created) { continue }
        if (([DateTime]$other.created) -ge ([DateTime]$Row.created)) { return $false }
    }
    return $true
}

function Get-RegisteredTree($Entry, $Table, [object[]]$Argv) {
    # 登记项 $Entry（pid / started_utc）在进程表 $Table 里的进程树核对。返回
    # @{ issues = @(没通过的各条)；pids = @(树里的启动器和解释器的 pid) }，issues 为空 = 树是完整的。
    $issues = New-Object System.Collections.ArrayList
    $pids = New-Object System.Collections.ArrayList
    $launcher = [int]$Entry.pid
    $started = [DateTimeOffset]::MinValue
    if (-not [DateTimeOffset]::TryParse([string]$Entry.started_utc, [Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::None, [ref]$started)) {
        [void]$issues.Add("registry started_utc unreadable")
        return @{ issues = $issues.ToArray(); pids = $pids.ToArray() }
    }
    $root = $Table[$launcher]
    if ($null -eq $root -or $null -eq $root.created) {
        [void]$issues.Add(("启动器 PID {0} 不在进程表里（整棵树已经退出）" -f $launcher))
        return @{ issues = $issues.ToArray(); pids = $pids.ToArray() }
    }
    $rootCreated = ([DateTime]$root.created).ToUniversalTime()
    if ([math]::Abs(($rootCreated - $started.UtcDateTime).TotalSeconds) -gt 1) {
        [void]$issues.Add(("启动器 PID {0} 上已经是别的进程（创建时刻 {1}，登记的是 {2}）" -f
            $launcher, $rootCreated.ToString("o"), $started.ToString("o")))
        return @{ issues = $issues.ToArray(); pids = $pids.ToArray() }
    }
    if (-not (Test-SameArgv (Split-CommandLine $root.cmd) $Argv $false)) {
        [void]$issues.Add(("启动器 PID {0} 的命令行和登记的不一致" -f $launcher))
        return @{ issues = $issues.ToArray(); pids = $pids.ToArray() }
    }
    [void]$pids.Add($launcher)
    $children = Get-ChildMap $Table
    $seen = @($launcher)
    $queue = New-Object System.Collections.Generic.Queue[int]
    $queue.Enqueue($launcher)
    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        if (-not $children.ContainsKey($current)) { continue }
        foreach ($kid in @($children[$current])) {
            if ($seen -contains $kid) { continue }
            $seen += $kid
            $queue.Enqueue([int]$kid)
            $row = $Table[[int]$kid]
            if (Test-ConsoleLeaf ([int]$kid) $row $Table) { continue }
            $image = ""
            try { $image = [IO.Path]::GetFileName([string]$row.exe).ToLowerInvariant() } catch { }
            if ([string]::IsNullOrWhiteSpace($image) -or $image -notin @("python.exe", "pythonw.exe", "python", "python3")) {
                [void]$issues.Add(("启动器 PID {0} 的进程树里有不是 Python 的进程：PID {1}（映像 {2}，父 PID {3}）" -f
                    $launcher, $kid, [string]$row.exe, $current))
                continue
            }
            $kidArgv = Split-CommandLine $row.cmd
            if (-not (Test-SameArgv $kidArgv $Argv $true)) {
                [void]$issues.Add(("解释器 PID {0} 的命令行和登记的不一致（启动器 PID {1}）" -f $kid, $launcher))
                continue
            }
            $sameImage = $false
            try {
                $sameImage = [string]::Equals([IO.Path]::GetFullPath([string]$kidArgv[0]),
                    [IO.Path]::GetFullPath([string]$row.exe), [StringComparison]::OrdinalIgnoreCase)
            } catch { }
            if (-not $sameImage) {
                [void]$issues.Add(("解释器 PID {0} 的映像（{1}）和命令行首项（{2}）不一致" -f $kid, [string]$row.exe, [string]$kidArgv[0]))
                continue
            }
            [void]$pids.Add([int]$kid)
        }
    }
    return @{ issues = $issues.ToArray(); pids = $pids.ToArray() }
}

function Test-IntentFile([string]$Path, $Magic) {
    # 目标意图 expected-<magic>.json：在、读得出、magic 是这个 magic 的（新格式；字段同 mt5live.reconcile 的 Intent）
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try { $doc = Get-Content -Raw -Encoding UTF8 -LiteralPath $Path | ConvertFrom-Json } catch { return $false }
    if ($null -eq $doc -or $doc -is [array]) { return $false }
    $magic = 0
    return ([int]::TryParse([string]$doc.magic, [ref]$magic) -and $magic -eq [int]$Magic)
}

function Get-RoleDeployIssues([string]$Kind, $Entry, [string]$LiveDir, $Table, $Magics) {
    # 最终核对里一个角色的各条：逐条输出没通过的（一条也没有 = 通过）。调用方用 @(...) 接。$Table 是
    # Get-ProcessTable 的进程表。
    if ($null -eq $Entry) { return "no registry entry" }
    $key = if ($Kind -eq "runner") { [string]$Entry.magic } else { $Kind }
    $issues = New-Object System.Collections.ArrayList
    $tree = Get-RegisteredTree $Entry $Table @($Entry.argv)
    foreach ($issue in @($tree.issues)) { [void]$issues.Add($issue) }
    $reason = Get-RoleReadiness $Kind $Entry $LiveDir ([ref]$Table)
    if ($reason -ne "") { [void]$issues.Add($reason) }
    $doc = $null
    try { $doc = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $LiveDir ("heartbeat-{0}.json" -f $key)) | ConvertFrom-Json } catch { }
    if ($null -ne $doc -and [string]$doc.deployment_sha -ne $DeploymentSha) {
        $mine = $(if ([string]::IsNullOrEmpty($DeploymentSha)) { "空" } else { $DeploymentSha })
        [void]$issues.Add(("心跳里的 deployment_sha（{0}）不是本次部署的（{1}）" -f [string]$doc.deployment_sha, $mine))
    }
    if ($Kind -eq "reconcile") {
        if ($null -eq $doc -or -not ($doc.reconcile_clean -is [bool] -and $doc.reconcile_clean)) {
            [void]$issues.Add("对账还没有报告 reconcile_clean=true（没有完成一轮没有差分、意图都是 confirmed 的对账）")
        }
        foreach ($magic in @($Magics)) {
            if (-not (Test-IntentFile (Join-Path $LiveDir ("expected-{0}.json" -f $magic)) $magic)) {
                [void]$issues.Add(("对账还没见到 magic {0} 的目标意图：expected-{0}.json 不在或读不出" -f $magic))
            }
        }
    }
    return $issues.ToArray()
}

function Get-RoleLabel($Role) {
    if ([string]$Role.kind -eq "runner") { return "{0} {1}" -f $Role.kind, $Role.key }
    return [string]$Role.kind
}

function Get-RoleIssuesNow($Role, [string]$LiveDir, $Table, $Magics) {
    # 一个角色在这一刻的各条（空数组 = 通过）；进程表取不到就是一条"process table unavailable"
    if ($null -eq $Table) { return @("process table unavailable") }
    return @(Get-RoleDeployIssues $Role.kind $Role.entry $LiveDir $Table $Magics)
}

function Wait-DeploymentReady($Roles, [string]$LiveDir, $Magics) {
    # $Roles：@( @{ kind = "runner" | "risk" | "reconcile"; key = <magic 或角色名>; entry = <登记项> } … )。
    # 每秒查一次；每个角色都通过之后，再对全部角色整查一遍（同一张进程表、同一刻），这一遍也全过才返回
    # $true——"全部通过"说的是最后一刻四个都对，不是各自在窗口里某一刻对过（对账要是拖上几十秒，最早
    # 过的运行器在这几十秒里死掉，光看各过的各的是发现不了的）。到上限还没齐：逐个点名没通过的角色和那一条，
    # 返回 $false——调用方按启动失败处置（不停任何进程、写 killSwitch、非零退出）。
    $limit = $ReadinessTimeoutSec
    $deadline = ((Get-Date).ToUniversalTime()).AddSeconds($limit)
    Write-Host ("宣布部署完成之前的最终核对（逐个角色，每秒一次，上限 {0} 秒）……" -f $limit)
    $pending = @($Roles)
    $last = @{}
    while ($pending.Count -gt 0) {
        $table = Get-ProcessTable
        $still = New-Object System.Collections.ArrayList
        foreach ($role in $pending) {
            $label = Get-RoleLabel $role
            $reasons = @(Get-RoleIssuesNow $role $LiveDir $table $Magics)
            $last[$label] = $reasons
            if ($reasons.Count -eq 0) {
                $tree = Get-RegisteredTree $role.entry $table @($role.entry.argv)
                $workers = @($tree.pids | Where-Object { $_ -ne [int]$role.entry.pid })
                if ($workers.Count -gt 0) {
                    Write-Host ("  [OK] deploy-ready {0}（启动器 PID {1}，解释器 PID {2}）" -f $label, $role.entry.pid, ($workers -join "、"))
                } else {
                    Write-Host ("  [OK] deploy-ready {0}（PID {1}）" -f $label, $role.entry.pid)
                }
            } else {
                [void]$still.Add($role)
            }
        }
        $pending = @($still)
        if ($pending.Count -eq 0) {
            # 各自都过了：同一刻再整查一遍全部角色（新取一张进程表）
            $table = Get-ProcessTable
            $again = New-Object System.Collections.ArrayList
            $whyAgain = New-Object System.Collections.ArrayList
            foreach ($role in @($Roles)) {
                $label = Get-RoleLabel $role
                $reasons = @(Get-RoleIssuesNow $role $LiveDir $table $Magics)
                $last[$label] = $reasons
                if ($reasons.Count -gt 0) {
                    [void]$again.Add($role)
                    [void]$whyAgain.Add(("{0}（{1}）" -f $label, ((@($reasons) | ForEach-Object { [string]$_ }) -join "；")))
                }
            }
            if ($again.Count -eq 0) { return $true }
            Write-Host ("  [!] 各自都通过之后再整查一遍，{0} 又没过——继续核对，到上限仍不过就报启动失败。" -f ($whyAgain -join "、")) -ForegroundColor Yellow
            $pending = @($again)
        }
        if ((Get-Date).ToUniversalTime() -ge $deadline) { break }
        Start-Sleep -Seconds 1
    }
    foreach ($role in $pending) {
        $label = Get-RoleLabel $role
        $why = (@($last[$label]) | ForEach-Object { [string]$_ }) -join "；"
        Write-Host ("× deploy-not-ready {0}：{1} 秒内没有通过最终核对（{2}）——启动失败：不停止任何进程（保留现场），本次启动不计为成功。" -f
            $label, $limit, $why) -ForegroundColor Red
    }
    return $false
}

# ---- T225：全新启动的判定和残留控制文件 ----
# "全新"不只看有没有活的 PID：<DataDir>\live 里没有登记，并且本次配置的 magic 都没有待恢复的执行
# 日志条目，才是全新启动（已有的登记哪怕进程都已经退出，也是恢复 / 重启路径）。这里只看执行日志的
# 未决项，口径同执行器的 _journal_refresh（src/mt5live/executor.py）：一个决策的状态是
# pending → sent → unknown → confirmed / rejected 的流水，最后一行之后还没有终态的就是待恢复的
# （pending / sent / unknown）；不是 JSON 对象、缺 decision_id / status 的行是撕裂行（执行器记成
# torn@<行号>，按 unknown 处理）。整个文件读不出来是另一回事：核实不了有没有待恢复的条目，判不了
# 是不是全新启动——调用方拒绝启动（评审 S1）。按恢复路径放过去的话，验空和残留核对两项都不做；而
# 执行器自己遇到这种情况（os.path.getsize 失败）会当成没有日志，拦不住任何东西。只读：不改任何日志。

function ConvertTo-JournalText($value) {
    # 执行器写的是 str(rec.get("decision_id") or "")：没有值、False、0 都算空，别的转成字符串
    if ($null -eq $value) { return "" }
    $text = [string]$value
    if ($value -isnot [string] -and $text -in @("", "0", "False")) { return "" }
    return $text
}

function Get-UnsettledJournal([string]$Path) {
    # 返回 $null：没有待恢复的条目（文件不存在，或者每个决策都已经有终态、也没有撕裂行）。
    # 否则返回 @{ Unreadable = …; Summary = … }：Summary 是一段说明（如 "pending 1、撕裂/损坏行 1"）；
    # 整个文件读不出来时 Unreadable 是 $true，Summary 是 "读不出来"。
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $finals = @{}
    $undecided = @{}
    $torn = 0
    $unreadable = $false
    try {
        foreach ($line in [IO.File]::ReadLines($Path, [Text.Encoding]::UTF8)) {
            if ([string]::IsNullOrWhiteSpace($line)) { continue }
            $did = ""
            $status = ""
            try {
                $rec = $line | ConvertFrom-Json
                if ($null -ne $rec -and $rec -isnot [array]) {
                    $did = ConvertTo-JournalText $rec.decision_id
                    $status = ConvertTo-JournalText $rec.status
                }
            } catch { }
            if ($did -eq "" -or $status -eq "") { $torn++; continue }
            if ($status -eq "pending" -and -not $finals.ContainsKey($did)) {
                $undecided[$did] = "pending"
            } elseif ($status -in @("sent", "unknown") -and $undecided.ContainsKey($did)) {
                $undecided[$did] = $status
            } elseif ($status -in @("confirmed", "rejected")) {
                $finals[$did] = $status
                $undecided.Remove($did)
            }
        }
    } catch { $unreadable = $true }
    $parts = @()
    foreach ($state in @("pending", "sent", "unknown")) {
        $n = @($undecided.Values | Where-Object { $_ -eq $state }).Count
        if ($n -gt 0) { $parts += ("{0} {1}" -f $state, $n) }
    }
    if ($torn -gt 0) { $parts += ("撕裂/损坏行 {0}" -f $torn) }
    if ($unreadable) { $parts += "读不出来" }
    if ($parts.Count -eq 0) { return $null }
    return @{ Unreadable = [bool]$unreadable; Summary = ($parts -join "、") }
}

function Get-FreshStartResidue([string]$LiveDir, $Entries, $Magics) {
    # 全新启动的 live 目录里不该有的东西：找到几项返回几项（字符串，一项一行）；目录读不出来也算一项
    # （fail-closed）。只看名字，不改动任何文件。$Entries 是 instances.json 解析出的登记：条目非空
    # 按判定已经走了恢复 / 重启路径，到不了这里；留着这一条是判定被改坏时登记仍然拦得住。
    # $Magics 是本次配置的 magic（心跳文件那一条要靠它分"本次配置的"和"别的 magic 的"）。
    # 调用方用 @(...) 接：没有残留时这里不输出任何东西，接到的就是空数组。
    $found = New-Object System.Collections.ArrayList
    if (@($Entries).Count -gt 0) { [void]$found.Add(("instances.json 里有 {0} 条登记" -f @($Entries).Count)) }
    $names = @()
    try {
        $names = @(Get-ChildItem -LiteralPath $LiveDir -Force -ErrorAction Stop | ForEach-Object { $_.Name })
    } catch {
        [void]$found.Add(("{0} 列不出来（{1}）" -f $LiveDir, $_.Exception.Message))
        return $found.ToArray()
    }
    foreach ($name in @("halt.json", "halt-risk-veto.json", "killSwitch")) {
        if ($names -contains $name) { [void]$found.Add($name) }
    }
    # 全局的 pause.json 和分 magic 的 pause-<magic>.json（哪个 magic 的都算：风控进程按 pause-*.json 通配）
    foreach ($pause in @($names | Where-Object { $_ -eq "pause.json" -or $_ -like "pause-*.json" } | Sort-Object)) {
        [void]$found.Add($pause)
    }
    # 对账阻断 reconcile-block-<magic>.json：闸门每次开仓都读它、存在即挡该 magic 的开仓
    # （src/mt5live/reconcile.py、gate.py）——和 pause-<magic>.json 是同一件事的两个文件，哪个 magic 的都算
    foreach ($block in @($names | Where-Object { $_ -like "reconcile-block-*.json" } | Sort-Object)) {
        [void]$found.Add($block)
    }
    # 心跳文件。风控进程每一轮读的是 live 目录下全部 heartbeat-<数字>.json 和旧版单文件 heartbeat.json
    # （src/mt5live/monitor.py 的 heartbeat_files），不看登记：没有人再去更新的那一份，在新的风控第一轮
    # 就是超时——它一上来就写 halt.json，角色起来之后才停。本次配置的 magic 的心跳会被刚启动的运行器
    # 在第一轮覆盖掉（T222：运行器完成一轮之后才起风控），不算；别的 magic 的和旧版单文件没有人覆盖，算。
    if ($names -contains "heartbeat.json") {
        [void]$found.Add("heartbeat.json（旧版单文件心跳——风控第一轮见到就写 halt.json）")
    }
    foreach ($beat in @($names | Where-Object { $_ -like "heartbeat-*.json" } | Sort-Object)) {
        if ($beat -match '^heartbeat-(\d+)\.json$') {
            $beatMagic = [long]0
            if ([long]::TryParse($Matches[1], [ref]$beatMagic) -and (@($Magics) -contains $beatMagic)) {
                continue
            }
            [void]$found.Add(("{0}（不在本次配置里的 magic 的心跳文件——风控第一轮见到就写 halt.json）" -f $beat))
        }
    }
    $commandsDir = Join-Path $LiveDir "commands"
    if (Test-Path -LiteralPath $commandsDir -PathType Container) {
        $cmdNames = @()
        try {
            $cmdNames = @(Get-ChildItem -LiteralPath $commandsDir -Force -ErrorAction Stop | ForEach-Object { $_.Name })
        } catch {
            [void]$found.Add(("commands 目录列不出来（{0}）" -f $_.Exception.Message))
        }
        if ($cmdNames -contains "flatten.json") {
            # 活动（未归档）的全平指令。读不出的也按残留处理：执行器把读不出的指令当成"要全平"
            # （src/mt5live/commands.py 的 read_flatten → CommandUnreadableError，执行器照样全平）。
            $state = "读不出/不是合法的全平指令——执行器会按""要全平""处理"
            try {
                $doc = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $commandsDir "flatten.json") -ErrorAction Stop | ConvertFrom-Json
                if ($null -ne $doc -and $doc -isnot [array] -and
                    -not [string]::IsNullOrWhiteSpace([string]$doc.id) -and
                    -not [string]::IsNullOrWhiteSpace([string]$doc.reason) -and
                    -not [string]::IsNullOrWhiteSpace([string]$doc.ts)) {
                    $state = ("活动全平指令（id {0}，原因：{1}）" -f $doc.id, $doc.reason)
                }
            } catch { }
            [void]$found.Add(("commands\flatten.json——{0}" -f $state))
        }
        # 全平指令的确认残件：风控归档后不该再有活动的 ack
        foreach ($ack in @($cmdNames | Where-Object { $_ -like "flatten.ack-*" } | Sort-Object)) {
            [void]$found.Add(("commands\{0}" -f $ack))
        }
    }
    return $found.ToArray()
}

# ---- T245：PaperSoak 的恢复路径（角色已死、原目录仍有旧登记） ----
# 2026-12-01 生产事故：三角色被外部结束后，原载体重启被"登记非空且无 -DeploymentSha"拒绝，
# 而 PaperSoak 拒收 -DeploymentSha——候选从此不能重启。裁决（选 (3)）：不移走任何文件、
# 不绕过检查，按 D118 补一条能处理旧登记的受支持恢复路径。两条出路，其余一律拒绝：
#   · 显式收编（-AdoptDeadRegistry '<原因>'）：逐条核 mode/data_dir/deployment_dir 与本次
#     一致、runner 的 magic 在本次配置里、整棵树确证不在；全部通过才把整份 instances.json
#     原样归档，再走 T225 的全新启动路径；
#   · 验证身份恢复（不需要开关）：登记全部带 verified_identity 且与本次一致 + 整棵树确证
#     不在 → 同样归档后全新启动。
# 旧登记的拒因一行（verified-tree-required: legacy entries …）逐字节保留——事故预检捕获的
# 就是它。拒绝原因全部走 Write-Host（包装脚本的信息流捕获是另一项待办）。

function Get-EntryLabel($Entry) {
    if ([string]$Entry.kind -eq "runner") { return ("runner {0}" -f $Entry.magic) }
    return [string]$Entry.kind
}

function Test-SamePath([string]$a, [string]$b) {
    # 规范绝对路径之后忽略大小写的判等（口径同 Test-SameArgv 的路径分支）；空串/算不出 = 不同
    try {
        if ([string]::IsNullOrWhiteSpace($a) -or [string]::IsNullOrWhiteSpace($b)) { return $false }
        return [string]::Equals([IO.Path]::GetFullPath($a), [IO.Path]::GetFullPath($b),
            [StringComparison]::OrdinalIgnoreCase)
    } catch { return $false }
}

function Get-FinalPath([string]$Path) {
    # 路径的最终形态（T245-b）：打得开句柄就走 GetFinalPathNameByHandleW——展开 8.3 短名、
    # 解析 subst/映射盘符、剥 \\?\ 前缀；打不开退回词法规范化（GetFullPath）。两者都失败
    # 返回 $null。只读（DesiredAccess=0 + FILE_FLAG_BACKUP_SEMANTICS），不改动任何文件。
    # 目录和文件都打得开；幸存者判定靠它把不同拼写的同一目录归一到同一个串。
    if ([string]::IsNullOrWhiteSpace($Path)) { return $null }
    $lexical = $null
    try { $lexical = [IO.Path]::GetFullPath($Path).TrimEnd('\').ToLowerInvariant() } catch { return $null }
    try {
        $handle = [Mt5DemoNative]::CreateFileW([IO.Path]::GetFullPath($Path), 0, 7,
            [IntPtr]::Zero, 3, 0x02000000, [IntPtr]::Zero)
        if ($handle -eq [IntPtr](-1)) { return $lexical }
        try {
            $length = 1024
            while ($true) {
                $buffer = New-Object System.Text.StringBuilder ($length + 1)
                $written = [Mt5DemoNative]::GetFinalPathNameByHandleW($handle, $buffer, ($length + 1), 0)
                if ($written -eq 0) { return $lexical }
                if ($written -le $length) {
                    $final = $buffer.ToString(0, $written)
                    if ($final.StartsWith('\\?\UNC\')) { $final = $final.Substring(8) }
                    elseif ($final.StartsWith('\\?\')) { $final = $final.Substring(4) }
                    return $final.TrimEnd('\').ToLowerInvariant()
                }
                $length = $written
            }
        } finally { [void][Mt5DemoNative]::CloseHandle($handle) }
    } catch { return $lexical }
}

function Test-VerifiedIdentityDirs($Entry, [string]$DataDir, [string]$DeployDir) {
    # verified_identity 里除 tree_head 之外的分量与本次是否一致（T245-b）。"" = 一致；否则
    # 是原因。目录或模式自相矛盾在显式收编（授权旧 tree_head 的换代）时也必须拒绝——
    # 显式授权的只是"换提交代次"，不是"换目录/换模式"。
    $vi = $Entry.verified_identity
    if ($null -eq $vi) { return "" }
    if (-not (Test-SamePath $vi.deployment_dir $DeployDir)) {
        return ("deployment_dir 不一致（登记的是 '{0}'，本次是 '{1}'）——嵌套身份自相矛盾" -f [string]$vi.deployment_dir, $DeployDir)
    }
    if (-not (Test-SamePath $vi.data_dir $DataDir)) {
        return ("data_dir 不一致（登记的是 '{0}'，本次是 '{1}'）——嵌套身份自相矛盾" -f [string]$vi.data_dir, $DataDir)
    }
    if ([string]$vi.mode -cne "PaperSoak") {
        return ("mode 不是 PaperSoak（登记的是 '{0}'）——嵌套身份自相矛盾" -f [string]$vi.mode)
    }
    return ""
}

function Test-VerifiedIdentity($Entry, [string]$TreeHead, [string]$DataDir, [string]$DeployDir) {
    # 登记的 verified_identity 与本次调用是否一致（T245）。"" = 一致；否则是原因（逐条点名）。
    # 目录/模式先核（T245-b），再核 tree_head。
    $vi = $Entry.verified_identity
    if ($null -eq $vi) { return "登记没有 verified_identity：本版之前的旧登记（T245）" }
    $whyDirs = Test-VerifiedIdentityDirs $Entry $DataDir $DeployDir
    if ($whyDirs -ne "") { return $whyDirs }
    $head = [string]$vi.tree_head
    if ($head -cne $TreeHead) {
        return ("tree_head 不一致（登记的是 {0}，本次部署树 HEAD 是 {1}）——不是同一代的登记" -f
            $(if ([string]::IsNullOrWhiteSpace($head)) { "空" } else { $head }), $TreeHead)
    }
    return ""
}

function Test-AdoptableEntry($Entry, [string]$DataDir, [string]$DeployDir, $Magics) {
    # 显式收编的逐条身份核对（T245）。"" = 可收编；否则是原因。mode 在 mode conflict 一节
    # 已整体核过一遍，这里对收编再逐条核（收编要的是"与本次一致"的显式结论）。runner 的
    # magic 必须在本次配置里：收编后不会有人拉起配置之外的角色，归档它的登记等于孤儿化
    # 那个策略，先拒绝。verified_identity 不要求：旧登记正是收编的对象。
    if ([string]$Entry.mode -cne "PaperSoak") {
        return ("mode 不一致（登记的是 '{0}'，本次是 PaperSoak）——外来登记不收编" -f [string]$Entry.mode)
    }
    # 注意：Test-SamePath 的调用不带 [string] 内联 cast——argument 模式下 [string]$x.y 会被
    # 解析成 ([string]$x).y（整个对象先被字符串化，再取属性），传进去的是对象格式化串；
    # 参数本身已声明 [string]，传原值即可。
    if (-not (Test-SamePath $Entry.data_dir $DataDir)) {
        return ("data_dir 不一致（登记的是 '{0}'，本次是 '{1}'）——外来登记不收编" -f [string]$Entry.data_dir, $DataDir)
    }
    if (-not (Test-SamePath $Entry.deployment_dir $DeployDir)) {
        return ("deployment_dir 不一致（登记的是 '{0}'，本次是 '{1}'）——外来登记不收编" -f [string]$Entry.deployment_dir, $DeployDir)
    }
    $kind = [string]$Entry.kind
    if ($kind -notin @("runner", "risk", "reconcile")) {
        return ("kind 不是 runner/risk/reconcile（登记的是 '{0}'）" -f $kind)
    }
    if ($kind -eq "runner") {
        $m = 0
        if (-not [int]::TryParse([string]$Entry.magic, [ref]$m) -or (@($Magics) -notcontains $m)) {
            return ("runner 的 magic {0} 不在本次配置里（本次：{1}）——收编后这个策略不会被拉起，先不收编" -f
                [string]$Entry.magic, (@($Magics) -join "、"))
        }
    }
    return ""
}

function Test-RegisteredChild($Row, $Table, $Registered) {
    # 命令行读不出来的进程是否与登记实例相关（T245-b）：父 PID 是登记 pid，创建时刻不早于
    # 登记启动时刻（-1 秒容差），且（该 PID 已被别的进程占用时）不早于现主人的创建时刻
    # ——旧父 PID 的陈旧链接不算，口径同 supervisor 的 _require_launcher_gone。
    # 时刻读不出来时按"相关"处理（相关且不可判 = 拒绝）。
    foreach ($r in $Registered) {
        if ([int]$Row.parent -ne [int]$r.pid) { continue }
        $created = $null
        try { $created = ([DateTime]$Row.created).ToUniversalTime() } catch { return $true }
        if ($null -eq $r.started) { return $true }
        if (($created - $r.started).TotalSeconds -lt -1) { continue }
        $occupant = $Table[[int]$r.pid]
        if ($null -ne $occupant -and $null -ne $occupant.created) {
            try {
                if ($created -ge (([DateTime]$occupant.created).ToUniversalTime())) { continue }
            } catch { }
        }
        return $true
    }
    return $false
}

function Get-TreeAbsentIssues($Entries, [string]$DataDir) {
    # 登记树是否整体缺席的只读核验（T245；T245-b 依裁决补漏）。supervisor 的 inspect
    # （live_supervisor.py 的 verify_deployment → verified_tree）强依赖完整 --sha、detached/
    # 干净部署与 Demo 登记，PaperSoak 用不了；这里只抽它"缺席"那一半的口径：
    #   · 登记的 pid 不在进程表里（在表里 = 角色可能活着或 PID 被占用——拒绝）；
    #   · 三个角色种类（runner/risk/reconcile）全部都查，不限于登记里出现的——部分登记
    #     （只登记 runner）而同目录有 risk 幸存时同样拦住（T245-b）；
    #   · 候选进程按 argv 认（CommandLineToArgvW 拆开，命令行里有以该角色脚本为文件名的项），
    #     幸存者按可核的 --data-dir 判：值经 Get-FinalPath 归一（展开 8.3 短名、subst/映射盘
    #     符、剥 \\?\ 前缀）后与本次数据目录一致才算幸存（T245-b——子串匹配会被另一种路径
    #     拼写骗过）；候选的 --data-dir 缺失或核不出来 = 身份不可判 = 拒绝，不得跳过；
    #   · 命令行读不出来的进程：与登记实例相关（Test-RegisteredChild 的父 PID/创建时刻口径）
    #     就拒绝；合法的系统 conhost 叶子（Test-ConsoleLeaf）照旧豁免；
    #   · 进程表读不出来 = 核对不了 = 拒绝。只读，不结束任何进程。返回原因列表；空 = 全部
    #     确证不在。
    $issues = New-Object System.Collections.ArrayList
    $table = Get-ProcessTable
    if ($null -eq $table) {
        [void]$issues.Add("进程表读不出来：核实不了登记的角色树是不是整体缺席（T245）——不收编、不启动")
        return $issues.ToArray()
    }
    $dataCanon = Get-FinalPath $DataDir
    if ([string]::IsNullOrWhiteSpace($dataCanon)) {
        [void]$issues.Add(("本次数据目录的最终路径核不出来（{0}）：缺席核验判不了——不收编、不启动。（T245-b）" -f $DataDir))
        return $issues.ToArray()
    }
    $roleScripts = @{ "runner" = "live_runner.py"; "risk" = "risk_process.py"; "reconcile" = "live_reconcile.py" }
    # 登记条目：pid 有效性 + 存活；相关子进程判定用的登记身份
    $registered = @()
    foreach ($e in @($Entries)) {
        $label = Get-EntryLabel $e
        $regPid = 0
        if (-not [int]::TryParse([string]$e.pid, [ref]$regPid) -or $regPid -le 0) {
            [void]$issues.Add(("{0} 的登记 pid 不可用（{1}）" -f $label, [string]$e.pid))
            continue
        }
        if ($table.ContainsKey($regPid)) {
            [void]$issues.Add(("{0} 的登记 PID {1} 还在进程表里：角色可能还活着（或 PID 已被别的进程占用）——绝不并行第二份，先按维护流程确认并处置。（T245）" -f $label, $regPid))
        }
        $started = $null
        try {
            $started = [DateTimeOffset]::MinValue
            if (-not [DateTimeOffset]::TryParse([string]$e.started_utc, [Globalization.CultureInfo]::InvariantCulture,
                    [Globalization.DateTimeStyles]::None, [ref]$started)) { $started = $null }
            if ($null -ne $started) { $started = $started.UtcDateTime }
        } catch { $started = $null }
        $registered += @{ pid = $regPid; started = $started }
    }
    # 每个进程分类一次：argv 拆一次、候选脚本种类、--data-dir 可核性各算一次
    $classified = @{}
    foreach ($procId in @($table.Keys)) {
        $row = $table[$procId]
        $argv = Split-CommandLine ([string]$row.cmd)
        if ($null -eq $argv) { $classified[$procId] = @{ argv = $null }; continue }
        $kinds = @()
        foreach ($kind in @("runner", "risk", "reconcile")) {
            $roleScript = [string]$roleScripts[$kind]
            foreach ($a in $argv) {
                try {
                    if ([IO.Path]::GetFileName(([string]$a).Trim()) -ieq $roleScript) { $kinds += $kind; break }
                } catch { }
            }
        }
        $dataOk = $false
        if ($kinds.Count -gt 0) {
            $items = @($argv)
            for ($i = 0; $i -lt $items.Count - 1; $i++) {
                if ([string]$items[$i] -ceq "--data-dir") {
                    $canonical = Get-FinalPath ([string]$items[$i + 1])
                    if (-not [string]::IsNullOrEmpty($canonical) -and $canonical -eq $dataCanon) {
                        $dataOk = $true
                        break
                    }
                }
            }
        }
        $classified[$procId] = @{ argv = $argv; kinds = $kinds; dataOk = $dataOk }
    }
    # 三个角色种类全部都查（T245-b），不限于登记里出现的种类
    foreach ($kind in @("runner", "risk", "reconcile")) {
        foreach ($procId in @($table.Keys)) {
            $row = $table[$procId]
            $cls = $classified[$procId]
            if ($null -eq $cls.argv) {
                # 命令行读不出来：合法系统 conhost 叶子豁免；与登记实例相关就拒绝（不可判）
                if (Test-ConsoleLeaf ([int]$procId) $row $table) { continue }
                if (Test-RegisteredChild $row $table $registered) {
                    [void]$issues.Add(("命令行读不出来的相关进程（PID {0}，父 PID {1}）：它可能是登记实例的幸存 worker（身份不可判）——不收编、不启动。（T245-b）" -f
                        $procId, [int]$row.parent))
                }
                continue
            }
            if (@($cls.kinds) -notcontains $kind) { continue }
            if (Test-ConsoleLeaf ([int]$procId) $row $table) { continue }
            if ($cls.dataOk) {
                [void]$issues.Add(("进程表里有同数据目录的 {0} 幸存进程（PID {1}，命令行带角色脚本 {2}、--data-dir 与本次一致）：{0} 的整棵树没有确证不在——绝不并行第二份。（T245-b）" -f
                    $kind, $procId, [string]$roleScripts[$kind]))
            } else {
                [void]$issues.Add(("候选进程（PID {1}）命令行带角色脚本 {2} 但 --data-dir 核不出来（没有 --data-dir 或解析不了）：可能是 {0} 的幸存 worker（整棵树没有确证不在、身份不可判）——不收编、不启动。（T245-b）" -f
                    $kind, $procId, [string]$roleScripts[$kind]))
            }
        }
    }
    return $issues.ToArray()
}

function Invoke-RegistryRetirement([string]$Reason, [string]$TreeHead, [string]$RegistryFile,
                                   [string]$LiveDir, [string]$ModeLabel, [string]$DataDir,
                                   [string]$DeployDir, [int]$EntryCount) {
    # T245：整份 instances.json 原样归档（不删不改）到 <live>\evidence\instances\：
    #   retired-<utc>.json         原字节（逐字节相同）
    #   retired-<utc>.sha256       一行 "<sha256>  retired-<utc>.json"（sha256sum 口径）
    #   retired-<utc>.reason.json  {"utc","mode","reason","tree_head","data_dir","deployment_dir",
    #                              "entries","sha256","archived_from"}
    # 目标已存在 → 拒绝（绝不覆盖归档）；写失败 → 拒绝启动并点名（可能留下的半截文件由维护
    # 流程核对处置，脚本不回滚、不静默删除）。磁盘上的 instances.json 原样保留（内容还是旧的），
    # 直到第一个新角色注册时被原子替换（T226 机制照旧）。调用方在全部条目核对通过、
    # instances.lock 独占内、任何角色启动之前调用；时间取 Get-Date（UTC），与脚本其余部分同钟。
    if (-not (Test-Path -LiteralPath $RegistryFile -PathType Leaf)) {
        Write-Host ("× 归档源不在（{0}）——拒绝收编。（T245，不应发生：收编只在登记存在时进入）" -f $RegistryFile) -ForegroundColor Red
        exit 1
    }
    $raw = [IO.File]::ReadAllBytes($RegistryFile)
    $utc = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss-fff")
    $dir = Join-Path $LiveDir "evidence\instances"
    $base = Join-Path $dir ("retired-" + $utc)
    $targets = @(($base + ".json"), ($base + ".sha256"), ($base + ".reason.json"))
    foreach ($t in $targets) {
        if (Test-Path -LiteralPath $t) {
            Write-Host ("× 归档目标已存在：{0}——绝不覆盖归档。换一个时刻再收编，或先按维护流程核对这份旧归档。（T245）" -f $t) -ForegroundColor Red
            exit 1
        }
    }
    try { [void](New-Item -ItemType Directory -Force -Path $dir) } catch {
        Write-Host ("× 归档目录建不了（{0}）：{1}——拒绝收编，登记原样保留。（T245）" -f $dir, $_.Exception.Message) -ForegroundColor Red
        exit 1
    }
    $sha = Get-Sha256Hex $raw
    try {
        [IO.File]::WriteAllBytes($targets[0], $raw)
        [IO.File]::WriteAllText($targets[1], ($sha + "  retired-" + $utc + ".json`n"), $script:Utf8NoBom)
        $meta = [ordered]@{
            utc = (Get-Date).ToUniversalTime().ToString("o"); mode = $ModeLabel
            reason = $Reason; tree_head = $TreeHead
            data_dir = $DataDir; deployment_dir = $DeployDir
            entries = $EntryCount; sha256 = $sha; archived_from = $RegistryFile
        }
        [IO.File]::WriteAllText($targets[2], (($meta | ConvertTo-Json -Depth 4) + "`n"), $script:Utf8NoBom)
    } catch {
        Write-Host ("× 归档写失败（{0}）：登记没有动、角色没有启动；{1} 下可能留下半截的归档文件，按维护流程核对处置后再来。（T245）" -f $_.Exception.Message, $dir) -ForegroundColor Red
        exit 1
    }
    Write-Host ("  [OK] 旧登记已原样归档（T245）：{0}" -f $targets[0])
    Write-Host ("       sha256={0}" -f $sha)
    Write-Host ("       归档原因：{0}" -f $Reason)
}

# ---- Stop shares the supervisor's full-tree identity and termination path. ----
if ($Stop) {
    try {
        $result = Invoke-VerifiedLifecycle "stop"
        Write-Host ("Verified stopped roles: " + ($result.stopped -join ","))
        Write-Host "instances.json retained for audit and verified restart."
        exit 0
    } catch {
        Write-Host ([string]$_) -ForegroundColor Red
        exit 1
    }
}

Write-Host ("== 演练启动前检查（阶段 F，蓝图 §7；模式 = {0}） ==" -f $Mode)

# 1) Python 解释器
$PythonExeAbs = Resolve-RepoPath $PythonExe
if (-not (Test-Path $PythonExeAbs)) {
    Write-Host "  [!]  $PythonExe 不存在，退回 PATH 里的 python" -ForegroundColor Yellow
    $PythonExeAbs = "python"
}
Assert-Ok ($PythonExeAbs -eq "python" -or (Test-Path $PythonExeAbs)) "Python 解释器可用：$PythonExeAbs"

# One effective gateway configuration for precheck AND every child.
if ([string]::IsNullOrWhiteSpace($GatewayConfig)) {
    $GatewayConfig = "config.json"
    if (-not (Test-Path (Resolve-RepoPath $GatewayConfig)) -and (Test-Path (Resolve-RepoPath "gateway.json"))) {
        $GatewayConfig = "gateway.json"
    }
}
$GatewayConfigAbs = Resolve-RepoPath $GatewayConfig
$env:PYTHONUNBUFFERED = "1"
if (-not [string]::IsNullOrWhiteSpace($DeploymentSha)) {
    if ($Mode -ne "Demo" -or $DeploymentSha -notmatch '^[0-9a-f]{40}$') {
        throw "DeploymentSha requires Demo and a full fixed SHA"
    }
    $actualSha = (& git -C $RepoRoot rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $actualSha -ne $DeploymentSha) { throw "deployment SHA mismatch" }
    & git -C $RepoRoot symbolic-ref -q HEAD | Out-Null
    if ($LASTEXITCODE -ne 1) { throw "deployment must be detached at fixed SHA" }
    $dirty = & git -C $RepoRoot status --porcelain --untracked-files=all
    if ($LASTEXITCODE -ne 0 -or $dirty) { throw "deployment must be clean and isolated" }
    if ($PythonExeAbs -eq "python") { throw "deployment requires explicit PythonExe" }
    $env:MT5_DEPLOYMENT_SHA = $DeploymentSha
} else {
    $env:MT5_DEPLOYMENT_SHA = ""
}
if ($Mode -eq "Demo" -and -not $SkipGatewayCheck) {
    Assert-Ok (Test-Path $GatewayConfigAbs) "Explicit gateway configuration: $GatewayConfigAbs"
}

# 2) 点差模型缓存（点差闸门 + 成本口径；缺文件在 PaperSoak 只告警、在
#    Demo 实盘路径拒绝启动——全链路演练要求重建后的模型在场）
$SpreadModelAbs = Resolve-RepoPath $SpreadModel
Assert-Ok (Test-Path $SpreadModelAbs) "点差模型缓存存在：$SpreadModel"

# 3) 研究库缓存副本（T27 研究库隔离；演练期间的成本口径应与研究库一致）
$ResearchCacheAbs = Resolve-RepoPath $ResearchCache
Assert-Ok (Test-Path $ResearchCacheAbs) "研究库缓存存在：$ResearchCache"

# 4) 合约快照（PaperBroker 盈亏换算和定手数必需）
$SpecsAbs = Resolve-RepoPath (Join-Path $DataDir "specs/latest.json")
Assert-Ok (Test-Path $SpecsAbs) "合约快照存在：$SpecsAbs"

# 5) 会话配置（换日禁入窗唯一来源）
$SessionsAbs = Resolve-RepoPath $SessionsConfig
Assert-Ok (Test-Path $SessionsAbs) "会话配置存在：$SessionsAbs"

# 6) 风控配置——存在，并且就是发布时选定的那一份（T224）：路径是部署树里的
#    config/risk.toml，内容和部署树 HEAD 跟踪的那一份一致。两种模式、-PrecheckOnly
#    都核对；排在连接终端和拉起任何角色之前。
$RiskConfigAbs = Resolve-RepoPath $RiskConfig
Assert-Ok (Test-Path $RiskConfigAbs) "风控配置存在：$RiskConfig"
if (Test-Path $RiskConfigAbs) {
    [void](Assert-RiskConfigIdentity $RiskConfigAbs)
}

# 7) 磁盘剩余空间
$DataDirAbs = Resolve-RepoPath $DataDir
$drive = (Get-Item $DataDirAbs -ErrorAction SilentlyContinue).PSDrive
if ($null -eq $drive) { $drive = Get-PSDrive -Name ((Split-Path $DataDirAbs -Qualifier).TrimEnd(":")) }
$freeGB = [math]::Round($drive.Free / 1GB, 2)
Assert-Ok ($drive.Free / 1GB -ge $MinFreeGB) "磁盘剩余 ${freeGB} GB ≥ ${MinFreeGB} GB（盘 $($drive.Name):）"

# ---- T245：PaperSoak 的验证身份 ----
# PaperSoak 不能用 -DeploymentSha 的"固定部署"核对（上面：DeploymentSha requires Demo），
# 但可以把部署树 HEAD 作为身份记进登记：{tree_head, deployment_dir, data_dir, mode}。
# 本版起的 PaperSoak 登记都带它（见 Start-DemoProcess）：角色死亡后再启动时，四项与本次
# 一致 + 整棵树确证不在 → 旧登记原样归档 → 全新启动，是受支持的恢复路径（不需要开关）；
# 对不上仍然一律拒绝。git 给不出 HEAD 就拒绝：没有验证身份，这一次的登记在角色死亡后
# 就没有受支持的恢复路径（fail-closed）。git 的可用性在这里不是新约束——T224 起两种模式
# 都要经 git 核对风控配置的身份，git 不在就已经拒绝启动。
$script:TreeHead = ""
if ($Mode -eq "PaperSoak") {
    $headLines = $null
    try {
        $headLines = @(& git -C $RepoRoot rev-parse HEAD)
        if ($LASTEXITCODE -ne 0) { $headLines = $null }
    } catch { $headLines = $null }
    if ($null -ne $headLines -and $headLines.Count -ge 1) { $script:TreeHead = ([string]$headLines[0]).Trim() }
    if ($script:TreeHead -notmatch '^[0-9a-f]{40}$') {
        Write-Host "× PaperSoak 的验证身份核不出来：git -C <部署树> rev-parse HEAD 没有给出完整的 HEAD 编号（git 不在 PATH 里，或脚本所在目录不是 git 仓库）。没有验证身份的登记在角色死亡后没有受支持的恢复路径——拒绝启动，不启动任何进程。（T245）" -ForegroundColor Red
        exit 1
    }
    Write-Host ("  [OK] PaperSoak 验证身份（T245）：tree_head={0} deployment_dir={1} data_dir={2} mode=PaperSoak" -f $script:TreeHead, $RepoRoot, $DataDirAbs)
}

# 8) 配置目录：每个配置经真解析器装载，magic 唯一（T224）
#    两种模式都做。magic、symbol、timeframe 只取 scripts/config_check.py 的结果——它调
#    LiveConfig 真解析器（mt5live.config.load），和运行器读的是同一份；脚本自己不再从
#    TOML 文本里取值（过去的正则把合法 TOML `magic = 902_501` 读成 902、读不到单引号的
#    `symbol = 'XAUUSD'`）。装载不了的配置 fail-closed：不启动任何进程。
$ConfigDirAbs = Resolve-RepoPath $ConfigDir
$configs = @()
if (Test-Path $ConfigDirAbs) {
    $configs = @(Get-ChildItem (Join-Path $ConfigDirAbs "*.toml") | Sort-Object Name)
}
Assert-Ok ($configs.Count -ge 1) "配置目录 $ConfigDir 有 $($configs.Count) 个 .toml"

$configCheckPy = Join-Path $PSScriptRoot "config_check.py"
Assert-Ok (Test-Path $configCheckPy) "配置解析器存在：scripts/config_check.py"
$magics = @{}                  # 解析出的 magic -> 配置文件名
$parsedConfigs = @()           # 解析成功的配置：file / name / magic / symbol / timeframe / volume_lots / has_risk_fraction
foreach ($c in $configs) {
    $raw = $null
    $info = $null
    $rc = 1
    try {
        $raw = & $PythonExeAbs $configCheckPy $c.FullName
        $rc = $LASTEXITCODE
    } catch { $rc = 1 }
    try { $info = ($raw | Select-Object -First 1) | ConvertFrom-Json } catch { $info = $null }
    if ($rc -ne 0 -or $null -eq $info -or -not $info.ok) {
        $ec = "?"
        if ($null -ne $info -and $info.error_code) { $ec = $info.error_code }
        Assert-Ok $false "$($c.Name) 配置解析失败（config_check error_code=$ec；输出：$raw）——fail-closed 拒绝"
        continue
    }
    # magic、symbol 必须在解析结果里（config_check.py 的契约）：不在就是取不到值，同样拒绝
    $parsedMagic = 0
    $parsedSymbol = [string]$info.symbol
    if ($null -eq $info.magic -or -not [int]::TryParse([string]$info.magic, [ref]$parsedMagic) -or
        $parsedMagic -le 0 -or [string]::IsNullOrWhiteSpace($parsedSymbol)) {
        Assert-Ok $false "$($c.Name) 的解析结果里没有可用的 magic / symbol（输出：$raw）——fail-closed 拒绝"
        continue
    }
    $magic = $parsedMagic
    if ($magics.ContainsKey($magic)) {
        Assert-Ok $false "magic $magic 重复（$($magics[$magic]) 与 $($c.Name)）"
    } else {
        $magics[$magic] = $c.Name
        $parsedConfigs += [pscustomobject]@{
            file = $c; name = $c.Name; magic = $magic
            symbol = $parsedSymbol; timeframe = [string]$info.timeframe
            volume_lots = $info.volume_lots; has_risk_fraction = [bool]$info.has_risk_fraction
        }
        Write-Host "  [OK] $($c.Name) magic=$magic symbol=$parsedSymbol timeframe=$($info.timeframe)"
    }
}

# 9) Demo 模式专项：固定 0.01 手（T52/R9-I2）——按第 8 步真解析器装载的实际值比对
#    （文本行匹配可被注释/多行字符串/表作用域欺骗）；装载不了的配置第 8 步已经拒绝。
if ($Mode -eq "Demo") {
    foreach ($p in $parsedConfigs) {
        if ($p.has_risk_fraction) {
            Assert-Ok $false "$($p.name) 使用 risk_fraction（按风险定手数）——Demo 模式必须固定 volume_lots=0.01"
            continue
        }
        Assert-Ok ($p.volume_lots -eq 0.01) "$($p.name) 固定 volume_lots=0.01（实际加载值：$($p.volume_lots)；Demo 手数上限）"
    }
}

if ($failures.Count -gt 0) {
    Write-Host ""
    Write-Host ("启动前检查未通过（" + $failures.Count + " 项），未启动任何进程。") -ForegroundColor Red
    exit 1
}

# ---- 临界区（T55/R9-I5 + C-1）：instances.lock 独占 ----
# 检测→预检→启动→登记→run-manifest 追加在同一段临界区内完成：并发启动
# 的第二个调用在取锁处立即失败（绝不并行第二份）；run-manifest 的追加
# 与实例登记同段，防互相覆盖。句柄存 $script: 变量防 GC 提前释放。
$LogDirAbs = Resolve-RepoPath $LogDir
New-Item -ItemType Directory -Force -Path $LogDirAbs | Out-Null
$LiveDirAbs = Join-Path $DataDirAbs "live"
New-Item -ItemType Directory -Force -Path $LiveDirAbs | Out-Null
$PaperStateAbs = Join-Path $LiveDirAbs "paper"
$pidsFile = Join-Path $LogDirAbs "pids.txt"
$InstanceLockPath = Join-Path $LiveDirAbs "instances.lock"
$InstanceRegistryFile = Join-Path $LiveDirAbs "instances.json"
$RunManifestFile = Join-Path $LiveDirAbs "run-manifest.json"
$accountHint = "paper"
if ($Mode -eq "Demo") { $accountHint = "demo" }
# T226：进入启动阶段（下面"---- 启动 ----"那一段）之后为 $true——从那里起的异常按部分启动失败处置
$script:StartPhase = $false
# T245：收编/恢复路径是否已经把旧登记归档（收编恢复续窗：运行窗 kind=restart）
$script:Adopted = $false

try {
    $script:InstancesLockHandle = [IO.File]::Open($InstanceLockPath,
        [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
} catch {
    Write-Host "× instances.lock 已被独占——另一个启动/停止流程正在进行（绝不并行第二份）。本次立即失败。" -ForegroundColor Red
    exit 1
}

try {
    # C-1：run-manifest 读失败 / JSON 损坏 / schema 不认识 → fail-closed。
    # 验收运行窗（runs 中当前 mode 最早 started_utc → now）不可核验时
    # 不允许启动——损坏的 manifest 会让 --accept 的窗口判定失真。
    if (Test-Path $RunManifestFile) {
        $manifestOk = $false
        try {
            $mf = Get-Content -Raw -Encoding UTF8 $RunManifestFile | ConvertFrom-Json
            if ($null -ne $mf -and $mf.schema_version -eq 1 -and $null -ne $mf.runs) { $manifestOk = $true }
        } catch { }
        if (-not $manifestOk) {
            Write-Host "× run-manifest.json 读失败或 JSON 损坏（schema_version 非 1 / 缺 runs 同样拒绝）——fail-closed：运行窗不可核验，拒绝启动。人工核验、修复或归档该文件后再来。" -ForegroundColor Red
            exit 1
        }
    }

    # Fixed deployments share the supervisor's complete process-tree verifier.
    # Legacy entries cannot prove missing workers; never drop them and fill gaps.
    $aliveRunners = @{}
    $aliveRoles = @{}
    $script:RegistryKept = @()
    $entries = @()
    if (Test-Path $InstanceRegistryFile) {
        try {
            $parsed = Get-Content -Raw -Encoding UTF8 $InstanceRegistryFile | ConvertFrom-Json
            if ($null -eq $parsed -or $parsed.schema_version -ne 1 -or $null -eq $parsed.instances) {
                throw "invalid schema"
            }
            $entries = @($parsed.instances | Where-Object { $null -ne $_ })
        } catch {
            Write-Host "instances.json invalid: refuse startup" -ForegroundColor Red
            exit 1
        }
    }
    foreach ($e in $entries) {
        if ([string]$e.mode -ne $Mode) {
            Write-Host ("mode conflict: kind={0} magic={1} PID={2}" -f $e.kind, $e.magic, $e.pid) -ForegroundColor Red
            exit 1
        }
    }
    if ([string]::IsNullOrWhiteSpace($DeploymentSha)) {
        $adoptWanted = $PSBoundParameters.ContainsKey("AdoptDeadRegistry")
        if ($adoptWanted -and $entries.Count -eq 0) {
            # T245-b（阻断一）：显式收编必须在锁内读到有效、非空的原登记。登记缺失或空表的
            # "收编"其实就是全新启动——绝不静默放行：退出非零、零角色、零新增运行记录；
            # 不带开关的普通首次启动仍走原入口（下面 entries.Count -gt 0 的分支不进来）。
            if (Test-Path -LiteralPath $InstanceRegistryFile) {
                Write-Host ("× 收编要求有非空的原登记：{0} 里没有条目——显式收编不成立，拒绝启动、零角色、没有写入任何运行记录；确认这是全新启动的话，去掉 -AdoptDeadRegistry 再来。（T245-b）" -f $InstanceRegistryFile) -ForegroundColor Red
            } else {
                Write-Host ("× 收编要求有原登记：{0} 不存在——没有可收编的旧登记，显式收编不成立，拒绝启动、零角色、没有写入任何运行记录；确认这是全新启动的话，去掉 -AdoptDeadRegistry 再来。（T245-b）" -f $InstanceRegistryFile) -ForegroundColor Red
            }
            exit 1
        }
        if ($entries.Count -gt 0) {
            if ($Mode -ne "PaperSoak") {
                Write-Host "verified-tree-required: legacy entries cannot authorize stop/replacement; retain registry and migrate verified identity" -ForegroundColor Red
                exit 1
            }
            # ---- T245：PaperSoak 的恢复路径（角色已死、原目录仍有旧登记） ----
            # T245-b（阻断二）：目录/角色/runner magic 的逐条核对（adoptIssues）两条路径共用；
            # 已有嵌套身份时，显式换代可以授权旧 tree_head（mismatchIssues 不拦显式），但目录
            # 或模式自相矛盾（contradictionIssues：嵌套身份里除 tree_head 外的分量与本次不一致）
            # 在哪条路径都拒绝。
            $adoptIssues = @()
            $legacyIssues = @()
            $mismatchIssues = @()
            $contradictionIssues = @()
            foreach ($e in $entries) {
                $whyAdopt = Test-AdoptableEntry $e $DataDirAbs $RepoRoot @($magics.Keys)
                if ($whyAdopt -ne "") { $adoptIssues += ("{0}（PID {1}）：{2}" -f (Get-EntryLabel $e), $e.pid, $whyAdopt) }
                if ($null -eq $e.verified_identity) {
                    $legacyIssues += ("{0}（PID {1}）没有 verified_identity：本版之前的旧登记（T245）" -f (Get-EntryLabel $e), $e.pid)
                } else {
                    $whyDirs = Test-VerifiedIdentityDirs $e $DataDirAbs $RepoRoot
                    if ($whyDirs -ne "") { $contradictionIssues += ("{0}（PID {1}）：{2}" -f (Get-EntryLabel $e), $e.pid, $whyDirs) }
                    $whyId = Test-VerifiedIdentity $e $script:TreeHead $DataDirAbs $RepoRoot
                    if ($whyId -ne "") { $mismatchIssues += ("{0}（PID {1}）：{2}" -f (Get-EntryLabel $e), $e.pid, $whyId) }
                }
            }
            $absentIssues = @()
            if ($adoptWanted -or ($legacyIssues.Count -eq 0 -and $mismatchIssues.Count -eq 0 -and
                    $adoptIssues.Count -eq 0 -and $contradictionIssues.Count -eq 0)) {
                $absentIssues = @(Get-TreeAbsentIssues $entries $DataDirAbs)
            }
            $canAdopt = ($adoptWanted -and $adoptIssues.Count -eq 0 -and $contradictionIssues.Count -eq 0 -and $absentIssues.Count -eq 0) -or
                        (-not $adoptWanted -and $legacyIssues.Count -eq 0 -and $mismatchIssues.Count -eq 0 -and
                         $adoptIssues.Count -eq 0 -and $contradictionIssues.Count -eq 0 -and $absentIssues.Count -eq 0)
            if (-not $canAdopt) {
                foreach ($why in @($adoptIssues + $legacyIssues + $mismatchIssues + $contradictionIssues + $absentIssues)) {
                    Write-Host ("× " + $why) -ForegroundColor Red
                }
                if (-not $adoptWanted) {
                    if ($legacyIssues.Count -gt 0) {
                        Write-Host "verified-tree-required: legacy entries cannot authorize stop/replacement; retain registry and migrate verified identity" -ForegroundColor Red
                        Write-Host "  （T245）显式收编这份旧登记：demo_run.ps1 -Mode PaperSoak -AdoptDeadRegistry '<原因>'——逐条核 mode/data_dir/deployment_dir 与本次一致、整棵树确证不在，全部通过才把整份 instances.json 原样归档，然后全新启动。不带开关不会自动收编（fail-closed）。" -ForegroundColor Red
                    } elseif ($adoptIssues.Count -gt 0) {
                        Write-Host "× 顶层登记与本次不一致（见上）：即便嵌套验证身份一致也拒绝——换数据目录或换配置的重启不是恢复，按维护流程处置，或显式收编（-AdoptDeadRegistry '<原因>'）换代。（T245-b）" -ForegroundColor Red
                    } else {
                        Write-Host "× verified-identity mismatch：登记的验证身份与本次部署树不一致（见上）——不是同一代的登记，不自动收编。确要换代重跑的话显式收编：-AdoptDeadRegistry '<原因>'。（T245）" -ForegroundColor Red
                    }
                } else {
                    Write-Host "× 收编被拒绝：登记一条都没归档、一个角色都没启动（fail-closed）。逐条处置上面点名的问题之后再来；外来登记（mode/data_dir/deployment_dir 与本次不一致）和嵌套身份自相矛盾（目录或模式对不上——显式换代只能授权旧 tree_head）都不收编。（T245/T245-b）" -ForegroundColor Red
                }
                exit 1
            }
            # 残留控制文件先核（T225 口径；登记传空——收编本来就是要把这份登记退役），有残留
            # 就不归档、不启动：被拒的收编零副作用。树已确证不在，这些文件不会再被任何角色更新；
            # 脚本不代删——按维护流程显式归档或移除（处置写进运维日志）之后再来。
            $adoptResidue = @(Get-FreshStartResidue $LiveDirAbs @() @($magics.Keys))
            if ($adoptResidue.Count -gt 0) {
                foreach ($item in $adoptResidue) {
                    Write-Host ("× 残留控制文件（收编恢复按 T225 全新启动口径核对）：{0}" -f $item) -ForegroundColor Red
                }
                Write-Host "× 收编被拒绝：live 目录里有残留的控制文件（见上）——登记一条都没归档、一个角色都没启动。整棵树已确证不在，这些文件不会再被任何角色更新；按维护流程显式归档或移除（处置写进运维日志；脚本不代删）之后再来。（T245/T225）" -ForegroundColor Red
                exit 1
            }
            $retireReason = $(if ($adoptWanted) { "operator adoption: " + $AdoptDeadRegistry } else { "verified-identity recovery: registered tree verified absent as a whole (T245)" })
            if ($PrecheckOnly) {
                Write-Host ("  [i] 收编预检（T245）：逐条核对已通过、归档未执行——正式启动将把整份 instances.json 原样归档到 evidence\instances\（原因：{0}）并全新启动全部角色；本次预检没有归档、没有启动任何进程。" -f $retireReason)
            } else {
                Invoke-RegistryRetirement -Reason $retireReason -TreeHead $script:TreeHead `
                    -RegistryFile $InstanceRegistryFile -LiveDir $LiveDirAbs -ModeLabel $Mode `
                    -DataDir $DataDirAbs -DeployDir $RepoRoot -EntryCount @($entries).Count
                if ($adoptWanted) {
                    Write-Host "  [OK] 收编完成（T245）：旧登记已原样归档（原因照录），下面全新拉起全部角色。"
                } else {
                    Write-Host "  [OK] 恢复启动（T245）：登记的验证身份与本次一致、整棵树确证不在——旧登记已原样归档，全新拉起全部角色（不需要开关的受支持恢复路径）。"
                }
            }
            $entries = @()
            $script:Adopted = $true
        }
    } else {
        try { $inspection = Invoke-VerifiedLifecycle "inspect" } catch {
            Write-Host ([string]$_) -ForegroundColor Red
            exit 1
        }
        foreach ($e in $entries) {
            $key = [string]$e.kind
            if ($key -eq "runner") { $key = [string]$e.magic }
            $alive = $inspection.alive.PSObject.Properties[$key]
            if ($null -eq $alive) { continue }  # verifier proved the WHOLE tree absent
            $script:RegistryKept += $e
            if ([string]$e.kind -eq "runner") {
                $aliveRunners[[int]$e.magic] = [int]$alive.Value
            } else {
                $aliveRoles[[string]$e.kind] = [int]$alive.Value
            }
        }
    }

    # ---- T225：这次是不是"全新启动" ----
    # 只在全新启动时做账户验空（Demo，下面保险丝参数里的 --account-empty 段）和残留控制文件核对：
    # 已有登记或未决执行的是恢复 / 重启路径，账户里有仓是正常的，照旧走原来的流程。
    $notFresh = @()
    $unreadableJournals = @()
    if ($entries.Count -gt 0) {
        $notFresh += ("instances.json 里有 {0} 条登记" -f $entries.Count)
    } else {
        foreach ($magic in @($magics.Keys | Sort-Object)) {
            $journalPath = Join-Path $LiveDirAbs ("execution-journal-{0}.jsonl" -f $magic)
            $unsettled = Get-UnsettledJournal $journalPath
            if ($null -eq $unsettled) { continue }
            if ($unsettled.Unreadable) {
                $unreadableJournals += $journalPath
            } else {
                $notFresh += ("magic {0} 的执行日志 execution-journal-{0}.jsonl 里有待恢复的条目（{1}）" -f $magic, $unsettled.Summary)
            }
        }
    }
    if ($unreadableJournals.Count -gt 0) {
        # 执行日志读不出来（评审 S1）：判不了是不是全新启动，拒绝。按恢复路径放过去等于验空和残留核对
        # 两项都不做；按全新启动去做又没有根据。连网关之前就拒。
        foreach ($why in $notFresh) {
            Write-Host ("  [i] {0}" -f $why)
        }
        foreach ($journalPath in $unreadableJournals) {
            Write-Host ("× 执行日志读不出来：{0}——核实不了里面有没有待恢复的条目（T225）。" -f $journalPath) -ForegroundColor Red
        }
        Write-Host "× 判不了这次属不属于全新启动：执行日志读不出来。拒绝启动，不启动任何进程；人工核对、修复或归档这个文件之后再来。" -ForegroundColor Red
        exit 1
    }
    $freshStart = ($notFresh.Count -eq 0)
    $freshResidue = @()
    $magicList = (@($magics.Keys | Sort-Object) -join "、")
    if ($script:Adopted) {
        # T245：收编/恢复按 T225 的全新启动口径核对残留控制文件（上面收编入口已核过一次并拒绝过；
        # 这里是同一把尺再核一遍——两次之间没有任何东西写进 live）。执行日志有未决项也不影响：
        # 那决定执行器的恢复动作，不决定这些控制文件的归属。
        $freshResidue = @(Get-FreshStartResidue $LiveDirAbs @() @($magics.Keys))
        if ($freshResidue.Count -eq 0) {
            if ($PrecheckOnly) {
                Write-Host "  [OK] 收编预检（T245/T225）：live 目录里没有残留的控制文件——按全新启动口径核对通过（本次预演没有归档，正式启动才会把旧登记原样归档）。"
            } else {
                Write-Host "  [OK] 收编恢复（T245/T225）：旧登记已归档，live 目录里没有残留的控制文件——按全新启动口径核对通过。"
            }
        } else {
            foreach ($item in $freshResidue) {
                Write-Host ("  × 残留控制文件（收编恢复按 T225 全新启动口径核对）：{0}" -f $item) -ForegroundColor Red
            }
        }
    } elseif ($freshStart) {
        Write-Host ("  [i] 全新启动（T225）：{0} 里没有登记，本次配置的 magic（{1}）没有待恢复的执行日志条目。" -f $LiveDirAbs, $magicList)
        $freshResidue = @(Get-FreshStartResidue $LiveDirAbs $entries @($magics.Keys))
        if ($freshResidue.Count -eq 0) {
            Write-Host "  [OK] 全新启动的 live 目录里没有残留的控制文件（T225：登记、halt.json、halt-risk-veto.json、killSwitch、pause、对账阻断、别的心跳、全平指令及确认残件）"
        } else {
            foreach ($item in $freshResidue) {
                Write-Host ("  × 残留控制文件：{0}" -f $item) -ForegroundColor Red
            }
        }
    } else {
        foreach ($why in $notFresh) {
            Write-Host ("  [i] 不是全新启动（T225：恢复/重启路径）：{0}——不做账户验空和残留控制文件核对；已登记的恢复、未决执行的核对和平仓减仓照旧。" -f $why)
        }
    }

    # ---- Demo 专项：DEMO 保险丝 + 网关预检（T51：源码走临时 .py 文件） ----
    if ($Mode -eq "Demo") {
        Write-Host ""
        # 报价检查查的是第 8 步解析出的品种（T224）：和运行器实际用的是同一份
        $symbols = @($parsedConfigs | ForEach-Object { $_.symbol } | Select-Object -Unique)
        $demoFusePy = @'
import sys
from pathlib import Path
sys.path.insert(0, "src")  # cwd = 仓库根（脚本已 Set-Location）
from mt5gw import GatewayConfig, MT5Gateway, load
try:
    from mt5gw.models import ACCOUNT_TRADE_MODE_DEMO
except ImportError:                                    # 常量兜底：0=DEMO
    ACCOUNT_TRADE_MODE_DEMO = 0
cfg = load(sys.argv[1])
if cfg.allow_live_trading is not False:
    raise SystemExit("FAIL Demo configuration must keep allow_live_trading=false")
# T225：参数里带 "--account-empty"（后面跟本次配置的 magic）才是全新启动，才查持仓和挂单；
# 已有登记或执行日志里有未决项的恢复/重启路径不带它——那些路径上账户里有仓是正常的。
MARK = "--account-empty"
args = sys.argv[2:]
if MARK in args:
    at = args.index(MARK)
    symbols = [s for s in args[:at] if s]
    magics = [int(m) for m in args[at + 1:] if m]
else:
    symbols = [s for s in args if s]
    magics = None
if magics is not None and not magics:
    raise SystemExit("FAIL account-empty requires at least one magic")
try:
    with MT5Gateway(cfg) as gw:
        st = gw.account.state()          # 读不到 → 异常 → fail-closed 拒启动
        if st.trade_mode != ACCOUNT_TRADE_MODE_DEMO:
            print(f"FAIL 账户 {st.login} trade_mode={st.trade_mode} 非模拟盘"
                  "（0=DEMO）——Demo 模式只允许模拟账户，拒绝启动")
            sys.exit(1)
        print(f"OK 网关连通；账户 {st.login}（trade_mode={st.trade_mode} 模拟盘，"
              f"{st.currency} 余额 {st.balance} 服务器 {st.server}）")
        for s in symbols:
            q = gw.market.quote(s)       # 只读行情，绝不下单
            if q is None or q.bid <= 0 or q.ask < q.bid:
                print(f"FAIL {s} 报价不可用（bid={getattr(q, 'bid', None)}）")
                sys.exit(1)
            print(f"OK {s} 报价 bid={q.bid} ask={q.ask}")
        if magics is not None:
            # T225：全新 Demo 启动的账户验空——全品种持仓明细 + 活动挂单明细，只读，不下单。
            # 按张数核对：同一 magic 多空相抵的两张也不是空的。任何一张（本配置的 magic、别的
            # magic 的、手工单）都拒绝全新启动。查询抛错或返回 None 都按读不出来处理（fail-closed）。
            try:
                positions = gw.account.positions()        # 不带品种 = 全品种
                orders = gw.account.pending_orders()      # 不带品种 = 全部活动挂单
            except Exception as e:
                print(f"FAIL 账户持仓/挂单明细读不出来（{type(e).__name__}: {e}）——查不了就不算空，"
                      "拒绝全新启动")
                sys.exit(1)
            if positions is None or orders is None:
                print("FAIL 账户持仓/挂单明细读不出来（网关返回 None）——查不了就不算空，拒绝全新启动")
                sys.exit(1)
            print(f"OK 账户持仓与挂单明细已查询：持仓 {len(positions)} 张、活动挂单 {len(orders)} 张")

            def magic_of(row):
                return getattr(row, "magic", 0)

            def describe(magic, pos, od):
                if pos:
                    detail = "、".join(f"{p.side} {p.volume:g} {p.symbol} #{p.ticket}" for p in pos)
                    if {p.side for p in pos} >= {"buy", "sell"}:
                        detail += "；多空相抵也不算空"
                    text = f"持仓 {len(pos)} 张（{detail}）"
                else:
                    text = "持仓 0 张"
                if od:
                    detail = "、".join(f"{o.kind} {o.volume:g} {o.symbol} #{o.ticket}" for o in od)
                    text += f"，活动挂单 {len(od)} 张（{detail}）"
                else:
                    text += "，活动挂单 0 张"
                return f"magic {magic} {text}"

            if positions or orders:
                print("FAIL 全新启动的账户不是空的：全账户应当零持仓、零活动挂单——拒绝启动，不启动任何进程。")
                print("  本配置的 magic：" + "；".join(
                    describe(m, [p for p in positions if magic_of(p) == m],
                             [o for o in orders if magic_of(o) == m]) for m in magics))
                others = sorted(({magic_of(p) for p in positions}
                                 | {magic_of(o) for o in orders}) - set(magics))
                if others:
                    print("  别的 magic 的：" + "；".join(
                        describe(m, [p for p in positions if magic_of(p) == m],
                                 [o for o in orders if magic_of(o) == m]) for m in others))
                else:
                    print("  别的 magic 的：没有")
                sys.exit(1)
            print("OK 账户验空（T225）：全账户零持仓、零活动挂单——本配置的 magic："
                  + "、".join(str(m) for m in magics))
except SystemExit:
    raise
except Exception as e:                   # GatewayError/连接失败 → fail-closed
    print(f"FAIL 网关预检未通过：{type(e).__name__}: {e}")
    sys.exit(1)
'@
        # T60：行尾归一（跨检出确定）。core.autocrlf=true 的全新克隆/CI 检出
        # 为 CRLF 时，here-string 值保留 \r\n，后续字节拷贝路径（WriteAllText
        # 写保险丝临时 .py 与 Invoke-PythonFile 写 $fuseCheckPy 临时 .py）会
        # 原样落 CRLF，与测试侧（read_text 通用换行恒 LF）sha 不等——赋值后
        # 立即归一为 LF（单一钉点，两条写盘路径全覆盖）。
        $demoFusePy = $demoFusePy -replace "`r`n", "`n"
        $fuseCheckPy = @'
import ast, hashlib, sys
data = open(sys.argv[1], 'rb').read()
ast.parse(data.decode('utf-8'))
print('sha256=' + hashlib.sha256(data).hexdigest())
'@
        $fuseCheckPy = $fuseCheckPy -replace "`r`n", "`n"
        # T225：只有全新启动才带 --account-empty（后面跟本次配置的 magic）——保险丝据此查全品种
        # 持仓和活动挂单；恢复 / 重启路径不带，不做账户验空。
        $fuseArgs = @($GatewayConfigAbs) + $symbols
        if ($freshStart) {
            $fuseArgs += "--account-empty"
            $fuseArgs += @($magics.Keys | Sort-Object | ForEach-Object { [string]$_ })
        }
        if ($SkipGatewayCheck) {
            # 只做保险丝源码语法/字节完整性检查（不连终端、不执行保险丝）
            Write-Host "== Demo 专项预检（-SkipGatewayCheck）：保险丝源码语法/字节检查，不连终端 =="
            $fuseFile = Join-Path ([IO.Path]::GetTempPath()) ("mt5demo-" + [guid]::NewGuid().ToString("N") + ".py")
            [IO.File]::WriteAllText($fuseFile, $demoFusePy, $script:Utf8NoBom)
            try {
                $hashLine = Invoke-PythonFile $fuseCheckPy @($fuseFile)
                if ($script:PyFileExit -ne 0 -or [string]::IsNullOrWhiteSpace([string]$hashLine)) {
                    Write-Host "  [X]  DEMO 保险丝源码语法/字节完整性检查未通过——不启动任何进程。" -ForegroundColor Red
                    exit 1
                }
                Write-Host ("  [OK] DEMO 保险丝源码语法检查通过（{0}，与脚本内原文逐字节一致）" -f (@($hashLine) | Select-Object -First 1))
                Write-Host "  [!]  网关连通检查已跳过（gateway skipped，-SkipGatewayCheck）：到达等待网关边界、未跨越——实际启动必须完整预检（账户为模拟盘 + 逐品种报价）。" -ForegroundColor Yellow
                if ($freshStart) {
                    Write-Host "  [!]  账户未查（T225）：-SkipGatewayCheck 不连终端，持仓和挂单明细没有核对——这一项不算通过，实际启动必须完整预检。" -ForegroundColor Yellow
                }
            } finally {
                Remove-Item -LiteralPath $fuseFile -Force -ErrorAction SilentlyContinue
            }
        } else {
            Write-Host "== Demo 专项预检：DEMO 保险丝 + 网关连通（只读，不下单） =="
            Invoke-PythonFile $demoFusePy $fuseArgs
            if ($script:PyFileExit -ne 0) {
                Write-Host "  [X]  DEMO 保险丝/网关预检未通过——不启动任何进程。" -ForegroundColor Red
                exit 1
            }
        }
    }

    if ($freshResidue.Count -gt 0) {
        if ($script:Adopted) {
            Write-Host ("× 收编恢复被拒绝：live 目录里有残留的控制文件（{0} 项，见上）——登记已归档但本次不启动、一个角色都没拉起（fail-closed）。按维护流程处置（显式归档或移除，写进运维日志；脚本不代删）之后重新收编。（T245/T225）" -f $freshResidue.Count) -ForegroundColor Red
        } else {
            Write-Host ("× 全新启动的 live 目录里有残留的控制文件（{0} 项，见上）——拒绝启动，不启动任何进程；按维护流程处置后再启动（T225）。" -f $freshResidue.Count) -ForegroundColor Red
        }
        exit 1
    }

    if ($PrecheckOnly) {
        Write-Host ""
        Write-Host "== -PrecheckOnly：检查完成，不启动任何进程 =="
        $skipped = @($aliveRunners.Keys | ForEach-Object { "runner/$_" }) + @($aliveRoles.Keys)
        if ($skipped.Count -gt 0) {
            Write-Host ("存活实例（若此时启动将被跳过）：" + ($skipped -join "、")) -ForegroundColor Yellow
        } else {
            Write-Host "未发现存活实例（各 magic/角色当前无运行中的进程）。"
        }
        exit 0
    }

    # ---- 启动 ----
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $manifest = @()
    $script:StartPhase = $true
    # T226：启动阶段的任何失败都走 Invoke-PartialStartFailure（见函数）。下面几个变量记的是这次启动在失败时
    # 要撤掉的东西：运行窗启动之前的字节（启动前没有这个文件就是 $null）、运行窗是否已经追加、本次清单是否
    # 已经写出、留存目录是不是这次才建的。
    $script:RunManifestBefore = $null
    if (Test-Path -LiteralPath $RunManifestFile -PathType Leaf) {
        $script:RunManifestBefore = [IO.File]::ReadAllBytes($RunManifestFile)
    }
    $script:ManifestAppended = $false
    $script:LauncherManifestWritten = $false
    $script:EvidenceDir = $null
    $script:EvidenceDirExisted = $null

    function Undo-RunRecord {
        # 启动失败时撤掉这次启动在运行窗里留下的记录：运行窗回到启动之前的字节（启动前没有这个文件就删掉它），
        # 本次清单删掉，留存目录是这次启动才建的一并删掉——失败了的启动在运行窗里不留记录、不作锚点。
        # 撤的时候出错就报出来（人工核对），不再抛。
        try {
            if ($script:ManifestAppended) {
                if ($null -eq $script:RunManifestBefore) {
                    Remove-Item -LiteralPath $RunManifestFile -Force
                } else {
                    Write-TextAtomic $RunManifestFile ([Text.Encoding]::UTF8.GetString($script:RunManifestBefore))
                }
                $script:ManifestAppended = $false
            }
            if ($script:LauncherManifestWritten) {
                Remove-Item -LiteralPath $manifestFile -Force -ErrorAction SilentlyContinue
                $script:LauncherManifestWritten = $false
            }
            if ($null -ne $script:EvidenceDir -and $script:EvidenceDirExisted -eq $false -and
                (Test-Path -LiteralPath $script:EvidenceDir)) {
                Remove-Item -LiteralPath $script:EvidenceDir -Recurse -Force
            }
            $script:EvidenceDir = $null
        } catch {
            Write-Host ("× 撤掉这次启动在运行窗里的记录时出错（{0}）：人工核对 {1} 的最后一条和 {2}。" -f
                $_.Exception.Message, $RunManifestFile, $manifestFile) -ForegroundColor Red
        }
    }

    function Invoke-PartialStartFailure([string]$What) {
        # T226：启动阶段失败的处置。$What 是失败的那一项（× 行已经打印过）。
        #  · 不停任何进程：现场保留；
        #  · 阻止继续开新仓：写 killSwitch（开头"停止方式一"）——风控下一轮写 halt.json，开仓腿被拒；平仓、减仓、
        #    全平照常可用。先写它，再取进程表、列身份：取表要一两秒、也可能取不到，不能留下"没有身份清单、也
        #    没有 killSwitch"的现场。这次一个角色都没起（登记是空的：没起、也没有因存活而跳过的）就不写——
        #    全新目录里留下一个 killSwitch，下一次全新启动会被 T225 的残留核对拒绝，纯摩擦；
        #  · 登记不动：已写进去的角色身份（启动器 PID、创建时刻）以 instances.json 为准，下面逐行列出；没写进去的
        #    （写登记失败的那种）只在下面的输出和 PID 历史里；
        #  · 调用方撤掉运行窗里的记录（Undo-RunRecord）并以 1 退出。
        Write-Host ""
        Write-Host ("× 启动失败：{0}。" -f $What) -ForegroundColor Red
        Write-Host "  本次已经启动的角色一个都不停：现场已保留，按维护流程处置（runbook §6.8 第 7 步的启动后核对、§6.3 的停机序列）。" -ForegroundColor Red
        $killSwitch = Join-Path $LiveDirAbs "killSwitch"
        if (@($script:RegistryKept).Count -eq 0) {
            Write-Host "  这次一个角色都没有起（登记是空的），不写 killSwitch。" -ForegroundColor Yellow
        } else {
            try {
                if (-not (Test-Path -LiteralPath $killSwitch)) {
                    $handle = [IO.File]::Open($killSwitch, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
                    $handle.Close()
                }
                Write-Host ("  已写 killSwitch：{0}——风控下一轮写 halt.json，开仓腿被拒；平仓、减仓、全平照常可用。处置完之后移除它和风控写的 halt.json（恢复=只移除停机信号；重启只针对已确认退出的进程）。" -f $killSwitch)
            } catch {
                Write-Host ("  × 写 killSwitch 失败（{0}）——已启动的角色还在运行、还可能开新仓，立即人工处置。" -f $_.Exception.Message) -ForegroundColor Red
            }
            $onDisk = @{}
            try {
                $doc = Get-Content -Raw -Encoding UTF8 -LiteralPath $InstanceRegistryFile -ErrorAction Stop | ConvertFrom-Json
                foreach ($e in @($doc.instances)) { if ($null -ne $e) { $onDisk[[int]$e.pid] = $true } }
            } catch { }
            $table = Get-ProcessTable
            Write-Host "  已启动的角色（身份以这几行、instances.json 和 PID 历史为准）："
            foreach ($e in @($script:RegistryKept)) {
                $label = if ([string]$e.kind -eq "runner") { "runner {0}" -f $e.magic } else { [string]$e.kind }
                $written = if ($onDisk.ContainsKey([int]$e.pid)) { "已写入登记" } else { "未写进登记（本次写登记失败）" }
                $state = "未知（进程表读不出来）"
                if ($null -ne $table) {
                    $state = if ($null -ne $table[[int]$e.pid]) { "在" } else { "已退出" }
                }
                Write-Host ("    {0,-16} 启动器 PID {1}  创建时刻 {2}  {3}  进程：{4}" -f $label, $e.pid, $e.started_utc, $written, $state)
            }
        }
        Write-Host "  本次启动不计为成功：运行窗（run-manifest.json）里没有这次启动的记录，它不能作正式窗口的锚点。" -ForegroundColor Red
    }

    function Append-PidLine([int]$procId, [string]$kind, [string]$name, [string]$log) {
        # pids.txt 追加式历史日志（R8-I6/T55：不参与存活检测）：pid<tab>
        # kind<tab>name<tab>log<tab>mode<tab>utc。
        $line = "{0}`t{1}`t{2}`t{3}`t{4}`t{5}" -f $procId, $kind, $name, $log,
            $Mode, (Get-Date).ToUniversalTime().ToString("o")
        Add-Content -Encoding UTF8 -Path $pidsFile -Value $line
    }

    function Start-DemoProcess([string]$kind, [string]$name, $magicVal, [string[]]$argList) {
        $argList = @("-u") + $argList
        $log = Join-Path $LogDirAbs ("{0}-{1}-{2}.log" -f $kind, $name, $stamp)
        $errLog = "$log.err"
        Write-Host ("启动 {0} {1} -> {2}" -f $kind, $name, (Split-Path $log -Leaf))
        $quotedArgs = @($argList | ForEach-Object {
            if ($_.Contains('"')) { throw "Unsupported quote in process argument" }
            '"' + $_.TrimEnd('\') + '"'
        })
        $p = Start-Process -FilePath $PythonExeAbs -ArgumentList $quotedArgs `
            -WorkingDirectory $RepoRoot -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput $log -RedirectStandardError $errLog
        $registeredStart = (Get-Date).ToUniversalTime().ToString("o")
        try { $registeredStart = $p.StartTime.ToUniversalTime().ToString("o") } catch { }
        $script:manifest += [ordered]@{
            kind = $kind; name = $name; pid = $p.Id
            log = $log; err_log = $errLog
            started_utc = (Get-Date).ToUniversalTime().ToString("o")
            command = ($PythonExeAbs + " " + ($argList -join " "))
        }
        Append-PidLine $p.Id $kind $name $log
        # T55 实例登记（instances.json，锁内）：存活三要素据此核验
        $newEntry = [ordered]@{
            pid = $p.Id; kind = $kind; magic = $magicVal; mode = $Mode
            started_utc = $registeredStart
            log = $log; account_hint = $accountHint
            argv = @($PythonExeAbs) + $argList
            data_dir = $DataDirAbs; deployment_dir = $RepoRoot
            deployment_sha = $DeploymentSha; gateway_config = $GatewayConfigAbs
        }
        if ($Mode -eq "PaperSoak") {
            # T245：PaperSoak 的验证身份（不能带 -DeploymentSha 的"固定部署"核对，把部署树
            # HEAD 记进登记，供角色死亡后的受支持恢复路径核对；deployment_sha 的语义不变，
            # 保持空串）。Demo 的登记不加这一块——Demo 路径的行为逐字节不变。
            $newEntry["verified_identity"] = [ordered]@{
                tree_head = $script:TreeHead; deployment_dir = $RepoRoot
                data_dir = $DataDirAbs; mode = "PaperSoak"
            }
        }
        $script:RegistryKept += $newEntry
        Write-InstancesFile $InstanceRegistryFile $script:RegistryKept
        return $p.Id
    }

    Write-Host ""
    if ($Mode -eq "Demo") {
        Write-Host "== 启动模拟盘进程（Demo：真实 demo 账户成交路径，固定 0.01 手） =="
    } else {
        Write-Host "== 启动模拟盘进程（PaperSoak：--paper 影子券商，绝不连真实下单通道） =="
    }

    # 1) 每配置一个运行器（先启动：写出意图/心跳/paper 状态）；
    #    该 magic 已有存活运行器 → 跳过（R8-I6：绝不并行第二份）
    foreach ($p in $parsedConfigs) {
        $c = $p.file
        $magic = $p.magic
        if ($aliveRunners.ContainsKey($magic)) {
            Write-Host ("跳过策略 {0}（magic {1} 已有存活运行器 PID {2}——绝不并行第二份；" -f $c.Name, $magic, $aliveRunners[$magic]) -ForegroundColor Yellow
            Write-Host "       如确认旧进程已死，先核对旧日志尾部再人工清理 instances.json 该条目）" -ForegroundColor Yellow
            continue
        }
        $runnerArgs = @(
            (Join-Path $RepoRoot "scripts/live_runner.py"),
            "--data-dir", $DataDirAbs,
            "--loop",
            "--config", $c.FullName,
            "--gateway-config", $GatewayConfigAbs,
            "--risk-config", $RiskConfigAbs,
            "--sessions-config", $SessionsAbs,
            "--spread-model", $SpreadModelAbs
        )
        if ($Mode -eq "PaperSoak") {
            $runnerArgs += "--paper"
        }
        Start-DemoProcess "runner" "$magic" $magic $runnerArgs | Out-Null
    }

    # 运行器完成一轮才起风控（T222）：本次配置里的每个 magic 都要完成一轮——新启动的按
    # 脚本刚启动的启动器核对，因已有存活运行器而跳过的按登记里的那一项核对。风控先于
    # 运行器心跳落盘启动会把心跳缺失写成 halt.json，所以顺序不变；固定 8 秒换成逐个核对。
    # 子进程一起来就退出的，在这里等不到心跳，到上限报启动失败。
    $runnerRoles = @()
    foreach ($magic in @($magics.Keys | Sort-Object)) {
        $runnerRoles += @{ kind = "runner"; key = [string]$magic; entry = (Get-RegistryEntry "runner" $magic) }
    }
    if (-not (Wait-RolesReady "运行器" $runnerRoles $LiveDirAbs)) {
        Invoke-PartialStartFailure "运行器没有全部完成一轮（见上面的 role-not-ready）"
        exit 1
    }

    # 2) 一个风控 --loop（PaperSoak：--paper-state 聚合读全部 state-<magic>.json，
    #    不连终端；Demo：直连真实 demo 终端只读账户）；已有存活风控 → 跳过
    if ($aliveRoles.ContainsKey("risk")) {
        Write-Host ("跳过风控进程（已有存活 PID {0}——绝不并行第二份）" -f $aliveRoles["risk"]) -ForegroundColor Yellow
    } else {
        $riskArgs = @(
            (Join-Path $RepoRoot "scripts/risk_process.py"),
            "--data-dir", $DataDirAbs,
            "--loop",
            "--gw-config", $GatewayConfigAbs,
            "--interval", "10.0",
            "--config", $RiskConfigAbs,
            "--sessions-config", $SessionsAbs
        )
        if ($Mode -eq "PaperSoak") { $riskArgs += @("--paper-state", $PaperStateAbs) }
        Start-DemoProcess "risk" "account" $null $riskArgs | Out-Null
    }

    # 风控完成一轮有效检查（心跳带 risk_cycle_ok）才起对账（T222）：只看心跳新鲜不够——
    # 等终端、断线降级、账户取数失败的轮次写出来的心跳也是新鲜的。固定 2 秒换成核对。
    if (-not (Wait-RolesReady "风控" @(@{ kind = "risk"; key = "risk"; entry = (Get-RegistryEntry "risk" $null) }) $LiveDirAbs)) {
        Invoke-PartialStartFailure "风控没有完成一轮（见上面的 role-not-ready）"
        exit 1
    }

    # 3) 一个对账 --loop（PaperSoak：--paper-state 同上；Demo：直连终端）；
    #    已有存活对账 → 跳过
    if ($aliveRoles.ContainsKey("reconcile")) {
        Write-Host ("跳过对账进程（已有存活 PID {0}——绝不并行第二份）" -f $aliveRoles["reconcile"]) -ForegroundColor Yellow
    } else {
        $reconArgs = @(
            (Join-Path $RepoRoot "scripts/live_reconcile.py"),
            "--data-dir", $DataDirAbs,
            "--loop",
            "--gw-config", $GatewayConfigAbs,
            "--interval", "30.0"
        )
        if ($Mode -eq "PaperSoak") { $reconArgs += @("--paper-state", $PaperStateAbs) }
        Start-DemoProcess "reconcile" "all" $null $reconArgs | Out-Null
    }

    # ---- T226：宣布部署完成之前的最终核对（四个角色都在、都能工作）----
    # 登记里的全部角色：本次配置的每个 magic 的运行器、风控、对账——本次新起的和因存活而跳过的都核。
    $deployRoles = @()
    foreach ($magic in @($magics.Keys | Sort-Object)) {
        $deployRoles += @{ kind = "runner"; key = [string]$magic; entry = (Get-RegistryEntry "runner" $magic) }
    }
    $deployRoles += @{ kind = "risk"; key = "risk"; entry = (Get-RegistryEntry "risk" $null) }
    $deployRoles += @{ kind = "reconcile"; key = "reconcile"; entry = (Get-RegistryEntry "reconcile" $null) }
    if (-not (Wait-DeploymentReady $deployRoles $LiveDirAbs @($magics.Keys))) {
        Invoke-PartialStartFailure "四个角色没有全部通过最终核对（见上面的 deploy-not-ready）"
        exit 1
    }

    # ---- T226：唯一的部署完成时刻 ----
    # 最终核对通过之后只取一次，含小数秒；运行窗这次启动的 started_utc、启动器清单的 started_utc 写的都是
    # 这一个原串，最后打印一行 deploy_completed_utc=<原串> 供部署记录照录。各角色自己的启动时刻另在各处。
    $script:DeployCompletedUtc = (Get-Date).ToUniversalTime().ToString("o")

    # ---- C-1 run-manifest：锁临界区内追加（与实例登记同段，绝不覆盖 runs） ----
    # 本次有被跳过的存活实例 = 恢复重启（kind=restart）；全新拉起 = start。
    # 重建窗：runs 中当前 mode 最早 started_utc → now（重启不清窗，B 组
    # demo_check --accept 据此判定运行窗）。经原子替换写入；之后任何一步失败都由
    # Undo-RunRecord 撤掉这一条。
    $runKind = "start"
    # T245：收编/恢复也续窗——它接的是同一份运行窗与纸面状态（重启不清窗）。kind 不造新值：
    # demo_check 的 manifest.run 校验只认 start|restart，新 kind 会破坏验收检查；语义上
    # "本次启动延续了已存在的运行代"与既有 restart（"有实例因存活被跳过"）同属一代延续。
    if ($aliveRunners.Count -gt 0 -or $aliveRoles.Count -gt 0 -or $script:Adopted) { $runKind = "restart" }
    $runs = @()
    if (Test-Path $RunManifestFile) {
        $existing = Get-Content -Raw -Encoding UTF8 $RunManifestFile | ConvertFrom-Json
        $runs = @($existing.runs | Where-Object { $null -ne $_ })
    }
    $runs += [ordered]@{ started_utc = $script:DeployCompletedUtc; log_dir = $LogDirAbs; kind = $runKind; mode = $Mode }
    $manifestObj = [ordered]@{
        schema_version = 1
        mode = $Mode
        magics = @($magics.Keys | Sort-Object | ForEach-Object { [int]$_ })
        runs = @($runs)
        account_hint = $accountHint
    }
    Write-TextAtomic $RunManifestFile (($manifestObj | ConvertTo-Json -Depth 6) + "`n")
    $script:ManifestAppended = $true

    # ---- 本次运行清单（LogDir 内，运维浏览用） ----
    $manifestFile = Join-Path $LogDirAbs ("demo-run-{0}-{1}.json" -f $Mode, $stamp)
    @{ started_utc = $script:DeployCompletedUtc
       mode = $Mode
       repo_root = $RepoRoot
       config_dir = $ConfigDirAbs
       paper_state_dir = $PaperStateAbs
       skipped_alive_runners = @($aliveRunners.Keys | ForEach-Object { [int]$_ })
       processes = $manifest } | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $manifestFile
    $script:LauncherManifestWritten = $true

    # ---- T180：锚点证据留存（Demo 部署启动；锁内、原件原字节） ----
    # manifest/launcher/instances 三副本进 <DataDir>\live\evidence\run-<序号>\，
    # 各自 sha256 打印在启动输出里，供 phase-f-log 部署记录引用。留存失败
    # 退出 1：进程已启动，但本次启动不能作正式窗口锚点（fail-closed，见
    # runbook §4.1/§6.3）。T226 起它和启动阶段的其他失败同一套处置：抛出去，
    # 由外层的 catch 撤掉运行窗里的记录、写 killSwitch、列出已启动的角色。
    if ($Mode -eq "Demo") {
        Write-Host ""
        Write-Host "== 证据留存（T180；formal_descriptor.py 的锚点输入） =="
        $script:EvidenceDir = Join-Path $LiveDirAbs ("evidence\run-" + ($runs.Count - 1))
        $script:EvidenceDirExisted = (Test-Path -LiteralPath $script:EvidenceDir)
        & powershell -NoProfile -ExecutionPolicy Bypass -File `
            (Join-Path $PSScriptRoot "save_run_evidence.ps1") `
            -LiveDir $LiveDirAbs -RunIndex ($runs.Count - 1) `
            -Manifest $RunManifestFile -Launcher $manifestFile -Instances $InstanceRegistryFile
        if ($LASTEXITCODE -ne 0) {
            Write-Host "× 锚点证据留存不完整（run-$($runs.Count - 1)）——进程已启动，但正式窗口不能用本次启动作锚点；排查后重新部署再起算。" -ForegroundColor Red
            throw "锚点证据留存不完整（run-$($runs.Count - 1)）"
        }
    }

    # T226 评审 S8：启动成功、但风控其实停着——恢复 / 重启路径不做残留核对，失败的启动留下的 killSwitch 和风控写的
    # halt.json 还在时再启动一次会成功，而部署并没有在开仓。这里说一声。
    $stillStopped = @()
    foreach ($name in @("killSwitch", "halt.json")) {
        if (Test-Path -LiteralPath (Join-Path $LiveDirAbs $name)) { $stillStopped += $name }
    }
    if ($stillStopped.Count -gt 0) {
        Write-Host ""
        Write-Host ("  [!] 风控处于停机状态（{0} 在 {1}）：开仓腿被拒——这次启动虽然完成，部署并没有在开仓。确认这是有意的；是失败了的启动留下的，按 runbook §6.8 第 7 步处置（移除 killSwitch 和风控写的 halt.json）之后再来。" -f ($stillStopped -join "、"), $LiveDirAbs) -ForegroundColor Yellow
    }
    Write-Host ""
    Write-Host ("模式 {0}：本次新启动 {1} 个进程（登记表：{2}；PID 历史日志（追加式）：{3}；运行清单：{4}；运行窗：{5}）" -f $Mode, $manifest.Count, $InstanceRegistryFile, $pidsFile, $manifestFile, $RunManifestFile)
    # 部署记录照录的一行（T226）：运行窗这次启动的 started_utc、启动器清单的 started_utc 就是这个原串
    Write-Host ("deploy_completed_utc=" + $script:DeployCompletedUtc)
    Write-Host "停止（killSwitch）：New-Item -ItemType File data/live/killSwitch   （先停开仓；恢复=只移除停机信号，重启仅针对已确认退出的进程）"
    Write-Host "停止（-Stop）      ：复用同一完整固定部署参数；先禁用 supervisor 并设置 killSwitch，见 runbook §6.3（整树核验，保留登记）"
    Write-Host "日常检查        ：$PythonExeAbs scripts/demo_check.py --day YYYY-MM-DD   或 --summary"
    Write-Host "阶段 F 验收     ：$PythonExeAbs scripts/demo_check.py --accept   （严格：无样本/未覆盖=未验收）"
} catch {
    # T226：启动阶段（"---- 启动 ----"之后：已经有角色在跑——本次启动的，或因存活而跳过的）出的一切异常都按
    # 部分启动失败处置：撤掉运行窗里的记录、写 killSwitch、列出已启动的角色、非零退出。启动之前的异常原样
    # 上抛（和以前一样）。
    if (-not $script:StartPhase) { throw }
    Undo-RunRecord
    Invoke-PartialStartFailure ("启动阶段出错：" + $_.Exception.Message)
    exit 1
} finally {
    if ($null -ne $script:InstancesLockHandle) {
        $script:InstancesLockHandle.Close()
        $script:InstancesLockHandle = $null
    }
}
