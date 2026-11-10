# Investment OS 2.0

一个本地优先、低成本的个人投资研究与日频监控系统。它不会自动交易，也不会把 AI 输出当作事实或投资建议。

本文件是**项目总入口文档**：目标、架构、模块、运行方式、依赖、质量门、已知风险。
开发约束见 [`AGENTS.md`](AGENTS.md)，当前任务见 [`CURRENT_TASK.md`](CURRENT_TASK.md)。

**2.0 当前交付范围**：保留现有界面，机会页使用可解释价值线索初筛，经人工确认进入原研究页；量化实验已退出主导航，历史 `#/quant` 链接转至机会页。本版为正式版 `2.0`（`2.0.0`），由负责人确认发布并重新构建安装。

机会页默认展示 **0–10只优先研究候选**：全量初筛后先检查财务证据、模型适用性、明确风险与流动性，再比较现金支撑和综合估值；不按线索数或低PB直接截前十。初筛、质量门拒绝、通过未展示与缺数字段分别统计，方法和每只依据可展开核对；首次优先依据随人工确认进入原研究来源卡。数据不足允许0只，不能据成交量推断爆仓，也不表示内在价值已核实。

版本唯一来源为 `pyproject.toml` 的 `project.version`。修改后运行 `node frontend/scripts/version.mjs --write` 同步各包；`--check` 核对一致性，前端构建也会检查。设置页显示产品版本、构建源码完整 SHA、构建时间和是否含未提交修改。桌面仍为唯一 `Investment OS.app`，版本号不改变 App 名称/标识或用户存储位置。

> **桌面布局（2026-10-26）**：项目资料集中在 `~/Desktop/Investment OS 工作台/`，里面是
> `源码/`（本仓库）、`备份/`（历史账本及旧软件备份）、`交接记录/` 和 `整理记录/`。
> 桌面真实软件仍是 `Investment OS.app`。旧 `Investment OS`、`Investment OS 源码`、
> `InvestmentOS_backups` 路径为隐藏兼容链接，供既有脚本使用；不要重建同名可见目录。
> 正式账本仍在 Application Support，本次未搬迁；备份位于源码仓库之外。

---

## 1. 项目目标

1. **账本可信**：所有金额来自用户提供的真实凭据（截图基线 + 流水 + CSV），缺失的部分显示「未知」，不填 0、不推测。
2. **数据可追溯**：每条报价带来源、数据日、抓取时间、校验状态；演示/离线价格永远不进正式估值。
3. **研究与监控分离**：确定性的风险规则负责触发，AI 只在有事件时被调用，输出标记为「待人工核实」。
4. **本地优先、零月费**：SQLite + 本地界面，默认不联网、不启用 AI。

## 2. 系统架构

```
                    ┌─────────────────────────────┐
   双击入口 ───────▶│ 界面层（两代并行）            │
                    │  A. Streamlit (app.py)      │
                    │  B. React 单文件原型 (v3)     │
                    │  C. Tauri 桌面壳 (v4/Gate1)   │
                    └──────────┬──────────────────┘
                               │  A: 直接调用         B: 设计 fixture
                               │  C: 127.0.0.1 + 每次启动随机口令（只读）
                               ▼
                    ┌─────────────────────────────┐
                    │ 服务/适配层                   │
                    │  investment_os/api/desktop.py│  ← 只读契约适配（FastAPI）
                    │  investment_os/cli.py        │  ← init/refresh/scan/backup/export
                    └──────────┬──────────────────┘
                               ▼
                    ┌─────────────────────────────┐
                    │ 领域层                        │
                    │  portfolio/  平均成本法、TWR、回撤│
                    │  monitoring/ 确定性风险规则      │
                    │  ai/         事件触发 + 复核     │
                    │  data/       行情 Provider      │
                    └──────────┬──────────────────┘
                               ▼
                    ┌─────────────────────────────┐
                    │ 存储层 storage/               │
                    │  SQLite（WAL）11 张业务表      │
                    └─────────────────────────────┘
```

**数据流（关键路径）**

