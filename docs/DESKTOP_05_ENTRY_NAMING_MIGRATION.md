# DESKTOP_05 — 桌面入口命名冲突与安全迁移（已执行）

- **日期**：2026-10-19
- **状态**：**已执行（2026-10-19 13:44–13:52）**
- **触发**：负责人 13:41 明确要求「你直接把软件放桌面，不然不好看」
- **关联**：GitHub Issue #4 §D

## 0. 执行后的实际布局

```text
~/Desktop/Investment OS.app          ← 真实 .app（可见，新图标，无快捷箭头）
~/Desktop/Investment OS 源码         ← 源码仓库（Git 根）
~/Desktop/Investment OS              ← 隐藏兼容符号链接 → Investment OS 源码
/Applications/Investment OS.app      ← 符号链接 → ~/Desktop/Investment OS.app
~/Desktop/Investment OS — 启动       ← 已删除
```

- 磁盘上只有一份真实 `.app`。
- Dock 只保留一个固定项，指向桌面真实应用（已修正重复项）。
- 旧绝对路径 `/Users/c0437/Desktop/Investment OS` 仍可用（隐藏链接），
  避免启动器、脚本、venv shebang 立即失效。
- 维护命令：`"~/Desktop/Investment OS.app/Contents/MacOS/investment-os" --quit`
  保存窗口状态并退出。

## 1. 执行前的现状（历史记录）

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

## 5. 实际执行步骤（已完成）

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

## 7. 执行结论

1. 源码文件夹已改名为 **`Investment OS 源码`**（仍在桌面）。
2. 旧路径用**隐藏符号链接**保留，当前 WorkBuddy 会话与旧脚本仍可工作；
    Finder 不显示它。
3. 桌面现在是**真实 `Investment OS.app`**，不是快捷方式；`/Applications` 只做链接。
4. 旧 `Investment OS — 启动` 已删除；Dock 固定项已改为桌面真实路径，只保留一个图标。
5. 回滚：删除 `/Applications/Investment OS.app` 链接与桌面 `.app`，把
   `Investment OS 源码` 改回 `Investment OS`，从备份恢复旧 app；详见 §6。
