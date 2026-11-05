# CURRENT_TASK.md — 统一任务记录

一个任务一块。**同时只允许一个任务处于「进行中」**，历史任务移到文件末尾「已完成任务」。
本文件是 AI 与负责人的共同事实来源：AI 只按本文件的任务块施工，超出方块范围的改动先报告。

---

## 使用规则

1. **验收标准必须先由负责人确认。** 未确认前，任务状态只能是「待确认」，AI 不得进入实现阶段。
2. **施工过程中不得为让任务通过而降低标准。** 需要改标准时，先改本文件并写明理由与影响，再改代码。
3. AI 完成实现后填写「实际完成情况」「测试要求」的实跑结果与「遗留问题」，不得留空、不得写「应该没问题」。
4. 任何未修的缺陷、绕过的限制、不确定判断，必须写进「遗留问题」，不许静默略过。
5. 触碰到需批准范围（见 `AGENTS.md` §9）时，状态转为「等待批准」并停止。

---

## 状态取值

`待确认` → `已确认，进行中` → `待验收` → `已完成` / `已回滚` / `等待批准`

---

# 当前任务

## T-2026-11-05-01｜错价研究系统：WP0 本机复验 + WP1 G1 数据质量验收（Issue #6）

- **状态**：已确认，进行中（仅限 WP0→WP1；WP2/G2、WP3/G3、WP4/G5 不自动开工）
- **负责人决策**：2026-11-05 明确确认「研究错价，尤其市场情绪造成的疑似过度低估」为产品核心，并指令上传 GitHub 布置任务。
- **执行主体**：由具备 Mac 本地访问权限的当前执行 Agent（WorkBuddy / Codex 等）接手；本条 GitHub 派工不代表任何 Agent 已自动启动。
- **任务与权威规格**：Issue #6 及 `my-ai-context/projects/investment-os/handoffs/20261105_chatgpt_mispricing_system_dispatch.md`；遵守本仓库 `AGENTS.md`。
- **静态核查基线**：`main@2b6498fa5515e441672d5f60f4d5ef894895a922`（2026-10-20，2026-11-05 读取）；它是远端基线，**不是本机验证的代码 SHA**。
- **历史任务**：2026-10-20 的 T-2026-10-20-01、2026-10-19 的 T-2026-10-19-06 均为「已实现待验收」，原状保留，不以本任务代替验收。

### 核心问题及禁止的假结论
1. 异常大跌 / 低 PE / 破净只是**疑似错价线索**，不是内在价值证明；必须与财务质量、行业结构性变化、治理风险、负债、流动性和竞争性解释对照。
2. 旧 `scanner.py` 是动量40%+低波25%+均线20%+量能15%，不得标作价值低估雷达；旧 `dataset.py` 是今天成交额前 N 回看历史，含样本选择偏差，旧策略绩效不得称为真实 alpha。
3. 新 PIT 数据层未接通旧快照 / 机会雷达；不能用页面存在、历史测试绿了替代财务口径核验。
4. 允许 `NO_BUY`、`INSUFFICIENT_EVIDENCE`、`VALUE_TRAP_RISK`、`REVIEW`；不强制给买点/目标价/收益承诺。

### WP0｜开工前只读基线和冲突排查（第一道门）
- 本机执行 Agent 先读取 `AGENTS.md`、此任务、Issue #6、`docs/20261020_G1_HANDOFF.md` 与最近交接；检查真实工作区、`git status`、工作分支、远端 HEAD、未合并 PR、未提交 diff、备份及正式账本位置/哈希。
- 无授权不得 `reset --hard` / 删除旧文件 / 覆盖未提交工作 / 操作真实账本；远端 GitHub 静态可读不等于 Mac 实机通过。
- 记录基线 Python / 前端测试的**真实运行结果**。最近一次历史报告是 `94 passed, 2 skipped`，本轮不能照抄冒充新测试。
- 输出 `WP0_BASELINE.md`（本地分支/SHA、冲突、回滚点、数据读写范围及 GO/BLOCKED）。

### WP1｜只在研究隔离区完成 G1 收尾
- 从至少 20 份原始上市公司披露文件，按预先覆盖不同年份、行业、财务状态（亏损/退市/更正/普通）抽样，逐项核对历史数据的实际公告日、披露当时版本、归母利润/每股收益、股本口径、经营现金流等**能取到的字段**；原始链接/页码、期别、单位、第三方数值、偏差及失败样本须在报告中可追溯。20 份是**核对样本规模**，不是策略检验样本量。
- 证明 `netProfit`（合并）与 `PARENT_NETPROFIT`（归母）不可混用；明确 `epsTTM`、股本、复权价/不复权价、现金流比率 vs 绝对额的口径。缺失字段必须是 `UNKNOWN`，不得填 0 或用大模型填数字。
- 复验 2018-10-01 / 2020-07-01 / 2024-01-02 等 PIT 时点及反例；必须显示财报更正历史和“现今回填的过去数据”不能被误当作当时最初版本的限制。
- 核对 BaoStock 5,563 与腾讯 5,573 的 10 个标的口径差异；复查错误退市标记、ST、停牌与历史行业分类缺口。
- 产出字段可用矩阵（来源、最早可靠时间、缺失率、时间可信等级、是否可用于 G2），严格区分“能复算”“有原文证据”“历史不可还原”。
- 仅做针对性回归与必要的最小修复；涉及新增依赖、研究库 schema 变化、正式 API、构建链、付费、正式账本写入或部署，先标 `等待批准`，取得单独确认后方可改。**不立即执行 37 小时全市场回填**。

### WP1 验收 / GO-NO-GO（必须全部给证据）
- [ ] 当前真实工作区与 GitHub 远端源码基线差异已查清，旧数据和正式账本未破坏；只读正式账本前后哈希（或者明确不能验证）。
- [ ] 披露原文抽核 >=20 份；每条有可访问来源、页码/章节、日期、数值单位、对照差异与异常处置。
- [ ] PIT 严格防未来数据 + 人工植入的未来公告测试，包含更正/退市/停牌/ST/缺失边界反例；清晰标记无法恢复的历史版本。
- [ ] 估值所需字段可用/不可用矩阵已完成，归母净利润与合并净利润、现金流绝对额与比率不混用。
- [ ] 输出 `G1_GO_NO_GO.md`，明确哪些时间段/行业/指标可以支撑历史估值，以及哪些不可以。
- [ ] Python pytest / compileall 与涉及改动对应的质量门实跑（未改前端不强迫重建）；失败必须列出测试 ID，未跑则写未跑。
- [ ] 新证据写入研究报告或私有交接（不得泄漏持仓、交易、密钥或原始敏感本地数据）；给出源码 SHA、回滚步骤、未完成/待确认事项。
- [ ] 若任一关键口径/历史版本无法支持可信研究，**G1=NO-GO**，停止历史收益结论；只允许升级为明确标记局限的单公司研究辅助。

### 后续门控，不属于当前施工授权
- **WP2 / G2**：G1=GO 后再登记范围，冻结细分非金融行业与约 10–20 个案例（至少 10 个可逐行复算，包括负例），输出异常价格→基本面证伪→保守/基准/乐观估值区间→安全边际与拒绝原因。用已知 PIT 证据而非推测利润；不重做 UI。
- **WP3 / G3**：同一批事前候选，比较立即入场 A / 最多等 60 交易日市场确认 B，固定终点 252 交易日，未买入仍进分母；收益净额、现金等待成本、MAE、最大回撤、区间估计与随机等待安慰剂完整报告。
- **WP4 / G5**：通过数据和策略验收后接入现有 Tauri + React；保护 Linear 侧栏、明暗主题、持仓与会计模块。

### 本轮修改影响范围
- **允许**：上述只读核验；研究隔离报告/测试；确有证据支持且经范围声明的 `investment_os/research/pit/` 最小问题修复。
- **默认不改**：`portfolio/`、`storage/`、正式账本 `investment_os.db`、`daily_close.py`、`api/`、`frontend/`、`desktop/`、旧回测入口与旧策略逻辑。
- **数据影响**：只允许独立研究库/临时样本，读写前声明目标文件；正式账本仅只读哈希。
- **UI / API / 发布**：本轮无变更。
- **回滚**：代码按当轮可追溯 commit 用 `git revert`；严禁 `reset --hard` / 强推；研究临时数据清理也要先核对用户现有数据并单独申请。
- **本次任务派发验证**：仅验证远端文档/Issue 已写入；**本机代码测试、G1 质量结果尚未运行**。

---


## T-2026-10-20-01 G0 基线审查 + G1 数据源/历史可用性审计（GitHub Issue #6）

- **状态**：已实现，待负责人验收（2026-10-20 14:37–15:05）
- **负责人**：你（2026-10-20 14:18 截图 Issue #6 + 「工作」）
- **执行**：阿布（WorkBuddy）
- **范围依据**：Issue #6 §3 —— 「第一条实际施工任务应为 G0 + G1 的数据源/历史可用性审计，
  而非一次性重写 UI 或跑模型」。本轮**不碰界面、不跑策略绩效结论**。

### 本轮目标

1. G0：核对仓库基线、旧研究模块引用图、数据与备份位置，给出保留/迁移/退役清单与回滚方式。
2. G1：用真实接口验证「能不能拿到当时真的知道的数据」——公告日、退市、ST、停牌、
   两源金额能否互证、以及过去某一天会不会看到未来的财报。
3. 产出可复查的覆盖报告与「不能用的数据」清单，供负责人判断是否付费买数据。

### 修改范围

- **新增** `investment_os/research/pit/`（`store.py` / `sources.py` / `audit.py` / `report.py`）。
- **新增** `tests/test_pit_time_machine.py`（10 条）。
- **修改** `investment_os/research/paths.py`（`pit_db_path()`）、`investment_os/cli.py`
  （`pit-audit` / `pit-early-check` / `pit-report` 三个子命令）。