1. 用户凭据（截图 / CSV / 手工录入）→ `accounts` / `transaction` / `position_snapshots` / `nav_history`。
2. 行情 `data/providers` → `quotes_daily`（带 `source` / `data_date` / `fetched_at` / `validation_status`）。
   桌面桥接另有一条**受控写路径**：交易日 15:10 后由 `data/daily_close.py` 写入当日真实收盘价
   （拒绝演示源、拒绝非当日行情、同日幂等），其余时间桥接只读。
3. `portfolio/calculator` 用「最新快照基线 + 其后的流水 + 合格报价」算持仓、成本、盈亏、现金。
4. 桌面只读接口在**读取边界**丢掉 `source` 含 `demo`/`fixture`/`offline` 的报价，再交给界面（这是 R-1 假价格风险在读取侧的封堵）。
5. `monitoring/rules` 生成去重预警（指纹）；有事件才调 AI，调用记录进 `ai_runs`（含模拟标记与费用）。

## 3. 主要模块

### 3.0 已实现能力（已核实存在）

- 多账户 SQLite 账本：买入、卖出、独立费用、分红、外部出入金、账户间转账。
- 历史持仓快照与交易流水分离。初始三只持仓及 359.70 元现金来自用户提供的历史截图；没有补造其余约 11 万元的账户。
- 平均成本法计算持仓、现金、已实现/未实现盈亏；缺价格或成本时返回「不可计算」。
- 完整净值/外部资金流 CSV 导入，并按独立账户范围计算 TWR 与最大回撤；模板位于 `examples/nav_history.csv`。
- CSV 导入、字段校验和 `external_id` 幂等去重；样例位于 `examples/transactions.csv`。
- AKShare 日线 Provider、手动刷新、命令行刷新、抓取日志、过期识别及明确标记的离线回退。
- 公告 URL 手工导入、唯一指纹去重；没有绕过源站反爬。
- 集中度、单日波动、行情过期、15%/20%/25% 回撤复核规则；去重和已读状态。
- 投资研究卡版本历史，包含三种情景、催化、风险、证据、失效条件和检查日期。
- 事件先触发、模型后调用的 AI 流程；无事件零调用，重大事件分析后独立复核，费用预算阻断；无密钥可运行显著标记的模拟链路。
- 中文 Streamlit 看板：总览、持仓与收益、观察池与研究、事件与预警、设置与健康。
- 全量 CSV ZIP 导出、SQLite 在线备份、验证后恢复。

### 3.1 模块依赖表

| 模块 | 路径 | 职责 | 关键依赖 |
|---|---|---|---|
| 配置 | `investment_os/config.py` | 读 `.env`，唯一 Settings 入口 | `python-dotenv` |
| 存储 | `investment_os/storage/db.py` | 建表、连接、事务上下文、WAL | stdlib `sqlite3` |
| 仓储 | `investment_os/storage/repository.py` | 全部读写 SQL、CSV 导入、去重、备份/恢复/导出 | `db.py` |
| 报价质量护栏 | `investment_os/storage/quote_quality.py` | **演示/离线价不得进估值**的唯一定义处；纯 stdlib，便于单测 | 无 |
| 组合计算 | `investment_os/portfolio/calculator.py` | 平均成本法、现金、未实现/已实现盈亏、过期识别 | `repository` |
| 绩效 | `investment_os/portfolio/performance.py` | TWR、最大回撤 | 纯函数 |
| 行情（日线刷新） | `investment_os/data/service.py` + `data/providers/` | 刷新编排、AKShare / 离线 Provider、回退 | `akshare`、`requests` |
| 盘中行情（展示层） | `investment_os/data/intraday.py` | 腾讯 / 新浪 / 东财免费源、55 秒缓存、故障切换；**不写账本、不进估值** | stdlib `urllib` |
| 监控 | `investment_os/monitoring/rules.py` | 集中度、单日波动、过期、回撤复核规则与指纹去重 | `calculator` |
| AI | `investment_os/ai/service.py` | 事件判定、调用、独立复核、费用预算、模拟隔离 | `requests` |
| 种子 | `investment_os/seed.py` | 三只持仓 + 359.70 元现金的真实截图基线 | `repository` |
| CLI | `investment_os/cli.py` | `init` / `refresh` / `scan-risks` / `backup` / `export` | 上述全部 |
| 录入台界面（隐藏通道） | `investment_os/ui/app.py`（入口 `app.py`） | 中文看板五页；**唯一可写入口** | `streamlit`、`pandas`、`plotly` |
| 桌面只读接口 | `investment_os/api/desktop.py` | 真实账本 → 前端契约；演示报价过滤；`/api/quotes` 盘中行情 | `fastapi` |
| 桌面桥启动器 | `investment_os/api/__main__.py` | 回环绑定、随机口令、`--health` 冒烟、父进程看门狗 | `uvicorn` |
| v3 前端（真软件的界面） | `frontend/src/` | React + TS + Tailwind 研究工作台；自研 hash 路由 | React 18、Vite、Tailwind |
| 前端数据缝 | `frontend/src/api/` | `client.ts` 决定用 fixture 还是真实桥；页面只调 `api` | — |
| 桌面外壳 | `desktop/src-tauri/` | Tauri 2 开窗、单实例、拉起/回收 Sidecar、写日志 | Rust / Tauri 2 |
| 录入台启动器（隐藏通道） | `launcher/InvestmentOSLauncher` | 定位项目、自检、绑回环、日志轮转、启动录入台 | shell |

