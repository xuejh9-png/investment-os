# V3_00_BASELINE.md — Investment OS v3 第 0 步：仓库审计（只读）

> 本文是对**现有真实代码与数据库**的只读审计结果，不是 README 的转述。
> 审计时间：2026-10-09。审计方式：阅读源码 + 只读查询 `data/investment_os.db` 的元数据与关键表。
> **本轮未修改任何业务代码、未修改任何真实数据库记录。**

---

## 0. 一句话结论

现有系统是一个**功能基本可用、但数据可信度防线有真实破口**的 Streamlit 单体应用：会计账本与去重逻辑扎实，但**「演示行情」与「真实行情」共用同一张表和同一个取值函数**，正式组合估值没有任何过滤。
前端部分必须先整体重建为 Linear 风格桌面级界面；账本与计算层应当保留、局部修复，而不是重写。

---

## 1. 仓库入口与关键路径

| 项目 | 值 |
|---|---|
| 项目根目录 | `/Users/c0437/Desktop/Investment OS` |
| Python 包 | `investment_os/`（23 个 .py） |
| Streamlit 入口 | `app.py`（仅 5 行，转发到 `investment_os.ui.app:main`） |
| 主前端 | `investment_os/ui/app.py`（466 行，`st.radio` 导航） |
| 业务模块 | `investment_os/portfolio/`、`data/`、`monitoring/`、`ai/`、`storage/` |
| CLI | `investment_os/cli.py`（`init` / `refresh` / `scan-risks` / `backup` / `export`） |
| 数据库 | `data/investment_os.db`（110 KB，WAL 模式，`schema_version=1`） |
| 离线 fixture | `data/fixtures/offline_quotes.csv`（8 行，data_date 全部为 `2026-10-09`） |
| 桌面入口 | `/Users/c0437/Desktop/启动 Investment OS.app` |
| 启动器脚本 | `launcher/InvestmentOSLauncher`（zsh，端口 8501，PID 文件 + 日志） |
| 测试 | `tests/` 共 8 个测试文件（账本、去重、备份恢复、绩效、监控/AI、20 日模拟、UI 冒烟、种子/安全） |
| 依赖 | streamlit / pandas / plotly / python-dotenv / requests / akshare / pytest |
| 需求包 | `design-brief/`（本轮由 ZIP 解压得到，**含真实持仓截图，见 §7 安全项**） |
| git 状态 | 已 `git init`，**0 次 commit**，全部文件处于 untracked；无 remote |

### ⚠️ 启动路径不一致（需修正认知，非本轮阻断）

`launcher/InvestmentOSLauncher` 与 `README.md` 假定正式项目位于
`$HOME/Library/Application Support/Investment OS`。
实查 **该目录不存在**；真实项目在 `/Users/c0437/Desktop/Investment OS`。
即桌面 `启动 Investment OS.app` 当前**指向一个不存在的位置**，会弹出「找不到本地运行环境」错误框。
本轮不改启动器（属 PR-3 范围），仅记录为待修正项。

### 现有数据库实况（只读）

```
accounts: 1            transactions: 0        position_snapshots: 3
quotes_daily: 20       watchlist: 8           research_theses: 0
disclosures: 0         alerts: 1              ai_runs: 0
job_runs: 3            nav_history: 0
```

`quotes_daily` 中同一 `(symbol, data_date=2026-10-09)` 下**同时存在**两类来源的记录：

| symbol | offline_demo_fixture | 真实来源（AKShare） |
|---|---|---|
| 600519 | 1550.00 | **1263.00** |
| 300750 | 260.00 | **297.75** |
| 600276 | 52.00 | **46.85** |
| 002594 | 110.00 | **84.95** |
| 688981 | 105.00 | **108.42** |
| 000538 | 51.40 | 51.40 |
| 159567 | 0.679 | 0.679 |
| 159516 | 0.622 | 0.622 |

---

## 2. 现有能力清单（已核实存在，非 README 声称）

