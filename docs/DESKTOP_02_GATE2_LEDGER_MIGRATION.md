# DESKTOP_02_GATE2_LEDGER_MIGRATION.md — Gate 2 正式账本单一化（迁移记录）

- **执行日期**：2026-10-13
- **授权**：负责人一次性授权（"全部我都授权你去放手干"）
- **依据**：`design-brief-desktop/07_数据迁移备份与密钥安全.md` §1（正式 SQLite 必须放在 macOS 用户级
  Application Support，**不得**放在工作目录、安装目录或 `.app/Contents/Resources`）
- **结论**：正式账本现在**只有一份**，位于
  `~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`。
  项目目录不再保留账本副本。

---

## 1. 开工前的实际状态（已取证，非推断）

三份同名账本同时存在：

| 编号 | 路径 | 谁在用 |
|---|---|---|
| A | `data/investment_os.db` | Streamlit（`config.py` 原默认值） |
| B | `~/Library/Application Support/com.investmentos.desktop/data/investment_os.db` | 桌面软件 `.app` 的只读服务 |
| C | `~/Library/Application Support/com.investmentos.desktop-dev/data/investment_os.db` | 开发端到端测试（`verify-desktop-live.mjs`） |

**A / B / C 的文件哈希互不相同**——这一点先前被误读为"数据已经不同步"。

实测更正：**三份内容逐行完全一致**。逐表行数相同，规范化内容指纹同为
`6b8f0002f70f1d2b009c14682131ed8f`，`PRAGMA integrity_check` 均为 `ok`，`schema_version` 均为 `1`。

| | 文件哈希（前 32 位） | 内容指纹 | integrity | 行数 |
|---|---|---|---|---|
| A 项目 | `1e16c419e9e63bdad214f2e331b415da` | `6b8f0002...` | ok | 1 / 0 / 3 / 20 / 8 / 0 / 0 / 1 / 0 / 3 / 0 |
| B 正式 | `0dd0ee0c37f4781913d760839ade474b` | `6b8f0002...` | ok | 同上 |
| C 开发 | `3e0875ff8b34c41326360d4a16a5f0c2` | `6b8f0002...` | ok | 同上 |

行数顺序：accounts / transactions / position_snapshots / quotes_daily / watchlist /
research_theses / disclosures / alerts / ai_runs / job_runs / nav_history。

**原因**：SQLite 文件哈希受页面分配顺序、freelist、WAL 检查点状态影响，内容相同的两个库文件哈希必然不同。
**教训**：用文件哈希判断"两份数据是否一致"是错的，必须比内容。

## 2. 真实风险（因此仍需迁移）

虽然内容一致，但结构风险成立：

1. **两份会被写坏的副本**。A 由 Streamlit 写入，B 由桌面软件读取，C 供测试。任何一方被写入后两侧立刻分叉，
   而用户会在两个入口看到不同的数字——这正是"看起来一样的两份东西"最坏的形态。
2. **WAL 分叉陷阱**。SQLite 的 `-wal` / `-shm` 文件名由传入的路径字符串决定。若两个进程用不同路径打开
   同一个库（例如用符号链接），会产生**两个 WAL 文件**，可能损坏数据。因此**不能**用 symlink 合并；
   必须让所有进程解析到**同一个路径字符串**。
3. `quotes_daily` 里已有 **8 条 `offline_demo_fixture` 演示报价**，与真实 AKShare 报价落在同一个交易日
   （例如 600519 演示价 1550 vs 真实价 1263）。演示价污染是实际存在的，不是理论风险。

## 3. 迁移动作

### 3.1 一致性快照（源库全程只读打开）

对 A / B / C 各做一份 SQLite 官方 backup API 快照，并逐项校验：
`integrity_check == ok` 且 `行数 == 源行数`，否则断言失败中止。

### 3.2 用户数据移出项目目录（移动，不删除）