## 4. 只有一个软件，加一条隐藏的录入通道

**用户可见的软件本体就一个**：`~/Desktop/Investment OS.app`（Tauri 2 原生外壳 +
冻结的 Python 只读服务：`investment-os` 8.8 MB + `investment-os-bridge` 16 MB）。
双击即开，只读——它不会改账本。

`/Applications/Investment OS.app` 是指向桌面这份应用的**符号链接**，供 Launchpad/Spotlight
使用；磁盘上仍然只有一份真实 `.app`。源码文件夹是 `~/Desktop/Investment OS 工作台/源码`；
旧路径 `~/Desktop/Investment OS` 是隐藏兼容链接，Finder 不显示。**不再有 `— 启动` 快捷方式。**

但只读的软件没法记账，所以保留一条**不做成图标**的录入通道：

| | 入口 | 能做什么 | 数据来源 |
|---|---|---|---|
| **软件（唯一真实安装）** | `~/Desktop/Investment OS.app`；`/Applications/Investment OS.app` 指向它 | 看：持仓 / 观察池 / 事件 / 复盘。**只读** | 正式账本（只读服务） |
| 录入通道（隐藏） | 双击项目内 `launcher/打开录入台.command`（或终端跑 `launcher/InvestmentOSLauncher`） | 录：手工流水、CSV 导入、净值导入、行情刷新、备份/恢复、设置 | 正式账本（可写） |

两者读写**同一份**正式账本（见 §5.5），所以数字永远对得上。
录入通道刻意**不做成桌面图标**：它会在终端里跑并自动打开浏览器，用完 `Ctrl-C` 关掉即可，
不占用 Dock、也不和软件本体抢名字。

> `frontend/` 里的 React 界面**不是**"又一个网页版"：它就是上面那个软件界面的源码，
> 通过 `tauri.conf.json` 的 `frontendDist` 打包进 `.app`（见 [`desktop/README.md`](desktop/README.md)）。
> 单独的 v3 高保真原型入口页已移除；需要单独预览界面时直接开 `frontend/dist/index.html`（设计演示数据）。

## 5. 运行方式

### 5.0 日常怎么用（非技术路径）

- **看数字** → 双击桌面的 **Investment OS**（就是真实的 `.app`，不带快捷箭头）。
  「应用程序」里的同名条目指向同一份桌面应用，不是两个版本。
  首次打开如果 macOS 问权限，点允许。
- **录流水 / 导入 CSV / 刷新行情 / 做备份** → 双击项目里的
  `launcher/打开录入台.command`（或终端跑 `launcher/InvestmentOSLauncher`）。
  它会启动本地服务并自动打开浏览器（`http://127.0.0.1:8501`，只绑本机），用完 `Ctrl-C` 结束。
  这条通道**刻意不放桌面图标**，避免和软件本体混淆。
- 工作台内、源码仓库外的 `备份/` 是可回滚备份，**不要删**；旧 `InvestmentOS_backups` 路径仍可访问。

### 5.1 录入通道（内部叫 Streamlit 版；开发时手动跑）

```bash
cd "$HOME/Desktop/Investment OS 工作台/源码"
./.venv/bin/python -m streamlit run app.py
```