| # | 能力 | 代码位置 | 状态 |
|---|---|---|---|
| 1 | 多账户 SQLite 账本（买卖/费用/分红/出入金/内部转账） | `storage/db.py` SCHEMA、`transactions` 表 | 存在 |
| 2 | 平均成本法持仓计算、已实现/未实现盈亏 | `portfolio/calculator.py:56` | 存在 |
| 3 | 快照与流水分离、期初基线不重复计入现金 | `calculator.py:103-106` | 存在 |
| 4 | CSV 流水导入 + `external_id` 幂等去重 | `repository.py:98,134` | 存在 |
| 5 | 净值/资金流 CSV + TWR + 最大回撤 | `repository.py:150`、`portfolio/performance.py` | 存在 |
| 6 | AKShare 日线 Provider（多源回退：Eastmoney→Tencent→Sina） | `data/providers/akshare_provider.py` | 存在 |
| 7 | 离线演示 Provider（明确 `validation_status`） | `data/providers/offline_provider.py` | 存在（但见 §3 BLOCKER-1） |
| 8 | 规则预警（集中度 / 过期报价 / 单日波动 / 回撤） + 指纹去重 | `monitoring/rules.py:15` | 存在 |
| 9 | 公告元数据 + 内容指纹去重 | `repository.py:290-312` | 存在 |
| 10 | 研究卡版本历史（不覆盖旧版） | `research_theses`（`UNIQUE(symbol,version)`） | 存在 |
| 11 | 「先触发后调用」AI 流程 + 预算阻断 + 模拟链路隔离 | `ai/service.py:80` | 存在 |
| 12 | 全量 CSV ZIP 导出 / 在线备份 / 校验恢复 | `repository.py:372-406` | 存在 |

**结论：会计与去重层质量高，必须复用，不得重写。** 本轮及后续 PR 均不触碰这部分计算规则。

---

## 3. P0 数据可信度风险（按严重度排序）

### 🔴 BLOCKER-1：演示行情可污染正式组合估值（数据误导事故，容忍度 0）

**证据链**（全部来自真实源码与真实库）：

1. `data/service.py:26-43`：真实 Provider 抛异常时，若 `allow_offline_fallback=True`，自动改用
   `OfflineQuoteProvider` 抓 fixture，然后**无条件 `repo.upsert_quote(payload)`** 写入。
2. `storage/db.py:73-86`：`quotes_daily` 的唯一键是 `(symbol, data_date, source)`，**没有 `is_demo` 列**。
   演示数据与真实数据**在同一张表、同一键空间**里共存。
3. `repository.py:245-251` `latest_quotes()`：`SELECT ... JOIN (SELECT symbol, MAX(data_date) ...)`，
   **没有任何 source / validation_status / demo 过滤**。
4. `portfolio/calculator.py:70-75`：在 `latest_quotes()` 结果里**按 `fetched_at` 最大值**挑一条：
   ```python
   if current is None or row["fetched_at"] > current["fetched_at"]:
       quotes[row["symbol"]] = row
   ```
5. 实库验证：`600519` 同时有 demo(1550.0) 与真实(1263.0)，**data_date 完全相同（2026-10-09）**。
   采用哪一个，取决于两次抓取的 `fetched_at` 秒级先后——目前恰好真实数据更晚 3 分 26 秒而"侥幸"取胜。

**判定**：这不是理论风险。`DATA-01`（演示报价 → 真实报价 → 演示报价，正式估值只准用真实报价）在当前代码下**必然失败**：
把 demo fixture 的抓取时间调到真实报价之后，正式估值立刻使用 demo 价。
`DATA-02`（完全无有效报价时必须显示缺失）同样失败——只要 fixture 里有该 symbol，就永远"有价"。

**修复方向（PR-3，不在本轮执行）**：
`quotes_daily` 增加 `is_demo` 列与 `observed_at`/`trading_date` 语义；`latest_quotes(verified_only=True)`
按 `is_demo=0 AND validation_status NOT IN ('demo_fixture_not_market_data')` 过滤；
演示数据写入独立命名空间（独立表或强制 `is_demo=1`），并在 API/UI 全链路透传 `is_demo`。
迁移前必须先 `python -m investment_os.cli backup`。

### 🟠 HIGH-2：`rows_written` 语义错误，无法支撑"刷新差异"

