# 单公司事实面板 API：影响范围与安全复核（2026-11-05）

对应 `T-2026-11-05-02` 第 3 条。新增一个**只读**端点，把本地 PIT 研究库的财务事实
暴露给桌面界面。本文件先声明合同与边界，再记录实跑证据。**没有改正式账本、没有改会计口径、
没有改 schema。**

> 审核状态说明：本文件是**执行 Agent 的自审**，不是 Codex 独立审查。
> 按 `AGENTS.md` §10，涉及 `investment_os/api/` 的改动应升级独立审查；当前无独立审查通道，
> 故把待质疑问题列在 §6，供下一轮独立复核。

---

## 1. 变更清单

| 文件 | 变更 | 是否新增依赖 |
|---|---|---|
| `investment_os/research/pit/panel.py` | 新增：只读事实面板构建 | 否 |
| `investment_os/api/desktop.py` | 新增 `GET /api/research/company/{symbol}` | 否 |
| `frontend/src/api/company.ts` | 新增：桌面桥接客户端 | 否 |
| `frontend/src/lib/company.ts` | 新增：类型与「能否采用」判断 | 否 |
| `frontend/src/hooks/useCompanyPanel.ts` | 新增：单次拉取、切标的丢弃旧响应 | 否 |
| `frontend/src/components/CompanyFactsPanel.tsx` | 新增：事实展示 | 否 |
| `frontend/src/components/MispricingWorkbench.tsx` | 增加「用参考价 / 用推算 EPS」按钮 | 否 |
| `frontend/src/pages/Research.tsx` | 详情页接入事实面板 | 否 |
| `desktop/scripts/build-sidecar.sh` | 增加一个 `--hidden-import` | 否 |

---

## 2. 接口合同

```
GET /api/research/company/{symbol}
Header: x-investment-os-token: <session token>
```

| 状态 | 条件 | 响应 |
|---|---|---|
| 200 | 合法六位代码 | 面板 JSON（见 §3） |
| 400 | 非六位数字 | `{"error": "股票代码必须是六位数字"}` |
| 401 | 缺少/错误 token，或 Origin 不在白名单 | `{"error": ...}` |
| 503 | 不适用：事实面板不依赖正式账本 | — |

**只允许 GET**（CORS `allow_methods=["GET"]` 已限定），无请求体，无写入路径。

---

## 3. 响应字段（白名单）

```
symbol, name, as_of, coverage(COVERED|UNCOVERED|UNAVAILABLE), coverage_note,
period{end, announced_at, available_from, date_confidence, label, source, age_days},
fields[{key,label,value,display,unit,kind(fact|derived|unknown),note}],
warnings[], model{pe_applicable,reason,prefill_eps,eps_note},
price{value,source,quote_time,fetched_at,is_stale,stale_reason,notice},
source_note
```

- 字段集合写死在 `FIELD_SPECS` / `UNKNOWN_SPECS`，**不直出数据库行**。
- 价格来自既有 `/api/quotes` 同一服务，标注「盘中参考价，不进入正式估值」。
- 不返回任何本机路径、SQL、持仓、交易或账户信息。

---

## 4. 安全边界

| 风险 | 处置 |
|---|---|
| SQL 注入 | 代码必须匹配 `^[0-9]{6}$`；SQL 全部参数化；无字符串拼接 |
| 越权读其他表 | 只 `SELECT` `pit_securities` / `pit_facts`；连接 `mode=ro` |
| 写库 | 只读 URI；不调用 `PitStore.__init__`，不建表、不写 WAL 内容；测试对比库文件哈希 |
| 路径穿越 | 不接受路径参数；库路径由 `pit_db_path()` 固定 |
| 资源耗尽 | 单代码最多 17 个字段；无循环查询；无外部网络（报价有 55 秒缓存） |
| 信息泄漏 | 仅公开公司财务与公开行情；错误信息只给异常类型，不回传堆栈 |
| 跨站调用 | 沿用 `require_token`：Origin 白名单 + 会话 token |

---

## 5. 失败时的行为（必须是「不知道」而不是「0」）

| 情况 | 行为 |
|---|---|
| `pit.db` 不存在 | `coverage=UNAVAILABLE` + 原因；页面提示「不会用演示数据填充」 |
| 代码不在样本内 | `coverage=UNCOVERED`，`fields=[]`，不返回行业均值/旧期次 |
| 字段缺失 | `value=null`、`kind=unknown`、`display=null` |
| 报价服务异常 | 财务事实照常返回；`price.value=null` + 原因 |
| 标的已退市 | 只展示 `period_end <= out_date` 的报告期 |
| 最近报告期过旧 | `warnings` 增加「距今 N 天，基本面可能已变化」 |

---

## 6. 待独立复核的问题

1. `mode=ro` 连接在 WAL 模式下是否可能在极端并发时返回 `database is locked`？当前
   `timeout=5s`，未做重试——是否需要？
2. `parent_net_profit` 用 `eps_ttm × 期末股本` 推算，误差在股本变动年份可达 12%。
   是否应在 API 层直接隐藏该字段，只让前端展示 EPS 与股本？
3. 面板返回 `pit_symbol`（如 `sh.600519`）是否属于不必要的信息暴露？
4. 报价与事实的日期可能不同（PIT 期末 vs 今日盘中），前端是否必须在同一屏强制标注两者日期？
   （当前已分别标注，但未做「日期不一致」的显式警告。）

---

## 7. 回归面与实跑

| 项 | 结果 |
|---|---|
| Python（主环境） | `113 passed, 3 skipped`（基线 105 + 新增 8；API 测试因主环境无 FastAPI 跳过） |
| Python（桌面环境） | `12 passed`（新增 4 条 API 测试 + 既有 8 条报价测试） |
| `compileall` | 0 错 |
| 前端 typecheck | 0 错 |
| 前端测试 | `32 passed`（基线 22 + 新增 10） |
| 实机接口 | `600519` 覆盖、`000001` 覆盖、`600036` 覆盖；无 token 401、非法代码 400 |

新增测试：

- `tests/test_company_panel.py`：推算标记、缺失为 None、未覆盖、退市过滤、负利润禁用 PE、非法代码、只读哈希、库缺失。
- `tests/test_company_api.py`：鉴权、参数校验、报价合并、报价失败不遮蔽事实。
- `frontend/tests/company.test.ts`：只在覆盖且模型可用时提供 EPS、过期价格不提供、来源说明含推算。

---

## 8. 回滚

```bash
git revert <本轮提交 SHA>        # 回滚 API、面板、前端与测试
```

`pit.db` 只读；无 schema 变更；无数据迁移；正式账本未写入。