浏览器通常自动打开 `http://localhost:8501`。首次搭建环境：

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m investment_os.cli init
```

无需网络的演示刷新与风险扫描：

```bash
./.venv/bin/python -m investment_os.cli refresh --offline
./.venv/bin/python -m investment_os.cli scan-risks
```

真实公开日线（会访问外部数据源）：

```bash
./.venv/bin/python -m investment_os.cli refresh
```

### 5.2 界面源码（真软件的 React 界面）

```bash
cd frontend
npm run dev       # 本地开发 http://127.0.0.1:5173
npm run build     # 产出 dist/index.html（单文件，可 file:// 双击，也是打包进 .app 的界面）
npm run capture   # 截图到 ../artifacts/design-review/
```

> 构建脚本末尾会把 JS/CSS **内联进单个 HTML**（`scripts/inline-build.mjs`）。这是为了 `file://` 双击能开；
> 浏览器拒绝从 `file://` 加载外部 ES module，不内联就白屏。**不要复制第二份 dist。**

### 5.3 macOS 桌面版（Gate 1；已安装）

前置：Xcode 命令行工具、Node、Python 3.11+（Rust 由脚本处理）。

```bash
python3 -m venv .venv-desktop
./.venv-desktop/bin/pip install -r requirements-desktop.txt
bash desktop/scripts/build-app.sh
```

构建产物在 `desktop/src-tauri/target/release/bundle/{macos,dmg}/`；
**真实安装的那一份在 `~/Desktop/Investment OS.app`**（用 `ditto` 复制，签名与字节均已校验一致）。
`/Applications/Investment OS.app` 只是指向它的符号链接。

安装/更新（幂等）：

```bash
bash desktop/scripts/install-app.sh                  # 未安装，或已装版本与构建一致
bash desktop/scripts/install-app.sh --replace        # 已装不同版本：旧包先移到备份目录
bash desktop/scripts/install-app.sh --shortcut-only  # 只确保桌面应用与 /Applications 链接
```

重装覆盖 / 卸载方式见 [`desktop/README.md`](desktop/README.md)。

### 5.4 数据、备份、恢复

```bash
./.venv/bin/python -m investment_os.cli backup     # → $APP_DATA_DIR/backups/
./.venv/bin/python -m investment_os.cli export     # → $APP_DATA_DIR/exports/*.zip（全表 CSV）
```

设置页也可一键备份、下载导出包、上传 `.db` 恢复（恢复前自动生成 `pre-restore-*.db` 并校验 `schema_meta`）。

### 5.5 正式账本放在哪（只有一份）

按 `design-brief-desktop/07 §1`，**正式账本不在项目目录里**：

```
~/Library/Application Support/com.investmentos.desktop/
├── data/investment_os.db     ← 唯一正式账本（录入台可写，桌面软件只读）
├── backups/                  ← CLI 与设置页的备份 / 导出
└── logs/                     ← bridge.log（桌面软件）
                               streamlit.log（录入台，超过 5 MB 自动轮转一次）
```

所有读写方都解析到**同一个路径字符串**（`config.py: APP_DATA_DIR`），因此共用同一个 `-wal` 文件。
**不要**用符号链接把别处的路径指过来——SQLite 的 `-wal`/`-shm` 按路径字符串命名，
两个不同路径打开同一个库会产生两个 WAL，可能损坏数据。
两个环境变量可覆盖：`INVESTMENT_OS_DATA_DIR`（整棵树）、`INVESTMENT_OS_DB`（仅账本文件）。

项目目录里的 `data/` 现在**只**放随程序发布的只读素材 `data/fixtures/`。
迁移过程、取证与回滚命令见 [`docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md`](docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md)。

## 6. 依赖

| 文件 | 用途 | 内容 |
|---|---|---|
| `requirements.txt` | Streamlit 运行 + 测试 | streamlit、pandas、plotly、python-dotenv、requests、akshare、pytest |
| `pyproject.toml` | 打包与 pytest 配置（`testpaths=["tests"]`、`pythonpath=["."]`） | 同上，`dev` extra 含 pytest |
| `requirements-desktop.txt` | **桌面桥专用**，刻意与主环境分离 | fastapi、uvicorn（运行时）+ pyinstaller（仅构建） |
| `frontend/package.json` | v3 前端 | react 18、lucide-react、clsx；dev: vite、tailwind、typescript、@playwright/test |
| `desktop/package.json` | 桌面壳 | @tauri-apps/cli |

