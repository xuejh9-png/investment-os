# 2026-11-05 施工说明 · 单公司错价研究工作台（真机交付）

对应 `T-2026-11-05-02`。本轮把「研究页 → 选公司 → 看财务证据 → 调假设 → 看折价与风险」
做成可双击打开、真实运行的 macOS 应用，**不是又一份审计报告**。

---

## 1. 一句话结论

`~/Desktop/Investment OS.app` 已更新（2026-11-05 13:33）。打开后进入「研究」，输入六位代码，
即可看到本地 PIT 库的财务事实与来源，用悲观/基准/乐观三情景算折价；没有数据时显示「未覆盖」，
不填 0、不猜、不自动给买入结论。

---

## 2. 做了什么

### 2.1 财务事实面板（新）

- 只读端点 `GET /api/research/company/{symbol}`：token + Origin 校验，六位数字校验，
  `pit.db` 以 `mode=ro` 打开，字段白名单，最多 17 项。
- 面板显示：报告期、公告日 → 可用日、时间精度、来源、当前参考价（盘中，标注「不进入正式估值」）。
- 三类标注：
  - **第三方事实**：合并净利润、EPS TTM、期末股本、主营收入、ROE、负债率、现金流比率；
  - **推算**：归母净利润 = EPS TTM × 期末股本，附「股本变动年份误差可达 12%」；
  - **未知**：现金流绝对额、净债务、归母原文直接值、行业中位数 PE、更正版本。
- 永久提示：财报更正/撤回没有历史版本（G1 结论），不能确认是首次披露还是更正后数值。

### 2.2 三情景草稿（接上真实数据）

- 悲观/基准/乐观分组输入 EPS 与 PE，实时算三个情景价与「现价相对该情景」的折溢价。
- 「用参考价」「用推算 EPS」必须**点击**才填入，并把推算口径写进「数据来源」；
  不点击就完全不预填，避免把系统推算伪装成用户资料。
- 负利润、缺来源、缺反方观点、情景顺序颠倒、价格非正 → 拒绝计算并列出原因。
- 草稿按标的存本地 `localStorage`，刷新保留，清空回到「证据不足」。

### 2.3 边界与失败态

| 情况 | 界面行为 |
|---|---|
| 代码不在本地样本（42 只） | 「本地库未覆盖」，不提供任何自动填入，不用行业均值 |
| 标的退市 | 只展示退市前报告期（`period_end <= out_date`） |
| 报告期 > 540 天 | 黄条提示「基本面可能已变化」 |
| 报价服务失败 | 财务事实照常显示，价格显示「不可用 + 原因」 |
| ETF | 不显示工业 PE 模型 |
| 研究库不存在 | 「研究库不可用」，提示不要用演示数据 |

---

## 3. 证据

### 3.1 测试（全部实跑）

```bash
./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp        # 113 passed, 3 skipped
./.venv-desktop/bin/python -m pytest tests/test_company_api.py   # 12 passed
./.venv/bin/python -m compileall -q investment_os tests          # 0 错
cd frontend && npm run typecheck && npm run test && npm run build # 0 错 / 32 passed / 单文件 360.6 kB
```

新增：`tests/test_company_panel.py`（8）、`tests/test_company_api.py`（4）、
`frontend/tests/company.test.ts`（4）。

### 3.2 实机 UI 验收

```bash
cd frontend && node scripts/verify-mispricing-ui.mjs
```

结果：`problems=[]`、`consoleErrors=[]`。覆盖 600519 事实面板、采用参考价/推算 EPS、
三情景计算、刷新保留、清空、深色、420px 小窗口、未覆盖代码、ETF、索引入口。

截图（`artifacts/desktop-gate1/mispricing/`）：

| 文件 | 内容 |
|---|---|
| `01_600519_light.png` / `01b_600519_facts.png` | 事实面板：报告期、公告日、来源、三类字段 |
| `02b_600519_scenarios.png` | 三情景输入与结果、折价说明 |
| `03_600519_dark.png` | 深色主题 |
| `04_600519_small.png` | 420×860 小窗口，无横向溢出 |
| `05_uncovered.png` | 未覆盖代码：无自动填入 |
| `06_etf.png` | ETF 不显示工业 PE 模型 |
| `07_index_entry.png` | 从研究索引输入代码进入详情 |

### 3.3 应用级验收

```bash
bash desktop/scripts/verify-app.sh     # PASS 10 / FAIL 0
```

- 真 `.app` 启动、单实例、崩溃无孤儿、反复启停 3 轮、令牌不入日志，全部通过。
- 安装包内的冻结桥接单独实跑：`/api/research/company/600519` → `COVERED`、823.20 亿元、实时价。
- 真机启动截图：`/tmp/app-launch.png`（本地账本已连接、盘中参考条正常）。

### 3.4 账本

- 逐表行数一致，`.dump` 内容指纹 `c1dbe924…` 开工=收尾。
- 文件 sha256 从 `b7080810…` 变为 `7ed1471d…`：应用打开账本触发 SQLite WAL checkpoint，
  **不是数据变化**；只读副本 `integrity_check=ok`。

---

## 4. 明确没做

- 没改正式账本内容、`portfolio/`、`storage/` schema、`daily_close.py`、交易权限。
- 没跑全市场历史回测，没恢复任何「策略收益」结论。
- 没加依赖、没买数据、没加自动交易。
- 没重做 UI 架构；只在现有 Linear 侧栏与卡片体系里加一块面板。

---

## 5. 已知限制

1. **macOS 辅助功能未授权**：无法脚本点击真窗口进入研究页。研究页截图来自
   **同一份构建产物 + 同一份冻结桥接**（Playwright，file:// 注入桥接），
   真机截图只证明应用启动与账本连接。若需要「真窗口内逐页点击」的证据，需在
   系统设置 → 隐私与安全性 → 辅助功能里授权终端。
2. **覆盖范围 42 只样本**：其余代码显示「本地库未覆盖」，这是设计行为，不是 bug。
3. **更正版本仍不可还原**（L-44）：面板已固定提示，但没有解决数据源问题。
4. **API 安全复核是自审**：`docs/COMPANY_FACTS_API_REVIEW.md` §6 列了 4 个待独立复核的问题。

---

## 6. 回滚

```bash
git revert <本轮提交 SHA>          # 回滚前端、API、面板、测试
```

旧 `.app`：`~/Desktop/InvestmentOS_backups/app-before-install-20261105-133338/Investment OS.app`，
用 `ditto` 拷回 `~/Desktop/Investment OS.app` 即可（不要建第二个快捷方式）。