- **新增数据** `$APP_DATA_DIR/research/pit.db`（与 `research.db`、正式账本都是独立文件）。
- **新增产物** `docs/G0_BASELINE_AND_RETIREMENT.md`、`docs/G1_DATA_SOURCE_AUDIT.html`、
  `artifacts/pit-audit/{g1_coverage.json,g1_early.json}`。
- **不改**：`research/` 其余 9 个文件、`portfolio/`、`storage/`、`api/`、`frontend/`、
  正式账本 `investment_os.db`、`daily_close.py`。

### 验收标准与实际结果

| 验收项 | 要求 | 实测 |
|---|---|---|
| 研究数据与账本隔离 | 无连接、无 join | `pit.db` 独立文件；账本 sha256 `dd4feffc…` 与开工一致 |
| 公告日可用 | 每条财务事实带实际披露日 | 15,092 条，**缺公告日 0 条** |
| 时光机 | 过去快照不得含未来财报 | 3 个观察日 **0 泄漏**；2018-10-01 最新可见报告期为 2018-06-30 |
| 退市覆盖 | 含已退市公司、不越界 | 339 只退市（主板 294 / 创业板 42 / 科创板 3）；样本 6 只，2021–2026 每年一只 |
| 两源互证 | 同口径 EPS 一致 | 144 个年报，**142 个相差 ≤2%（98.6%）** |
| PE 闭环 | 自算 PE 与第三方一致 | 71 个「股票×日期」，**98.6% 落在 ±10%**，中位差异 0.0% |
| 投资域复原 | 逐只判定当时可买 | 3 个交易日：2018-09-28 纳入 26/36、2020-07-01 23/36、2024-01-02 32/36 |
| 对抗测试 | 未来公告必须被拒 | 注入「2022 才公告的 2020 年报」→ 2020/2021 快照均看不到；检测器能抓出人为植入的泄漏 |
| 测试不降 | 不低于基线 82 | **94 passed, 2 skipped** |

### 关键结论

1. **不用买 Tushare 也能做 PIT**：BaoStock 免费提供证券主数据（含退市/上市日）、
   日线（含 ST/停牌）、财务（含 pubDate）、复权因子；东财补绝对额与交叉校验。
2. **免费源的三处硬缺口**：历史行业分类只有当期快照（退市股 339/339 无标签）；
   东财逐日 PE/PB 只到 2018 年；两家都不保留财报更正版本（本轮已加版本机制，从今天起留痕）。
3. **一个会让人算错的坑**：BaoStock 的 `netProfit` 是**合并净利润**，不是归母。
   两源净利润完全一致率只有 9.7%，其中 1 笔正负号相反（万科 2024Q1）。
   用 `netProfit` 直接算 PE 会得到错误结论，必须用 `epsTTM` 或自算归母利润。
4. **主数据有 2 只误标退市**（近 30 天仍交易）：样本已用「名称含退市标记」筛掉，
   正式使用该字段时必须二次校验。
5. **价格、股本、利润三条线已经闭合**：用当天不复权收盘 ÷ 当天可见的 TTM 每股收益自算 PE，
   与东财 PE_TTM 的 71 个配对里 98.6% 落在 ±10%，说明三处口径没有互相打架。
6. **「有退市公司」不等于「知道当天能买什么」**：已按六条规则（上市/退市/成交/ST/上市年限/流动性）
   在样本内逐只复原三个历史时点，被排除的原因逐条列出。全市场复原仍待回填。

### 测试与实跑证据

- Python：`94 passed, 2 skipped`（基线 82 + 新增 12）；`compileall` 0 错。
- 审计实跑：36 只样本（30 分层 + 6 退市），109,107 根日线，15,092 条财务事实。
- 2012–2015 抽检：6 只 × 176 条事实，**无公告日缺失**，45.6 秒。
- 全市场回填估算：日线约 6.3 小时、财务约 30.8 小时（单线程，实测单只 4.08s / 20.07s）。
- 报告：`docs/G1_DATA_SOURCE_AUDIT.html`（单文件，file:// 可开，1280 宽无横向溢出）。

### 遗留问题

| # | 问题 | 影响 | 处置 |
|---|---|---|---|
| L-34 | 全市场未回填（只有 36 只样本） | 不能直接跑全市场回测 | 需先定分片/多进程方案，约 37 小时单线程 |
| L-35 | 历史行业分类缺失 | 「当时行业中位数」规则无法严格复现 | 降级为全市场分位，或购买含历史行业的源 |
| L-36 | 2012–2017 无现成 PE/PB 序列 | 估值分位必须自算 | 用「不复权收盘 ÷ 当时已知 TTM EPS」 |
| L-37 | 财报更正无历史版本 | 2026 年前的追溯调整不可还原 | 已加版本表，从今天起每次抓取留痕 |
| L-38 | `baostock` 只装在隔离目录，未写入依赖清单 | 换机器重跑需要手动装 | 需负责人批准 `requirements-research.txt` |
| L-39 | 北交所、B 股未覆盖 | 回测域不完整 | 显式排除并写进策略说明 |
| L-40 | 主数据 2 只误标退市 | 直接按 status 过滤会漏股 | 名称含退市标记 + 最后交易日双重校验 |
| L-41 | 尚未与财报原文逐份对照 | 两源互证不等于原文正确 | G2 之前抽 20 份原始年报人工核对 |
| L-42 | 投资域复原只在 36 只样本内 | 不能直接说「全市场历史可投资域已复原」 | 随全量回填一起做，需先定分片方案 |
| L-43 | 腾讯枚举 5,573 vs BaoStock 5,563，差 10 只未解释 | 两个来源的「全市场」口径不同 | 做代码差集（上市地/类型/退市状态），不假设任一方是真值 |

---

## T-2026-10-19-06 本轮聚焦：市场状态 / 量化实验室 / 机会雷达（Issue #5）

- **状态**：已实现，待负责人验收（2026-10-19 15:40–16:20）
- **负责人**：你（2026-10-19 15:40 截图「干活儿」，指向 GitHub Issue #5）
- **执行**：阿布（WorkBuddy）
- **范围依据**：Issue #5 顶部「本轮唯一生效施工范围」。**券商账户接入、持仓更新、QMT/PTrade、
  对账单导入全部暂停**，本轮不触碰。

### 本轮目标

1. 新建**独立研究数据层**：真实行情 → 版本化数据集 → 数据质量门，与正式账本物理隔离。
2. 【市场状态】页面：趋势 / 波动 / 量能 / 宽度 / 行业相对强弱，确定性规则 + 判定证据 + 历史变迁。
3. 【量化研究】页面：至少一个真实可复现实验，含净值、基准、同池等权、回撤、换手、分状态绩效。
4. 【机会雷达】页面：不再返回硬编码空列表，由真实因子与质量门产出候选，带理由/风险/失效条件。
5. 三个页面必须出现在真实 `.app` 中，小窗口与深浅主题可用。

### 修改范围

- **新增** `investment_os/research/`：`paths.py`、`feed.py`、`store.py`、`dataset.py`、
  `regime.py`、`backtest.py`、`strategies.py`、`lab.py`、`scanner.py`、`snapshot.py`。
- **新增** `frontend/src/api/research.ts`、`lib/useResearchBoard.ts`、`components/LineChart.tsx`、
  `pages/Market.tsx`、`pages/Quant.tsx`；重写 `pages/Opportunities.tsx`。
- **修改** `investment_os/api/desktop.py`（三个只读端点 + `/api/opportunities` 投影）、
  `investment_os/api/__main__.py`（启动后台构建快照）、`investment_os/cli.py`（`research-build`）、
  `investment_os/components/ui.tsx`（SectionHeader 支持图标）、`router.tsx`、`Sidebar.tsx`、`AppShell.tsx`。
- **新增** `tests/test_research_engine.py`（20 条）。
- **不改**：正式账本 `investment_os.db` 的任何表与数据、会计口径、`portfolio/`、
  `storage/` schema、`daily_close.py` 写路径。

### 验收标准

- 研究数据写在 `$APP_DATA_DIR/research/`，**与 `investment_os.db` 无连接、无 join**。
- 回测：信号 T 日收盘计算、T+1 开盘成交；100 股整手；涨停/跌停/停牌不可成交；
  佣金、印花税、滑点、现金约束全部生效；无净值序列不得画曲线。
- 市场状态：标签由固定规则产生，页面能看到「规则 → 观测值 → 结论」。
- 机会雷达：候选带数据日期、因子依据、风险、失效条件；无数据时说明缺项，不用演示数据填充。
- 偏差必须显式：**同池等权基准**与「相对等权」列必须存在，且在页面上说明选择偏差。
- Python 测试数不得低于基线 62；前端 typecheck / test / build 全绿；产物仍是单文件 + evidence。

### 实际完成

- **数据层**：腾讯批量报价枚举出 5573 个 A 股代码 → 按当日成交额取前 400 → 390 只通过质量门，
  24.97 万根前复权日线，覆盖 2024-01-22 → 2026-10-16。
- **市场状态**：2026-10-16 判定「偏防御」（趋势分 -2、宽度 31%、波动分位 24%、量能 1.02）。
- **量化实验**：7 个实验（动量 20/40、低波动、均值回归 × 5/10/20/40 调仓）。
  关键结果：同池等权 +222.8%，动量 20/20 仅 +146.6%（**跑输 23.6%**）；
  动量 40/20 +280.7%（跑赢 17.9%）；低波动 +47.1%（跑输 54.4%）。
  → 大多数「超额」来自选池偏差，不是策略；页面照实展示。
- **机会雷达**：8 个候选（中国石油、中国移动、交通银行等），评分含动量/波动/趋势/量能四项分位。
- **API**：`/api/research/board`、`/api/research/experiments/{id}`、`/api/opportunities`（改为真实投影）。
- **前端**：新增「市场状态」「量化研究」两个导航项，重写「机会雷达」；6 张截图（浅/深各 3 页）。

### 测试结果（2026-10-19 实跑）

