# DESKTOP_00_CURRENT_AUDIT.md — Investment OS v4 macOS 桌面化 · Gate 0 只读审计

> 审计对象：`/Users/c0437/Desktop/Investment OS` 当前工作区**真实源码与真实数据库**。
> 审计时间：**2026-10-10** ｜ 审计方式：只读阅读源码 + `mode=ro` 只读查询 SQLite + 工具链探测。
> **本轮未修改任何业务代码、未写入任何真实数据库记录。**
> 本文件对应主指令 §二 要求的审计产物；所有结论均标注证据来源（`Current verified` / `Historical baseline`）。

---

## 0. 一句话结论

用户满意的"最新版"实际上是**两个互不连通的半成品**：一个好看的 **React 原型前端（只读演示假数据）** + 一个能算账的 **Streamlit 后台（真 SQLite）**。

要交付"React 界面 + 真实账本"的桌面应用，**缺的正是中间那层后端接口**——任务包假设"若现有 FastAPI 可复用则复用"，但本仓库**根本没有 HTTP 接口**。

因此桌面化第一步不是"包壳"，而是**先补一层最薄的 Python 只读接口**，把前端从 fixture 切到真数据；同时**必须先修掉演示报价污染正式估值这个历史数据破口**，否则桌面版会把假价格当真价格展示。

---

## 1. 版本基准与运行环境

| 项 | 值 | 来源 |
|---|---|---|
| 审计基准 commit | **`dad4ef795dc13a4910ddb4dd642ed43aa6860f2d`**（branch `master`） | Current verified |
| 说明 | 仓库原本 **0 次 commit**（全 untracked、无 remote）。本 Gate 建立了首个可回滚基线快照 | Current verified |
| CPU 架构 | **arm64（Apple Silicon）** | `uname -m` |
| macOS 版本 | **26.5.1**（BuildVersion 25F80） | `sw_vers` |
| 项目根 | `/Users/c0437/Desktop/Investment OS` | 实查 |
| 需求包（本轮） | `design-brief-desktop/`（v4 交付包，11 个 md + 8 张视觉参考 + 6 张旧问题截图 + 验收模板） | 实查 |
| 历史需求包 | `design-brief/`（v3，含真实持仓截图，已 gitignore） | 实查 |

### 构建工具链实况（Gate 1 前置条件）

| 工具 | 状态 | 用途 |
|---|---|---|
| Node | ✅ v22.22.2 | 前端构建 |
| npm | ✅ 10.9.7 | 前端依赖 |
| Xcode Command Line Tools | ✅ `/Library/Developer/CommandLineTools` | 编译原生 |
| Python | ✅ 3.13.12 | 后台/Sidecar |
| 项目 venv | ✅ `.venv/`（567 MB） | Streamlit 运行环境 |
| **Rust / cargo** | ❌ **未安装** | **Tauri 2 必需** |
| **PyInstaller** | ❌ **未安装** | **Python Sidecar 打包必需** |

> ⚠️ **Gate 1 阻断项**：Tauri 构建与本机没有 Rust、Sidecar 打包没有 PyInstaller。二者属于**构建机依赖**（非终端用户依赖），需先安装。安装 Rust 约需 1–2 GB 磁盘与数分钟。

---

## 2. 真实技术栈核对（任务包假设 vs 实况）

| 任务包假设（`02` 文档） | 实况 | 判定 |
|---|---|---|
| "最新前端是否为 React？" | **是**。`frontend/package.json`：react 18.3 / react-dom 18.3 / vite 5.4 / typescript 5.6 / tailwindcss 3.4；`frontend/src/` 27 个文件、约 5144 行 TS/TSX | ✅ 假设成立 |
| "现有后端是否为 FastAPI？" | **否**。全仓库 `grep fastapi` 为空；后端是 **Streamlit**（`app.py` → `investment_os.ui.app:main`） | ❌ **假设不成立** |
| "React 与 Python 如何通信？" | **不通信**。`frontend/src/api/client.ts` 是 `fixtureClient`，`grep fetch(/localhost/127.0.0.1/http://` 于 `frontend/src` **零命中**；所有返回值硬编码 `is_demo` | ❌ **无任何连接** |
| "是否已存在打包器（Tauri/Electron/pywebview）？" | **无**。全仓库 `grep tauri/electron/pywebview/webview` **零命中** | 需新建 |
| "使用什么密钥存储？" | `.env` + `python-dotenv`（`investment_os/config.py`）。**无 Keychain**，无密钥库 | 需改造 |
| "SQLite 正式文件在哪？" | `data/investment_os.db`（`INVESTMENT_OS_DB` 可覆盖；默认 = 仓库根 `data/`） | 需迁移到 App Data |
| "本机 Mac 架构？" | arm64 / macOS 26.5.1 | 已确认 |
| "最新 UI 满意版本是哪一版？" | `frontend/dist/index.html`（单文件内联，305 KB，2026-10-09 构建）+ `evidence/` | 已确认 |

