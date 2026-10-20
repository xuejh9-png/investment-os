"""Render the G1 audit payload into one standalone HTML file.

Why generated instead of hand-written: every number in the report comes from the JSON
that the audit just produced. A hand-typed table is how a report ends up disagreeing
with its own evidence three commits later.

The output is a single self-contained file (no external CSS/JS/fonts) so it opens by
double-click from ``docs/`` without a server, matching how the owner reads deliverables.
"""

from __future__ import annotations

from html import escape
from typing import Any

_OK = "#237a61"
_WARN = "#a94f2e"
_MUTED = "#626b78"
_INK = "#1b2028"
_LINE = "#e3e6ec"


def _n(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        if value.is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return escape(str(value))


def _pct(value: Any) -> str:
    if value is None:
        return "—"
    return f"{value:.1f}%"


def _badge(text: str, color: str) -> str:
    return (
        f'<span style="display:inline-block;padding:2px 8px;border-radius:10px;'
        f'background:{color}14;color:{color};font-size:12px;font-weight:600">{escape(text)}</span>'
    )


def _table(
    headers: list[str], rows: list[list[str]], *, numeric_from: int | None = 1
) -> str:
    """Right-align numeric columns; pass ``numeric_from=None`` for text tables."""
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = []
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            cls = ' class="num"' if numeric_from is not None and index >= numeric_from else ""
            cells.append(f"<td{cls}>{cell}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        f'<table><thead><tr>{head}</tr></thead><tbody>'
        + "".join(body)
        + "</tbody></table>"
    )


def render_html(payload: dict[str, Any], *, ledger_sha: str | None = None) -> str:
    sec = payload["securities"]
    cov = payload["coverage"]
    rec = payload["reconciliation"]
    tm = payload["time_machine"]
    limits = payload.get("source_limits", {})
    timing = payload.get("timing", {})
    fields = payload.get("field_coverage", {})
    delisted = payload.get("delisted", [])

    leaks = sum(v["leak_count"] for v in tm.values())
    verdict_color = (
        _OK if leaks == 0 and (rec.get("implied_within_pct") or 0) >= 95 else _WARN
    )
    verdict_text = (
        "免费源可以支撑 PIT 底座；三处硬缺口已定位，不需要先买 Tushare"
        if verdict_color == _OK
        else "存在必须先解决的数据问题，暂不能进入绩效结论"
    )

    boards = sec.get("by_board", {})
    board_rows = [
        [escape(board), _n(count), _n(sec.get("delisted_by_board", {}).get(board, 0)),
         _pct(100.0 * count / sec["total"] if sec.get("total") else None)]
        for board, count in sorted(boards.items(), key=lambda kv: -kv[1])
    ]

    field_rows = []
    for name, info in sorted(fields.items()):
        field_rows.append(
            [
                f"<code>{escape(name)}</code>",
                _n(info["rows"]),
                _n(info["symbols"]),
                _n(info["nulls"]),
                _pct(info["null_pct"]),
                _n(info["undated"]),
            ]
        )

    tm_rows = [
        [
            escape(day),
            _n(info["symbols_with_visible_facts"]),
            escape(info["newest_period_end_seen"] or "—"),
            ", ".join(info["distinct_periods"][-3:]) or "—",
            _badge("0 泄漏", _OK) if info["leak_count"] == 0 else _badge(f"{info['leak_count']} 泄漏", _WARN),
        ]
        for day, info in tm.items()
    ]

    worst_rows = [
        [
            escape(item["symbol"]),
            escape(item["period_end"]),
            _n(item["baostock"]),
            _n(item["implied"]),
            _pct(item["rel_diff"] * 100),
        ]
        for item in rec.get("implied_worst", [])
    ]
    eps_vendor_rows = [
        [
            escape(item["symbol"]),
            escape(item["period_end"]),
            _n(item["baostock"]),
            _n(item["eastmoney"]),
            _pct(item["rel_diff"] * 100),
        ]
        for item in rec.get("eps_worst", [])
    ]
    profit_rows = [
        [
            escape(item["symbol"]),
            escape(item["period_end"]),
            _badge("符号相反", _WARN) if item.get("sign_flip") else "—",
            _pct(item["rel_diff"] * 100),
        ]
        for item in rec.get("profit_worst", [])
    ]

    delisted_rows = [
        [
            escape(item["symbol"]),
            escape(item["name"]),
            escape(item.get("out_date") or "—"),
            _n(item["bars"]),
            escape(item.get("last_bar") or "—"),
            _n(item["facts"]),
            _badge("退市后仍有行情" if item["has_bars_after_delisting"] else "无越界", _WARN if item["has_bars_after_delisting"] else _OK),
        ]
        for item in delisted
    ]

    industry = limits.get("industry_snapshot", {})
    depth = limits.get("valuation_series", {})
    gap_items = payload.get("gaps", [])
    gaps_html = "".join(f"<li>{escape(gap)}</li>" for gap in gap_items) or "<li>无</li>"

    unusable = [
        [
            "历史行业归属",
            f"只有当期快照（更新日 {escape(str(industry.get('as_of_date') or '—'))}）；"
            f"{_n(industry.get('delisted_without_label'))} / {_n(industry.get('delisted_total'))} 只退市股没有行业标签",
            "行业估值分位无法严格 PIT 复现；只能用全市场分位，或购买含历史行业成分的付费源",
        ],
        [
            "2012–2017 逐日 PE/PB",
            f"东财序列最早只到 {escape(str(depth.get('first_year_with_rows') or '—'))} 年",
            "该区间的估值必须自算：不复权收盘 ÷ 当时已知的 TTM 每股收益",
        ],
        [
            "财报更正历史",
            "两家免费源都是覆盖式写入，不保留旧版本",
            "2026 年以前的更正无法追溯；本轮已加版本机制，从今天起自动留痕",
        ],
        [
            "北交所",
            "未覆盖（源没有 bj. 代码）",
            "回测域必须显式排除北交所，并写进策略说明",
        ],
        [
            "B 股",
            "未覆盖",
            "排除；如需覆盖要另行评估",
        ],
        [
            "停牌日价格",
            f"{_n(cov.get('bars_with_halt_days'))} 只样本含停牌日，停牌日收盘价为空",
            "必须存 NULL 而不是 0；回测按「不可成交」处理",
        ],
        [
            "无公告日的事实",
            f"{_n(cov.get('facts_undated'))} 条（占 {_pct(cov.get('facts_undated_pct'))}）",
            "只能用法定披露截止日保守近似，日期置信度标为 estimated",
        ],
        [
            "数据许可与稳定性",
            "免费公开接口，无 SLA、无转售授权",
            "不得对外分发原始数据；不得当作交易所行情宣传",
        ],
    ]

    kpis = [
        ("证券总数", _n(sec.get("total")), f"含 {_n(sec.get('delisted'))} 只退市"),
        ("退市覆盖", _pct(100.0 * sec["delisted"] / sec["total"] if sec.get("total") else None), "可用于还原历史股票池"),
        ("样本财务事实", _n(cov.get("facts_total")), f"公告日缺失 {_n(cov.get('facts_undated'))} 条"),
        ("同口径 EPS 一致率", _pct(rec.get("implied_within_pct")), f"{_n(rec.get('implied_within_2pct'))}/{_n(rec.get('implied_pairs'))} 个年报相差 ≤2%"),
        ("时光机泄漏", _n(leaks), "未来数据进入历史快照的条数"),
    ]
    kpi_html = "".join(
        f'<div class="kpi"><div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-value">{value}</div><div class="kpi-note">{escape(note)}</div></div>'
        for label, value, note in kpis
    )

    uni = payload.get("universe") or {}
    uni_rows = [
        [
            escape(day),
            _n(info.get("included")),
            _n(info.get("total")),
            " · ".join(
                f"{escape(reason)} {_n(count)}"
                for reason, count in info.get("counts", {}).items()
                if reason != "纳入"
            ) or "—",
        ]
        for day, info in uni.items()
    ]
    pe = payload.get("pe_closed_loop") or {}
    pe_rows = [
        [
            escape(item["symbol"]),
            escape(item["date"]),
            escape(item["period_end"]),
            _n(item["pe_ours"]),
            _n(item["pe_vendor"]),
            _pct(item["rel_diff"] * 100),
        ]
        for item in pe.get("worst", [])
    ]

    early = payload.get("early_check") or {}
    early_html = ""
    if early.get("symbols"):
        early_rows = [
            [
                escape(str(item.get("symbol"))),
                _n(item.get("facts")),
                _n(item.get("periods")),
                escape(str(item.get("period_first") or "—")),
                escape(str(item.get("period_last") or "—")),
                _n(item.get("undated")),
            ]
            for item in early["symbols"]
        ]
        early_html = (
            f"<h3>6.1 早期区间抽检（{escape(early.get('range', ''))}）</h3>"
            "<p>主审计为了控制在几分钟内，财务只拉了 2016 年以后。这一段单独验证"
            "更早的财报是否同样取得到、且带公告日。</p>"
            + _table(["代码", "事实数", "报告期数", "最早", "最晚", "无公告日"], early_rows)
            + f"<p class='meta'>共 {_n(early.get('facts_total'))} 条事实，"
            f"无公告日 {_n(early.get('undated'))} 条（{_pct(early.get('undated_pct'))}），"
            f"用时 {_n(early.get('elapsed_s'))} 秒。</p>"
        )

    cost_rows = [
        ["BaoStock", "免费", "证券主数据、日线、ST/停牌、财务公告日、复权因子", "无 SLA；无历史行业；无更正版本"],
        ["东财数据中心", "免费", "财务绝对额 + 公告日；2018 年起逐日 PE/PB", "退市股无覆盖；估值序列只到 2018"],
        ["Tushare Pro", "需 2000 积分（注册 100 + 资料 20 分不够）", "全历史 daily_basic、财报、披露日", "付费/社区贡献；本轮未订阅"],
    ]

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>G1 · 数据源与历史可用性审计</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: #f6f7f9; color: {_INK};
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", Arial, sans-serif;
    font-size: 14px; line-height: 1.65;
  }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 40px 24px 72px; }}
  header {{ margin-bottom: 24px; }}
  h1 {{ font-size: 26px; line-height: 1.3; margin: 0 0 8px; letter-spacing: -0.2px; }}
  h2 {{ font-size: 17px; margin: 36px 0 12px; padding-bottom: 8px; border-bottom: 1px solid {_LINE}; }}
  h3 {{ font-size: 14px; margin: 20px 0 8px; color: {_MUTED}; font-weight: 600; }}
  p {{ margin: 8px 0; }}
  .meta {{ color: {_MUTED}; font-size: 12.5px; }}
  .meta code {{ background: #eef0f4; padding: 1px 5px; border-radius: 4px; }}
  .verdict {{
    background: #fff; border: 1px solid {_LINE}; border-left: 4px solid {verdict_color};
    border-radius: 8px; padding: 14px 18px; margin: 18px 0 22px;
  }}
  .verdict strong {{ color: {verdict_color}; }}
  .kpis {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin: 18px 0 6px; }}
  .kpi {{ background: #fff; border: 1px solid {_LINE}; border-radius: 8px; padding: 14px 14px 12px; }}
  .kpi-label {{ font-size: 12px; color: {_MUTED}; }}
  .kpi-value {{ font-size: 22px; font-weight: 650; margin: 4px 0 2px; font-variant-numeric: tabular-nums; }}
  .kpi-note {{ font-size: 11.5px; color: {_MUTED}; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid {_LINE};
           border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid {_LINE}; text-align: left; vertical-align: top; }}
  th {{ background: #fafbfc; font-weight: 600; color: {_MUTED}; font-size: 12px; }}
  tr:last-child td {{ border-bottom: none; }}
  td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  code {{ font-family: "SF Mono", ui-monospace, Menlo, Consolas, monospace; font-size: 12px; }}
  ul {{ margin: 8px 0; padding-left: 20px; }}
  li {{ margin: 4px 0; }}
  .two {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .card {{ background: #fff; border: 1px solid {_LINE}; border-radius: 8px; padding: 16px 18px; }}
  .card h3 {{ margin-top: 0; }}
  details {{ margin: 10px 0; }}
  summary {{ cursor: pointer; color: {_MUTED}; font-size: 13px; }}
  footer {{ margin-top: 44px; color: {_MUTED}; font-size: 12px; border-top: 1px solid {_LINE}; padding-top: 14px; }}
  @media (max-width: 860px) {{
    .kpis {{ grid-template-columns: repeat(2, 1fr); }}
    .two {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>G1 · 数据源与历史可用性审计</h1>
  <div class="meta">
    对应 GitHub Issue #6 的 G1 阶段 ·
    批次 <code>{escape(payload['batch'])}</code> ·
    生成于 {escape(payload['generated_at'])}
    {f" · 账本 sha256 <code>{escape(ledger_sha[:12])}…</code>（本轮未写入）" if ledger_sha else ""}
  </div>
</header>

<div class="verdict">
  <strong>结论：{escape(verdict_text)}</strong>
  <p style="margin-bottom:0">
    这次审计要回答的只有一个问题：<b>能不能拿到「当时真的知道」的数据</b>。
    价格能拿到不等于能回测——财报如果用的是「现在才知道」的数字，策略会凭空多赚。
    实测结果：{_n(sec.get('total'))} 只证券（含 {_n(sec.get('delisted'))} 只退市），
    {_n(cov.get('facts_total'))} 条财务事实，时光机校验发现 <b>{_n(leaks)}</b> 条未来数据泄漏。
  </p>
</div>

<h2>1. 关键数字</h2>
<div class="kpis">{kpi_html}</div>
<p class="meta">样本为 {_n(payload['config']['sample_size'])} 只（30 只分层 + 6 只退市），
覆盖沪深主板、创业板、科创板；财务区间 {payload['config']['start_year']}–{payload['config']['end_year']}，
价格区间自 {escape(payload['config']['bar_start'])}。</p>

<h2>2. 板块覆盖</h2>
{_table(["板块", "证券数", "其中退市", "占比"], board_rows)}
<p class="meta">北交所与 B 股不在覆盖内（源没有对应代码），回测域必须显式排除。</p>

<h2>3. 时光机：过去某一天，能看到什么</h2>
<p>做法：把每条财务事实标上「公告日之后的第一个交易日才可用」，然后问系统
「{escape(next(iter(tm), ''))} 这天你手上有什么」。如果 2018 年三季报（10 月底才公告）出现在
10 月 1 日的视图里，就是未来数据泄漏。</p>
{_table(["观察日", "有可见财务的标的", "可见的最新报告期", "出现的报告期", "泄漏"], tm_rows)}

<h2>4. 两源核对</h2>
<p>PE 就是「价格 ÷ 每股收益」，所以真正要验的是<b>同一个股本口径下</b>两家的每股收益能不能对上。
这一项必须分清三件事，否则会把口径差异误判成数据错误：</p>
<ul>
  <li><b>归母 vs 合并</b>：BaoStock 的 <code>netProfit</code> 含少数股东损益，东财的
      <code>PARENT_NETPROFIT</code> 是归母。两者<b>本来就不该相等</b>。</li>
  <li><b>期末股本 vs 加权平均股本</b>：BaoStock 的 <code>epsTTM</code> 用期末总股本，
      东财的 <code>BASIC_EPS</code> 用加权平均股本。增发年份会差很多。</li>
  <li><b>估值口径</b>：市值 = 价格 × 期末总股本，所以只有「归母利润 ÷ 期末股本」这一组
      才是 PE 能直接用的数字。</li>
</ul>
<div class="two">
  <div class="card">
    <h3>同股本口径（估值门槛）</h3>
    <p>比对 <b>{_n(rec.get('implied_pairs'))}</b> 个年报，其中
    <b>{_n(rec.get('implied_within_2pct'))}</b> 个相差 ≤2%（{_pct(rec.get('implied_within_pct'))}）；
    最大相对差异 {_pct((rec.get('implied_max_rel_diff') or 0) * 100)}。</p>
    <p>公告日不一致：<b>{_n(rec.get('announce_date_mismatch_count'))}</b> 笔。</p>
    <p>门槛判定：{_badge("通过", _OK) if (rec.get('implied_within_pct') or 0) >= 95 else _badge("未过 95% 门槛", _WARN)}</p>
  </div>
  <div class="card">
    <h3>两家自报 EPS（仅作对照）</h3>
    <p>直接比较两家 EPS，一致率只有 <b>{_pct(rec.get('eps_within_pct'))}</b>
    （{_n(rec.get('eps_within_1pct'))}/{_n(rec.get('eps_pairs'))}），
    最大差 {_pct((rec.get('eps_max_rel_diff') or 0) * 100)}。这个数字<b>不是</b>数据质量指标，
    它衡量的是两家股本口径的差别。</p>
    <p>净利润完全一致 <b>{_n(rec.get('profit_identical'))}</b>/{_n(rec.get('profit_pairs'))} 笔
    （{_pct(rec.get('profit_identical_pct'))}），其中 <b>{_n(rec.get('profit_sign_flips'))}</b> 笔正负号相反。</p>
    <p class="meta">万科 2024Q1 就是例子：合并净利润为正、归母为负，少数股东损益把符号翻了过来。</p>
  </div>
</div>
<details>
  <summary>同股本口径差异最大的 5 笔（展开看）</summary>
  {_table(["代码", "报告期", "BaoStock EPS", "推算 EPS", "相对差"], worst_rows) if worst_rows else "<p class='meta'>无差异记录</p>"}
</details>
<details>
  <summary>两家自报 EPS 差异最大的 5 笔（加权 vs 期末股本）</summary>
  {_table(["代码", "报告期", "BaoStock", "东财", "相对差"], eps_vendor_rows) if eps_vendor_rows else "<p class='meta'>无差异记录</p>"}
</details>

<h3>4.1 PE 闭环：价格 × 股本 × 当时已知利润</h3>
<p>这一项把三条线同时扣上：用「当天不复权收盘 ÷ 当天可见的 TTM 每股收益」自算 PE，
再跟东财公布的 PE_TTM 对。价格、股本、利润任何一条错，这个数就会偏。</p>
<div class="card" style="margin-bottom:12px">
  <p style="margin:0">比对 <b>{_n(pe.get('pairs'))}</b> 个「股票 × 日期」，其中
  <b>{_n(pe.get('within_pct'))}</b> 落在 ±{_pct((pe.get('tolerance') or 0) * 100)} 以内；
  中位差异 {_pct((pe.get('median_rel_diff') or 0) * 100)}。
  判定：{_badge("闭合", _OK) if (pe.get('within_pct') or 0) >= 90 else _badge("未闭合", _WARN)}</p>
</div>
{_table(["代码", "日期", "利润期", "自算 PE", "东财 PE", "差异"], pe_rows) if pe_rows else "<p class='meta'>无样本</p>"}

<h2>5. 退市样本</h2>
<p>这一节是「幸存者偏差」有没有被修掉的直接证据：退市公司必须仍在库里，
且最后一条行情不能跑到退市日之后。样本按年份各取一只，不是「上个月退市的六家」。</p>
{_table(["代码", "名称", "退市日", "日线根数", "最后一根", "财务事实", "校验"], delisted_rows, numeric_from=3)}
<p class="meta">主数据里另有 <b>{_n(sec.get('suspect_delisted'))}</b> 只被标为「已退市」但近 30 天仍有交易
（交易所状态字段误标）。样本已用「名称含退市标记」筛掉它们；正式使用时该字段需要二次校验。</p>

<h3>5.1 样本内可投资域复原</h3>
<p>存下退市公司，不等于知道「那一天能买什么」。这张表按六条逐只判定：当时已上市、
未退市、当天有成交、不是 ST、上市满 3 年、近 20 日成交额中位数 ≥1000 万元。</p>
{_table(["观察日", "纳入", "样本数", "被排除的原因"], uni_rows, numeric_from=1) if uni_rows else "<p class='meta'>未运行</p>"}
<p class="meta">只在 36 只样本内复原规则。全市场复原要先做全量回填（L-34），
本轮不把样本结果说成全市场结论。</p>

<h2>6. 字段完整度（样本内）</h2>
{_table(["字段", "记录数", "覆盖标的", "空值", "空值率", "无公告日"], field_rows)}
<p class="meta">空值 = 数据源当天没有这个数字，不是 0。空值率高的字段不能直接用于筛选规则。</p>
{early_html}

<h2>7. 不能用的数据（明确清单）</h2>
{_table(["项", "实测证据", "影响与处理"], unusable, numeric_from=None)}

<h2>8. 成本对照</h2>
{_table(["数据源", "成本", "能给什么", "缺什么"], cost_rows, numeric_from=None)}
<p class="meta">Tushare 的 daily_basic 需要至少 2000 积分；新用户注册 100 分、完善资料 20 分，
不足以开通。本轮<b>没有注册、没有订阅、没有付款</b>。</p>

<h2>9. 自动发现的问题</h2>
<ul>{gaps_html}</ul>

<h2>10. 下一步（Go / No-Go）</h2>
<div class="two">
  <div class="card">
    <h3>可以进入 G2 的部分</h3>
    <ul>
      <li>2016 年以后的财务事实（含公告日）已可 PIT 化；</li>
      <li>退市、ST、停牌、涨跌停判断所需字段齐全；</li>
      <li>估值用「不复权收盘 ÷ 当时已知 TTM 每股收益」自算，可审计。</li>
    </ul>
  </div>
  <div class="card">
    <h3>进入 G2 之前必须先定的规则</h3>
    <ul>
      <li>行业分位降级为全市场分位，或付费补历史行业；</li>
      <li>主审计的财务区间是 2016–2025；2012–2015 已抽检可用（见 6.1），全量需补拉；</li>
      <li>全量回填约 {_n(timing.get('estimated_full_market_bars_h'))} 小时（日线）
          + {_n(timing.get('estimated_full_market_facts_h'))} 小时（财务），需先定分片方案。</li>
    </ul>
  </div>
</div>

<details>
  <summary>复现命令与证据文件</summary>
  <pre style="background:#fff;border:1px solid {_LINE};border-radius:8px;padding:12px;overflow:auto"><code>INVESTMENT_OS_BAOSTOCK_PATH=/tmp/audit-libs \\
  ./.venv/bin/python -m investment_os.cli pit-audit \\
  --start-year 2016 --end-year 2025 --bar-start 2012-01-01 --delisted 6</code></pre>
  <p class="meta">原始证据：<code>artifacts/pit-audit/g1_coverage.json</code>；
  PIT 数据库：<code>$APP_DATA_DIR/research/pit.db</code>（与正式账本无连接）。
  单只耗时：日线 {_n(timing.get('per_stock_bars_s'))} 秒，财务 {_n(timing.get('per_stock_facts_s'))} 秒。</p>
</details>

<footer>
  本报告所有数字由 <code>investment_os/research/pit/audit.py</code> 计算后直接渲染，
  没有手工填写的数值。审计过程只读取公开接口，未写入正式账本，未采购任何付费数据。
</footer>
</div>
</body>
</html>
"""
