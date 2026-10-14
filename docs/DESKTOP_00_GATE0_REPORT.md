# DESKTOP_00_GATE0_REPORT.md — Gate 0 汇报（按 `design-brief-desktop/10_Codex_进度汇报模板.md`）

## 本阶段：Gate 0（仓库审计与备份方案）

### 做了什么
- **本次实际改变**：
  - 新增 `design-brief-desktop/`（v4 交付包落位，29 个文件）。
  - 新增 `docs/DESKTOP_00_CURRENT_AUDIT.md`（Gate 0 只读审计）。
  - 新增本汇报文件。
  - 修改 `.gitignore`：排除 `design-brief-desktop/`、`.workbuddy/`。
  - 新增 git 基线 commit `dad4ef7`（此前仓库 0 commit）。
  - 项目外备份：`~/Desktop/InvestmentOS_backups/20261010-101316/`。
- **本次明确没有改动**：
  - 未改任何 Python 业务代码（账本 / 计算 / Provider / Streamlit UI 全部原样）。
  - 未写任何真实数据库记录（全程 `mode=ro` 只读）。
  - 未安装 Rust / PyInstaller；未建 Tauri 工程；未打包 `.app`。
- **相关 commit / 文件**：`dad4ef7`；`docs/DESKTOP_00_CURRENT_AUDIT.md`。

### 我如何验收
- **最新桌面应用产物路径**：**暂无**（Gate 0 不产出 `.app`）。
- **目标 Mac 版本、芯片、app 版本**：macOS 26.5.1 / arm64 / app 版本未定。
- **Finder 启动步骤**：**BLOCKED（尚无 .app）**。
- **必看的证据**：`docs/DESKTOP_00_CURRENT_AUDIT.md`（§0 结论 / §2 栈核对 / §4 数据实况 / §5 风险）。

### 验证证据
- 测试总数：本阶段为只读审计，未跑测试套件。
- 关键测试 ID：**D-01 ~ D-18 全部 BLOCKED**（尚无 `.app`）。
- 是否实际运行 `.app`：**否**。
- 是否实际安装 `.dmg`：**否**。
- 数据：**未触碰**；数据库 `integrity_check = ok`；只读统计已记录。

### 风险
- **对真实账本的影响**：无。已在线备份至项目外目录，且全程只读。
- **已知不工作的功能**：
  - 🔴 前端不连真实后端（`client.ts` 是 fixture-only）。
  - 🟠 无 HTTP 接口层；启动器指向不存在的路径；DB 不在 App Data 目录。
  - ❌ Rust / PyInstaller 未安装（Gate 1 阻断）。
- **回滚方式**：`git reset --hard dad4ef7`；DB 从 `~/Desktop/InvestmentOS_backups/20261010-101316/investment_os.db` 还原。

### 需要我决定的事（最多三项）
1. **Gate 1 需安装 Rust 工具链（~1–2 GB 磁盘、数分钟下载）与 PyInstaller**，是否直接开始？
2. **后端接口形态确认**：仓库没有 FastAPI。Gate 1 拟**新增最薄只读 FastAPI**（仅 `127.0.0.1` + 会话 token），复用现有 `repository`/`calculator`——是否认可此最小侵入方案？
3. **R-1 数据破口的修复时机**：演示报价污染正式估值需在**接真库之前**修复（加 `is_demo` 列 + 过滤）。是否同意在 Gate 2 接真库时一并做（Gate 1 用隔离测试库，可先不修）？