- Python：`82 passed, 2 skipped`（基线 62 → 新增 20 条，无回归）。
- 前端：`typecheck` 通过；`npm run test` 22 passed（基线 22）；`npm run build` 单文件 342.9 KB + evidence。
- 截图：`frontend/artifacts/research-review/{market,quant,opportunities}-{light,dark}.png`，
  实跑 `file://` 产物 + 注入本地 bridge，控制台无报错。

### 遗留问题（已登记，不静默略过）

- **L-26 腾讯历史接口限流**：批量抓取约 400 只后，腾讯网关对后续请求（含 curl）返回 501 挑战页。
  已加全局节流（120ms/请求、4 并发、指数退避）与新浪备源。代价：重抓会变慢；
  新浪是**不复权**，已有前复权数据的标的不允许被覆盖（`symbol_has_source` 守卫）。
- **L-27 三只标的口径被备源覆盖**：`sh600519` / `sz000001` / `sh601318` 在验证备源时被新浪不复权数据
  写入。现有快照不受影响；下次腾讯恢复后重抓会覆盖回前复权。重抓前不要把这 3 只当成已核准。
- **L-28 幸存者/选择偏差未消除**：股票池按**构建当日**成交额选出，退市与长期停牌样本缺失，
  绝对收益不可外推。页面已写明，判断策略请看「相对同池等权」。
- **L-29 历史长度上限 640 个交易日**：免费接口上限，无法覆盖完整牛熊周期。
- **L-30 行业相对强弱用 ETF 代理**：不是官方行业分类，已在页面标注。
- **L-31 精选资讯未实施**：Issue #5 的 P1 模块。新闻源授权边界尚未核实到一个可自动化的稳定接口，
  本轮按 P0 优先交付，不做全量抓取。
- **L-32 估值/资金流/财报因子未接入**：候选只含价量因子，不含基本面；页面已写明。
- **L-33 桌面 sidecar 新增 `requests` 依赖**：腾讯网关对 urllib 的 TLS 指纹返回 501，必须用 requests。
  已写入 `requirements-desktop.txt`；冻结体积会略微增加。

---

## T-2026-10-19-05 一次交付：图标曲线 / 收盘日线 / L-20 / 两条调研

- **状态**：已完成，待负责人验收（2026-10-19 14:00–15:00）
- **负责人**：你（2026-10-19 14:02「一口气把全部任务一起全部完成」+ 图标曲线截图）
- **执行**：阿布（WorkBuddy）
- **优先级**：高

### 本轮目标

1. 修掉应用图标里「上升曲线不够丝滑」的观感问题，重出图标并重装应用。
2. 关闭 L-18：收盘后把**真实收盘价**写入 `quotes_daily`，不再让日线停在 2026-10-09。
3. 关闭 L-20：`verified_quotes` 改成「先过滤演示价、再取每个标的的最新真实日期」。
4. 交付 Issue #3 阶段 A：Stock_ana v2.0 只读盘点 + 指标口径复核（不写业务代码）。
5. 交付 Issue #2：华尔街见闻授权 / 可用性 / 条款核查（不写业务代码、不批量抓取）。

### 修改范围

- 图标：`desktop/brand/app-icon.svg`、`desktop/src-tauri/app-icon.png`、`icons/*`、`icons/icon.icns`。
- 新增：`investment_os/data/daily_close.py`、`tests/test_daily_close_refresh.py`。
- 修改：`investment_os/api/desktop.py`（L-20 + 任务标签）、`investment_os/api/__main__.py`
  （启动收盘任务 + 令牌改走 stdin）、`investment_os/cli.py`（`refresh-daily`）、
  `desktop/src-tauri/src/main.rs`（L-21：令牌不再进 argv）、`README.md`、`desktop/README.md`。
- 新增文档：`docs/STOCKANA_V2_AUDIT.html`、`docs/WALLSTREETCN_SOURCE_REVIEW.html`。
- **不改**：会计口径、账本 schema、正式账本业务数据、前端页面结构。

### 验收标准

- 图标曲线在 1024 与 32 px 下都无折角/曲率跳变；`icon.icns` 与 1024 母版同源。
- 收盘任务：15:10 前不跑、周末不跑、非当日行情不写、演示源不写、同日重复跑幂等。
- `verified_quotes`：最新日期只有演示价时，回退到该标的最近一条真实报价（不再整只丢掉）。
- 两份调研报告：每条结论都有可复查证据（文件行号 / HTTP 状态 / 原文摘录）。
- 全部 Python 测试通过；账本 `iterdump()` 与开工基线一致（本轮不手工写正式库；
  收盘任务在 15:10 后按设计自动写入，属功能本身）。

### 实施记录（2026-10-19 14:00–14:55）

- **图标**：原曲线是 3 段三次贝塞尔拼接（`M196 728C292 706 362 662 440 624C520 584 568 522 624 464C686 400 748 330 822 248`），
  两个接点处切线虽近似对齐、但曲率不连续，放大后能看出「折一下」。改为**单段**三次贝塞尔
  `M196 724C276 714 604 466 826 252`，数学上 C∞（全程无接点），起手平缓、后段抬升。
  重新渲染 1024 PNG → `npx tauri icon` → 16/32/64/128/512/1024 + `icon.icns`（789 KB）。
- **收盘日线**：新增 `refresh_daily_closes()`；只写 `source="腾讯财经/收盘"`、`validation_status="validated"`，
  同一 `(symbol,data_date,source)` 已存在且价格相同则计 `unchanged` 不重写。
  启动时在桥接进程内起一个 daemon 线程（20 秒后首检，之后每 10 分钟检查），
  当天已成功过一次就不再跑；`INVESTMENT_OS_DAILY_REFRESH=0` 可关。
- **L-20**：`verified_quotes` 的 SQL 改为先按 `DEMO_SOURCE_MARKERS` 过滤再 `GROUP BY symbol` 取
  `MAX(data_date)`；marker 列表仍只来自 `quote_quality.py`，没有第二份实现。
- **L-21**：Rust 不再把 `--token` 放进 argv，改成 `--token-stdin` 后通过管道写入；Python 读一行即用。
- **调研**：Stock_ana 原包在微信目录找到（`Stock_ana_v2.0.zip`，8.33 MB，49 条目），
  只在 `/tmp` 展开，未安装依赖、未运行训练；华尔街见闻只请求官方文档列出的 2 个端点各 1 次。

### 实跑证据（2026-10-19 14:00–14:55）

| 项 | 结果 |
|---|---|
| 图标 | 1024×1024 透明 PNG；单段曲线；`.icns` 789 KB；16/32/64/128/512/1024 齐全 |
| 收盘任务单测 | `13 passed`（时间门槛 / 周末 / 节假日不倒填 / 盘中价不当收盘 / 演示源 / 幂等 / 失败 / 线程真触发） |
| L-20 回归 | `2 passed`（演示价在新日期不吞掉真实价；只有演示价的标的仍不估值） |
| 桌面桥接测试 | `8 passed` |
| 真实网络实跑（账本副本） | `.venv/bin/python` 对 `/tmp` 副本强制跑：`requested=8 written=8 data_date=2026-10-19`，8 条全部 `腾讯财经/收盘` / `validated`，`job_runs` 记 1 条 success |
| 令牌改走 stdin | 管道输入 `abc123` 启动，握手行返回 `"token":"abc123"`；实机 `ps` 里只剩 `--token-stdin`，无令牌 |
| 重建与安装 | 24.56 MiB；旧包移至 `InvestmentOS_backups/app-before-install-20261019-141615/`；桌面 `.app` 的 `icon.icns` 与源文件 sha256 一致（`e3c7be60…`） |
| 实机启动 | 1 个外壳 + 2 个桥接 PID（one-file 正常）；`127.0.0.1:62633 LISTEN`；窗口恢复 1120×720 @ (160,54) |
| 账本（验收前） | `iterdump()` 212 行 / sha `29b33eb2…`；`quotes_daily` 20 条、最新 2026-10-09；`job_runs` 3 条 |
| Stock_ana 盘点 | 35 个 py / 4,498 行 / 4 个模型权重；`ml/data` 为空；无 `validation_curve.csv`、无 `monthly_ics.csv` |
| 华尔街见闻 | `robots.txt` Allow /；`llms.txt` 允许引用须署名；`/rss` `/feed` 均 404；官方 Skill 两个端点 200 |

### 遗留问题（本轮新增）

| # | 问题 | 状态 |
|---|---|---|
| L-24 | 收盘任务只在应用运行期间存在；关机/不打开应用的日子仍不会刷新 | 开放：常驻需 Gate 3 单独批准，可加 launchd（未安装） |
| L-25 | `--force` 仍会写「今天、≥15:00」的行情；若在 15:00–15:10 之间跑，可能拿到尚未结算完的收盘价 | 低风险：默认自动任务在 15:10 之后；建议下一轮加 15:05 二次校验 |
| L-26 | Stock_ana 的估值/资金流/HMM 三处前视泄漏未修（本轮只审查，不改原工程） | 开放：需负责人决定是否投 2–3 天修复后重跑 |

---

## T-2026-10-19-04 整合版：小窗口 / 深色 / 窗口记忆 / 图标 / 入口（GitHub Issue #4）

- **状态**：Phase 1 已完成，待负责人验收；桌面布局已按 2026-10-19 13:41 指令改为
  「真实 `.app` 放桌面」；图标曲线于 14:20 重做为单段贝塞尔（见 T-2026-10-19-05）
- **负责人**：你（2026-10-19 13:21「继续工作」+ Issue #4）
- **执行**：阿布（WorkBuddy）
- **创建日期**：2026-10-19
- **优先级**：高

### 本轮目标

1. 今日页只保留上证 / 深证 / 创业板三张指数卡；宽屏一行三列、小屏单列，禁止 2+1。
2. 深色与浅色主题的正文、次级文案、表头、时间、来源、状态标签对比度达到 WCAG AA
   （常规文字 4.5:1，大字 3:1）。
3. 窗口大小 / 位置记忆：正常退出时保存，下次恢复；默认 1120×720 非全屏；
   离屏 / 换显示器时钳制到可见区域。