**新增依赖前必须记录**：目的、成本、替代方案。Tauri 2 / PyInstaller / FastAPI / SQLite 的组合够用时，
不引入 Redis、Postgres、Celery、Docker、云函数。

## 7. AI（可选）

复制 `.env.example` 为 `.env`，按供应商当前官方配置填写：

```dotenv
AI_API_KEY=...
AI_BASE_URL=https://api.deepseek.com
AI_MODEL=
AI_MONTHLY_BUDGET_CNY=50
AI_INPUT_CNY_PER_MILLION_TOKENS=...
AI_OUTPUT_CNY_PER_MILLION_TOKENS=...
```

模型名与价格**没有硬编码**。没有密钥时真实调用按钮禁用，核心账本与监控照常工作。
模拟记录带 `is_simulated=1`，不作为正式事实。

## 8. 会计与数据口径

- 本位币为 CNY。当前真实核算只覆盖 CNY；未来直接持有港股时必须先实现带日期与来源的汇率。
- A 股上市跨境 ETF 按人民币价格记账。
- 买入成本包含手续费与税费；卖出使用移动平均成本法，手续费与税费冲减卖出所得；分红计入已实现损益。
- 外部入金/出金和内部转账只改变资本/现金，不计入证券已实现盈亏。完整净值历史的 TWR 使用「资金流发生于期末估值前」的日频约定。
- 初始快照平均成本由 `截图市值 - 截图浮动盈亏` 推导；这不是一笔虚构交易，也不代表经券商流水核验的完整成本。
- 未提供完整历史净值和外部资金流时，不展示总账户收益率或最大回撤。
- 暂不支持送转、拆分、ETF 份额变化和港币换汇自动核算；发生这类事件时应先停止自动收益解释并人工对账。
- AKShare 官方声明数据仅供研究参考，且部分接口可能因不可控因素移除。系统保留最后有效值并标明日期/来源，不称为实时行情。

完整字段与恢复说明见 [`docs/OPERATIONS.md`](docs/OPERATIONS.md)。

## 9. 测试与质量门

```bash
./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp   # 32 passed, 1 skipped
./.venv/bin/python -m compileall -q investment_os tests
cd frontend && npm run typecheck && npm run build && npm run capture
cd frontend && npm run test                                 # 14 passed（无需新增依赖）
```

- Python 测试：账本现金/成本/盈亏、转账、TWR、最大回撤、CSV/公告去重、过期行情、AI 零调用与模拟隔离、
  种子快照精确性、备份/恢复、20 日波动仿真、Streamlit 五页烟测、敏感文件忽略规则，
  以及 **`tests/test_demo_quote_guard.py`**——钉死"演示价不得进估值"（含承重证明：不做过滤时市值确实会被改掉）。
- 前端测试：`npm run test` 用 **Node 内置 test runner + 原生类型剥离**跑 `frontend/tests/*.test.ts`，
  零新增依赖，不进入生产类型检查范围（`tsconfig.json` 的 `include` 只有 `src`）。
  覆盖"未知值绝不变成 0"、金额/百分比/时间格式与四舍五入边界。
- 桌面：`desktop/scripts/verify-app.sh` 与 `frontend/scripts/verify-desktop-live.mjs` 端到端断言
  （真实账本已连接、演示价未使用、失败时显示重连而非回落演示）。
- 冻结服务自检（等价于"发布版能不能读正式账本"）：
  `"~/Desktop/Investment OS.app/Contents/MacOS/investment-os-bridge" --health --db "$HOME/Library/Application Support/com.investmentos.desktop/data/investment_os.db"`
- **当前基线（2026-10-13 实跑）：Python 32 passed / 1 skipped；前端 14 passed。** 质量门细节见 `AGENTS.md`。

> ⚠️ 沙箱环境直接跑 `pytest -q` 会因拒绝在 `/private/var/folders/...` 建临时目录而报 12 个
> `PermissionError`（看起来像 5 passed / 12 errors）。**不是代码回归**，加 `--basetemp=./.pytest-tmp` 即可。

