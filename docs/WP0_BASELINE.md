# WP0 本机基线复验（2026-11-05）

对应任务 `T-2026-11-05-01` / GitHub Issue #6 的 **WP0 第一道门**。
本文件只记录**本机实跑**结果；GitHub 上的静态文档不代表本机通过。

---

## 1. 结论

**WP0 = GO（带两条限制）**，可以进入 WP1。

| 门 | 结果 | 说明 |
|---|---|---|
| 工作区可施工 | GO | 工作区干净、无 stash、无未合并 PR；本地与远端各多一个文档提交，已在本地合并，代码零差异 |
| 正式账本未被破坏 | GO | `PRAGMA integrity_check = ok`；开工前后哈希一致；只读副本查询，未写入 |
| 测试真实可跑 | GO | Python `94 passed, 2 skipped`；前端 `typecheck` 0 错、`22 passed`（本轮实跑，不是照抄历史） |
| 披露原文可下载 | **BLOCKED** | 本机网络策略拦截巨潮 `static.cninfo.com.cn`、上交所/深交所主站、`pdf.dfcfw.com`；详见 §6 |
| 全市场回填 | 未做（按任务禁止） | 不执行约 37 小时单线程回填 |

---

## 2. 工作区与版本

| 项 | 实测值 |
|---|---|
| 工作区真实路径 | `/Users/c0437/Desktop/Investment OS 工作台/源码`（`/Users/c0437/Desktop/Investment OS` 为隐藏兼容链接） |
| 起始分支 / HEAD | `desktop/gate1` / `e590697`（10-26 文档归拢提交，未推送） |
| 远端 main | `60d3108`（11-05 派工文档提交） |
| 远端工作分支 | `origin/desktop/gate1` = `2b6498f` |
| 分叉情况 | 本地比远端工作分支多 1 个文档提交；main 比基线多 1 个派工文档提交 |
| 处理 | 本地 `git merge origin/main`，仅 `CURRENT_TASK.md` 冲突；保留双方任务块后提交 `a662424` |
| 合并后代码差异 | `git diff --stat HEAD origin/main -- ':(exclude)*.md'` → **空**（代码与 main 完全一致） |
| `git status` / stash / PR | 干净 / 无 / 无（`gh pr list --state all` 返回空） |
| 回滚点 | 标签 `wp0-baseline-e590697`；合并提交 `a662424`；回滚：`git revert a662424` 或 `git reset --hard wp0-baseline-e590697`（**未获授权，不执行**） |

---

## 3. 正式账本（只读核验）

路径：`~/Library/Application Support/com.investmentos.desktop/data/investment_os.db`

| 项 | 开工时 |
|---|---|
| sha256（主库） | `b7080810b32c0d1205869a92652600a1bc5419b37c5b3ff6dd0206775a609fd2` |
| sha256（-wal） | `c671a9767d9acde1582961d9b01cb55c510f815a1276ac1c052c48e924d04dd1` |
| sha256（-shm） | `c6b96533141e28ec824326facedac2f39672ed206e5467bf18629398abe1763c` |
| 大小 / mtime | 118,784 B / 2026-10-28 13:21；WAL 226,632 B / 2026-10-29 15:12 |
| `PRAGMA integrity_check` | `ok`（在 `/tmp/wp0-ledger/` 只读副本上执行） |
| 表 | accounts / transactions / position_snapshots / nav_history / quotes_daily / job_runs / watchlist / disclosures / research_theses / ai_runs / alerts / schema_meta |
| 记录数 | accounts 1、position_snapshots 3、quotes_daily 44、job_runs 6、watchlist 8、transactions 0 |
| 最新日线 | `quotes_daily` 覆盖 8 个标的，区间 2026-10-08 → **2026-10-29** |
| 最近刷新 | `refresh_daily_closes` 2026-10-29 15:11 success，写入 8 个标的；此前 10-28、10-19 各一次 |

说明：账本带 WAL 属正常运行态（应用运行期写入未 checkpoint）。本轮**未**对正式库执行任何写操作、
未 checkpoint、未迁移；只把 `db`/`-wal`/`-shm` 复制到 `/tmp` 后查询副本。

研究库 `$APP_DATA_DIR/research/pit.db`（22.1 MB，2026-10-20）同样只读：5,563 只证券、
129,722 根日线、17,369 条财务事实、5 个抓取批次。

---

## 4. 备份

`~/Desktop/Investment OS 工作台/备份/` 现有 21 个目录（20261010 起，含 7 份历史账本与 10 份旧 `.app`），
本轮**未删除、未移动任何备份**。

---

## 5. 测试（2026-11-05 11:52 实跑）

| 项 | 命令 | 结果 |
|---|---|---|
| Python 全量 | `./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp` | **94 passed, 2 skipped**（9.41s） |
| Python 语法 | `./.venv/bin/python -m compileall -q investment_os tests` | 无输出（0 错） |
| 前端类型 | `cd frontend && npm run typecheck` | 0 错 |
| 前端测试 | `cd frontend && npm run test` | **22 passed / 0 fail** |
| 前端构建 | 未跑 | 本轮不改 `frontend/`，按任务「未改前端不强迫重建」 |

环境动作（不写入项目依赖）：`baostock` 与 `pypdf` 以 `--no-deps --no-cache-dir` 装到
`/tmp/audit-libs`、`/tmp/pdf-libs`，仅本轮核对使用；`requirements*.txt` 未改。

---

## 6. 数据读写范围与阻断项

- **允许**：只读查询正式账本与研究库；在 `/tmp` 建立副本与下载缓存；写 `$APP_DATA_DIR/research/` 下的新研究产物。
- **未做**：未写正式账本、未改 schema、未改 `portfolio/` `storage/` `api/` `frontend/` `desktop/`、未加依赖、未推送。
- **BLOCKED（本轮实测）**：本机网络对以下域名返回「URL过滤」拦截页（HTTP 200 + 2,578 B HTML），
  IP 直连同样被拦，排除代理环境变量后仍被拦：

  | 域名 | 用途 | 实测 |
  |---|---|---|
  | `static.cninfo.com.cn` | 巨潮公告 PDF | 拦截页 |
  | `www.sse.com.cn` / `query.sse.com.cn` | 上交所公告元数据 | 拦截页 |
  | `www.szse.cn` | 深交所公告接口 | 拦截页 |
  | `pdf.dfcfw.com` | 东财公告 PDF | 拦截页 / TLS 重置 |
  | `vip.stock.finance.sina.com.cn` | 新浪公告 | 拦截页 |

  **可用**：`www.cninfo.com.cn` 的公告检索 API（官方公告日期可查）、
  `np-anotice-stock.eastmoney.com`（东财公告元数据）、`basic.10jqka.com.cn`（同花顺 F10，
  其 `notice.10jqka.com.cn/api/pdf/*.pdf` 镜像可直接下载，但只覆盖最近约 3 年）。
  该限制如何影响 G1 结论，见 `G1_GO_NO_GO.md`。

---

## 7. 下一步

进入 WP1：PIT 时点复验、公告日与巨潮官方日期交叉核对、两源口径矩阵、
可下载到的原始披露逐字段核对，输出 `G1_GO_NO_GO.md`（允许 NO-GO）。
