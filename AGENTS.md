# AGENTS.md — AI 开发约束

> **2026-12-03｜退役优先规则（D-013）**：本仓库不再是活动开发项目。开工先读 [知势求胜研究入口](https://github.com/xuejh9-png/my-ai-context/tree/main/projects/investment-os)，禁止依据旧任务、Issue 或旧规则继续施工。以下工程与安全规则作为历史及数据保护约束保留；任何恢复开发、修改代码、账本、备份、本地目录或安装操作仍需独立授权。


本文件是**任何 AI（WorkBuddy / DeepSeek / Codex 等）在本仓库动手前必须先读的约束**。
与 `README.md`（是什么、怎么跑）和 `CURRENT_TASK.md`（这次做什么）配套：
**本文件管「不许怎么做」，`CURRENT_TASK.md` 管「这次做什么、做到什么算完」。**

违反本文件任一条 → 停止修改并先报告，不要「先做了再说」。

---

## 0. 开工顺序

1. 读 `CURRENT_TASK.md` 当前任务块，确认**验收标准是否已经由负责人确认**。没确认就不进入实现。
2. 读本文件；读 `README.md` 的架构与模块表。
3. 声明**影响范围**（见 §2 模板），再动手。
4. 实现、自测、跑质量门（§5）、按 §8 汇报。

---

## 1. 复用优先，禁止擅自重构

- **优先复用现有架构与模块**：账本口径、去重、幂等、备份/恢复、只读接口、去重指纹等已实现且质量高，
  必须复用，**不得重写**。
- **不得擅自大规模重构**：重命名目录、换框架、改数据库 schema、拆分包边界、替换状态管理、
  更换构建工具，都属于「大规模重构」，一律先出方案并由负责人批准。
- **不得修改无关业务模块**：任务只涉及 A 文件时，不要顺手改 B。发现 B 有问题 → 记入
  `CURRENT_TASK.md` 的「遗留问题」，不要在同一个改动里夹带。
- 保留两代界面并行现状：`app.py`（Streamlit）与 `frontend/`（v3）互不覆盖。
- 不做「为了 AI 而增加复杂度」：不引入 Agent 框架、抽象层、消息队列、微服务、容器编排。

## 2. 修改前必须声明影响范围

动手前，在 `CURRENT_TASK.md` 的「修改范围」里写清并确认：

```
影响范围声明
- 目标文件：（逐个列出）
- 不改的文件：（明确排除，例如 investment_os/portfolio/ 与 schema）
- 数据影响：是否读写 SQLite？读哪个库（源库 / 隔离库 / 开发库）？
- 对外影响：是否改变接口契约 / 构建产物 / 用户可见文案？
- 回归面：哪些已有测试或行为可能受影响？
- 回滚方式：如何一键回到改动前（commit / 备份路径）？
```

## 3. 提高审查级别的场景（数据库 / 权限 / 敏感数据）

以下改动**一律视为高风险**，必须：先备份 → 单独 commit → 出验收证据 → 由负责人确认：

- 任何 `investment_os/storage/` 与 schema 变更、任何数据迁移、任何 `restore` 操作。
- 触碰**真实账本**：`~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`
  （唯一正式账本）以及开发隔离库 `.../com.investmentos.desktop-dev/data/investment_os.db`。
  **未备份不得写入**；不得直接对真实库跑 ad-hoc SQL 修数据。
  注意：项目目录里**不应**再出现任何 `.db`；若出现，说明有代码回退到了 cwd 相对路径，先查再改。
- 权限与安全边界：本地服务绑定地址（必须 `127.0.0.1`）、会话口令、CORS 白名单、
  Tauri capability、前端是否能拿到系统命令。
- **桥接的写路径**：桌面桥接默认只读，**唯一允许的写入**是
  `investment_os/data/daily_close.py`（交易日收盘后写当日真实收盘价）。
  任何新增写路径（改账本、改估值、写 schema）都必须单独批准，不得顺手加在桥接里。
- 敏感数据：真实证券代码、持仓、金额、截图、`design-brief*/`（含真实持仓截图，已 gitignore）。

## 4. 密钥与敏感信息

- **不得把密钥写入代码**：API key / token / 口令 / Cookie 只能来自 `.env` 或运行时注入。
- **不得提交到 Git**：`.env`、数据库、备份、导出、日志、`design-brief*/`、冻结 Sidecar、
  含真实代码/金额的截图 —— 均已由 `.gitignore` 排除，**不要用 `git add -f` 绕过**。
- 密钥不得出现在：前端 bundle、命令行参数、URL、日志、报错信息、截图、汇报正文。
- 新增文件前自查：是否含真实证券代码 / 金额 / 本机绝对路径 / 凭据。

## 5. 质量门（改完必须跑，且如实报告结果）

按改动类型选择；**不得跳过，不得伪造结果**。

| 改动类型 | 必须执行 |
|---|---|
| 任何 Python 改动 | `./.venv/bin/python -m pytest -q` + `./.venv/bin/python -m compileall -q investment_os tests` |
| 账本 / 组合 / 绩效逻辑 | 上述 + 新增/更新对应单元测试；说明数值口径未变 |
| 存储 / schema | 上述 + 备份与恢复测试 + 手工验证 `PRAGMA integrity_check` |
| 前端 `frontend/src` | `cd frontend && npm run typecheck && npm run test && npm run build`，产物必须仍是**单文件 + evidence/** |
| 桌面 / 桥接 / 启动器 | `desktop/scripts/verify-app.sh` 或 `frontend/scripts/verify-desktop-live.mjs`；改了启动器要同步进桌面 `.app` 并重新临时签名 |
| 文案 / 界面 | 实跑截图或实机打开确认；确认没有把技术报错暴露到投资使用页 |

**基线（2026-10-19 实跑）**：Python `62 passed, 2 skipped`；桌面环境 `25 passed`；前端 `22 passed`。
若你的改动让数量下降 → 视为回归，不许汇报为通过。

```bash
./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp   # Python（沙箱下必须带 --basetemp）
cd frontend && npm run test                                # 前端（Node 内置 runner，零新增依赖）
```

> **环境提示（非项目缺陷）**：在被沙箱托管的 Python 里，pytest 默认把临时目录建到系统
> `/private/var/folders/...`，会被沙箱拒绝并报一批 `PermissionError` setup error（表现为
> 「通过数骤降到个位数」）。这不是代码回归。遇到时改用工作区内临时目录重跑：
> `./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp`，跑完删掉 `./.pytest-tmp`。
> 汇报时必须说明这是沙箱限制，不得把它当成测试失败或测试通过。

- **不得伪造测试结果**：不许写「应该会通过」「理论上是绿的」。没跑就说没跑，跑了失败就贴失败输出。
- 不许为了让测试通过而**降低验收标准**、删断言、放宽阈值、改测试数据迁就实现。
  标准要改，先在 `CURRENT_TASK.md` 里改并说明理由，再改代码。
- 修复新问题按固定顺序：现象 → 定位模块 → 最小复现 → 根因证据 → 修复 → 自动化测试 → 回归记录。
  **不靠反复盲试**。

## 6. 重要修改必须可回滚

- 每个阶段一个**可回滚的 commit**；改前先确认 `git status` 干净或已知。
- 触碰数据前先备份：CLI `backup`，或 `shasum -a 256` 记录源库哈希，改后比对。
- 汇报里必须写明回滚命令与备份位置。
- 不得使用破坏性 Git 操作（`push --force`、`reset --hard`、`rebase`）改历史。

## 7. 项目专属红线（比通用规范优先级更高）

1. **口径不许改**：平均成本法、现金/成本/已实现/未实现盈亏、TWR、最大回撤的算法与
   「资金流发生于期末估值前」的约定，属计会计准则，未经负责人书面同意不得改动。
2. **未知就是未知**：未覆盖的数据只能显示「未知 / 未连接 / 失败」，**不能填 0、不能推测、不能造历史净值**。
3. **演示数据不得进正式估值**：`is_demo: true` 或 `source` 含 `demo`/`fixture`/`offline` 的记录，
   必须被阻断在正式估值与正式界面之外。不得用演示持仓/演示行情填充正式资产。
   **盘中参考价同样不得写入 `quotes_daily`、`market_value`、TWR 或任何正式估值**；
   它只能出现在「行情」页，并明确标注“不进入正式估值”。
4. **不得硬编码模型厂商 / 模型名 / 价格**；不得让大模型算会计数值。
5. **不得绕过反爬 / 猜密码 / 抓 Cookie**；不得假定 Mac 支持 Windows-only 券商 SDK；
   不得自动登录券商、自动提交买卖订单。
6. **界面禁止**：`st.radio` 圆形单选导航、顶部五标签代替侧边栏、胶囊按钮导航、裸数据库字段表、
   满屏大标题、大饼图撑满、渐变与玻璃拟态。
   **唯一有效导航形态**：常驻 Linear 风格左侧栏（图标 + 文字列表，可折叠为窄图标栏）。
   （「取消侧边栏改顶部导航」的旧建议已正式作废。）
7. **不得生成无效伪网址**：演示/占位链接一律指向随构建发布的本地录制素材
   （`frontend/public/evidence/*.html` → `dist/evidence/`），不许用 `.invalid` 之类不可解析域名。
   没有原文时**不渲染链接**。
8. **不得复制平行副本**：一个版本只有一个产物目录（`frontend/dist`）与一个根目录入口文件。
   `dist/` 现在含 `index.html` + `evidence/` 两项，内联脚本只清理 `assets/`，不要顺手清掉 `evidence/`。
9. **不得说「页面能打开 / 测试绿了」就等于有真实账户同步或无人值守监控。**
10. **不得用 `npm run dev` / `pip install` 的运行方式称为「已交付成品」**。用户能双击打开的那一份才叫交付。
11. **正式账本只有一个位置**：`$APP_DATA_DIR/data/investment_os.db`
    （默认 `~/Library/Application Support/com.investmentos.desktop/`；见 `config.py: APP_DATA_DIR`）。
    不得把用户数据写进项目目录、`.app/Contents/Resources` 或 `/tmp`（依据 `design-brief-desktop/07 §1`）。
    **不得用符号链接把另一个路径指向同一份库** —— SQLite 的 `-wal`/`-shm` 按传入的路径字符串命名，
    两个不同路径打开同一个库会产生两个 WAL 文件，可能损坏数据。
    `.../com.investmentos.desktop-dev/` 是**开发端到端测试用的隔离库**，刻意独立，不要合并、也不要让它指向正式库。
12. **不得删除或清理可回滚备份**：实际目录是 `~/Desktop/Investment OS 工作台/备份/`；
    旧 `~/Desktop/InvestmentOS_backups/` 是隐藏兼容链接，仍供安装与回滚脚本访问。
13. **只有一个真实软件**：`~/Desktop/Investment OS.app`（负责人 2026-10-19 明确要求
    “直接把软件放桌面”，不要带箭头的快捷方式）。
    **桌面仅一个可见项目文件夹**：`~/Desktop/Investment OS 工作台/`，内含 `源码/`（唯一源码仓库）、
    `备份/`、`交接记录/`、`整理记录/`。备份与交接材料位于源码仓库之外，不提交 Git。
    旧 `~/Desktop/Investment OS 源码` 与 `~/Desktop/Investment OS` 均为指向源码的
    **隐藏兼容符号链接**（保留给既有脚本与开发环境，不要在 Finder 里显示/删除）。
    此布局依据负责人 2026-10-26「一个项目放一个文件夹」的指令更新；不得再散建桌面项目目录。
    `/Applications/Investment OS.app` 是指向桌面应用的符号链接，供 Launchpad/Spotlight。
    **不得**：复制第二份 `.app`；再建 `Investment OS — 启动` 快捷方式；
    把录入通道做成图标或 `.app`；新建根目录入口页。
14. **不得删除 `frontend/`**：它不是"又一个网页版"，而是 `~/Desktop/Investment OS.app`
    界面的源码（`tauri.conf.json` 的 `frontendDist` 指向 `frontend/dist`）。删了就无法重建软件界面。
15. **不得把免费源说成交易所实时行情**：腾讯 / 新浪 / 东财是公开网页接口，属**准实时**；
    必须显示行情时间、抓取时间与提供方，过期要标警告；不得宣称逐笔、交易所推送或无人值守监控。
    不得擅自开通或购买付费行情 API。

## 8. 汇报要求

- **技术汇报用白话**：先讲「这是什么、对我们有什么影响」，术语只放括号里补充；新名词当场一句话解释。
- **汇报完成前必须验证磁盘上的真实内容**（路径、文件存在性、哈希、实际行数），不得凭记忆。
- **交付要真的打开**：生成 HTML 后额外跑一次 `open "<绝对路径>"`，并在回复里说「已经打开了」。
- **长清单折叠**：会话名、明细表等放进默认收起的折叠区，主视图只留结论与图表。
- 汇报必须包含：做了什么 / 明确没动什么 / 如何验证 / 证据位置 / 回滚方式 / 遗留问题。
- **必须记录未解决问题**：任何未修的缺陷、绕过的限制、不确定的判断，都写进
  `CURRENT_TASK.md` 的「遗留问题」，**不许静默略过**。

## 9. 必须由负责人批准的操作

- 任何触碰**真实账本**的写入、迁移、恢复。
- schema 变更、依赖新增、构建链/架构变更。
- 开机自启、后台常驻、定时任务、无限重试网络任务。
- 删除或移动既有文件/目录；清理任何「看起来是临时文件」的东西。
- `git push` / 建新分支 / 改 remote。
- 对外分发（签名、公证、发给别人的 Mac）。

## 10. 必须升级给 Codex 独立审查的情形

- 账本口径、schema、迁移、备份/恢复的任何改动。
- `investment_os/api/`（只读契约与安全边界）的任何改动。
- 涉及密钥、权限、CORS、Tauri capability 的改动。
- 声称修复了 P0 / 数据可信度问题，或声称某项风险已消除。
- 单次改动超过约 300 行，或同时跨 3 个以上模块。
- 与验收标准存在解释分歧，或某条验收标准本次要下调。

审查时提供给 Codex：`CURRENT_TASK.md` 任务块 + `git diff` + 实跑证据 + 明确的待质疑问题。

> **待审项**：当前有一份已备好的独立审查请求 ——
> [`docs/DESKTOP_03_CODEX_REVIEW.md`](docs/DESKTOP_03_CODEX_REVIEW.md)
> （含 Q1–Q7 与"直接复制给 Codex 的提示词"，配套 diff 在 `artifacts/codex-review/`）。
> 在你动手改 `config.py`、`storage/`、`api/` 或 `launcher/` 之前，先确认它的结论。

---

## 附：常用命令

```bash
# 测试与语法
./.venv/bin/python -m pytest -q
./.venv/bin/python -m compileall -q investment_os tests

# 前端
cd frontend && npm run typecheck && npm run build && npm run capture

# 桌面
bash desktop/scripts/build-app.sh
bash desktop/scripts/verify-app.sh

# 数据
./.venv/bin/python -m investment_os.cli backup
./.venv/bin/python -m investment_os.cli export
shasum -a 256 data/investment_os.db
```