4. 1024×1024 独立图标母版（SVG + PNG）+ `.icns` 多尺寸；Dock / Finder / App 一致；
   不直接裁品牌展示海报。
5. 桌面入口：**真实 `Investment OS.app` 直接放桌面**（不是带箭头的快捷方式）；
   源码文件夹改名 `Investment OS 源码`；`/Applications/Investment OS.app` 指向桌面应用。
6. #2（华尔街见闻）/ #3（Stock_ana v2.0）排在 #4 Phase 1 之后，不并行。

### 修改范围

- 前端：`frontend/src/index.css`（对比度 token）、`frontend/src/pages/Today.tsx`
  （三指数条、正式日线日期、盘中参考）。
- 桌面壳：`desktop/src-tauri/src/main.rs`（窗口状态）、`icons/*`、`brand/app-icon.svg`、
  `frontend/scripts/render-icon.mjs`。
- 构建：重建 frontend / sidecar / app；安装到 `~/Desktop/Investment OS.app`，
  `/Applications/Investment OS.app` 只做符号链接。
- **不改**：会计口径、账本 schema、正式账本业务内容、#2/#3 代码。

### 验收标准

- 1040×660 / 1200×800 / 1440×900 × 明暗主题：无横向溢出；三指数卡在 1040 为三列
  （不是 2+1）；行情表至少代码 / 价格 / 涨跌幅可见。
- 深色关键文字对比度 ≥4.5:1（实际渲染或 DOM 计算，不只看 CSS token）。
- 退出后 `window-state.json` 写入；重启恢复；离屏状态被钳制；不强制全屏；重装后仍保持。
- 图标 1024×1024 透明母版；16/32/64/128/512/1024 与 `.icns`；Dock / Finder / App 一致。
- 账本 `iterdump()` 与基线一致。
- 入口：真实 `Investment OS.app` 在桌面；源码文件夹改名；`/Applications` 指向桌面应用；
  无 `— 启动` 快捷方式、无第二份真实 `.app`。

### 影响范围声明

- 数据：不写账本；窗口状态写在 `$APP_DATA_DIR/window-state.json`，与账本隔离。
- 对外：图标与窗口行为变化；桌面改为真实 `.app`（无箭头）；源码文件夹改名
  `~/Desktop/Investment OS 源码`；`/Applications` 只做链接；旧 `— 启动` 已删除。
- 回滚：把桌面 `.app` 换回 `~/Desktop/InvestmentOS_backups/` 中的旧包；
  `git checkout` 前端 / Rust 改动；删除 `window-state.json` 回到默认窗口；
  如迁移有问题，删除隐藏兼容链接并把源码文件夹改回原名。

### 分项状态

| 项 | 状态 |
|---|---|
| 三指数卡 / 深色对比度 | **已完成**（30 组合全过） |
| 窗口大小 / 位置记忆 | **已完成**（保存 / 恢复 / 离屏钳制实测） |
| 1024 图标母版 + `.icns` | **已完成**（Dock / Finder 一致） |
| 最小窗口 × 明暗主题实跑 | **已完成**（1040/1200/1440 × 明暗） |
| 桌面真实 `.app` + 源码改名 | **已完成**（2026-10-19 13:44–13:52） |
| #2 / #3 | 阶段 A 已交付（T-2026-10-19-05）：见 `docs/WALLSTREETCN_SOURCE_REVIEW.html`、`docs/STOCKANA_V2_AUDIT.html` |

### 实施记录（2026-10-19 13:20–13:40）

- 审计到本机已有未提交改动：标题去掉“报价日期”、今日页只放三指数。**保留**这两项；
  外部改动没有覆盖源码目录或账本。
- 修正三指数网格：`sm:grid-cols-2 xl:grid-cols-3` → `sm:grid-cols-3`，
  1040 宽也是三列，不再出现 2+1。
- 描述恢复正式日线日期（`{data.health.trading_day}`），避免只说“账本最新数据”而看不出过期。
- 浅色 token：`--text-muted` #7a8290→#626b78；`--warning` #b95c39→#a94f2e；
  `--success` #2b856a→#237a61。
- 深色 token：`--text-secondary` #b4bbc6→#c3cad6；`--text-muted` #858d9f→#9aa4b6；
  `--border` #2b303c→#333947。
- 窗口状态：`$APP_DATA_DIR/window-state.json`；默认 1120×720 居中；退出保存；
  离屏 / 换显示器钳制；不持久化全屏。
- 图标：`desktop/brand/app-icon.svg` → `desktop/src-tauri/app-icon.png`（1024，透明）
  → `icons/*`（`.icns` 与多尺寸）；不使用展示海报裁剪。

### 实跑证据（2026-10-19 13:30–13:52）

| 项 | 结果 |
|---|---|
| 响应式矩阵 | `30 runs / 0 problems`；1040/1200/1440 × 明暗 × 5 页；无横向溢出 |
| 三指数卡 | 三种尺寸均 `rowCounts=[3]`，1040 宽也是一行三列 |
| 对比度 | 最低 5.39:1（浅色行情页）；深色最低 6.72:1；全部 ≥4.5 |
| 窗口默认 | 1120×720 @ (160,53)，居中 |
| 窗口恢复 | 1100×700 @ (120,120) → 实际一致 |
| 离屏钳制 | 5000×3000 @ (9000,9000) → 1440×812 @ (0,30)，落在工作区 |
| 真实保存 | `--quit` 后 `window-state.json` 写入 1120×720 @ (160,54) |
| 图标 | 1024×1024 透明 PNG；`icon.icns` 772 KB；16/32/64/128/512/1024 多尺寸 |
| 桌面布局 | `~/Desktop/Investment OS.app` 真实应用；`/Applications/Investment OS.app` 符号链接；旧 `— 启动` 已删除 |
| 源码目录 | `~/Desktop/Investment OS 源码`；旧路径 `~/Desktop/Investment OS` 为隐藏兼容链接 |
| 交易时段 5 轮 | 13:51:58–13:52:31；上证 3739.85→3742.51、600519 1336.80→1337.16、ETF 0.660→0.661；0 错误 |
| 账本 | `iterdump()` 59 条语句与基线一致；`job_runs` 3、`quotes_daily` 20 |
| 备份 | `pre-desktop-install-20261019.bundle`（33 MB）+ 旧 app 目录 |

维护命令：`"~/Desktop/Investment OS.app/Contents/MacOS/investment-os" --quit`
会让已运行实例保存窗口状态并退出（不依赖 AppleScript/辅助功能权限）。

---

## T-2026-10-19-01 盘中行情缺失排查 + Mac 桌面启动入口（GitHub Issue #1）

- **状态**：A/B/C 已完成，待负责人验收（2026-10-19）
- **负责人**：你（2026-10-19「起来干活儿」+ GitHub Issue #1）
- **执行**：阿布（WorkBuddy）
- **创建日期**：2026-10-19
- **优先级**：高

### 任务目标

① 查清桌面版“看不到实时盘面”的真实原因，给出可核对证据；
② 在 Mac 桌面提供一个可双击、指向唯一正式应用的入口；
③ 给出盘中行情的方案、数据源、验收口径与成本，批准后再开发。

### 关键结论（先看这里）

1. **不是行情源坏了**：2026-10-19 11:36 用项目自己的 Provider 实抓，600519 = 1337.37、
   159567 = 0.659，与腾讯公开行情一致。腾讯 / 新浪 / 东财三个免费源当前都可用。
2. **是“没人去抓”**：账本里 `job_runs` 只有 3 次刷新，全部发生在 2026-10-09；`quotes_daily`
   最新日期停在 2026-10-09，此后 10 天没有任何刷新任务。系统里没有定时刷新（Gate 3 未做）。
3. **桌面端当时根本没有盘中能力**：`investment_os/data/providers/` 只有“日线历史”适配器；
   桌面桥只有 `/api/snapshot` 等账本只读接口；前端只在启动时取一次快照，没有轮询。
   冻结 Sidecar 按设计不打包 akshare/pandas，所以它连现有 Provider 都调不到。
   **C 阶段已补上**：`intraday.py` + `/api/quotes` + 「行情」页 + 今日页盘中条。
4. **安装包当时是 10-10 的旧包**：`/Applications/Investment OS.app` 构建于 2026-10-10 11:46，
   早于 10-13 的账本迁移与界面修复。**C 阶段已重建并安装（2026-10-19 12:08）**。
5. **桌面入口已恢复**：`~/Desktop/Investment OS — 启动` → `/Applications/Investment OS.app`。
   ⚠️ 2026-10-19 13:41 后布局已改：桌面为真实 `Investment OS.app`，源码改名
   `Investment OS 源码`，旧 `— 启动` 已删除；详见 T-2026-10-19-04。
   实测双击后进程路径确为 `/Applications/...`；二次打开仍 1 个外壳、1 个监听端口。

### 现场证据（2026-10-19 11:33–11:38）

| 项 | 实测 |
|---|---|
| 应用 | `/Applications/Investment OS.app`，bundle id `com.investmentos.desktop`，版本 0.1.0，构建时间 2026-10-10 11:46 |
| 启动路径 | 通过桌面入口打开后：`/Applications/Investment OS.app/Contents/MacOS/investment-os` |
| 账本 | `~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`，`db_readable: true` |
| 报价日期 | 桥接 `/api/health` 返回 `trading_day: 2026-10-09` |
| 刷新记录 | 3 次，均为 2026-10-09；最后一次 09:09:12Z，`status: success`，`rows_written: 8` |
| 历史失败原因 | 2026-10-09 两次 `partial`：`push2his.eastmoney.com` 经代理 `RemoteDisconnected`；Tencent 回退成功/失败混合，失败时写入 `offline_demo_fixture` |
| 当前真实行情 | 600519 1337.37 @ 2026-10-19 11:36:27（腾讯），前收 1329.00，+0.63%，成交额 33.60 亿 |
| 当前真实行情 | 159567 0.659 @ 2026-10-19 11:36:03（腾讯），前收 0.659，0.00% |
| 当前真实行情 | 000001 上证 3722.20 @ 2026-10-19 11:36:00（腾讯），前收 3716.28，+0.16% |
| 项目 Provider | 600519 / 159567 均返回 `data_date=2026-10-19`，收盘价与上面一致（`AKShare/Eastmoney`） |
| 账本一致性 | 启动 App 前后用 `iterdump()` 逐语句比对：**59 条语句完全一致**（文件哈希变化只是 SQLite 页面布局 / WAL，不代表数据变了） |
| 账本快照 | `~/Desktop/InvestmentOS_backups/20261019-task1-baseline/investment_os.db` |
| 进程清理 | 关闭 App 后 `investment-os` / `investment-os-bridge` 均为 0，监听端口释放 |

