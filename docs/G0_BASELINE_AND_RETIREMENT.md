# G0 · 基线审查与退役计划

对应 GitHub Issue #6（V0.3 研究闭环）第 2 节 **G0**。
执行：阿布（WorkBuddy）｜日期：2026-10-20｜状态：已完成，待负责人确认

> 本文只做审查与计划，**没有改任何旧模块**。所有退役动作都排在 G1 通过之后，
> 且逐项列了「动之前必须先查什么」。

---

## 1. 一句话结论

仓库是干净的，Issue 里写的基线提交 `4a917b7` **今天复核仍然一致**，没有未合并 PR，
没有脏工作区。旧研究模块的引用面很小（4 处 Python + 3 个前端页面），
**可以安全地先并行、后替换**，不需要推倒重来。正式账本没有被本轮任何操作写过。

---

## 2. 基线事实（2026-10-20 14:37 实测）

| 项 | 实测值 |
|---|---|
| 当前分支 | `desktop/gate1` |
| HEAD | `4a917b7518147ae3c44a256ded9cdaa1d9099bd8`（2026-10-19 16:20） |
| `origin/main` | 同一个提交，无领先/落后 |
| 打开中的 PR | 无（`gh pr list --state all` 返回空） |
| 工作区 | 开工前干净（本轮改动见 §7） |
| 正式账本 | `~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`<br>118,784 B，sha256 `dd4feffc…`，mtime 2026-10-19 16:18:54 |
| 研究数据 | `~/Library/Application Support/com.investmentos.desktop/research/`，47 MB |
| 备份 | `~/Desktop/InvestmentOS_backups/`，7 个 app 备份 + 1 个 git bundle |

### 2.1 研究数据体积

| 路径 | 大小 | 是否可重建 |
|---|---|---|
| `research/research.db` | 46.6 MB | 可（重新下载 ≈ 40 分钟） |
| `research/snapshot.json` | 927 KB | 可（`research-build` 生成） |
| `research/experiments/*.json` | 7 × ≈210 KB | 可（随实验重跑生成） |
| `research/pit.db` | 本轮新增 | 可（`pit-audit` 生成） |

---

## 3. 旧研究模块清单（Issue §1「退役对象」的实物）

| 文件 | 行数 | 职责 | 处置建议 |
|---|---|---|---|
| `research/feed.py` | 273 | 腾讯/新浪公开行情（前复权日线，640 根上限） | **保留**：G1 的指数与近期价格可复用；不复权问题已由 `pit` 层独立解决 |
| `research/regime.py` | 341 | 市场状态规则（趋势/波动/量能/宽度） | **保留**：与「B 买点」信号同源，G3 直接复用 |
| `research/backtest.py` | 536 | T+1、整手、涨跌停、停牌、费用、现金约束 | **保留核心**：G3 在其上扩展 ST/北交所差异；不重写 |
| `research/store.py` | 326 | 价量研究库（bars/universe/datasets/experiments/candidates） | **保留**：与 `pit.db` 物理分离 |
| `research/dataset.py` | 412 | 按当日成交额选池 + 质量门 | **退役**：按「今天成交额」选池就是选择偏差的来源（L-28） |
| `research/strategies.py` | 113 | 动量 / 低波 / 均值回归 | **退役**：旧实验的正式入口，2026-10-19 已证明多数超额来自选池偏差 |
| `research/lab.py` | 240 | 实验编排与报告落盘 | **保留**：报告/版本机制对 G3 仍有用 |
| `research/scanner.py` | 200 | 短线候选打分（纯价量） | **退役**：V0.3 的候选改为基本面低估，打分逻辑不再适用 |
| `research/snapshot.py` | 163 | 一次算完、多处读取 | **迁移**：保留读取接口，构建入口在 G5 换成 PIT 版本 |
| `research/paths.py` | 47 | 研究目录解析 | **保留**，新增 `pit_db_path()` |

**没有任何一个文件现在被删除。** 退役 = 先摘掉用户可见入口，代码留档到 G5 再决定。