## 10. 桌面版说明

macOS 桌面版（Tauri 2 外壳 + Python 只读 Sidecar + 现有 React 界面）的设计、安全边界、
构建方式、数据/日志/备份位置、卸载方式与已知边界，全部见 [`desktop/README.md`](desktop/README.md)。

当前机器上的实际部署：

- **已安装**：`~/Desktop/Investment OS.app`（真实 `.app`，`ditto` 复制，签名与字节已校验一致）。
  `/Applications/Investment OS.app` 是指向它的符号链接，不再有 `Investment OS — 启动` 快捷方式。
- **源码位置**：`~/Desktop/Investment OS 工作台/源码`（2026-10-26 统一归拢）。
  旧路径 `~/Desktop/Investment OS` 与 `~/Desktop/Investment OS 源码` 是**隐藏兼容符号链接**，保证旧脚本/绝对路径仍可用；
  Finder 不显示它，不要删除。安装/更新脚本只认真实 `.app`，不会重建快捷方式。
- **录入通道启动器**：[`launcher/InvestmentOSLauncher`](launcher/InvestmentOSLauncher)（zsh 脚本，唯一源）
  与同目录的 `打开录入台.command`（双击用）。
  它负责：定位项目、**功能性**自检 Python 能跑、检查正式账本存在、端口占用检查、日志轮转、
  显式 `export INVESTMENT_OS_DB`、以 `127.0.0.1` 绑定并打开浏览器。
  **录入通道不再打包成 `.app`**（原先那个“录入台”桌面图标已移除并备份）；软件本体的桌面入口见上一条。

### 10.1 盘中行情（展示层，2026-10-19 新增）

桌面软件左侧栏新增「行情」页（`#/quotes`），显示 A 股、场内 ETF 与三大指数的最新可用
盘中参考价：最新价、涨跌幅、成交额、行情时间、抓取时间、提供方。

- **数据源**：腾讯 `qt.gtimg.cn` 主源；失败自动切到新浪 `hq.sinajs.cn`，再切到东方财富
  `push2.eastmoney.com`。全部免费、无密钥，实测延迟约 3 秒。**不是交易所推送或逐笔实时**，
  页面必须保留行情时间与抓取时间，过期要标「过期」。
- **接口**：`GET /api/quotes?symbols=600519,159567,sh000001`，沿用现有 token 鉴权与回环绑定；
  进程内缓存 55 秒（休市 5 分钟），**不落盘、不写 SQLite**。
- **不进入正式估值**：盘中价只用于观察；`quotes_daily`、持仓市值、TWR、回撤仍只认
  通过质量筛选的日线报价。页面在状态栏与页脚两处明确写出这一点。
- **故障行为**：三个源都失败时保留上一笔成功数据并标注「过期 + 数据源失败」，不显示 0、
  不用演示价、不冒充最新价。
- **轮询**：交易时段约 60 秒；午休 / 收盘 / 周末 5 分钟；窗口不可见时暂停，关闭应用即停止。
- **依赖**：Sidecar 只用 stdlib `urllib`，不引入 akshare / pandas；前端不新增依赖。

### 10.2 窗口与图标（2026-10-19 新增）

- **窗口记忆**：正常退出时保存大小/位置到 `$APP_DATA_DIR/window-state.json`，下次恢复；
  默认 1120×720 居中，不强制全屏；换显示器或分辨率变化时钳制到可见工作区。
  删除该文件即恢复默认。
- **图标母版**：`desktop/brand/app-icon.svg`（1024×1024，透明背景，可复用）；
  1024 PNG 为 `desktop/src-tauri/app-icon.png`；`.icns` 与 16–1024 多尺寸在
  `desktop/src-tauri/icons/`。**不要**把 `Investment OS霓虹图标展示板.png` 直接裁成图标。
  重新生成命令见 [`desktop/README.md`](desktop/README.md)。

## 11. 已知风险与未解决问题