### 修改范围

- 新增：`desktop/scripts/install-desktop-shortcut.sh`、`desktop/scripts/install-app.sh`
- 修改：`README.md`、`AGENTS.md`、`desktop/README.md`、`CURRENT_TASK.md`
- 环境动作：创建 `~/Desktop/Investment OS — 启动` 符号链接；启动 / 退出 App 做验证；
  生成账本一致性快照（只读备份）
- **不改**：账本 schema、会计口径、`investment_os/` 任何 Python 代码、`frontend/`、`tests/`、
  `investment_os/api/`（C 阶段才动，且需批准）

### 验收标准

A（调查）

1. 已安装应用、bundle id、构建日期、实际启动路径均有实测证据。
2. 账本路径、`job_runs`、`quotes_daily` 最新日期、历史失败原因均有证据。
3. 至少 1 只 A 股 + 1 只 ETF 的真实报价（来源、报价时间、抓取时间、价格），且与项目 Provider 交叉核对。
4. 明确区分「日线刷新没跑」与「盘中能力未实现」。

B（桌面入口）

5. `/Applications/Investment OS.app` 仍是唯一安装；桌面只有一个 `Investment OS — 启动` 指向它。
6. 项目文件夹 `~/Desktop/Investment OS` 未被覆盖、移动或删除。
7. 双击入口后进程路径是 `/Applications/...`；二次打开仍为 1 个外壳、1 个监听端口。
8. 关闭后无残留进程 / 端口。
9. 入口创建幂等，并纳入 `desktop/scripts/install-app.sh` 安装 / 更新流程。
10. 旧「桌面不允许图标」的文档规则已更新，单软件安装原则保留。

C（盘中行情）

11. 方案、数据源、验收口径、成本经负责人确认后，才进入开发。

### 影响范围声明

- 数据影响：只读查询；启动 App 会触发 `Repository.__init__` 的幂等 `schema_meta` 写入（L-9），
  已用快照与逐语句比对证明业务数据未变。
- 对外影响：桌面多一个快捷入口；新增两个安装脚本；文档规则更新。
- 回归面：无 Python / 前端源码改动；Python `32 passed, 1 skipped`、前端 `14 passed` 保持不变。
- 回滚方式：删除 `~/Desktop/Investment OS — 启动`；`git checkout -- README.md AGENTS.md desktop/README.md CURRENT_TASK.md`；
  删除两个新脚本；账本无需回滚（内容一致），如需可用快照覆盖。

### 测试要求 / 实跑结果

| 项 | 命令 | 结果 |
|---|---|---|
| Python 回归 | `./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp` | 32 passed, 1 skipped |
| 前端纯函数 | `cd frontend && npm run test` | 14 passed |
| 入口幂等 | `bash desktop/scripts/install-app.sh --shortcut-only` | 已存在且指向正确 |
| 安装幂等 | `bash desktop/scripts/install-app.sh` | 版本一致，跳过复制 |
| 单实例 | 连续 `open` 两次后 `pgrep` / `lsof` | 1 个外壳、1 个监听端口 |
| 退出清理 | `pkill` 后 `pgrep` / `lsof` | 0 残留 |
| 账本一致性 | `iterdump()` 比对 | 59 条语句一致 |

### C 阶段方案（已批准，已实现；验收记录见下）

**目标**：打开软件能看到 A 股 + 场内 ETF + 三大指数的最新可用盘中报价，
含最新价、涨跌幅、成交额（若源提供）、行情时间、抓取时间、提供方；
正确区分交易中 / 午休 / 已收盘；过期要给明确警告。

**数据源（全部免费、无需密钥，已实测可用）**

- 主源：腾讯 `qt.gtimg.cn`（GBK，批量，字段含价格 / 前收 / 成交额 / 行情时间；实测延迟约 3 秒）
- 备源 1：新浪 `hq.sinajs.cn`（需 `Referer`，字段齐全）
- 备源 2：东方财富 `push2.eastmoney.com`（JSON，需 `secid` 映射）

**架构（不碰正式估值，不写账本）**

1. Sidecar 内新增 stdlib-only 的盘中报价模块（`urllib` + `json` / GBK 解析），
   不引入 akshare/pandas，不新增依赖。
2. 新增 `GET /api/quotes` 只读端点，沿用现有 token 鉴权与回环绑定；内存缓存 TTL ≈ 55 秒，不落盘。
3. 前端新增「行情」页（左侧栏一级入口），交易时段约 60 秒轮询 + 手动刷新；
   `document.visibilityState` 不可见时暂停，关闭窗口即停止。
4. 盘中价与 `quotes_daily` / 正式估值严格分离：UI 明确标注「盘中参考价，不进入正式估值」。
5. 故障切换：腾讯失败 → 新浪 → 东财；三者都失败时保留上一笔并标注「已过期 + 数据源失败」，
   不显示 0、不冒充最新价。
6. 交易时段按 `Asia/Shanghai`：9:30–11:30、13:00–15:00；午休 / 收盘 / 周末显示「休市」，
   行情时间早于阈值则标「过期」。

**为什么不做「直接写 SQLite」**：现有桥是只读安全边界，频繁写正式账本会破坏可审计性；
盘中价只做展示缓存，收盘后的正式日线仍走原有刷新 / 估值链路。

**成本**：免费源 ¥0；不采购任何付费 API。若未来要更稳 / 更细，再单独评估（不擅自开通）。

**验收口径（沿用 Issue #1）**

- 交易时段 3 个标的持续刷新 ≥5 轮，每轮有行情时间 + 抓取时间 + 提供方，可与公开行情核对。
- 断网：显示旧价 / 错误并继续可用；恢复网络后自动重连。
- 多次启动 / 退出无僵尸服务。
- 正式账本逻辑内容与基线一致（`iterdump` 比对），演示数据隔离测试通过。
- Python / 前端回归测试不下降。
- 改动涉及 `investment_os/api/` 与前端 `src`，按 AGENTS §3/§10 先批准、后由 Codex 独立审查。

### C 实施结果（2026-10-19）

**已落地**

- 新增 `investment_os/data/intraday.py`（纯 stdlib）：腾讯主源 + 新浪/东财备源；批量解析；
  `Asia/Shanghai` 交易时段；过期判定；55 秒内存缓存；三源全失败保留上一笔并标警告。
- 新增 `GET /api/quotes?symbols=...&force=...`：沿用 token 鉴权与回环绑定；不依赖账本；
  空 symbols 返回 400；最多 60 个标的。
- 前端新增 `#/quotes`「行情」页：持仓 + 观察池 + 三大指数；表格含最新价、涨跌幅
  （红涨绿跌）、成交额、行情时间、抓取时间、提供方；60 秒轮询（休市 5 分钟），
  页面不可见时暂停；手动刷新。
- 修正 L-23：`_jobs` 对历史 success 不再写“全部标的已取到最新行情”，改为
  “最近一次成功在 2026-10-09（10 天前），当前报价已过期；请重新刷新行情。”
- 时区：行情与“今天”的判断统一用 `Asia/Shanghai`，不跟随 Mac 本地时区。

**验证（2026-10-19 11:46–12:00）**

| 项 | 结果 |
|---|---|
| 行情模块单测 | 17 passed |
| 桥接 API 测试（`.venv-desktop`） | 6 passed |
| Python 全量 | 49 passed, 2 skipped |
| 前端 typecheck | 0 错误 |
| 前端测试 | 22 passed |
| 真实源码桥接 `/api/quotes` | 600519 1337.37 / 159567 0.659 / 上证 3722.20；市场状态 lunch；providers 腾讯财经 |
| 冻结包 UI 实跑 | `verify-desktop-live.mjs` 通过；行情页 11 行；无 console 错误；无横向溢出；演示价未出现 |
| 今日页盘中条 | `hasIntradayStrip` / `hasFormalHint` / `hasDailyCoverageLabel` / `hasIndexQuote` 全部为 true；截图 `artifacts/desktop-gate1/01_today_light_live.png` |
| 真实安装包 5 轮 | 2026-10-19 11:59:30–43，600519 / 159567 / 上证指数，`force=true`；5 次 `fetched_at` 各不相同，0 错误，提供方腾讯财经 |
| 断网 UI 演练 | 拦截 `/api/quotes` 后：11 行保留、显示「行情接口不可用」、状态列改为「未更新」、0 problems |
| 账本 | `iterdump()` 59 条语句与基线一致；`job_runs` 3 条、`quotes_daily` 20 条未变 |
| 构建 | 新 `.app` 约 24 MB；Sidecar 约 16 MB；安装到 `/Applications`（旧包备份） |

> 测试环境注：主 venv 与 `.venv-desktop` 的 pytest **不能并行**跑，二者默认共用同一个
> `--basetemp`，会互相删目录并出现 1 个 `FileNotFoundError`。分开跑即
> `49 passed, 2 skipped`；这不是代码回归。

**今日页补充（回应用户 2026-10-19 12:04 反馈）**

- 今日页标题加「（正式估值用日线）」；描述写明「正式估值使用日线报价（YYYY-MM-DD）；
  盘中参考 …，不进入正式估值」。
- 新增「盘中参考」条：3 个指数 + 首个持仓，60 秒轮询、可见性暂停、手动刷新，
  链接到 `#/quotes`；失败时显示「盘中行情暂不可用」，不填 0。
