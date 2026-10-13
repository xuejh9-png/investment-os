# DESKTOP_03_CODEX_REVIEW.md — 独立审查请求

- **提出日期**：2026-10-13
- **审查对象**：基线 `d4821b5` 起至审查时的 `HEAD`（本次为 6 个提交）
- **审查人**：Codex（独立方）
- **提出人**：阿布（WorkBuddy）；需求方与负责人：项目所有者
- **一句话**：请**带着怀疑**审这三件事——账本位置搬家、假价格护栏、桌面入口收敛。
  其中第 2 项和第 3 项直接关系钱和用户可用性。

> **范围以命令为准**：本文所有对提交范围的描述都以 `git diff d4821b5..HEAD` 为最终依据。
> `artifacts/codex-review/` 本身是审查包，不参与审查（patch 里已排除）。

---

## 0. 怎么把这份文件交给 Codex（负责人照做即可）

**前提**：让 Codex 打开**这个仓库**（工作目录 = `/Users/c0437/Desktop/Investment OS`）。
本文件与配套 patch 都已在 `0184d87` 提交里，Codex 用 `git` 就能读到，不需要额外打包。
仓库根目录的 `AGENTS.md` 是**项目开发红线**，Codex 会自动读取并受其约束。

**然后直接把下面这段话复制给它**：

```text
你在这个仓库里做一次独立代码审查。不要修改任何文件，只输出审查结论。

仓库：/Users/c0437/Desktop/Investment OS
审查范围：`git diff d4821b5..HEAD`（基线与范围以这条命令为准，不要写死某个 commit 号）

先读这三个文件：
1. docs/DESKTOP_03_CODEX_REVIEW.md — 审查请求，以及需要你回答的 Q1–Q7
2. AGENTS.md — 本项目的开发红线，你的结论必须与之一致
3. CURRENT_TASK.md — 任务记录与遗留问题池（L-1 ~ L-16）

然后自己执行 git diff d4821b5..HEAD 查看全部改动。
（artifacts/codex-review/changes.patch 是同一份 diff 的副本；若你无法执行 git，就直接读它。
  artifacts/codex-review/evidence.txt 是实测证据输出。）

要求：
- 逐条回答 Q1–Q7。每条给出：结论 / 依据（文件:行号）/ 风险等级 / 建议改法。
- Q1（账本文件缺失时会静默建一个空账本）与 Q2（演示价过滤的选择语义）必须给出明确判断，不要含糊其辞。
- 如果你发现请求书里没列到的问题，单独写一节「额外发现」。
- 明确指出你认为我判断错误、过度设计、或改动风险过高的地方，不要客套。
- 不要修改任何文件、不要提交。
```

**不需要**在提示词里重复项目背景：`.md` 里已经写全了。

> 如果你用的是**网页版 Codex（不能访问本机文件）**，那就把这四个文件作为附件给它：
> `docs/DESKTOP_03_CODEX_REVIEW.md`、`AGENTS.md`、`CURRENT_TASK.md`、
> `artifacts/codex-review/changes.patch`，并把上面提示词里的"自己执行 git diff"改成"读附件里的 patch"。

---

## 1. 配套文件

| 文件 | 内容 |
|---|---|
| `artifacts/codex-review/changes.patch` | 完整 diff：`git diff d4821b5..HEAD -- . ':(exclude)artifacts/codex-review'`（2122 行）。排除审查包自身，避免 diff 里嵌套旧版 patch |
| `artifacts/codex-review/file-list.txt` | 变更文件清单 + 全部提交（生成时刻的 HEAD 记录在文件头） |
| `artifacts/codex-review/evidence.txt` | 实测证据（测试、类型检查、服务自检、账本指纹） |

```bash
# 复现（在项目根目录）
git diff d4821b5..HEAD
./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp   # 期望 32 passed, 1 skipped
cd frontend && npm run test                                # 期望 14 passed
cd frontend && npm run typecheck                           # 期望 0 错误
```

---

## 2. 改了什么（按风险排序）

### 2.1 正式账本搬家（风险最高）

原先三份同名 SQLite 同时存在（项目目录一份、应用数据目录一份、开发隔离库一份）。
现在**只有一份**正式账本：`~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`。