> 详细审计见 [`docs/V3_00_BASELINE.md`](docs/V3_00_BASELINE.md)、
> [`docs/DESKTOP_00_CURRENT_AUDIT.md`](docs/DESKTOP_00_CURRENT_AUDIT.md)、
> [`docs/DESKTOP_01_GATE1_REPORT.md`](docs/DESKTOP_01_GATE1_REPORT.md)、
> [`docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md`](docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md)。
> 两个外部课题的核查报告：[`docs/STOCKANA_V2_AUDIT.html`](docs/STOCKANA_V2_AUDIT.html)（旧量化模型能否复用）、
> [`docs/WALLSTREETCN_SOURCE_REVIEW.html`](docs/WALLSTREETCN_SOURCE_REVIEW.html)（资讯源授权边界）。
> 最近一次施工的完整记录（改了什么/怎么验证/怎么回滚）：[`docs/20261110_RADAR_AUTOSCAN.md`](docs/20261110_RADAR_AUTOSCAN.md)（机会雷达 19:00 自动扫描）、
> [`docs/20261105_MISPRICING_WORKBENCH_HANDOFF.md`](docs/20261105_MISPRICING_WORKBENCH_HANDOFF.md)、
> [`docs/20261105_WP0_WP1_HANDOFF.md`](docs/20261105_WP0_WP1_HANDOFF.md)、
> [`docs/20261020_G1_HANDOFF.md`](docs/20261020_G1_HANDOFF.md)、
> [`docs/20261019_HANDOFF.md`](docs/20261019_HANDOFF.md)。
> 单公司事实面板的接口边界与安全复核：[`docs/COMPANY_FACTS_API_REVIEW.md`](docs/COMPANY_FACTS_API_REVIEW.md)。
> WP1 数据质量结论（含 NO-GO 理由与解除条件）：[`docs/G1_GO_NO_GO.md`](docs/G1_GO_NO_GO.md)、
> 基线：[`docs/WP0_BASELINE.md`](docs/WP0_BASELINE.md)。
> V0.3 的数据可行性审计：[`docs/G1_DATA_SOURCE_AUDIT.html`](docs/G1_DATA_SOURCE_AUDIT.html)、
> [`docs/G0_BASELINE_AND_RETIREMENT.md`](docs/G0_BASELINE_AND_RETIREMENT.md)。
> 活动问题清单维护在 [`CURRENT_TASK.md`](CURRENT_TASK.md) 的「遗留问题」一节。

- **R-1 演示价污染（已缓解，根源未除）**：正式账本 `quotes_daily` 里此刻就有 **8 条
  `offline_demo_fixture` 报价**，且与真实 AKShare 报价**落在同一个交易日**（600519 演示价 1550 vs 真实价 1263）。
  读取边界已按 `source` 字符串过滤（`storage/quote_quality.py`），并有回归测试钉住；
  但表本身仍无 `is_demo` 字段，一旦有新的 Provider 命名绕过三个关键词即会失效。**建议下一轮单独任务处理。**
- **R-5 刷新计数口径**：`job_runs.rows_written` 是「处理标的数」，不是「价格变化数」；界面显示「未测量」而非假数字。
- **只读服务在存储层其实会写一次**：`Repository.__init__` 会执行 `CREATE TABLE IF NOT EXISTS` 与
  `INSERT OR REPLACE schema_meta`，因此桌面软件启动时会向正式账本写入（幂等）。对外只暴露查询接口，
  但"只读"是接口层面的，不是文件层面的。若要求严格只读，需单独改造。
- **权限**：软件本体与正式账本都在不受 macOS 隐私保护的位置（`/Applications` 与
  `~/Library/Application Support`），双击即可用。桌面入口只是指向 `/Applications` 的符号链接，
  不引入额外的 TCC 授权；录入通道在终端里跑，天然继承终端的「桌面」访问权限。
- ~~账本已分叉为三份~~ **已解决**：三份内容其实逐行相同（哈希不同是 SQLite 文件布局所致），
  现已单一化到 `~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`。
  开发用的 `...desktop-dev` 保留为隔离测试库（刻意不是副本）。
- ~~残留孤儿进程~~ **已清理**：占用 8501 端口、绑定 `*:8501`（暴露到局域网）的 10-09 遗留 Streamlit 进程已终止；
  新的录入台启动器显式绑定 `127.0.0.1`。
- ~~日志无上限~~ **已处理**：录入台日志迁到 `$APP_DATA_DIR/logs/streamlit.log`，超过 5 MB 自动轮转一次
  （保留一份 `.1`）。项目内的 18 MB 旧日志已移出到迁移备份目录。