- 「实时行情覆盖」改为「日线报价覆盖」，新增「盘中参考」行；页脚说明盘中价不进入估值。
- **仍未做**：把日线收盘价自动写入 `quotes_daily`（L-18 / Gate 3）。这需要写正式账本，
  必须单独批准、先备份、再由 Codex 审查；本轮 C 按已批准方案保持展示层只读。

### 后续任务（GitHub Issue #2 / #3，均排在 #1 之后）

- **#2 华尔街见闻**：先做官方授权 / 可用性 / 条款调研，不写业务代码、不批量抓取。
- **#3 Stock_ana v2.0**：先做阶段 A：Mac 本地只读盘点原工程、报告、权重与回测证据，
  复核前视泄漏与指标口径；阶段 B 界面设计待确认。
- 两件都不得与 #1 并行；本文件仍只允许一个「进行中」。

### 已知风险（本任务只给复现，不修）

`investment_os/api/desktop.py:verified_quotes` 先按 `MAX(data_date)` 取最新日期，再过滤演示价。
**复现（在 `/tmp` 副本上，未动正式库）**：给 600519 插入一条 2026-10-20 的 `offline_demo_fixture` 后，
当前实现把 600519 整只丢掉；而把「过滤演示价」放到取最新日期之前，能正确回退到 10-09 的 1263.00。
**当前正式库未触发**：8 个标的在最新日期上都至少有 1 条真实报价。
**审查意见**：应改成「先过滤演示源，再取每个标的的最新真实日期」；属于估值口径相关改动，
按 AGENTS §10 单独提 Codex 审查，不与盘中行情混在一起改。

### 遗留问题（新增 / 变化）

| # | 问题 | 状态 |
|---|---|---|
| L-17 | 桌面端无盘中行情（Provider / 端点 / 轮询都没有） | **已实现，待验收（C）** |
| L-18 | 无定时刷新；`job_runs` 停在 2026-10-09 | **已实现（2026-10-19）**：`data/daily_close.py`，交易日 15:10 后应用内自动写入真实收盘价；常驻/关机场景见 L-24 |
| L-19 | 安装包是 2026-10-10 构建，落后当前源码 | **已重建并安装（2026-10-19）** |
| L-20 | `verified_quotes` 先取最新日期再过滤演示价 | **已修（2026-10-19）**：先过滤再 `MAX(data_date)`；新增 2 条回归测试 |
| L-21 | 桥接 token 通过 `--token` 命令行参数传递，会出现在进程列表 | **已修（2026-10-19）**：改 `--token-stdin`，令牌走管道，不再进 argv |
| L-22 | 主 venv 未安装 fastapi / uvicorn，本地无法直接跑 `investment_os/api` | 部分解决：`.venv-desktop` 已装 fastapi/uvicorn + 测试用 pytest/httpx；主 venv 保持 Streamlit 环境不装 |
| L-23 | `_jobs` 对历史成功记录无条件写“全部标的已取到最新行情”，不校验报价日期 | **已修（2026-10-19）**：按 `Asia/Shanghai` 日期判断，过期时显示“最近一次成功在 X（N 天前）……” |

---

## 已完成任务（2026-10-13 批次，本轮归档）

## T-2026-10-13-03 只留一个软件入口 + 同步仓库 + 备好 Codex 审查文件

- **状态**：已完成（2026-10-19 归档；负责人已转入新任务，未提出返工）
- **负责人**：你（2026-10-13 指令：「把网页版给我删除干净，然后同步 git 仓库，
  然后把我之前要求的方便给 codex 审查的文件都做好」）
- **执行**：阿布（WorkBuddy）
- **创建日期**：2026-10-13
- **优先级**：高

### 任务目标

① 让"用户可见的软件入口"只剩一个，消除同名混淆；② 让本地仓库与磁盘现状完全一致；
③ 产出可直接交给 Codex 做独立审查的文件包。

### 业务背景

- 桌面上曾同时存在两个叫 "Investment OS" 的东西（真软件从未安装，能点到的只是打开旧网页的脚本），
  导致负责人判定"版本乱了"。**根因是入口层级，不是代码版本。**
- 仓库**没有远程地址**，机器上**没有 `gh`**，因此"同步"只能同步到本地。
- `frontend/` 是软件界面的源码（`tauri.conf.json: frontendDist` 指向 `frontend/dist`），
  **不是**第二个网页版，不能删。

### 决策记录（负责人当场选定）

1. 旧网页版：**删可见入口，保留隐藏录入通道**。
   原因：它是唯一可写入口（录流水 / 导入 CSV / 刷新行情 / 备份恢复），真软件是只读的。
2. git：**只做本地提交**。不建远程、不推送。

### 修改范围

- 移出（先备份到 `~/Desktop/InvestmentOS_backups/20261013-remove-web-entries/`）：
  桌面 `Investment OS 录入台.app`、根目录 `Investment OS v3 高保真原型.html`
- 新增：`launcher/打开录入台.command`、`docs/DESKTOP_03_CODEX_REVIEW.md`、
  `artifacts/codex-review/`（patch + 证据）
- 修改：`README.md`、`AGENTS.md`、`desktop/README.md`、`CURRENT_TASK.md`
- **不改**：`app.py`、`investment_os/ui/`、`frontend/`、任何业务逻辑与测试

### 不允许修改的内容

- 旧网页版的**代码**（只清入口，不删代码）
- `frontend/` 任何文件（软件界面源码）
- 会计口径、schema、既有测试断言
- Git 历史（只追加本地提交）

### 验收标准

1. 桌面只剩 `Investment OS`（项目文件夹）与 `InvestmentOS_backups`；**没有任何 `.app`**。
2. 用户可见启动入口只有 `/Applications/Investment OS.app` 一个。
3. 项目根目录**不再有任何 `.html` 入口页**。
4. 录入通道仍可用：双击 `launcher/打开录入台.command` → 服务起来 → `HTTP 200` → 只绑 `127.0.0.1`。
5. 结束时**没有**网页服务在跑（8501 无监听），避免"删了却还在运行"的错觉。
6. `git status` 工作区干净；本轮改动全部进入本地提交；**无远程、未推送**。
7. Codex 审查包包含：审查范围、复现命令、实测证据、**明确的待质疑问题清单**、完整 patch。
8. Python 测试保持 `32 passed, 1 skipped`；前端保持 `14 passed`。

### 影响范围声明

- 数据影响：无（未触碰账本；仅停止了一个本机服务）。
- 对外影响：桌面图标消失；根目录入口页消失；README 的"三种界面"表述改为"一个软件 + 一条隐藏通道"。
- 回归面：`tests/test_ui_smoke.py` 仍覆盖旧网页版五页（代码未删，测试必须继续通过）。
- 回滚方式：把备份目录里两项拷回原位（`.app` 拷回桌面、html 拷回项目根），无需改代码。

### 测试要求

| 项 | 命令 | 期望 |
|---|---|---|
| Python 回归 | `./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp` | 32 passed, 1 skipped |
| 前端纯函数 | `cd frontend && npm run test` | 14 passed |
| 前端类型门 | `cd frontend && npm run typecheck` | 0 错误 |
| 录入通道 | 双击 `launcher/打开录入台.command`，同一次调用内 `curl -sS -o /dev/null -w "%{http_code}" http://127.0.0.1:8501/_stcore/health` | `200` |
| 绑定范围 | `lsof -nP -iTCP:8501 -sTCP:LISTEN` | 仅 `127.0.0.1` |
| 可见入口 | `ls ~/Desktop`、`ls -d /Applications/Investment\ OS.app` | 桌面无 `.app`；只有一个软件 |
| 仓库状态 | `git status --short` | 干净（仅负责人自有图标文件未跟踪） |

### 实际完成情况

- **入口清理**：桌面 `.app` 与根目录原型页已移出到备份目录（**移动，未删除**）。
- **隐藏通道**：新增 `launcher/打开录入台.command`；实测启动后 `HTTP 200`、仅绑 `127.0.0.1:8501`。
  用完已把服务停掉，8501 无监听。
- **可见面最终状态**：桌面 = `Investment OS` + `InvestmentOS_backups`；应用程序 = `Investment OS.app`。
- **文档**：README §4 由"三种界面并行"改写为"只有一个软件，加一条隐藏的录入通道"；
  新增 `AGENTS.md` 红线 13/14（不得再造可见入口、不得删 `frontend/`）。
- **仓库**：本轮改动已全部本地提交；无远程地址，未推送（依负责人选择）。
- **实跑证据**：Python `32 passed, 1 skipped`；前端 `14 passed`；`typecheck` 0 错；
  录入通道 `HTTP 200` + `127.0.0.1:8501` 监听（同一次调用内验证）。
- **Codex 审查包**：`docs/DESKTOP_03_CODEX_REVIEW.md` + `artifacts/codex-review/`
  （`changes.patch`、`evidence.txt`、`file-list.txt`）。

### 遗留问题

（承接 T-2026-10-13-02 的池子，仅列出变化与新增）

| # | 问题 | 状态 |
|---|---|---|
| L-1 | 演示价污染根源（`quotes_daily` 无 `is_demo` 字段） | 仍开放，**下一轮单独任务** |
| L-3 | `job_runs.rows_written` 口径 | 仍开放 |
| L-7 | 未做 Apple 签名/公证 | 仍开放（另行决策） |
| L-9 | 「只读服务」在存储层会写一次（`Repository.__init__` 建表 + 写 `schema_meta`） | 仍开放 |
| L-10 | ~~录入台双击受 TCC 限制~~ | ✅ 随桌面 `.app` 一起消失（改终端通道，天然继承终端权限） |
| L-11 | ~~无安装脚本~~ | 部分：安装了但仍是手工 `ditto`；建议加 `desktop/scripts/install-app.sh` |
| L-12 | 未做开机自启 / 后台常驻 / 定时刷新（Gate 3） | 仍开放 |
| **L-13** | ~~两个同名用户可见入口导致"版本乱了"~~ | ✅ 已解决：只剩一个软件入口（红线 13 固化） |
| **L-14** | 负责人自有文件 `Y标志图标.png`（项目根，1.1 MB）无任何代码引用 | 开放：**未跟踪、未提交、未删除**，等负责人确认是留是删 |
| **L-15** | `artifacts/design-review/*.png`（30 张 v3 原型截图）仍在库中 | 开放：属设计评审证据，v3 原型入口页已移除，是否保留待定 |
| **L-16** | 真软件仍**只读**，记账只能走隐藏通道 | 开放：建议下一轮把"录入"并入软件本体（Gate 3 范围） |