做法：`investment_os/config.py` 新增 `APP_DATA_DIR`，`database_path` / `backups_dir` / `exports_dir`
全部由它派生；`cli.py` 与 `ui/app.py` 的写盘地址跟着改。项目内的账本被**移动**（非删除）到
外部备份目录。依据是 `design-brief-desktop/07 §1`：正式 SQLite 必须在 Application Support，
不得放在工作目录。

**实测**：迁移前后内容指纹一致（`6b8f0002f70f1d2b009c14682131ed8f`），总资产仍为 `40,561.10`。
取证与回滚命令见 `docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md`。

### 2.2 假价格护栏（关系钱）

`quotes_daily` 表**没有** `is_demo` 字段，唯一信号是 Provider 写进 `source` 的字符串。
正式账本里此刻就有 **8 条 `offline_demo_fixture` 报价，与真实 AKShare 报价落在同一个交易日**
（600519 演示 1550 vs 真实 1263；002594 演示 110 vs 真实 84.95；300750 演示 260 vs 真实 297.75）。

本次把过滤规则从 `api/desktop.py` 抽到 `investment_os/storage/quote_quality.py`（纯 stdlib，
可脱离 FastAPI 单测），并新增 `tests/test_demo_quote_guard.py`（15 条，含"承重证明"：
不做过滤时演示价确实会改写市值）。

### 2.3 桌面入口收敛

原先用户可见两个同名入口，其中"真软件"从未安装、桌面上那个只是打开旧网页的 4 KB 脚本，
导致负责人判定"版本乱了"。现在：可见入口只有 `/Applications/Investment OS.app`；
旧网页版保留为**不做图标**的隐藏录入通道（`launcher/打开录入台.command`）。

---

## 3. 已自查并确认无问题的部分

- 未改数据库 schema、未改会计口径（平均成本法 / TWR / 回撤约定）、未改既有测试断言。
- 未新增任何运行时依赖；前端测试用 Node 内置 runner + 原生类型剥离。
- 未改 Git 历史，未推送（本仓库无远程）。
- 迁移全程源库只读打开 + SQLite 官方 backup API，快照逐一校验 `integrity_check` 与行数。

---

## 4. 请重点质疑的问题（**这是本文件的核心**）

### Q1. 账本默认路径改动是否引入"静默生成空账本"的失败模式？🔴

`config.py` 的默认值从项目内路径改为 `~/Library/Application Support/...`。
`Repository.__init__` 会 `initialize()` → `CREATE TABLE IF NOT EXISTS`。
**因此若目标文件不存在，程序不会报错，而是静默创建一个空账本**，用户会看到"资产全没了"。

当前缓解：只加在录入通道启动器里（检查账本存在 → 不存在就弹错并拒绝启动）。
**请判断**：这个缓解够不够？写库路径（CLI、桌面服务的 `Repository(db_path)`）是否也需要同样的守卫？
空账本与"账本被误删"在用户视角几乎无法区分——是否应该在 `initialize()` 层加一条
"库已存在但业务表为空 → 拒绝并告警"的规则？

### Q2. 演示价过滤的**选择语义**是否会在真实场景下退化？🔴

`newest_verified_quotes()` 只在该 symbol **已是最大 `data_date`** 的行里挑非演示行。
考虑这个场景：

- 2026-10-09 收盘后抓到真实价（`AKShare/Tencent`，data_date = 10-09）；
- 之后断网，离线回退写入演示价（`offline_demo_fixture`，**data_date 晚于 10-09**）。

于是 `MAX(data_date)` 落在只有演示行的那一天 → 全部被过滤 → 该 symbol **无报价** →
持仓退回**截图基线市值**（`basis = historical_snapshot`），而 10-09 的**真实**收盘价明明还在库里。

方向上是保守的（绝不拿假价当真价），但代价是**丢掉了可用且真实的信息**。
**当前严格性说明**：`data/fixtures/offline_quotes.csv` 里所有行的 `data_date` 都是 `2026-10-09`，
与真实报价同日，因此**此刻不会触发**该退化——它是一个**潜在**缺陷，触发条件是离线样例的日期
晚于真实抓取日期。