## 12. 研究实验室（2026-10-19 新增）

桌面版左栏新增两个页面，并把「机会雷达」接上真实数据：

| 页面 | 数据来源 | 关键点 |
|---|---|---|
| 市场状态 | `investment_os/research/regime.py` | 趋势/波动/量能/宽度的**确定性规则**，页面可见「规则 → 观测值 → 结论」 |
| 量化研究 | `research/lab.py` + `backtest.py` | 7 个可复现实验，含净值、沪深300、**同池等权**、回撤、换手、分状态绩效 |
| 机会雷达 | `research/scanner.py` | 真实因子打分；带理由、风险、失效条件；无数据时说明缺项 |

- **数据隔离**：研究数据在 `$APP_DATA_DIR/research/`（独立 SQLite + JSON 快照），
  与正式账本 `investment_os.db` 无连接、无 join；研究报价不进 `quotes_daily`、不进正式估值。
- **偏差披露**：股票池按构建当日成交额选出，含幸存者/选择偏差。判断策略请看「相对同池等权」，
  不要看相对沪深300。
- **重建**：`./.venv/bin/python -m investment_os.cli research-build --top 400 --positions 15`；
  桌面 bridge 启动时若快照缺失或超过 12 小时，会在后台线程重建。
- **依赖**：sidecar 新增 `requests`（腾讯网关对 urllib 的 TLS 指纹返回 501）。
- 施工说明与遗留问题：`docs/20261019_RESEARCH_LAB_HANDOFF.md`、`CURRENT_TASK.md` T-2026-10-19-06。

---

## 13. PIT 研究数据层（2026-10-20 新增，V0.3 · G1）

V0.3 的第一块地基。它回答的不是「价格怎么走」，而是「**2018 年 10 月 1 日，一个投资者
真正能看到哪一期财报**」——这两个问题的失败方式完全不同，所以数据也分开存。

| 项 | 内容 |
|---|---|
| 位置 | `$APP_DATA_DIR/research/pit.db`（独立文件，与 `research.db`、正式账本都无连接） |
| 代码 | `investment_os/research/pit/`：`store.py` / `sources.py` / `audit.py` / `report.py` |
| 数据源 | BaoStock（主：证券主数据、日线、ST/停牌、财务公告日）+ 东财数据中心（交叉校验） |
| 规则 | 财报在公告日的**下一个交易日**才可用；缺失存 `NULL`；数值变更生成新版本，不覆盖历史 |
| 命令 | `pit-audit`（审计）、`pit-early-check`（2012–2015 抽检）、`pit-report`（渲染 HTML） |
| 报告 | [`docs/G1_DATA_SOURCE_AUDIT.html`](docs/G1_DATA_SOURCE_AUDIT.html)、[`docs/G0_BASELINE_AND_RETIREMENT.md`](docs/G0_BASELINE_AND_RETIREMENT.md) |
| 依赖 | `baostock`（**仅研究环境**，可选；桌面运行时不需要它） |

2026-10-20 实跑：5,563 只证券（含 339 只退市）、36 只样本、15,092 条财务事实、
公告日缺失 0 条、三个历史观察日 **0 条未来数据泄漏**、两源同口径 EPS 一致率 98.6%。

⚠️ 两条必须记住的口径：

- BaoStock 的 `netProfit` 是**合并净利润（含少数股东）**，不是归母；算 PE 要用 `epsTTM`
  （期末股本口径）或自算「归母利润 ÷ 期末总股本」。用 `netProfit` 算会算错。
- 免费源**没有历史行业分类**，也**没有财报更正版本**。别把「今天的行业」当成「当时的行业」，
  也别指望还原 2026 年以前的追溯调整。

> V0.3 的阶段计划与停产门见 GitHub Issue #6；本轮只完成 G0 与 G1，界面与策略结论均未开始。

---

## 13. 费用

本地 Streamlit + SQLite + 免费研究数据接口的现金运行费用为 0 元/月。AI 与未来商业数据费用取决于用户自行选择的供应商；
系统默认不启用，月度预算上限默认 50 元。免费公开接口不提供稳定性或交易级 SLA。