---

## 更早的已完成任务

### T-2026-10-13-02 账本单一化 + 桌面软件就位 + 补护栏测试（Gate 2）

- **状态**：已完成（2026-10-13）
- **负责人**：你（2026-10-13 一次性授权「全部我都授权你去放手干」）
- **执行**：阿布（WorkBuddy）
- **创建日期**：2026-10-13
- **优先级**：高

### 任务目标

把上一轮列出的「需批准清单」全部执行完，并消除"桌面上那个 app 到底是不是我们的软件"这一困惑：
① 清理占用 8501 的孤儿进程；② 正式账本单一化（Gate 2）；③ 修好桌面入口；④ 补两项最小测试；
⑤ 把真正构建出来的桌面软件安装到可双击的位置。

### 业务背景

- 真正的软件（Tauri 原生程序 + 冻结 Python 服务）**从未被安装**，一直躺在
  `desktop/src-tauri/target/release/bundle/` 里；桌面上唯一叫 "Investment OS" 的东西是一个
  **4.4 KB 的 shell 脚本**，只负责打开旧版网页。名字撞车 = 用户看到"版本乱了"。
- 三份同名账本同时存在，任何一份被写入后立刻分叉；用户会在两个入口看到不同数字。
- 正式账本里已有 **8 条与真实报价同交易日的演示报价**，读取边界是"假价格"与"真估值"之间唯一的门，却没有测试守护。

### 修改范围

- 新增：`investment_os/storage/quote_quality.py`、`tests/test_demo_quote_guard.py`、
  `frontend/tests/format.test.ts`、`docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md`
- 修改：`investment_os/config.py`（新增 `APP_DATA_DIR`；`backups_dir` / `exports_dir` 派生）、
  `investment_os/cli.py`、`investment_os/ui/app.py`（备份/导出写入位置）、
  `investment_os/api/desktop.py`（改用共享护栏，删除重复实现）、
  `investment_os/api/__main__.py`（仅补交叉引用注释）、
  `launcher/InvestmentOSLauncher`（重写）、`frontend/package.json`（新增 `test` 脚本）、
  `README.md` / `AGENTS.md` / `CURRENT_TASK.md`
- 环境动作：安装 `/Applications/Investment OS.app`；重命名桌面入口并重新临时签名；
  终止孤儿进程 59384；账本快照 + 移出 + 验证
- 不改：数据库 schema、会计口径、既有测试的断言、`frontend/src` 任何组件、
  `desktop/src-tauri` 源码、`design-brief*/`

### 不允许修改的内容

- 会计口径（平均成本法 / TWR / 回撤约定）、`storage/db.py` 的 schema
- `tests/` 中既有测试的断言与测试数据
- 设计令牌与界面结构（`index.css`、`tailwind.config.js`、各页面组件）
- `design-brief/`、`design-brief-desktop/`（含真实持仓截图）
- Git 历史（本轮只做本地提交，不推送、不改写历史）

### 验收标准

1. 项目目录内**不再存在任何 `.db`**；`data/` 只剩 `fixtures/`。
2. 正式账本数字与迁移前一致：已确认总资产 **¥40,561.10**；三只持仓数量/市值不变。
3. Python 测试数**不少于**原有 17 条，且全部通过。
4. 新增的"演示价不得进估值"测试包含**承重证明**（不做过滤时市值确实会被改动）。
5. 前端新增测试可在**不引入任何新依赖**的前提下通过；`npm run typecheck` 保持 0 错误。
6. 随软件发布的冻结服务对正式账本 `--health` 返回 `ok: true`。
7. 桌面入口与真软件**名字与用途不再混淆**；两者读写**同一份**账本。
8. 8501 端口无遗留监听；新启动器只绑 `127.0.0.1`。

### 影响范围声明

- 数据影响：**是**。正式账本位置从项目目录改到 Application Support；项目内账本已移出（未删除）。
  全程先做一致性快照并校验行数，回滚命令见迁移文档 §6。
- 对外影响：桌面入口改名；新增 `npm run test` 脚本；新增 `APP_DATA_DIR` 配置概念。
- 回归面：`config.py` 默认值是 `cli.py` / `ui/app.py` 的写入位置的来源，已同步修改；测试用 tmp_path 隔离，不受影响。
- 回滚方式：`git checkout investment_os/config.py investment_os/cli.py investment_os/ui/app.py`；
  账本按迁移文档 §6 用快照覆盖。

### 测试要求

| 项 | 命令 | 期望 |
|---|---|---|
| Python 回归 | `./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp` | 32 passed, 1 skipped |
| 语法检查 | `./.venv/bin/python -m compileall -q investment_os tests` | 无输出 |
| 前端纯函数 | `cd frontend && npm run test` | 14 passed |
| 前端类型门 | `cd frontend && npm run typecheck` | 0 错误 |
| 启动器语法 | `zsh -n launcher/InvestmentOSLauncher` | 通过 |
| 冻结服务自检 | `"/Applications/Investment OS.app/Contents/MacOS/investment-os-bridge" --health --db "$HOME/Library/Application Support/com.investmentos.desktop/data/investment_os.db"` | `ok: true, holdings: 3` |
| 项目内无账本 | `find . -name "*.db"`（排除 node_modules/desktop） | 无输出 |
| 8501 无遗留 | `lsof -nP -iTCP:8501 -sTCP:LISTEN` | 无输出（或本机自启的录入台，仅绑 127.0.0.1） |

### 实际完成情况

- **孤儿进程**：已确认身份（PID 59384，cwd 为项目目录，绑 `*:8501`）后 `kill`，端口已释放。
- **账本单一化**：三份账本内容指纹实测**完全一致**（`6b8f0002…`，此前"已分叉"的判断是错的，
  仅凭文件哈希推断导致的误判，已在 README §11 与迁移文档中更正）。
  已生成三份一致性快照 + 原文件移出 + 清单落盘到
  `~/Desktop/InvestmentOS_backups/20261013-ledger-home/`。
- **代码**：`APP_DATA_DIR` 成为唯一权威位置；备份/导出改写到该目录；护栏收敛为单一实现。
- **测试**：新增 15 条 Python（护栏）+ 1 条 importorskip（桌面适配器）；新增 14 条前端纯函数测试。
- **桌面**：`/Applications/Investment OS.app` 已安装（逐文件哈希校验一致）；
  桌面入口重命名为 `Investment OS 录入台.app` 并同步 Info.plist 名称、重新临时签名。
- **实跑证据（2026-10-13）**：
  - Python `32 passed, 1 skipped`；前端 `14 passed`；`typecheck` 0 错；`compileall` 0 错
  - 冻结服务：`{"ok": true, "accounts": 1, "holdings": 3, "watchlist": 8, "positions_valued": 3}`
  - 迁移后总资产仍为 `40561.1`
  - 真软件启动后 Sidecar 参数：`--db .../com.investmentos.desktop/data/investment_os.db`
- **未完成验证（如实记录）**：录入台的"双击 → 授权 → 打开浏览器"整条链路**未能在本机沙箱内端到端验证**。
  以 `open` 启动该 `.app` 时，子进程读 `.venv/pyvenv.cfg` 被拒（`Operation not permitted`），
  疑似 macOS 对「桌面」文件夹的 TCC 保护；直接运行同一脚本则完全正常（HTTP 200、只绑 127.0.0.1、
  账本/日志/pid 均落在 Application Support）。启动器已内置自检，被拒时会弹出可执行的中文提示。

### 遗留问题

| # | 问题 | 证据 | 影响 | 建议归属 |
|---|---|---|---|---|
| L-1 | 演示价污染只缓解未根除：`quotes_daily` 无 `is_demo` 字段 | 正式库现有 8 条 `offline_demo_fixture`，与真价同交易日（600519：1550 vs 1263） | 换 Provider 命名即可能绕过关键词过滤 | **下一轮单独任务** |
| L-2 | ~~账本已分叉为三份~~ | 内容指纹实测一致；已单一化 | — | ✅ 已解决 |
| L-3 | `job_runs.rows_written` 语义是「处理标的数」而非「价格变化数」 | `docs/V3_00_BASELINE.md` HIGH-2 | 任何基于它的"刷新差异"展示都是错的 | 需先改口径再展示 |
| L-4 | ~~前端无单元测试~~ | 已补 14 条纯函数测试 | — | ✅ 已解决（仍无组件/交互测试） |
| L-5 | ~~孤儿进程占用 8501~~ | 已终止；新启动器只绑回环 | — | ✅ 已解决 |
| L-6 | ~~日志无上限~~ | 录入台日志已加 5 MB 轮转；18 MB 旧日志已移出 | — | ✅ 已解决 |
| L-7 | 未做 Apple 签名/公证 | `docs/DESKTOP_01_GATE1_REPORT.md` §四.3 | 别人 Mac 上会被 Gatekeeper 拦 | 另行决策 |
| L-8 | 项目外的明文凭据表 `密码 jiahao.xue_credentials.xlsx`（桌面） | `ls ~/Desktop` | 与本项目无关，属凭据卫生风险 | 仅提示，不在本项目范围 |
| L-9 | 「只读服务」在存储层其实会写一次 | `Repository.__init__` → `initialize()` 执行建表 + `INSERT OR REPLACE schema_meta` | 桌面软件启动即写正式账本（幂等），"只读"仅是接口层面 | 如需严格只读需单独改造 |
| L-10 | 录入台双击链路未端到端验证（macOS 桌面 TCC 权限） | 见「实际完成情况」末条 | 用户首次双击可能需授权一次 | 待用户实测反馈 |
| L-11 | `/Applications` 安装是手工 `ditto`，无安装脚本 | 本轮手工执行 | 重装软件需重跑同样命令 | 建议加 `desktop/scripts/install-app.sh` |
| L-12 | 未做开机自启 / 后台常驻 / 定时刷新（Gate 3） | 需求包列为 Gate 3；涉及常驻需单独批准 | 行情不会自动更新 | Gate 3 |