### 仓库结构全景

```
Investment OS/
├── app.py                     # Streamlit 入口（5 行，转发 ui.app:main）
├── investment_os/             # Python 业务包（23 个 .py）
│   ├── config.py              # Settings（.env 读取，DB 路径）
│   ├── cli.py                 # init/refresh/scan-risks/backup/export
│   ├── storage/{db,repository}.py   # SQLite schema + 数据访问
│   ├── portfolio/{calculator,performance}.py  # 平均成本法、TWR/回撤
│   ├── data/{service, providers/*}.py # akshare / offline 行情
│   ├── monitoring/rules.py    # 风险规则 + 指纹去重
│   ├── ai/service.py          # 先触发后调用 AI 流程
│   └── ui/app.py              # Streamlit 界面（466 行，st.radio 导航）
├── frontend/                  # v3 React 原型（真身）
│   ├── src/{App,router,state,types}.tsx + pages/×6 + components/×7
│   ├── src/api/client.ts      # ← fixture-only，唯一数据缝
│   ├── src/fixtures/demo.ts   # 817 行演示数据
│   ├── dist/index.html        # 单文件构建产物（file:// 可开）
│   └── scripts/{inline-build,capture-screenshots}.mjs
├── launcher/InvestmentOSLauncher   # zsh 启动器（打开浏览器 :8501）
├── data/investment_os.db      # ★ 真实库（WAL）
├── design-brief/              # v3 需求包（真实持仓截图，已 gitignore）
├── design-brief-desktop/      # v4 需求包（本轮落位）
└── tests/                     # 8 个测试文件
```

---

## 3. 模块映射表（主指令 §三 边界）

| 模块 | 真实路径 | 现有职责 | 桌面版策略 | 风险 |
|---|---|---|---|---|
| **Frontend** | `frontend/src/**` | 五页 Linear 风格原型，fixture 驱动 | **保留 UI 不动**，只把 `api/client.ts` 的 `fixtureClient` 换成 `httpClient`（该文件设计时已预留此切换） | UI 回归（低） |
| **Backend API** | **不存在** | — | **新增最薄 FastAPI**（仅 127.0.0.1 + per-session token），复用 `repository`/`calculator` | 认证/并发（中） |
| **Ledger** | `portfolio/calculator.py`、`performance.py` | 平均成本法、盈亏、TWR | **不重写**，只读暴露 | 真实账本损坏（高，须只读） |
| **Data provider** | `data/providers/akshare_provider.py`、`offline_provider.py` | 行情抓取 | 保留来源规则，**先隔离 demo** | 数据过期（高） |
| **Storage** | `storage/db.py`、`repository.py` | SQLite 访问 | 迁移到 App Data 目录 + 备份/回滚/完整性 | 丢数（高） |
| **Monitoring** | `monitoring/rules.py` | 风险规则 + 去重 | 复用 | 中 |
| **AI** | `ai/service.py` | 先触发后调用 | 复用，Keychain 存密钥 | 密钥泄露（高） |
| **Desktop shell** | **新增** | — | Tauri 2（窗口/生命周期/Sidecar/单实例） | Sidecar 生命周期（中） |

**边界铁律**（主指令 §三）：React / Tauri / Python 之间**绝不复制第二套会计逻辑**；**绝不由模型算账户价格比分**。

---

## 4. 数据库实况（只读查询）

```
路径            data/investment_os.db（WAL 模式）
schema_version  1
integrity_check ok
```