**请判断**：这是可接受的保守，还是应该改成"在**非演示**行里取最新 date"（即优先用最近的**真实**价，
同时如实标注该日期已过期）？我倾向后者更符合"不丢信息 + 不造假"，但它会改变 `stale` 与
`valuation_date` 的语义，所以我没有擅自改，只在报告里指出。

### Q3. 字符串匹配的护栏是否足够？是否必须上 schema？🟠

判据是 `source` 字符串包含 `demo` / `fixture` / `offline`（大小写不敏感，见 `quote_quality.py`）。
**请列举绕过路径**：例如新 Provider 命名为 `cache`、`fallback`、`local`、`sample`、`test`
就不会被拦。同时请评估：加一个 `quotes_daily.is_demo`（或 `source_type`）字段的成本与迁移风险
（表已有 20 行、11 张表、无 migration 框架），是否值得？

### Q4. 「只读服务」其实会写库，有没有隐患？🟠

桌面软件的只读桥用 `Repository(db_path)`，而 `Repository.__init__` 会执行
`CREATE TABLE IF NOT EXISTS` 与 `INSERT OR REPLACE INTO schema_meta`。
也就是**每次启动都会对正式账本发起写事务**，"只读"只是接口层面。

现在录入通道（可写）与桌面服务（名义只读）会**同时打开同一个库**，因此共用同一个 `-wal`。
**请判断**：在 WAL 模式下，一个长驻写入方 + 一个启动即写一次的读取方，是否存在锁竞争或
`database is locked` 的现实风险？是否应该显式设置 `busy_timeout`、或让桥以 `mode=ro` 打开？

### Q5. 前端测试不在类型检查范围内，是否会漂移？🟡

`frontend/tests/format.test.ts` 刻意放在 `tsconfig.json` 的 `include`（只有 `src`）之外，
以避免因缺少 `@types/node` 而让生产类型门失败。
**副作用**：测试文件自身的类型错误不会被 `tsc --noEmit` 发现，只能靠运行时报错。
**请判断**：这是合算的取舍，还是应该单独加一个 `tsconfig.tests.json` + `@types/node` 检查测试？

### Q6. 启动器的"功能性自检"是否过度？🟡

`launcher/InvestmentOSLauncher` 目前会实际调用 `python -c 'import sys; print(...)'` 来验证解释器可用
（而不只是 `-x` 判断文件存在），理由：macOS 对「桌面」目录的隐私保护会让解释器能被执行、
却读不到 `.venv/pyvenv.cfg`，从而抛出裸的 `Fatal Python error`。
**请判断**：这个自检会不会有副作用（冷启动变慢、异常时误报）？是否有更标准的做法？

### Q7. 提交粒度与信息是否合理？🟡

3 个提交按 `docs` / `feat(ledger)` / `test` 切分，后续又追加了入口收敛与审查包提交（共 6 个）。
文档提交里同时包含了"迁移后的事实"（即它描述的是最终状态，而不是那一步的中间状态）。
**请判断**：这样切分是否反而妨害了回滚粒度？（若要回滚账本迁移，文档不会跟着回滚。）

---

## 5. 明确不在本次审查范围

- UI 视觉与交互（未改动 `frontend/src` 任何组件）
- 会计算法本身（未改动 `portfolio/`、`monitoring/`）
- Gate 3 能力（开机自启、后台常驻、定时任务、把录入并入软件本体）——均未实施
- `docs/V3_00_BASELINE.md` 等历史审计文档中的结论（本次未复核）

---

## 6. 已知未解决项（不要求本次审查，但请知悉）

| # | 项 | 说明 |
|---|---|---|
| L-1 | 演示价根源 | 见 Q3 |
| L-3 | `job_runs.rows_written` 口径是"处理标的数" | 未改 |
| L-9 | 只读服务在存储层会写一次 | 见 Q4 |
| L-11 | 安装到 `/Applications` 仍是手工 `ditto` | 无安装脚本 |
| L-12 | 无开机自启 / 定时刷新 | Gate 3 |
| L-14 | 项目根 `Y标志图标.png`（1.1 MB）无代码引用 | 未跟踪、未删 |
| L-15 | `artifacts/design-review/*.png` 30 张仍在库 | 是否保留待定 |
| L-16 | 真软件仍只读，记账只能走隐藏通道 | 建议下一轮处理 |

完整清单见 `CURRENT_TASK.md` 的「遗留问题」。