---

### T-2026-10-13-01 建立 AI 开发与质量验收机制（文档初始化）

- **状态**：已完成（2026-10-13）
- **负责人**：你
- **执行**：阿布（WorkBuddy）
- **创建日期**：2026-10-13
- **优先级**：高（阻塞后续所有改动）
- **交付**：`README.md`（完善）、`AGENTS.md`（新建）、`CURRENT_TASK.md`（新建）。
  原任务细节保留在下方，「遗留问题池」已合并进 T-2026-10-13-02 并更新状态。

### 任务目标

在不破坏现有系统的前提下，建立一套轻量级、可复用的 AI 开发与质量验收机制：
完成现状调查、补齐 `README.md` / `AGENTS.md` / `CURRENT_TASK.md`、评估测试基础并给出最小测试方案。

### 业务背景

项目已迭代到 v4 桌面化（Gate 1 完成），但缺少统一的开发约束与任务记录格式。
结果是：AI 每次改动都重新判断边界，容易出现「顺手重构」「改了无关模块」「改完不知道算不算完」。
负责人不是职业程序员，需要一套不依赖口头约定的、文件化的规则。

### 修改范围

- 新增：`AGENTS.md`、`CURRENT_TASK.md`
- 完善：`README.md`（在保留原有全部事实内容的前提下，补充架构图、模块依赖表、依赖清单、质量门、风险指针）
- **只读调查**：`investment_os/`、`tests/`、`docs/`、`frontend/`、`desktop/`、`data/`、`design-brief*/`
- 不改：任何业务代码、任何 SQLite、任何构建产物、Git 历史

### 不允许修改的内容

- `investment_os/**` 全部源码（尤其 `storage/`、`portfolio/`、`ai/`、`api/`）
- `tests/**`（不改断言、不改测试数据）
- `frontend/**`、`desktop/**` 源码与配置
- `data/**` 下所有账本、备份、导出、日志
- `docs/**` 既有文档（只新增，不覆盖）
- `design-brief/`、`design-brief-desktop/`（含真实持仓截图）
- `.gitignore`、`pyproject.toml`、`requirements*.txt`
- Git：不提交、不推送、不建分支、不改历史

### 验收标准

（**待负责人逐条确认**——确认后 AI 才开始后续实现类任务）

1. `README.md` 能独立回答：项目目标、系统架构、主要模块及依赖关系、数据存储位置与数据流、三种运行方式、现有依赖清单；原有事实内容（已实现能力清单、会计口径、AI 可选配置、费用）**一条都没有丢**。
2. `AGENTS.md` 覆盖全部指定约束：复用现有架构 / 不擅自大规模重构 / 不改无关模块 / 改前声明影响范围 / 数据库与权限与敏感数据提高审查级别 / 密钥不入代码与 Git / 重要修改可回滚 / 不伪造测试结果 / 必须记录未解决问题。
3. `CURRENT_TASK.md` 提供统一任务记录格式，包含全部指定字段，且**明确写出「验收标准应在开发前由负责人确认」与「不得为通过而降低标准」**。
4. 给出最小可行测试方案，且**不引入新框架**（复用现有 pytest / Playwright / 验收脚本）。
5. 交付报告涵盖：项目结构、主要工程风险、创建或修改的规范文件、建议增加的最小测试能力、需负责人批准的操作、值得交 Codex 审查的问题。
6. **未修改任何业务代码**；`git status` 中除新增规范文件与本文件外无其他变化；Python 测试仍 17 passed。

### 测试要求

| 项 | 命令 | 期望 |
|---|---|---|
| Python 回归 | `./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp`（见注） | 17 passed |
| 语法检查 | `./.venv/bin/python -m compileall -q investment_os tests` | 无输出（0 错） |
| 未改业务代码 | `git status --short` | 仅新增 3 个 md 文档 + 原有未跟踪图标文件 |
| 文件落盘核验 | `ls -la README.md AGENTS.md CURRENT_TASK.md`；`wc -l` | 三个文件存在且非空 |

> 注：直接跑 `pytest -q` 时，沙箱会拦截 pytest 在 `/private/var/folders/...` 建临时目录，
> 报 12 个 `PermissionError` setup error（表现为 5 passed / 12 errors）。**这不是代码回归**，
> 用 `--basetemp=./.pytest-tmp` 即可得到真实结果 17 passed，跑完删除该目录。

（前端类型检查 / 构建 / 截图本轮不适用：未改 `frontend/`。）

### 实际完成情况

- 现状调查：已完成（技术栈、模块依赖、数据流、启动构建、Git、测试、风险、文档完备度，见交付报告）。
- `README.md`：已完善。新增架构图、模块依赖表、两代/三代入口对照表、三种运行方式、依赖表、质量门、已知风险。
  原有「已实现能力」「会计与数据口径」「AI 可选配置」「费用」「测试」内容全部保留；
  修正了原文中失效的启动路径（原为 `~/Documents/ChatGPT/投资`，现为实际项目路径）。
- `AGENTS.md`：已新建。
- `CURRENT_TASK.md`：已新建（本文件）。
- 业务代码：**未改动一行**。
- 实跑证据（2026-10-13）：
  - `pytest -q --basetemp=./.pytest-tmp` → **17 passed in 5.63s**
  - `compileall -q investment_os tests` → 无输出（0 错）
  - `git status --short` → `M README.md`、`?? AGENTS.md`、`?? CURRENT_TASK.md`、`?? Y标志图标.png`（图标为改动前既有未跟踪文件）
  - 文档落盘：README.md 247 行 / 15,184 B；AGENTS.md 165 行 / 9,841 B；CURRENT_TASK.md 175 行 / 8,485 B
- 待补：无（等负责人确认验收标准后，本任务转「已完成」）。

### 遗留问题

> 本轮只调查、未修复。以下为已核实存在的工程风险，按建议优先级排列。

| # | 问题 | 证据 | 影响 | 建议归属 |
|---|---|---|---|---|
| L-1 | 演示价污染只缓解未根除：`quotes_daily` 无 `is_demo` 字段，靠在读取边界按 `source` 字符串过滤 | `investment_os/api/desktop.py:33,72-91`；`docs/V3_00_BASELINE.md` BLOCKER-1 | 换一个 Provider 命名就可能绕过过滤，假价格进正式估值 | Gate 2 |
| L-2 | 账本已分叉为三份且哈希不同 | `shasum` 三库哈希互不相等 | 用户看到的两处数字可能不一致；误合并会丢数据 | Gate 2（迁移方案先行） |
| L-3 | `job_runs.rows_written` 语义是「处理标的数」而非「价格变化数」 | `docs/V3_00_BASELINE.md` HIGH-2 | 任何基于它的「刷新差异」展示都是错的 | 需先改口径再展示 |
| L-4 | 无 AI 界面层自动化测试：`frontend/` 无单元测试，只有 Playwright 截图断言 | `frontend/package.json` 无 test 脚本 | 逻辑回归只能靠人眼看截图 | 建议加最小 vitest 或纯函数断言 |
| L-5 | 残留孤儿进程占用 8501 端口 | `lsof -iTCP:8501` → PID 59384（10-09 启动，绑定 `*:8501`） | 旧进程持旧路径；且监听所有网卡 | 需负责人批准后清理 |
| L-6 | 日志无上限 | `data/investment-os.log` 18 MB，无轮转 | 长期膨胀占盘 | 低优先，可加轮转 |
| L-7 | 未做 Apple 签名/公证 | `docs/DESKTOP_01_GATE1_REPORT.md` §四.3 | 别人 Mac 上会被 Gatekeeper 拦 | 另行决策 |
| L-8 | 项目外的敏感文件：桌面存在明文凭据表 `密码 jiahao.xue_credentials.xlsx` | `ls ~/Desktop` | 与本项目无关，但属凭据卫生风险 | 仅提示，不在本项目范围 |

---

## 空白模板（复制这段新建任务）

```markdown
## T-YYYY-MM-DD-NN 任务标题

- **状态**：待确认
- **负责人**：
- **执行**：
- **创建日期**：
- **优先级**：

### 任务目标

（一句话说清做完之后世界变成什么样）

### 业务背景

（为什么要做；不做会怎样）

### 修改范围

- 新增：
- 修改：
- 只读调查：
- 不改：

### 不允许修改的内容

（明确排除，防止 AI 顺手扩大范围）

### 验收标准

（**必须由负责人逐条确认后才开工**；可测量、可复现、不依赖主观判断）

1.

### 影响范围声明

- 数据影响：
- 对外影响：
- 回归面：
- 回滚方式：

### 测试要求

| 项 | 命令 | 期望 |
|---|---|---|
|  |  |  |

### 实际完成情况

（AI 填：做了什么、实跑结果、证据位置。不得写「应该通过」）

### 遗留问题

（AI 填：未修缺陷、绕过的限制、不确定判断。没有就写「无」）
```

---

## 更早的任务

- Gate 0 / Gate 1 的汇报在 [`docs/DESKTOP_00_GATE0_REPORT.md`](docs/DESKTOP_00_GATE0_REPORT.md)、
  [`docs/DESKTOP_01_GATE1_REPORT.md`](docs/DESKTOP_01_GATE1_REPORT.md)，
  v3 前端在 [`docs/V3_01_DESIGN_REVIEW.md`](docs/V3_01_DESIGN_REVIEW.md)。格式不同，保留原样，不迁移。
