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

## T-2026-10-13-02 账本单一化 + 桌面软件就位 + 补护栏测试（Gate 2）

- **状态**：待验收（授权范围内已全部执行）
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

## 已完成任务

### T-2026-10-13-01 建立 AI 开发与质量验收机制（文档初始化）

- **状态**：已完成（2026-10-13）
- **执行**：阿布
- **交付**：`README.md`（完善）、`AGENTS.md`（新建）、`CURRENT_TASK.md`（新建）。
- 原任务块保留在下方，其中「遗留问题池」已合并进 T-2026-10-13-02 并更新状态。

### T-2026-10-13-01 建立 AI 开发与质量验收机制（文档初始化）

- **状态**：已完成（2026-10-13）
- **负责人**：你
- **执行**：阿布（WorkBuddy）
- **创建日期**：2026-10-13
- **优先级**：高（阻塞后续所有改动）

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