| 表 | 行数 | 表 | 行数 |
|---|---|---|---|
| accounts | 1 | research_theses | 0 |
| transactions | 0 | disclosures | 0 |
| position_snapshots | 3 | alerts | 1 |
| quotes_daily | 20 | ai_runs | 0 |
| watchlist | 8 | job_runs | 3 |
| nav_history | 0 | | |

**`quotes_daily` 来源分布（🔴 关键）**：

| source | 条数 | data_date 范围 |
|---|---|---|
| `offline_demo_fixture` | **8** | 2026-10-09 |
| `AKShare/Tencent A-share` | 8 | 2026-10-08 ~ 10-09 |
| `AKShare/Eastmoney` | 2 | 2026-10-09 |
| `AKShare/Tencent ETF` | 2 | 2026-10-09 |

---

## 5. 风险清单（按严重度）

### 🔴 R-1（P0 阻断）：演示报价与真实报价同表共存，可污染正式估值

`offline_demo_fixture` 与 AKShare 真实报价**在同一张 `quotes_daily` 表、同一 `(symbol, data_date, source)` 键空间**里，且 `600519` 等标的 **data_date 完全相同（2026-10-09）**。`latest_quotes()` 无 `is_demo`/`validation_status` 过滤，`calculator.py` 按 `fetched_at` 最大值挑一条——**取到演示价还是真实价取决于两次抓取的时间先后**。

- 证据：`storage/db.py:73-86`（唯一键无 `is_demo`）、`repository.py:245-251`（无过滤）、`calculator.py:70-75`（按 fetched_at 挑）。
- 影响：直接导致验收项 **D-13 必然 FAIL**（"演示报价不进入正式组合估值"）。
- 处理：**必须在接真库前修复**（加 `is_demo` 列 + 过滤 + 全链路透传）。详见 v3 基线 §3 BLOCKER-1 的迁移方案。

### 🟠 R-2：无 HTTP 接口层

没有 FastAPI，前端与业务计算**完全未解耦**。这是"不能只包壳"的根因，也是 Gate 1 的主要工作量。

### 🟠 R-3：桌面启动器指向不存在的路径

`launcher/InvestmentOSLauncher` 假定项目在 `$HOME/Library/Application Support/Investment OS`，**该目录不存在**（实查）。真实项目在 `~/Desktop/Investment OS`。桌面 `启动 Investment OS.app` 当前会弹"找不到本地运行环境"。

### 🟠 R-4：数据库位于仓库工作目录内

DB 在 `data/investment_os.db`（`.gitignore` 已排除，安全），但**不在 macOS 用户级 App Data 目录**。桌面版必须迁移到稳定 App Data 目录（`07` 文档要求）。

### 🟡 R-5：`rows_written` 语义错误

`job_runs` 三条 `rows_written` 全为 `8`，实为"处理了几个标的"而非"更新了几行"（`data/service.py:43` 无条件自增）。UI 会把 8 误读为"更新了 8 行"。

### 🟡 R-6：日志膨胀

`data/investment-os.log` 已达 **15 MB** 且持续增长，无轮转。

### 🟡 R-7：密钥用 `.env` 明文

`investment_os/config.py` 经 `python-dotenv` 读 `.env`（`AI_API_KEY` 等）。未入 git（✅），但**未使用 Keychain**，`07` 文档要求首选 Keychain。

### 🟡 R-8：无交易日历 / 后台调度

过期判断用自然日 4 天（`calculator.py:31-34`）；无 `launchd`、无调度器。属 P1 范围。

---

## 6. 安全实查

| 检查项 | 结果 |
|---|---|
| `.env` 是否入库 | ✅ `.gitignore` 排除，仅 `.env.example` 在库 |
| 数据库是否入库 | ✅ `data/*.db`、`data/*.db-*` 已排除 |
| 真实持仓截图是否入库 | ✅ `design-brief/` 已排除；**本轮新增 `design-brief-desktop/` 排除** |
| `.workbuddy/`（工具记忆）是否入库 | ✅ 本轮新增排除 |
| 首次基线 commit 敏感项 | ✅ 已核验 103 个文件，无 `.env`/`.db`/截图 |
| git 历史泄露 | ✅ 提交前 0 commit；基线为首个提交 |
| 关键凭据是否落入 UI/日志 | ✅ 未见 API key 落库；`ai_runs` 仅存 token/成本 |
| 本地服务监听范围 | ⚠️ Streamlit 未显式绑定；桌面版须显式 `127.0.0.1` + token |

