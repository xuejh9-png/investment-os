# 2026-11-10｜机会雷达：App 每天 19:00 自动扫描（方案 B 第一批）

任务书：[`docs/OPPORTUNITY_RADAR_V2_APPROVED_20261110.md`](OPPORTUNITY_RADAR_V2_APPROVED_20261110.md)（远端纠正提交 `9b58622`）
任务登记：`CURRENT_TASK.md` T-2026-11-10-02

## 一句话

以前机会页是「你打开页面，它才扫描，结果只在内存里，关掉就没了」。
现在改成：**App 自己每天北京时间 19:00 扫一次并写盘**，你点「开始扫描」走的是同一套引擎。

## 这次改了什么

| 文件 | 作用 |
|---|---|
| `investment_os/research/radar_store.py`（新增） | 运行记录 `runs.jsonl` 追加写、最新快照 `latest.json` 原子替换、首次入选历史与名单差异 |
| `investment_os/research/radar_scheduler.py`（新增） | 19:00 计划时间、错过窗口判定、补扫、失败重试上限、进程内守护线程 |
| `investment_os/research/scanner.py` | 新增 `execute_scan()`；`ScannerService` 改为「先读盘上的快照，再按需重算」 |
| `investment_os/api/desktop.py` | 新增只读 `GET /api/research/radar/status`（需会话令牌） |
| `investment_os/api/__main__.py` | 桥接启动时拉起调度线程；`INVESTMENT_OS_RADAR_AUTO=0` 可关 |
| `investment_os/cli.py` | 新增 `radar-scan`（不读也不创建账本，供后续受控调度调用） |
| `frontend/src/api/research.ts`、`frontend/src/pages/Opportunities.tsx` | 运行状态条、「开始扫描」按钮、首次入选与名单变化展示 |
| `tests/test_radar_{store,scheduler,api}.py`（新增） | 29 条边界测试 |
| `tests/conftest.py` | 自动隔离 `INVESTMENT_OS_RESEARCH_DIR`，测试不再写进你的真实研究目录 |

**没有动**：账本与 schema、`portfolio/` 会计口径、`research/pit/`、去重与备份逻辑、页面结构与主题。

## 关键设计（三条，都是为了不撒谎）

### 1. 定时跑在 App 进程里，不是系统级任务

复用 `data/daily_close.py` 已有的模式：一个只在 App 运行期间存在的守护线程，60 秒看一次墙钟。

- **优点**：不需要安装任何系统级东西，不改开机项，关掉 App 就彻底停，权限最小。
- **代价**：**窗口关掉后不会再准点跑**。19:00 时 App 没开 → 这个时段记为「错过」，下次打开时立刻补扫，并在运行记录里同时写下「原计划时间」和「实际执行时间」。

任务书里「关闭窗口仍可调度」那一条，需要装 macOS `launchd` 任务才能满足。按 `AGENTS.md` §9，**定时任务的实际安装属于需要你批准的范围**，所以这次只把 CLI 入口（`radar-scan`）准备好，**没有注册任何系统级任务**。

### 2. 幂等键 = 数据日 + 规则版本

- 自动、补扫、手动三路共用一把运行锁，同一时刻只可能有一次扫描在跑；
- 数据日没推进（休市、财报未到、源还没更新）→ 记为「成功，但数据日未推进」（`no_new_data`），不会每天硬造一个新榜单；
- 数据日+规则版本相同 → `duplicate=true`，旧快照的「首次入选日/首次价格」原样带过来，不重写。

### 3. 失败不覆盖上一次的好结果

扫描失败时：`latest.json` 保持上一次成功的快照不动，运行记录追加一条 `FAILED`，页面显示失败原因（只显示异常类型，不上屏内部路径；详情进 `bridge.log`）。

## 实跑证据（2026-11-10）

真实公开源、真实本机目录，不是 fixture：

```
$ ./.venv/bin/python -m investment_os.cli radar-scan --trigger manual
status: READY   data_day: 2026-11-10   candidates: 10   elapsed: 14.0s
idempotency_key: 2026-11-10|value-screen-2
```

紧接着用 `--trigger auto --planned-at 2026-11-10T19:00:00+08:00` 再跑一次（模拟同一时段第二次触发）：

```
duplicate: true   no_new_data: true   candidate_count: 10
first_seen_day: 2026-11-10   first_seen_price: 5.09   seen_runs: 2   appearance: retained
history: new 0 / retained 10 / removed 0
```

落盘位置（不在项目目录、不碰账本）：

```
~/Library/Application Support/com.investmentos.desktop/research/radar/runs.jsonl
~/Library/Application Support/com.investmentos.desktop/research/radar/latest.json
```

测试：

- 主环境：`183 passed, 5 skipped`（基线 164/4，新增 29 条）
- 桌面环境 API 专项：`19 passed`
- 前端：`tsc --noEmit` 通过；`43 passed, 0 failed`（基线 43）

## 19:00 自动触发怎么验的

调度是纯函数 + 注入时钟，测试直接喂时间，不等真实时钟：

| 场景 | 用例 |
|---|---|
| 周二 19:01 | `auto`，计划键 `2026-11-10T19:00:00+08:00` |
| 周二 21:40（错过） | `catchup`，仍记录原计划 19:00 |
| 周六 12:00 | 上一个有效时段是周五 19:00 |
| 周一 09:00 | 上一个有效时段是上周五 19:00 |
| 已成功过 | 重启后同一时段不再重复 |
| 失败 | 15 分钟内不重试，单时段最多 3 次 |

## 回滚

```bash
cd "/Users/c0437/Desktop/Investment OS"
git revert <本任务 commit>      # 代码
rm -rf "$HOME/Library/Application Support/com.investmentos.desktop/research/radar"  # 运行记录，可重建
```

删 `radar/` 不影响账本、既有研究卡、PIT 库或历史实验。

## 遗留问题（未做，明确记录）

1. **系统级 19:00 准点（关机也能跑）未实现**：需要安装 `launchd` LaunchAgent，按 §9 需你批准。现在的行为是「App 开着就准点，关着就下次打开补扫」。
2. **P0 审计抽检（≥10 个处罚/审计异常/财报更正案例）未做**：属任务书 §6 的另一条 P0，是独立工作量，本轮没有碰。
3. **华域汽车 2026-10-22/23/30 三点回放未做**：PIT 历史版本不全，要做只能先补数据；不能拿 11-10 的数据假装当时可见。
4. **P1 前瞻跟踪（20/60/120 交易日）未做**：需要先积累运行记录，现在只有 2 条。
5. 候选数量会随行情变化；本轮 10 只是**研究顺序**，不是买入建议，也没有回测证明。