- `data/service.py:43`：`written += 1` 在**每次 upsert 后无条件自增**，完全忽略 `upsert_quote` 的返回值
  （`repository.py:243` 返回 `conn.total_changes > before`，本身也没被使用）。
- 实库证据：`job_runs` 三条记录 `rows_written` 全为 `8`，而其中一条 `status=success`、两条 `status=partial`
  且 message 中带有 `HTTPSConnectionPool(...)` 失败信息 —— **8 是"处理了几个标的"，不是"更新了几个价格"**。
- `ui/app.py:372-381` 把 job 结果直接打印给用户，用户会把 8 读成"更新了 8 行"。
- 违反 `DATA-03`（`changed=0, unchanged=n`）与 PRD §5.2（`requested/fetched/validated/changed/unchanged/failed/outdated/demo_excluded`）。

### 🟠 HIGH-3：缺失行情数据血缘字段

`quotes_daily` 现缺 PRD §5.2 要求的 `security_id`、`price_type`、`trading_date`、
`validation_status` 之外的 `is_demo`、`observed_at`。`QuoteResult`（`providers/base.py:9-21`）
也没有 `is_demo` 字段 —— 演示性从 Provider 层就没被结构化表达，只靠一个 `validation_status` 字符串，
而该字符串在下游**从未被读取**。

### 🟠 HIGH-4：导航是 `st.radio`，直接违反视觉宪法

`ui/app.py:445-449`：
```python
page = st.radio("导航", ["总览","持仓与收益","观察池与研究","事件与预警","设置与健康"], ...)
```
这正是需求包明令禁止的"圆形单选按钮导航"。同时页面信息架构（总览/持仓与收益/观察池与研究/事件与预警/设置与健康）
与 v3 目标架构（今日/持仓/研究/机会/复盘 + 辅助入口）**不一致**，需要重构而非改名。

### 🟠 HIGH-5：观察池与研究页裸露数据库字段

`ui/app.py:243` 直接 `dataframe(repo.list_watchlist())`，把 `priority`、`status`、`theme`、`added_at`
等后台字段原样抛给用户 —— 即旧截图 `03_旧版_观察池_裸数据库字段.png` 的问题，
也是 `UI-10`（不暴露 SQL 技术字段）的失败项。

### 🟡 MEDIUM-6：无 API 适配层、无连接器协议

全仓库不存在 `FastAPI`、不存在 `AccountConnector` / `BrokerReadOnlyConnector` /
`BrokerExportConnector` / `SnapshotConnector`（PRD §5.3）。当前所有数据写入都靠
Streamlit 页面内的表单与 `file_uploader`，**UI 与业务计算未解耦** —— 这是"不能继续在 Streamlit 上叠 CSS"的根因。

### 🟡 MEDIUM-7：无后台调度

只有手动按钮（`ui/app.py:367`）与 CLI。`launchd` 未落地，`AUTO-01/02/08/10` 全部无载体。
`README.md:50` 明确写"MVP 不主动修改用户系统计划任务"，与 PRD §6.1 要求不符。

### 🟡 MEDIUM-8：公告依赖人工导入，无自动采集与版本

`ui/app.py:305-325` 要求用户手填标题 + URL；`disclosures` 表无 `report_period`、
`severity`、`article_hash`、`revision_of`、`event_type`、`credibility`
（PRD §6.2 要求）。`status`→`acknowledged` 是布尔，无法表达"更正/补充/撤回"独立版本。
即旧截图 `05_旧版_事件预警_手工导入.png` 的问题未解决。

### 🟡 MEDIUM-9：ETF 与跨境品种按股票口径记账

`seed.py:19-21` 把 `159567`「港股创新药ETF银华」记为 `market="ETF"`、数量 44400（份额），
`market` 字段在 DB 里只是自由文本，无证券类型/交易币种/交易日历元数据（PRD §5.1）。
`159567` 是 A 股上市的跨境 ETF，其真实币种与份额口径需单独建模，当前无承载。

### 🟡 MEDIUM-10：无交易日历

`calculator.py:31-34` `_is_stale` 用**自然日 4 天**判断过期。`AUTO-06` 要求按交易日历判断
"今天是否有新交易日"，长假与周末会误判。`OPERATIONS.md` 已自述这是保守近似。

