# Investment OS MVP

一个本地优先、低成本的个人投资研究与日频监控系统。它不会自动交易，也不会把 AI 输出当作事实或投资建议。

---

## v3 高保真前端原型（PR-0 / PR-1 / PR-2 交付物）

新前端正在 `frontend/` 下以 React + TypeScript + Tailwind + Vite 重建，目标是把 Streamlit 界面替换为
Linear 风格的研究工作台（常驻可折叠侧边栏 / 深色浅色双主题 / ⌘K 全局搜索 / 五页真实交互）。

**打开方式**：双击项目根目录的 `Investment OS v3 高保真原型.html`
（真身是 `frontend/dist/index.html`，单文件构建产物，可在 `file://` 下直接打开，不需要服务器）。

**注意**：这是设计评审用的原型，界面内所有数值均为设计演示数据，未连接任何真实券商或数据库，
**没有修改任何业务代码**。原先的 Streamlit 版（`app.py`）保持原样可用，两者并行。

| 文档 | 内容 |
|---|---|
| `docs/V3_00_BASELINE.md` | 现有仓库只读审计：能力清单、P0 数据风险、备份与迁移计划、技术方案取舍 |
| `docs/V3_01_DESIGN_REVIEW.md` | 本轮交付说明：如何打开、截图清单、逐页交互、与原版差异、仍是样例的部分 |
| `docs/V3_OPEN_QUESTIONS.md` | 需要你决策的 3 个开放问题（券商接口 / 资产规模 / 数据源优先级） |

开发命令：

```bash
cd frontend
npm run dev       # 本地开发 http://127.0.0.1:5173
npm run build     # 重新产出 dist/index.html（单文件）
npm run capture   # 重新生成截图到 ../artifacts/design-review/
```

---

## 日常打开

在桌面双击 **启动 Investment OS.app**。入口会自动启动本地服务并打开浏览器，无需打开终端。桌面的 `Investment OS` 文件夹是项目入口，指向 macOS 的 Application Support 中保存的唯一正式项目；不要删除该入口。

## 已实现

- 多账户 SQLite 账本：买入、卖出、独立费用、分红、外部出入金、账户间转账。
- 历史持仓快照与交易流水分离。初始三只持仓及 359.70 元现金来自用户提供的历史截图；没有补造其余约 11 万元的账户。
- 平均成本法计算持仓、现金、已实现/未实现盈亏；缺价格或成本时返回“不可计算”。
- 完整净值/外部资金流 CSV 导入，并按独立账户范围计算 TWR 与最大回撤；模板位于 `examples/nav_history.csv`。
- CSV 导入、字段校验和 `external_id` 幂等去重；样例位于 `examples/transactions.csv`。
- AKShare 日线 Provider、手动刷新、命令行刷新、抓取日志、过期识别及明确标记的离线回退。
- 公告 URL 手工导入、唯一指纹去重；没有绕过源站反爬。
- 集中度、单日波动、行情过期、15%/20%/25% 回撤复核规则；去重和已读状态。
- 投资研究卡版本历史，包含三种情景、催化、风险、证据、失效条件和检查日期。
- 事件先触发、模型后调用的 AI 流程；无事件零调用，重大事件分析后独立复核，费用预算阻断；无密钥可运行显著标记的模拟链路。
- 中文 Streamlit 看板：总览、持仓与收益、观察池与研究、事件与预警、设置与健康。
- 全量 CSV ZIP 导出、SQLite 在线备份、验证后恢复。

## 快速启动（macOS）

```bash
cd /Users/c0437/Documents/ChatGPT/投资
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m investment_os.cli init
python -m streamlit run app.py
```

浏览器通常自动打开 `http://localhost:8501`。

无需网络的演示刷新：

```bash
python -m investment_os.cli refresh --offline
python -m investment_os.cli scan-risks
```

真实公开日线 PoC：

```bash
python -m investment_os.cli refresh
```

每日收盘后的 macOS `launchd` 或 `cron` 可以调用同一条刷新命令；MVP 不主动修改用户系统计划任务。

## AI（可选）

复制 `.env.example` 为 `.env`，按供应商当前官方配置填写：

```dotenv
AI_API_KEY=...
AI_BASE_URL=...
AI_MODEL=...
AI_MONTHLY_BUDGET_CNY=50
AI_INPUT_CNY_PER_MILLION_TOKENS=...
AI_OUTPUT_CNY_PER_MILLION_TOKENS=...
```

模型名和价格没有硬编码。没有密钥时真实调用按钮禁用，核心账本与监控照常工作。设置页提供模拟链路；模拟记录带 `is_simulated=1`，不作为正式事实。

## 会计与数据口径

- 本位币为 CNY。当前真实核算只覆盖 CNY；未来直接持有港股时必须先实现带日期与来源的汇率。
- A 股上市跨境 ETF 按人民币价格记账。
- 买入成本包含手续费与税费；卖出使用移动平均成本法，手续费与税费冲减卖出所得；分红计入已实现损益。
- 外部入金/出金和内部转账只改变资本/现金，不计入证券已实现盈亏。完整净值历史的 TWR 使用“资金流发生于期末估值前”的日频约定。
- 初始快照平均成本由 `截图市值 - 截图浮动盈亏` 推导；这不是一笔虚构交易，也不代表经券商流水核验的完整成本。
- 未提供完整历史净值和外部资金流时，不展示总账户收益率或最大回撤。
- 暂不支持送转、拆分、ETF 份额变化和港币换汇自动核算；发生这类事件时应先停止自动收益解释并人工对账。
- AKShare 官方声明数据仅供研究参考，且部分接口可能因不可控因素移除。系统保留最后有效值并标明日期/来源，不称为实时行情。

完整字段与恢复说明见 [docs/OPERATIONS.md](docs/OPERATIONS.md)。

## 测试

```bash
source .venv/bin/activate
pytest -q
python -m compileall -q investment_os tests
```

测试覆盖账本现金/成本/盈亏、转账、TWR、最大回撤、CSV/公告去重、过期行情、AI 零调用与模拟隔离、种子快照精确性和敏感文件忽略规则。

## 费用

本地 Streamlit + SQLite + 免费研究数据接口的现金运行费用为 0 元/月。AI 与未来商业数据费用取决于用户自行选择的供应商；系统默认不启用，月度预算上限默认 50 元。免费公开接口不提供稳定性或交易级 SLA。