`data/investment_os.db`、`-wal`、`-shm`、`investment-os.log`（18 MB）、`investment-os.pid`、
`data/backups/…db`、`data/exports/…zip` 全部移出。空目录 `data/backups`、`data/exports` 删除（仅目录）。
**保留** `data/fixtures/offline_quotes.csv`（随程序发布的只读素材，不是用户数据）。

### 3.3 代码：把正式账本位置收敛为唯一常量

`investment_os/config.py` 新增 `APP_DATA_DIR`，`database_path` 默认值从 `ROOT/data/…` 改为
`APP_DATA_DIR/data/investment_os.db`；同时派生 `backups_dir`、`exports_dir`。
`INVESTMENT_OS_DATA_DIR` / `INVESTMENT_OS_DB` 两个环境变量仍可覆盖（测试与开发端靠它们隔离）。

连带改为写入 `settings.backups_dir` / `settings.exports_dir`（此前是 `ROOT/data/…`）：
`investment_os/cli.py`（backup / export）、`investment_os/ui/app.py`（导出包、备份、恢复前备份）。

`investment_os/api/__main__.py` 的默认账本路径**保持不变**（本来就指向正确位置），
只补了交叉引用注释，明确与 `config.py` 的同步关系——该模块刻意不 import `config`，
因为冻结的 Sidecar 必须只依赖 stdlib + FastAPI/uvicorn，而 `config` 会拉进 python-dotenv。

## 4. 备份位置（回滚用）

```
~/Desktop/InvestmentOS_backups/20261013-ledger-home/
├── manifest.json                        # 全部哈希、行数、时间、动作清单
├── snapshots/{project,app-support,app-support-dev}/investment_os.db   # 一致性快照
└── retired-from-project/data/…          # 原文件按字节移出（含 18 MB 旧日志）
```

## 5. 迁移后验证（实跑）

| 检查项 | 结果 |
|---|---|
| 项目目录内已无任何 `.db` | 通过（`data/` 只剩 `fixtures/`） |
| 正式账本可读 | 通过 |
| 已确认总资产 | **¥40,561.10**（与迁移前一致，未变） |
| 持仓 | `000538` 100 @ 5140.00；`159516` 7900 @ 4913.80；`159567` 44400 @ 30147.60 |
| 账户数 / 观察池 | 1 / 8 |
| 随软件发布的冻结服务自检 | `{"ok": true, "accounts": 1, "holdings": 3, "watchlist": 8, "positions_valued": 3}` |
| 桌面软件启动后 Sidecar 实际参数 | `--db .../com.investmentos.desktop/data/investment_os.db`（即正式账本） |
| Python 测试 | 32 passed, 1 skipped |

## 6. 回滚方式

任一步都可逆，且**不需要**改代码回滚：

```bash
# 1) 把项目内的账本放回去（可选，仅当需要恢复旧布局）
cp -R ~/Desktop/InvestmentOS_backups/20261013-ledger-home/retired-from-project/data/investment_os.db \
      "/Users/c0437/Desktop/Investment OS/data/"

# 2) 恢复代码默认值
git checkout investment_os/config.py investment_os/cli.py investment_os/ui/app.py

# 3) 若正式账本被写坏：用快照覆盖（先确认已停止所有进程）
cp ~/Desktop/InvestmentOS_backups/20261013-ledger-home/snapshots/app-support/investment_os.db \
   ~/Library/Application\ Support/com.investmentos.desktop/data/investment_os.db
```

## 7. 遗留问题

- **`app-support-dev`（C）刻意保留为独立账本**：它是开发端到端测试的隔离库，不属于"副本"。
  若后续把测试也指向正式库，测试将污染正式数据——**不要这么做**。
- **`.gitignore` 仍写着 `data/*.db` / `data/backups/` 等条目**，现已无实际作用，但
  `tests/test_seed_and_security.py` 会断言该文件包含 `data/*.db`，因此**不修改**。
- **无 schema 变更**：本次没有动表结构，`is_demo` 字段的缺失（R-1 根源）留待后续单独任务。