---

## 4. 旧数据库路径与备份计划

| 项 | 值 |
|---|---|
| 真实库 | `/Users/c0437/Desktop/Investment OS/data/investment_os.db` |
| WAL 伴随文件 | `data/investment_os.db-wal`、`-shm`（备份必须用 SQLite online backup，不能裸拷） |
| 现有备份目录 | `data/backups/`（被 `.gitignore` 排除） |
| 备份命令 | `python -m investment_os.cli backup`（`repo.backup()` 走 `sqlite3.Connection.backup`，安全） |
| 恢复命令 | 设置页上传 `.db` → 自动先备份 `pre-restore-*.db` → `repo.restore()` 校验 `schema_meta` |

**PR-3 迁移计划（不破坏性）**：
1. 迁移前强制 `cli backup`，并把产物复制到项目外目录一份。
2. 用 `ALTER TABLE quotes_daily ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0`
   （SQLite 加列是 O(1) 元数据操作），再 `UPDATE ... SET is_demo=1 WHERE source LIKE '%demo%'`。
3. `schema_version` 从 `1` 升到 `2`，在 `db.py` 里保留向前兼容的 `initialize()` 顺序。
4. 新旧前端**并行启动**：Streamlit 旧版（8501）保留，新前端独立端口，验证通过再切换。
5. 迁移失败即用 §4 备份回滚，旧版照常可用。

---

## 5. Mac 启动方式（实况）

| 通道 | 命令 | 说明 |
|---|---|---|
| 现状（旧版） | `python -m streamlit run app.py` | README 写的路径 `~/Documents/ChatGPT/投资` **已失效** |
| 桌面入口 | `open "/Users/c0437/Desktop/启动 Investment OS.app"` | ⚠️ 指向不存在的 Application Support 目录，当前不可用 |
| CLI 补跑 | `python -m investment_os.cli refresh --offline` / `scan-risks` | 可用 |
| 本轮新增（v3 原型） | 双击 `Investment OS v3 高保真原型.html` | 纯静态，file:// 直接打开，不依赖 Python |

---

## 6. 功能缺口（对照 PRD，v3 需要新增）

| 缺口 | 对应 PRD / 验收项 | 归属阶段 |
|---|---|---|
| React/TS 前端 + App Shell + 双主题 + 折叠侧边栏 + ⌘K | §7、§3、UI-01~06 | **PR-1（本轮）** |
| 五页真实交互 + 通知抽屉 + 证券详情 + 六类 UI 状态 | §4、04 文档、UI-07~10 | **PR-2（本轮）** |
| FastAPI 薄适配层（先只服务原型，不接真库） | §7、§8 | PR-3 |
| 演示/真实数据隔离、报价质量、刷新 delta、覆盖标记 | §5.2、DATA-01~04 | PR-3 |
| `AccountConnector` 协议族 + CSV 导入预览 | §5.3、AUTO-09 | PR-3/4 |
| 行情/公告 Provider interface + launchd 调度 | §6.1-6.2、AUTO-01~08 | PR-4 |
| 事件推断结构化输出 + 模型/成本审计 | §6.3-6.4、RESEARCH-06~09 | PR-5 |
| 机会引擎（非金融烟蒂 / 金融企业分型） + ETF 模板 | §4.4、RESEARCH-03~05 | PR-5 |
| 复盘（决策审计轨迹、不造假净值） | §4.5 | PR-5 |
| 桌面原生打包 | §10 Phase 5 | PR-6（可选） |

---

## 7. 安全与环境实查

| 检查项 | 结果 |
|---|---|
| `.env` 是否入库 | ✅ `.gitignore` 已排除；仓库内只有 `.env.example` |
| 数据库是否入库 | ✅ `.gitignore` 排除 `data/*.db`、`data/*.db-*` |
| 个人资产截图是否入库 | ❌ **`design-brief/`（含 6 张真实持仓截图）未被 `.gitignore` 排除** → 本轮修 |
| git 历史是否已泄露 | ✅ 0 次 commit，无历史 |
| 关键凭据是否出现在 UI/日志 | ✅ 未见 API key 落库；`ai_runs` 只存 token/成本 |
| 本地服务监听范围 | ⚠️ 旧版 Streamlit 未显式绑定，Streamlit 默认绑定 `localhost`；PR-3 需显式 `127.0.0.1` |

