# DESKTOP_04 — 盘中行情 `/api/quotes` 独立审查请求

- **日期**：2026-10-19
- **审查等级**：**HIGH**（触碰 `investment_os/api/` 的只读安全边界 + 数据可信度）
- **基线**：`b73d0d8`（A/B 阶段）
- **待审变更**：工作区中的 C 阶段改动（提交号在收尾提交后补到本文件顶部）
- **审查者**：Codex（独立审查；WorkBuddy 不自评通过）

---

## 1. 为什么需要独立审查

AGENTS.md §10 规定：`investment_os/api/` 的任何改动、涉及权限/安全边界的改动、
数据可信度相关改动，必须升级给 Codex 独立审查。本次同时命中三条：

1. 新增 `GET /api/quotes`，桥接第一次**主动访问外网**；
2. 盘中价与正式估值极易被混用，属于数据可信度红线；
3. `_jobs` 的文案从“无条件说最新”改为按日期判断，影响用户对“报价是否过期”的判断。

## 2. 变更清单

| 文件 | 变更 |
|---|---|
| `investment_os/data/intraday.py` | **新增**。stdlib-only 行情抓取、解析、故障切换、缓存、市场状态、过期判定 |
| `investment_os/api/desktop.py` | 新增 `GET /api/quotes`；`_jobs` 的 success 文案按 `data_date` 判断；`date.today()` 改为 `Asia/Shanghai` 日期 |
| `tests/test_intraday_quotes.py` | **新增** 17 条：腾讯/新浪/东财解析、故障切换、时段、过期、缓存、代码归一化 |
| `tests/test_desktop_quotes_api.py` | **新增** 6 条：401/400/200、参数透传、L-23 文案 |
| `frontend/src/pages/Quotes.tsx` | **新增**「行情」页：表格、状态栏、手动刷新、60 秒轮询、可见性暂停 |
| `frontend/src/lib/useQuoteBoard.ts` | **新增**共享轮询 hook；今日页与行情页共用同一套缓存/可见性逻辑 |
| `frontend/src/pages/Today.tsx` | 新增「盘中参考」条；标题标注「正式估值用日线」；「实时行情覆盖」改为「日线报价覆盖」 |
| `frontend/src/lib/quotes.ts` + `frontend/tests/quotes.test.ts` | **新增** 纯函数与 8 条测试：涨跌色、成交额、轮询间隔、代码汇总 |
| `frontend/src/api/*`、`router.tsx`、`Sidebar.tsx`、`AppShell.tsx`、`CommandPalette.tsx` | 接入新路由与 `getQuotes` |
| `frontend/scripts/verify-desktop-live.mjs` | 实跑脚本增加行情页与 `/api/quotes` 断言 |
| `README.md` / `AGENTS.md` / `desktop/README.md` / `CURRENT_TASK.md` | 文档与红线更新 |

**未改**：会计口径、`quotes_daily` schema、`portfolio/`、`storage/`、现有 Provider、既有测试断言。

## 3. 安全自检（请逐条质疑）

1. **SSRF**：`symbols` 只接受 6 位数字或 `sh`/`sz` + 6 位；URL 主机固定为
   `qt.gtimg.cn` / `hq.sinajs.cn` / `push2.eastmoney.com`；没有用户可控的 host/path。
   单次最多 60 个代码。请确认归一化没有绕过路径。
2. **鉴权**：沿用 `X-Investment-OS-Token`；端点挂在 `create_app` 内，未新增匿名入口。
   CORS 仍只允许 `ALLOWED_ORIGINS`。
3. **只读边界**：`intraday.py` 不 import `sqlite3`，不 import `Repository`，不写文件。
   请用静态检查确认没有隐式写库路径。
4. **依赖**：没有新增第三方库；`urllib` / `json` / `zoneinfo` 均为 stdlib。
   `httpx`/`pytest` 只装在 `.venv-desktop` 开发环境，不进入冻结 Sidecar。
5. **命令执行**：没有 `subprocess` / `eval` / `exec` / shell。
6. **超时与资源**：每个请求 6 秒超时；批量最多 60 个；缓存 55 秒（休市 5 分钟），
   不会形成高频外网请求。
7. **错误信息**：对外只返回“网络连接失败 / 请求超时 / 行情源返回格式异常 / 暂时不可用”，
   不返回 host、URL query、堆栈。
8. **代理**：`urllib` 会读取 `HTTP(S)_PROXY` 环境变量。桌面 App 由 Finder 启动，
   通常没有该变量；但若用户 shell 注入，流量会走代理。请评估是否需要显式禁用代理，
   以及禁用后对企业网络的影响。
9. **缓存并发**：`_cache` 读写用 `threading.Lock` 保护写入；读取在锁外进行
   （CPython dict 读原子），缓存 payload 存入后不再修改。请确认是否存在竞态或共享可变对象。
10. **时区**：行情时间用 `Asia/Shanghai`；`_jobs` 的“今天”也改用 `Asia/Shanghai`
    日期，避免 Mac 时区不同导致误判。

## 4. 数据可信度自检

