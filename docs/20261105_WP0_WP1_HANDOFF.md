# 2026-11-05 施工说明 · WP0 本机复验 + WP1 G1 数据质量验收

对应 `T-2026-11-05-01` / GitHub Issue #6。本轮**没有重做 UI、没有跑历史收益、没有全市场回填、
没有动正式账本、没有新增付费源**。

---

## 1. 一句话结论

**G1 判 NO-GO（针对历史绩效/历史估值结论）**：公告日已经能和官方对上 99.74%，
但「数值是哪一版」对不上——更正/撤回不留痕、退市后三板财报混进 A 股代码、
2012–2023 原文在本机拿不到。允许做的只有「2016 年起、单公司研究辅助、逐条标注局限」。

---

## 2. 做了什么

### 2.1 WP0：先把本机状态钉死

- 工作区真实路径 `~/Desktop/Investment OS 工作台/源码`；分支 `desktop/gate1`。
- 本地比远端工作分支多 1 个文档提交，main 比基线多 1 个派工提交；`git merge origin/main`
  只冲突 `CURRENT_TASK.md`，保留双方任务块后提交 `a662424`。
- 合并后**代码与 main 零差异**（`git diff --stat HEAD origin/main -- ':(exclude)*.md'` 为空）。
- 正式账本只读：复制到 `/tmp` 后查 `integrity_check=ok`；主库 sha256 开工=收尾。
- 测试实跑：Python `94 passed, 2 skipped`；前端 `typecheck` 0 错、`22 passed`。
- 产出 `docs/WP0_BASELINE.md`。

### 2.2 WP1：四类核对

**（1）公告日 vs 巨潮官方**（`CninfoClient`）

对 42 只样本全部年报期逐条比对，388 对里 387 完全一致。唯一差异是「2019 年报（已取消）」
——先发后撤，不是抓错日期。

**（2）原文逐字段**（`ThsFilingClient` + `extract_fields`）

- 巨潮 PDF 主机被网络策略拦截，改用同花顺 F10 的公开镜像（`notice.10jqka.com.cn/api/pdf/`），
  只抓页面里给出的链接，没有绕过任何验证码/反爬。
- 26 份年报（13 家公司、2022–2025），成功解析 24 份；招商银行 2 份 PDF 无 ToUnicode，
  整页乱码，如实标为不可机读。
- 抽取时踩到并修掉四个真实坑：`净利润除以…1,830.21 亿股` 这类叙述句、百万元/千元/千股单位、
  `134, 778` 被逗号空格拆开的数字、`归属于本行股东的净利润`（银行）与「母公司」表述。

**（3）PIT 时点与反例**

三个观察日 0 泄漏；人工植入未来公告、植入泄漏的检测器测试都在跑。
新增 `delisting_check`：发现 3 只退市股有 121 条事实的报告期晚于退市日（三板披露）。

**（4）口径与差集**

- `net_profit` 是合并口径：24 组原文，中位高 +4.99%，19/24 超 2%，极值 +45.3%。
- `eps_ttm` 与法定基本 EPS：中位差 −0.03%，但 5/24 超 2%（加权平均 vs 期末股本）。
- 腾讯 5,574 vs BaoStock 5,563：17 只仅腾讯（13 只撤单/未上市，腾讯仍给价），
  6 只仅 BaoStock（4 只退市 + 302132/689009 被我们自己的代码段漏掉）。

### 2.3 代码改动（只读 + 一个过滤口）

| 文件 | 改动 |
|---|---|
| `investment_os/research/pit/verify.py` | 新增：巨潮公告检索、镜像原文抓取、字段抽取、四类核对 |
| `investment_os/research/pit/store.py` | `facts_as_of(period_not_after=…)`；新增 `tradable_facts_as_of()`（排名前过滤退市后期次） |
| `investment_os/cli.py` | 新增 `pit-verify` 子命令 |
| `tests/test_pit_verify.py` | 新增 11 条（解析规则、标题过滤、退市后过滤、单位换算） |
| `docs/WP0_BASELINE.md`、`docs/G1_GO_NO_GO.md` | 本节证据与结论 |
| `artifacts/pit-verify/*.json` | 原始结果、原文清单、逐份核对 |

**明确没动**：`portfolio/`、`storage/`、正式账本、`daily_close.py`、`api/`、`frontend/`、
`desktop/`、旧回测入口、`requirements*.txt`。

---

## 3. 怎么验证

```bash
./.venv/bin/python -m pytest -q --basetemp=./.pytest-tmp     # 105 passed, 2 skipped
./.venv/bin/python -m compileall -q investment_os tests      # 0 错

./.venv/bin/python -m investment_os.cli pit-verify           # 公告日/口径/时点/退市，约 3 分钟
PYTHONPATH=/tmp/pdf-libs ./.venv/bin/python -m investment_os.cli pit-verify \
  --skip-date --filings artifacts/pit-verify/filings_manifest.json \
  --output artifacts/pit-verify/g1_filings.json              # 原文逐份，约 7 分钟
```

账本核验：`shasum -a 256 "$HOME/Library/Application Support/com.investmentos.desktop/data/investment_os.db"`
→ `b7080810b32c0d1205869a92652600a1bc5419b37c5b3ff6dd0206775a609fd2`（开工=收尾）。

---

## 4. 结论与边界

| 用途 | 判定 |
|---|---|
| 历史绩效 / 回测 / A-B 策略结论 | **NO-GO** |
| 2016–2025 全市场筛选 | 有条件（样本 32–41 只，未全量回填） |
| 2012–2015 | 不可（只有 6 只） |
| 历史行业中位数 | 不可（无历史行业分类） |
| 单公司研究辅助（2016 起） | 可用，须标注：无更正版本、2022–2025 之外无原文核验、退市后事实已剔除 |

解除 NO-GO 的最小清单见 `docs/G1_GO_NO_GO.md` §7：更正黑名单（或带版本源）、
退市后过滤接入 G2、2012–2023 原文补齐（需网络白名单或离线 PDF）、银行 PDF 换源。

---

## 5. 遗留问题

见 `CURRENT_TASK.md` 的 L-44 ~ L-52。最关键三条：

- **L-44 更正无版本**：可能用更正后的数配最初的公告日，这是前视，不是精度。
- **L-45 退市后事实**：`tradable_facts_as_of()` 已就绪，G2 必须用它。
- **L-46 历史原文不可达**：本机对巨潮 static / 上交所 / 深交所 / 东财 PDF 全部被拦截；
  IP 直连、去代理环境变量同样被拦。需要白名单或本地 PDF 夹。

---

## 6. 回滚

```bash
git revert <本轮施工提交>      # 回滚核对代码、文档、测试
```

`pit.db` 全程只读，未建新表、未写入；`artifacts/pit-verify/` 可直接删除。
基线标签：`wp0-baseline-e590697`。
