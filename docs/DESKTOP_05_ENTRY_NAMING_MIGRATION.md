# DESKTOP_05 — 桌面入口命名冲突与安全迁移方案

- **日期**：2026-10-19
- **状态**：**方案待负责人批准；本轮未移动 / 重命名任何源码目录**
- **关联**：GitHub Issue #4 §D

## 1. 现状核对（本机实测）

```text
/Users/c0437/Desktop/Investment OS              ← 源码仓库（Git 根），目录名与目标入口名完全相同
/Users/c0437/Desktop/Investment OS — 启动       ← 当前桌面入口（符号链接 → /Applications/Investment OS.app）
/Applications/Investment OS.app                 ← 唯一正式安装（bundle id com.investmentos.desktop）
```

同一个目录下不能同时存在两个名为 `Investment OS` 的条目，所以**只要源码文件夹还叫这个名字，
桌面入口就不可能正式命名为 `Investment OS`**。这不是图标或脚本能绕过的问题。

## 2. 目标

- 用户可见名称：`Investment OS`
- 双击打开的是 `/Applications/Investment OS.app`，不是第二份 `.app`
- Dock / Finder / 应用内名称与图标一致
- 不破坏源码、虚拟环境、Git、启动器、账本与现有备份

## 3. 方案对比

| 方案 | 做法 | 优点 | 风险 / 代价 |
|---|---|---|---|
| **A（推荐）** | 源码文件夹**原地重命名**为 `Investment OS 源码`；桌面新建 `Investment OS` 入口指向 `/Applications/Investment OS.app` | 仍在桌面、路径只改一段；可回滚；不复制大文件 | 所有绝对路径需更新；`.venv` 的 pip/pytest 入口 shebang 会指向旧路径；当前 WorkBuddy 会话工作目录会失效 |
| B | 源码移到 `~/Projects/Investment OS`；桌面放 `Investment OS` 入口 | 桌面最干净；长期更合理 | 路径变化更大；启动器、文档、会话全部要改；用户不常去 `~/Projects` |
| C | 保留源码文件夹，只在 Dock 放 `Investment OS` | 零路径改动 | **不满足**“桌面入口正式命名为 Investment OS”；只是 Dock 名称对 |

**推荐 A**：一次性、可逆、对用户习惯影响最小。**未获批准前不执行。**

## 4. 方案 A 的影响清单（已核对）

| 位置 | 影响 | 处理 |
|---|---|---|
| `launcher/InvestmentOSLauncher:20` | `PROJECT_DIR` 默认写死 `$HOME/Desktop/Investment OS` | 改为新路径；保留 `INVESTMENT_OS_PROJECT_DIR` 覆盖 |
| `.venv/bin/*`、`.venv-desktop/bin/*` | pip / pytest 等脚本 shebang 含旧绝对路径 | 重建两个 venv（约 1–2 分钟），或批量改 shebang |
| `frontend/node_modules/.bin/*` | 相对链接，通常不受影响 | 重建后跑 `npm run typecheck/test` 验证 |
| `desktop/scripts/*.sh` | 用 `ROOT="$(cd ...)"` 相对定位 | 不需要改 |
| `README.md`、`CURRENT_TASK.md`、`docs/*` | 多处绝对路径示例 | 统一替换 |
| `my-ai-context/projects/investment-os/*` | 记录了旧路径 | 追加迁移记录，不改历史 |
| Git | `.git` 随目录移动，提交历史不变 | `git status` / `git log` 验证 |
| 正式账本 | 在 `~/Library/Application Support/...`，与源码路径无关 | 不受影响；迁移后 `iterdump()` 比对 |
| 已安装 App | `/Applications/Investment OS.app` 不含源码路径 | 不需要重装；可重建验证 |
| 桌面入口 | 删除 `Investment OS — 启动`，新建 `Investment OS` | 先建新入口并验证，再删旧入口 |

## 5. 执行步骤（批准后）

1. **冻结**：退出 App；记录 `git status`、`git rev-parse HEAD`、当前桌面条目、账本快照。
2. **备份**：`git bundle create ~/Desktop/InvestmentOS_backups/pre-rename-<timestamp>.bundle --all`；
   复制 `launcher/InvestmentOSLauncher` 与 `.env`（如有）到备份目录。
3. **重命名**：`mv "/Users/c0437/Desktop/Investment OS" "/Users/c0437/Desktop/Investment OS 源码"`。
4. **重建环境**：重建 `.venv` / `.venv-desktop`；跑 Python 与前端回归。
5. **更新路径**：启动器默认值、README / CURRENT_TASK / docs；确认没有残留旧绝对路径。
6. **新建入口**：优先用 Finder alias；若 Automation/TCC 阻断，用符号链接
   `~/Desktop/Investment OS` → `/Applications/Investment OS.app`。
7. **验收**：Finder 双击、Dock 启动、单实例、桥接、关闭释放、图标一致、账本内容不变。
8. **清理**：确认新入口可用后，才删除旧的 `Investment OS — 启动`。

## 6. 回滚

```bash
# 1) 删除新入口
rm "$HOME/Desktop/Investment OS"
# 2) 目录改回
mv "$HOME/Desktop/Investment OS 源码" "$HOME/Desktop/Investment OS"
# 3) 重建 venv、恢复启动器路径
# 4) 如 App 有改动，从 ~/Desktop/InvestmentOS_backups/ 恢复旧 .app
```

`mv` 是原地重命名，不复制、不删除文件；Git 历史与账本都不受影响。

## 7. 需要负责人批准的点

1. 是否同意把源码文件夹改名为 **`Investment OS 源码`**（仍留在桌面）？
2. 是否接受迁移期间**短暂退出 App / 重开 WorkBuddy 会话**？
3. 入口优先用 Finder alias；若系统权限阻断，是否接受符号链接作为等效方案？

在得到明确批准前，本轮继续使用 `Investment OS — 启动`，不会为了改名而移动仓库。