---

## 4. 引用图（动旧模块之前必须逐个改的地方）

| 位置 | 引用 | 影响 |
|---|---|---|
| `investment_os/api/__main__.py:183` | 启动后台构建 `research_snapshot` | 移除触发器前要确认启动耗时与失败重试 |
| `investment_os/api/desktop.py:635` | `/api/opportunities` 投影 | 前端「机会」页的旧契约 |
| `investment_os/api/desktop.py:661` | `/api/research/board` | 市场状态 / 量化 / 机会三页的唯一数据源 |
| `investment_os/api/desktop.py:675` | `/api/research/experiments/{id}` | 实验详情深链 |
| `investment_os/cli.py:43` | `research-build` 命令 | 手工重建入口 |
| `frontend/src/pages/{Market,Quant,Opportunities}.tsx` | 三个页面 | G5 的替换面 |
| `frontend/src/api/research.ts`、`lib/useResearchBoard.ts` | 数据钩子 | 同上 |

结论：退役旧实验的**页面入口**只影响 3 个页面 + 1 个 hook；`api/research/board`
可以继续供「市场状态」使用，只要把候选与实验卡片换掉。**不需要动 API 契约。**

---

## 5. 保留 / 迁移 / 退役

### 保留（不动）

正式账本与 `portfolio/` 会计口径、持仓与净值、行情页、研究卡版本、备份与恢复、
AI 事件复核、Tauri 外壳、Linear 侧栏、深浅主题、`$APP_DATA_DIR` 数据隔离。

### 迁移（换实现，不换位置）

| 对象 | 现状 | 目标 |
|---|---|---|
| 候选来源 | `scanner.py` 价量打分 | PIT 基本面低估 + 质量门（G2） |
| 数据集 | 当日成交额前 400 | 当时可投资域（含退市、ST、停牌） |
| 快照构建 | 启动时后台跑一次 | G5 改为按需/定时，且不阻塞首屏 |

### 退役（先摘入口，后归档）

动量 / 低波 / 均值回归三个旧实验的正式入口、旧 Quant 页、短线候选算法。

> **禁止**：`rm -rf research/`、删除 `research.db`、删除实验 JSON。
> 这些是 2026-10-19 的审计证据，Issue 明确要求保留审计历史。

---

## 6. 风险与需要负责人拍板的三件事

| # | 事项 | 现状 | 需要决定 |
|---|---|---|---|
| G0-1 | 旧 Quant 页何时下线 | 现在与 V0.3 并存 | G5 一次性替换，还是 G2 后先加「旧实验（已归档）」折叠？ |
| G0-2 | `research.db` 46 MB 是否保留 | 含 7 个实验报告 | 保留（建议）／G5 后归档到 `artifacts/` |
| G0-3 | 是否引入 `baostock` 作为**研究专用**依赖 | 只装在隔离目录 `/tmp/audit-libs`，项目 venv 未装 | 允许写入 `requirements-research.txt`（不进桌面包）？ |

三项都不阻塞 G1 审计，但 G2 开工前需要答复 G0-3。

---

## 7. 本轮实际改动（G0 自身）

- 新增 `investment_os/research/pit/`（PIT 数据层，见 `docs/G1_DATA_SOURCE_AUDIT.html`）
- 新增 `tests/test_pit_time_machine.py`
- 修改 `investment_os/research/paths.py`（加 `pit_db_path()`）
- 修改 `investment_os/cli.py`（加 `pit-audit` 子命令）
- **未改**：`research/` 其余 9 个文件、`portfolio/`、`storage/`、`api/`、`frontend/`、账本

---

## 8. 回滚

```bash
git revert <本轮 commit>          # 代码
rm "$HOME/Library/Application Support/com.investmentos.desktop/research/pit.db"  # PIT 数据
```

`pit.db` 不含任何用户资产信息，删除只损失一次重新抓取（约 15 分钟）。
账本本轮未被写入，可用上面的 sha256 复核。