**本轮安全动作**：把 `design-brief/`、`frontend/node_modules/` 加入 `.gitignore`，
确保首次 commit 不含真实持仓截图。

---

## 8. 明确的"非目标设计"声明（重要纠错）

以下两种方案**都不是** v3 目标，任何旧文档/旧聊天中的相关建议一律作废：

1. ❌ 保留 `st.radio` 圆形单选按钮做左侧导航（现状，违反视觉宪法 §4）。
2. ❌ 取消左侧栏、改为顶部五个标签页导航（需求包 `06_需求误解_顶部导航示意_已作废.png` 已明示废弃）。

✅ **唯一有效目标**：默认常驻 **Linear 风格左侧导航栏**（图标 + 文字列表，可折叠为窄图标栏，
激活项为浅色背景 + 稍强调文字，非 radio、非按钮组），顶部工具条只承载
「折叠 / 面包屑 / 搜索 / 主题 / 通知」等上下文操作。

---

## 9. 技术方案与取舍（本阶段决策）

| 决策 | 选择 | 理由 | 与需求包建议的差异 |
|---|---|---|---|
| 前端框架 | React 18 + TypeScript | 需求包首选；交互能力与可维护性满足桌面级要求 | 一致 |
| 构建工具 | **Vite 5** | 本地优先、无 SSR 需求、构建产物可直接 `file://` 打开 | 一致（`base: './'` + hash 路由，为本机双击交付服务） |
| 样式 | **Tailwind CSS 3** + 自定义 design tokens | tokens 全站复用，克制、可控 | 一致 |
| 组件库 | **手写组件**（不引入 shadcn/ui 生成器） | ① UI 是 Linear 式定制密度，shadcn 默认模板气质需大量覆盖；② 避免 CLI 生成器与 Radix 依赖树带来的不确定性；③ 用户约定"避免无必要抽象"。仅引入 `clsx` 做类名合并 | **有意偏离**，理由如上；键盘可达性（⌘K 焦点管理、Esc 关闭）自行实现 |
| 路由 | 自研 hash 路由（`#/today`、`#/research/000538`） | 同时满足「真实客户端路由切换」（UI-03）与「file:// 双击打开」（用户交付习惯） | 未用 react-router（省一个依赖，行为完全够用） |
| 数据 | 独立 fixture + Mock API 适配器，全链路 `is_demo: true` | 严格对齐 §8 API 契约，未来换成 FastAPI 时前端零改动 | 一致 |
| 后端 | **本轮不动 Python** | 主指令「不能直接大规模重写已有投资账本」+ 第一审批门未通过 | 一致 |

---

## 10. 待用户确认的开放问题（第一审批门集中提出）

见 `docs/V3_OPEN_QUESTIONS.md`。核心三条：

1. **券商只读接口**：是否持有任何券商/平台的官方只读授权（如迅投 QMT、券商 OpenAPI）？
   若无，PR-3 将只实现「CSV/XLSX 导出文件导入 + 本地目录监测」，不宣称自动同步。
2. **确认当前资产规模与账户数量**：截图账户约 4.06 万元（3 只持仓 + 359.70 现金）；
   你提到的约 15 万元其余部分位于哪些账户？在完成对账前，系统将一律显示"未知"而非估算。
3. **研究数据源优先级**：是否接受以「巨潮资讯 + 交易所原始披露」为首选公告源
   （免费、合规、但需遵守频率限制），AKShare 仅作行情候选？

---

## 附：本轮交付边界（第一审批门）

**已完成**：基线审计（本文）。
**本轮继续**：PR-1（Design System + App Shell）、PR-2（五页高保真可交互原型 + 独立演示 fixture）。
**本轮不做**：任何 Python 业务代码修改、任何真实数据库写入、任何券商/行情接入、FastAPI 落地。
**停下等你评审**：确认 UI 后，再进入 PR-3 的 P0 数据修复。
