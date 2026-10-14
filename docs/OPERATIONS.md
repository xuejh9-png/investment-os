# 数据字典、运维与人工验收

## 主要数据表

| 表 | 事实含义 | 关键去重字段 |
|---|---|---|
| `accounts` | 已确认账户和期初现金基线 | `name` |
| `transactions` | 用户或 CSV 提供的真实流水 | `external_id` |
| `position_snapshots` | 某时点历史持仓，不是交易 | `account_id + symbol + observed_at` |
| `quotes_daily` | 带数据日、抓取时和来源的日线 | `symbol + data_date + source` |
| `watchlist` | 观察标的，不代表持仓 | `symbol` |
| `research_theses` | 不可覆盖的研究卡版本 | `symbol + version` |
| `disclosures` | 公告元数据和人工摘录 | 内容指纹 `uid` |
| `alerts` | 确定性规则预警 | 规则指纹 `fingerprint` |
| `ai_runs` | AI 分析/复核、Token、耗时和费用 | 自增运行记录 |
| `job_runs` | 刷新任务健康记录 | 每次运行一条 |
| `nav_history` | 完整账户净值和外部资金流 | `scope + data_date` |

时间字段含义不同：`data_date` 是行情所属交易日，`published_at` 是市场获知公告的时间，`fetched_at` 是系统抓取时间，`observed_at` 是截图/人工观察时间。

## 数据源边界

- AKShare 适配器调用其 A股日线与 ETF 日线接口，底层站点可能调整。`provider_returned_unreconciled` 表示成功返回但尚未和交易所/券商对账。
- `offline_demo_fixture` 只用于断网演示，其 `validation_status` 为 `demo_fixture_not_market_data`。
- 公告首版使用人工 URL/本地路径入口，因为没有假设交易所网页允许稳定自动抓取。系统不绕过验证码或反爬。
- 行情默认超过 4 个自然日标过期，以覆盖周末；长假中可能显示过期，这是保守设计。后续接入交易日历再细化。

## 备份与恢复

命令行备份和导出：

```bash
python -m investment_os.cli backup
python -m investment_os.cli export
```

设置页也可一键创建备份、下载 CSV ZIP、上传 `.db` 恢复。恢复前系统自动创建 `pre-restore-*.db`，并校验 `schema_meta`。所有数据库、备份和导出均被 `.gitignore` 排除。

## 人工验收清单

1. 总览核对三只持仓数量、市值、现金和总计 40,561.10 元；确认没有第二个虚构现金账户。
2. 在设置页执行离线刷新，确认每条行情显示 `offline_demo_fixture`，而不是“实时”。
3. 新建演示账户，导入 `examples/transactions.csv` 两次；第二次应全部跳过。
4. 添加一只观察股；创建研究卡两次；确认版本 1 仍可查看。
5. 同一公告 URL/标题/时间保存两次；第二次应提示已存在。
6. 将公告重要性设为 `major`，运行模拟 AI；确认分析与复核各一条、均标模拟/待人工验证。
7. 执行风险扫描两次；第二次不应重复制造相同预警。
8. 生成导出 ZIP 和数据库备份；用设置页恢复并确认记录仍在。

## 故障定位顺序

`设置与健康 → job_runs 最后错误 → 数据源是否返回 → quotes_daily 是否写入 → 报价日期/来源 → 组合计算 → 规则预警`

账本异常先查 `transactions.external_id`、交易时间是否晚于账户/快照基线、币种、数量和费用。不要通过修改行情或研究卡来“修正”账本。