---

## 7. 本轮安全动作（已完成，非破坏性）

1. ✅ v4 交付包落位到 `design-brief-desktop/`（主指令要求名称）。
2. ✅ `.gitignore` 新增排除 `design-brief-desktop/`、`.workbuddy/`。
3. ✅ **数据库在线备份**（`sqlite3 .backup`，非裸拷）：
   `~/Desktop/InvestmentOS_backups/20261010-101316/investment_os.db` → `integrity_check = ok`
4. ✅ **项目代码快照**：同目录 `project-snapshot.tar.gz`（16 MB，排除 .venv/node_modules/.git）
5. ✅ **git 可回滚基线**：commit `dad4ef7`（branch `master`）
6. ✅ 复核验收：以上产物均已 `ls` 磁盘确认存在。

> 备份副本存放在**项目目录之外**（`~/Desktop/InvestmentOS_backups/`），符合 `07` 文档"把产物复制到项目外目录一份"。

---

## 8. 迁移策略（Gate 2 用，本轮不执行）

对照 `07_数据迁移备份与密钥安全.md` 与 v3 基线 §4：

1. 选定稳定 bundle id（候选 `com.investmentos.desktop`，需确认不与现有 app 冲突）。
2. App Data 目录：`~/Library/Application Support/<bundle-id>/`，内含 `data/`、`logs/`、`backups/` 分离。
3. **先修 R-1**：`quotes_daily` 加 `is_demo INTEGER NOT NULL DEFAULT 0`，`UPDATE ... SET is_demo=1 WHERE source LIKE '%demo%'`；`latest_quotes(verified_only=True)` 过滤；`schema_version` 1 → 2。SQLite 加列为 O(1) 元数据操作。
4. 迁移前强制备份 → 在**独立目录**迁移副本 → 校验行数/金额/交易 ID → 通过才原子提升。
5. 失败即回滚，旧库不动；已迁移标记须可校验目标库（非布尔 flag）。
6. DB 路径由 `data/`（仓库内）改为 App Data；`config.py` 默认值同步调整，保留 `INVESTMENT_OS_DB` 覆盖能力。

---

## 9. Gate 0 结论与 Gate 1 计划

### Gate 0 结论：**PASS**（审计完成，无可阻断审计本身的缺失）

### Gate 1 计划（最小桌面闭环，**不改真实账本**）

| 步 | 工作 | 依赖 |
|---|---|---|
| 1 | 切独立分支 `desktop/gate1`（当前 `master` 基线 `dad4ef7` 可回滚） | git |
| 2 | **装 Rust + PyInstaller**（构建机依赖） | 需下载 ~1–2 GB |
| 3 | 新增**最薄只读接口**（FastAPI，仅 127.0.0.1 + per-session token），复用 `repository`/`calculator`，接**隔离测试库** | Python |
| 4 | `client.ts` 切 `httpClient`（接口已预留），前端零改页面 | 前端 |
| 5 | 建 Tauri 2 shell：窗口/图标/生命周期/单实例，加载 React 生产构建 | Rust |
| 6 | PyInstaller 打 arm64 Sidecar（target `aarch64-apple-darwin`），`--health` 自检 | Python |
| 7 | 构建 arm64 `.app`，Finder 双击启动，3 次退出/重开无孤儿进程 | 全部 |
| 8 | 出 Gate 1 报告（`10` 模板）+ 运行截图，**停等用户确认** | — |

> **Gate 1 硬边界**：使用**隔离测试库**，绝不碰 `data/investment_os.db`；`healthy` 只代表本地 Python 已响应，**不代表行情/券商/AI 已连通**。

---

## 附：本轮明确**未做**的事

- ❌ 未修改任何 Python 业务代码（账本/计算/Provider/UI 全部原样）
- ❌ 未写入任何真实数据库记录（全程 `mode=ro`）
- ❌ 未安装 Rust / PyInstaller（属 Gate 1，需先确认磁盘与耗时）
- ❌ 未新建 Tauri 工程、未打包 `.app`
- ❌ 未改动 `launcher/`、`app.py`、前端 UI