1. `intraday.py` 的报价**不进入** `build_app_data`、`verified_quotes`、
   `calculate_portfolio`、`quotes_daily`。请用调用图确认。
2. UI 在状态栏与页脚两处标注“盘中参考价，不进入正式估值”；今日页顶部另有一条
   「盘中参考」，并在标题旁标注“正式估值用日线”，避免把 10-09 的日线日期误读成实时日期。
3. 三个源都失败时：保留上一笔成功数据，标 `warning` 与 `is_stale`；不返回 0、不用演示价。
4. 行情日期不是今天：`is_stale=true`，并给出“行情时间不是今天（YYYY-MM-DD）”。
5. 工作日 09:40 后若所有报价仍是昨天：市场状态改为“休市（今日无行情）”，
   避免节假日被显示成“交易中”。
6. `_jobs` 的 success 文案：`data_date < 今天` 时显示“最近一次成功在 X（N 天前），
   当前报价已过期”，不再无条件写“全部标的已取到最新行情”。

## 5. 待质疑问题（请直接回答 Q1–Q9）

- **Q1**：`/api/quotes` 是否可能被用来访问任意主机或读取本机文件？
- **Q2**：新增外网请求是否破坏“只读桥”的安全模型？是否需要出网白名单或显式禁用代理？
- **Q3**：`intraday.py` 是否存在写账本、写文件或隐式副作用的路径？
- **Q4**：缓存实现是否有竞态、内存无界增长或跨请求污染？
- **Q5**：市场状态与过期判定在午休、节假日、停牌、半日市（如除夕）下是否会误判？
  当前没有交易日历，是否可接受？
- **Q6**：`change_pct` 统一用小数（0.0063 = +0.63%）是否与前端 `formatSignedPercent` 一致？
  是否存在某个源用百分数导致 100 倍误差？
- **Q7**：`_jobs` 的日期比较是否会把“今天成功但行情尚未更新”误判为过期？
- **Q8**：免费源字段（腾讯 [30]/[37]、新浪 [9]/[30]/[31]、东财 `f59`/`f170`）
  的解析是否有单位/索引错误？请用给定样本核对。
- **Q9**：前端 60 秒轮询 + 可见性暂停是否足够克制？是否存在重复定时器或卸载后 setState？

## 6. 实测证据（2026-10-19 11:46–12:02）

| 项 | 结果 |
|---|---|
| Python 全量 | `49 passed, 2 skipped`（基线 32/1；新增 17 条行情单测） |
| 行情模块单测 | `17 passed` |
| 桥接 API 测试（`.venv-desktop`） | `6 passed` |
| 前端 typecheck | 0 错误 |
| 前端测试 | `22 passed`（基线 14 + 新增 8） |
| 真实源码桥接 `/api/quotes` | 600519 1337.37 / 159567 0.659 / 上证 3722.20；`market_state=lunch`；`providers=["腾讯财经"]` |
| 冻结包 UI 实跑 | 行情页 11 行；无 console 错误；无横向溢出；演示价未出现；`problems=[]` |
| 断网 UI 演练 | 拦截 `/api/quotes` 后 11 行保留；显示「行情接口不可用」；行状态「未更新」 |
| 真实安装包 5 轮 | 11:59:30–43，3 个标的，`force=true`；5 次 `fetched_at` 不同；0 错误 |
| 正式账本 | `iterdump()` 59 条语句与基线一致；`job_runs` 3 条、`quotes_daily` 20 条未变 |

## 7. 复现命令

```bash
cd "/Users/c0437/Desktop/Investment OS"

# 1) 主环境（无 fastapi）：行情模块单测
./.venv/bin/python -m pytest -q tests/test_intraday_quotes.py --basetemp=./.pytest-tmp

# 2) 桌面环境（含 fastapi/httpx）：桥接端点与 L-23
./.venv-desktop/bin/python -m pytest -q tests/test_desktop_quotes_api.py --basetemp=./.pytest-tmp

# 3) 真实源码桥接
./.venv-desktop/bin/python -m investment_os.api --db /tmp/ios-quote-test.db \
  --port 0 --token test-token --print-handshake
curl -H "x-investment-os-token: test-token" \
  "http://127.0.0.1:<port>/api/quotes?symbols=600519,159567,sh000001"

# 4) 前端
cd frontend && npm run typecheck && npm run test && npm run build

# 5) 冻结包 UI 实跑（会启动冻结桥 + file:// 单文件界面）
cd .. && node frontend/scripts/verify-desktop-live.mjs
```

## 8. 明确不在本次审查范围

- **L-20**：`verified_quotes` 先取 `MAX(data_date)` 再过滤演示价；已在 `/tmp` 副本复现，
  正式库当前未触发。属估值口径改动，另行审查，不与本变更混改。
- **L-18**：没有定时刷新任务（Gate 3）。盘中页只做展示轮询，不承担收盘日线刷新。
- **L-19**：安装包重建由本轮交付处理，不改变业务逻辑。
- **付费行情源**：未接入、未采购。
- **自动交易 / 券商登录**：未涉及。
