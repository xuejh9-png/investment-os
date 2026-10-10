from __future__ import annotations

import json
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from investment_os.ai.service import AIResearchService
from investment_os.config import ROOT, settings
from investment_os.data.providers import AkshareQuoteProvider, OfflineQuoteProvider
from investment_os.data.service import refresh_quotes
from investment_os.monitoring.rules import scan_risks
from investment_os.portfolio.calculator import calculate_portfolio
from investment_os.portfolio.performance import max_drawdown, time_weighted_return
from investment_os.seed import seed_database
from investment_os.storage.repository import Repository, utc_now

st.set_page_config(page_title="Investment OS", page_icon="◫", layout="wide")

st.markdown(
    """
    <style>
      .block-container {padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1500px;}
      [data-testid="stMetric"] {background:#F7F8FA; border:1px solid #E7E9EE; padding:14px; border-radius:10px;}
      .ios-note {padding:.8rem 1rem; border-left:4px solid #D49A24; background:#FFF8E7; border-radius:4px;}
      .ios-ok {padding:.8rem 1rem; border-left:4px solid #2F855A; background:#F0FFF4; border-radius:4px;}
      .ios-bad {padding:.8rem 1rem; border-left:4px solid #C53030; background:#FFF5F5; border-radius:4px;}
      .muted {color:#667085; font-size:.9rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_repo(db_path: str) -> Repository:
    repo = Repository(db_path)
    seed_database(repo)
    return repo


repo = get_repo(str(settings.database_path))


def money(value: float | None) -> str:
    return "无法计算" if value is None else f"¥{value:,.2f}"


def dataframe(rows: list[dict], *, column_config: dict | None = None) -> None:
    if rows:
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, column_config=column_config)
    else:
        st.info("暂无记录。")


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def get_portfolio() -> dict:
    return calculate_portfolio(repo, stale_after_days=settings.quote_stale_after_days)


def render_overview() -> None:
    page_header("总览", "只显示已核实账户；约 15 万元总投资资产中的未核实部分不计入账本。")
    portfolio = get_portfolio()
    positions = portfolio["positions"]
    cols = st.columns(4)
    cols[0].metric("已确认总资产", money(portfolio["confirmed_total_assets"]))
    cols[1].metric("已确认证券市值", money(portfolio["confirmed_security_value"]))
    cols[2].metric("已确认账户现金", money(portfolio["confirmed_cash"]))
    ratio = portfolio["confirmed_cash"] / portfolio["confirmed_total_assets"] if portfolio["confirmed_total_assets"] else 0
    cols[3].metric("已确认现金比例", f"{ratio:.1%}")
    st.markdown(
        '<div class="ios-note"><b>待确认：</b>当前截图账户约 4.06 万元。其余投资资产的位置、余额和流水未知，系统没有创建虚构账户；完整历史收益率和最大回撤因此不适用。</div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.35, 1])
    with left:
        st.subheader("已确认资产构成")
        chart_rows = [{"标的": p["name"], "金额": p["market_value"] or 0} for p in positions]
        if portfolio["confirmed_cash"]:
            chart_rows.append({"标的": "现金", "金额": portfolio["confirmed_cash"]})
        if chart_rows:
            fig = px.pie(pd.DataFrame(chart_rows), names="标的", values="金额", hole=.58)
            fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10), legend_orientation="h")
            st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("数据健康")
        jobs = repo.list_job_runs(limit=5)
        if not jobs:
            st.warning("尚未执行行情刷新。历史截图不是实时行情。")
        for job in jobs:
            icon = "✅" if job["status"] == "success" else "⚠️" if job["status"] == "partial" else "❌"
            st.write(f"{icon} {job['job_name']} · {job['status']} · 数据日 {job['data_date'] or '未知'}")
            message = job["message"] or ""
            st.caption(message if len(message) <= 180 else message[:180] + "…（完整错误见设置与健康）")
        stale = [p for p in positions if p["stale"]]
        if stale:
            st.error(f"{len(stale)} 项持仓报价过期或仅来自历史快照。")

    st.subheader("需要处理")
    unread = [row for row in repo.list_alerts() if row["status"] == "unread"]
    events = [row for row in repo.list_disclosures() if not row["acknowledged"]]
    a, b, c = st.columns(3)
    a.metric("未读预警", len(unread))
    b.metric("未确认公告", len(events))
    c.metric("AI 本月估算费用", money(repo.monthly_ai_cost()))


def transaction_form(existing: dict | None = None) -> None:
    accounts = repo.list_accounts()
    if not accounts:
        st.warning("请先创建账户。")
        return
    with st.form(f"transaction-{existing['id'] if existing else 'new'}"):
        c1, c2, c3 = st.columns(3)
        account_names = [row["name"] for row in accounts]
        default_account = account_names.index(existing["account"]) if existing and existing["account"] in account_names else 0
        account = c1.selectbox("账户", account_names, index=default_account)
        tx_types = ["BUY", "SELL", "FEE", "DIVIDEND", "DEPOSIT", "WITHDRAWAL", "TRANSFER_IN", "TRANSFER_OUT"]
        tx_type = c2.selectbox("类型", tx_types, index=tx_types.index(existing["type"]) if existing else 0)
        occurred_at = c3.text_input("发生时间（ISO 8601）", value=existing["occurred_at"] if existing else datetime.now().astimezone().isoformat(timespec="seconds"))
        c1, c2, c3, c4 = st.columns(4)
        symbol = c1.text_input("证券代码（资金类可空）", value=(existing or {}).get("symbol") or "")
        name = c2.text_input("名称", value=(existing or {}).get("name") or "")
        quantity = c3.number_input("数量", min_value=0.0, value=float((existing or {}).get("quantity") or 0), step=100.0)
        price = c4.number_input("成交价", min_value=0.0, value=float((existing or {}).get("price") or 0), step=0.01)
        c1, c2, c3, c4 = st.columns(4)
        amount = c1.number_input("资金金额", min_value=0.0, value=float((existing or {}).get("amount") or 0), step=100.0)
        fee = c2.number_input("手续费", min_value=0.0, value=float((existing or {}).get("fee") or 0), step=0.01)
        tax = c3.number_input("税费", min_value=0.0, value=float((existing or {}).get("tax") or 0), step=0.01)
        transfer_ref = c4.text_input("转账关联编号", value=(existing or {}).get("transfer_ref") or "")
        external_id = st.text_input(
            "唯一流水号（券商流水号或自定义）",
            value=(existing or {}).get("external_id") or f"manual-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        )
        note = st.text_input("备注", value=(existing or {}).get("note") or "")
        submitted = st.form_submit_button("保存修改" if existing else "新增流水", type="primary")
    if submitted:
        payload = {
            "external_id": external_id, "occurred_at": occurred_at, "account": account,
            "type": tx_type, "symbol": symbol, "name": name, "market": "CN",
            "quantity": quantity or None, "price": price or None, "amount": amount or None,
            "fee": fee, "tax": tax, "currency": "CNY", "transfer_ref": transfer_ref,
            "source": "manual", "note": note,
        }
        try:
            if existing:
                repo.update_transaction(existing["id"], payload)
                st.success("交易流水已修改。")
            else:
                created, message = repo.add_transaction(payload)
                st.success(message) if created else st.warning(message)
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def render_portfolio() -> None:
    page_header("持仓与收益", "平均成本法；截图快照与完整交易流水严格分离。")
    portfolio = get_portfolio()
    positions = portfolio["positions"]
    display = []
    for row in positions:
        display.append({
            "账户": row["account"], "代码": row["symbol"], "名称": row["name"],
            "数量": row["quantity"], "平均成本": row["average_cost"], "标记价格": row["mark_price"],
            "市值": row["market_value"], "未实现盈亏": row["unrealized_pnl"], "已实现盈亏": row["realized_pnl"],
            "估值日期": row["valuation_date"], "来源": row["price_source"], "数据状态": "过期/历史" if row["stale"] else "有效日线",
        })
    dataframe(display)
    st.caption("截图成本根据“截图市值 − 截图浮动盈亏”推导，仅用于基线快照；没有伪造买入交易。")
    account_rows = []
    for account in repo.list_accounts():
        account_positions = [p for p in positions if p["account_id"] == account["id"]]
        cash_row = next((c for c in portfolio["cash_by_account"] if c["account"] == account["name"]), None)
        securities = sum(p["market_value"] or 0 for p in account_positions)
        known_cash = cash_row["cash"] if cash_row and cash_row["verified"] else None
        account_rows.append({
            "账户": account["name"], "证券市值": securities,
            "可用现金": known_cash, "账户总资产": securities + known_cash if known_cash is not None else None,
            "现金核实状态": "已核实" if known_cash is not None else "待核实",
        })
    st.markdown("#### 账户拆分")
    dataframe(account_rows)

    st.subheader("历史绩效")
    scopes = [row["account_scope"] for row in repo.query("SELECT DISTINCT account_scope FROM nav_history ORDER BY account_scope")]
    scope = st.selectbox("净值范围", scopes) if scopes else None
    nav = repo.query("SELECT * FROM nav_history WHERE account_scope=? ORDER BY data_date", (scope,)) if scope else []
    if len(nav) < 2:
        st.info("完整净值和资金流历史不足：不计算总账户历史收益率或最大回撤。")
    else:
        twr = time_weighted_return(nav)
        drawdown = max_drawdown(row["nav"] for row in nav)
        c1, c2 = st.columns(2)
        c1.metric("资金流调整收益率（TWR）", f"{twr:.2%}" if twr is not None else "无法计算")
        c2.metric("最大回撤", f"{drawdown:.2%}" if drawdown is not None else "无法计算")
        st.line_chart(pd.DataFrame(nav).set_index("data_date")["nav"])
    with st.expander("导入完整净值与外部资金流 CSV"):
        nav_file = st.file_uploader("净值 CSV", type="csv", key="nav-upload")
        st.caption("模板见 examples/nav_history.csv。每个 scope 必须使用一致口径，外部入金填正数、出金填负数。")
        if nav_file and st.button("导入净值历史"):
            try:
                result = repo.import_nav_csv(nav_file.getvalue())
                st.success(f"已写入或更新 {result['written']} 条净值。")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    st.subheader("交易账本")
    entry, import_tab, edit_tab = st.tabs(["手工新增", "CSV 导入", "修改流水"])
    with entry:
        transaction_form()
    with import_tab:
        uploaded = st.file_uploader("选择 UTF-8 CSV", type="csv")
        st.caption("字段模板见 examples/transactions.csv；external_id 用于阻止重复入账。")
        if uploaded and st.button("校验并导入", type="primary"):
            result = repo.import_transactions_csv(uploaded.getvalue())
            if result["errors"]:
                st.error("\n".join(result["errors"]))
            st.success(f"新增 {result['imported']} 条，跳过重复 {result['duplicates']} 条。")
    with edit_tab:
        transactions = repo.list_transactions()
        if transactions:
            selected_id = st.selectbox("选择流水", [row["id"] for row in transactions], format_func=lambda value: next(f"#{r['id']} {r['occurred_at']} {r['type']} {r.get('symbol') or ''}" for r in transactions if r["id"] == value))
            transaction_form(next(row for row in transactions if row["id"] == selected_id))
        else:
            st.info("暂无可修改流水。")
    dataframe(repo.list_transactions())


def render_research() -> None:
    page_header("观察池与研究", "观察池不是持仓；研究结论区分事实、推断和假设，并保留全部版本。")
    watchlist = repo.list_watchlist()
    st.subheader("观察池")
    dataframe(watchlist)
    with st.expander("添加观察标的", expanded=False):
        with st.form("watchlist-add"):
            c1, c2, c3 = st.columns(3)
            symbol = c1.text_input("证券代码")
            name = c2.text_input("名称")
            asset_type = c3.selectbox("类型", ["stock", "etf"])
            theme = st.text_input("行业/主题")
            submitted = st.form_submit_button("添加")
        if submitted:
            if symbol and name and repo.add_watchlist(symbol.strip(), name.strip(), "CN", asset_type=asset_type, theme=theme):
                st.success("已添加。")
                st.rerun()
            else:
                st.warning("代码/名称不能为空，或该代码已存在。")

    st.subheader("研究卡")
    if not watchlist:
        st.info("先添加观察标的。")
        return
    selected = st.selectbox("研究标的", [row["symbol"] for row in watchlist], format_func=lambda value: next(f"{r['symbol']} · {r['name']}" for r in watchlist if r["symbol"] == value))
    history = repo.list_research(selected)
    if history:
        latest = history[0]
        st.markdown(f"**当前版本 v{latest['version']} · {latest['fact_inference_assumption']}**")
        st.write(latest["thesis"])
        with st.expander("查看情景、证据与历史版本"):
            dataframe(history)
    else:
        st.info("该标的尚无研究卡。")
    with st.form("research-card"):
        classification = st.selectbox("内容性质", ["已核实事实", "基于事实的推断", "待核实假设"])
        thesis = st.text_area("投资假设（必填）")
        valuation = st.text_input("估值方式")
        c1, c2, c3 = st.columns(3)
        bear = c1.text_area("悲观情景")
        base = c2.text_area("基准情景")
        bull = c3.text_area("乐观情景")
        catalysts = st.text_area("潜在催化")
        risks = st.text_area("主要风险")
        evidence = st.text_area("证据链接（每行一个；请在链接对应材料中核对发布时间）")
        questions = st.text_area("待确认问题")
        invalidation = st.text_area("失效条件")
        review_date = st.date_input("下次检查日期", value=date.today())
        submitted = st.form_submit_button("保存为新版本", type="primary")
    if submitted:
        if not thesis.strip():
            st.error("投资假设不能为空。")
        else:
            repo.add_research_thesis(
                selected, thesis=thesis, valuation_method=valuation, bear_case=bear,
                base_case=base, bull_case=bull, catalysts=catalysts, risks=risks,
                evidence=evidence, questions=questions, invalidation_conditions=invalidation,
                next_review_date=review_date.isoformat(), fact_inference_assumption=classification,
            )
            st.success("已保存新版本，旧版本仍保留。")
            st.rerun()


def render_events() -> None:
    page_header("事件与预警", "公告只保存来源和时间；重复事件不会反复入库或报警。AI 结果不是交易指令。")
    with st.expander("手工导入公告链接", expanded=False):
        with st.form("disclosure-add"):
            c1, c2 = st.columns(2)
            symbol = c1.text_input("证券代码")
            importance = c2.selectbox("重要性", ["normal", "major"])
            title = st.text_input("公告标题")
            url = st.text_input("原始 URL")
            published = st.text_input("公告发布时间（ISO 8601，可空）")
            content = st.text_area("原始文字摘录（可空，不要粘贴未经授权的全文）")
            submitted = st.form_submit_button("保存公告")
        if submitted:
            if not symbol or not title or not url:
                st.error("证券代码、标题和 URL 必填。")
            else:
                created, _ = repo.add_disclosure(
                    symbol=symbol, title=title, source_url=url, published_at=published or None,
                    fetched_at=utc_now(), source="manual_url", content=content or None,
                    importance=importance, validation_status="user_supplied_pending_verification",
                )
                st.success("已保存。" if created else "相同公告已存在，未重复写入。")
                st.rerun()

    disclosures = repo.list_disclosures()
    st.subheader("公告与事件")
    dataframe(disclosures)
    if disclosures:
        selected_id = st.selectbox("选择事件进行研究", [row["id"] for row in disclosures], format_func=lambda value: next(f"#{r['id']} {r['symbol']} · {r['title']}" for r in disclosures if r["id"] == value))
        selected = next(row for row in disclosures if row["id"] == selected_id)
        ai = AIResearchService(repo, settings)
        c1, c2 = st.columns(2)
        if c1.button("运行 AI 研究", disabled=not ai.enabled(), type="primary"):
            with st.spinner("分析并独立复核中…"):
                result = ai.process(selected)
            st.write(result)
        if c2.button("运行显著标记的模拟链路"):
            result = ai.process(selected, simulate=True)
            st.write(result)
        if not ai.enabled():
            st.caption("未配置 API 密钥或模型名；真实 AI 调用已禁用，模拟记录不会进入正式事实。")

    st.subheader("规则预警")
    if st.button("立即执行风险扫描"):
        result = scan_risks(repo, get_portfolio())
        st.success(f"新增 {result['created']} 条去重预警。")
        st.rerun()
    alerts = repo.list_alerts()
    unread_ids = [row["id"] for row in alerts if row["status"] == "unread"]
    if unread_ids:
        selected_alert = st.selectbox("标记已读", unread_ids)
        if st.button("确认已读"):
            repo.mark_alert_read(selected_alert)
            st.rerun()
    dataframe(alerts)
    st.subheader("AI 研究与复核记录")
    dataframe(repo.list_ai_runs())


def render_settings() -> None:
    page_header("设置与健康", "配置、数据源状态、费用、备份和导出。")
    st.subheader("行情刷新")
    mode = st.radio("数据源", ["AKShare 公开日线（研究用途）", "离线演示 fixture"], horizontal=True)
    st.caption("AKShare 接口依赖上游网页，可能变化或移除；结果尚未与交易所逐笔对账，不应视为交易级实时行情。")
    if st.button("手动刷新日线", type="primary"):
        provider = (
            AkshareQuoteProvider() if mode.startswith("AKShare")
            else OfflineQuoteProvider(ROOT / "data" / "fixtures" / "offline_quotes.csv")
        )
        with st.spinner("正在刷新…"):
            result = refresh_quotes(
                repo, repo.list_watchlist(), provider,
                offline_fixture=ROOT / "data" / "fixtures" / "offline_quotes.csv",
                allow_offline_fallback=mode.startswith("AKShare"),
            )
        if result["status"] == "success":
            st.success(result)
        else:
            st.warning(result)
    dataframe(repo.list_job_runs())

    st.subheader("AI 配置与预算")
    ai = AIResearchService(repo, settings)
    c1, c2, c3 = st.columns(3)
    c1.metric("真实模型", "已配置" if ai.enabled() else "未配置")
    c2.metric("月度预算", money(settings.ai_monthly_budget_cny))
    c3.metric("本月估算支出", money(repo.monthly_ai_cost()))
    st.caption("模型名、接口地址和当前供应商价格全部来自 .env；未配置单价时费用显示 0，不代表供应商免费。")

    st.subheader("账户")
    dataframe(repo.list_accounts())
    with st.expander("新增账户"):
        with st.form("account-add"):
            c1, c2 = st.columns(2)
            name = c1.text_input("账户名")
            kind = c2.selectbox("类型", ["brokerage", "bank", "cash"])
            opening = st.number_input("已核实期初现金", min_value=0.0, step=100.0)
            verified = st.checkbox("现金已核实")
            submitted = st.form_submit_button("创建账户")
        if submitted:
            try:
                repo.add_account(name, kind, "CNY", opening if verified else None, date.today().isoformat(), verified)
                st.success("账户已创建。")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    st.subheader("本地数据导出与备份")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    export_path = ROOT / "data" / "exports" / f"investment-os-{stamp}.zip"
    if st.button("生成全部 CSV 导出包"):
        repo.export_zip(export_path)
        st.session_state["export_path"] = str(export_path)
    if st.session_state.get("export_path"):
        path = Path(st.session_state["export_path"])
        if path.exists():
            st.download_button("下载导出包", path.read_bytes(), file_name=path.name, mime="application/zip")
    backup_path = ROOT / "data" / "backups" / f"investment-os-{stamp}.db"
    if st.button("创建本地数据库备份"):
        repo.backup(backup_path)
        st.success(f"已备份到 {backup_path}")
    uploaded = st.file_uploader("恢复数据库（会覆盖当前本地数据，请先备份）", type="db")
    confirm = st.checkbox("我确认恢复操作会覆盖当前数据库")
    if uploaded and confirm and st.button("验证并恢复"):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as handle:
            handle.write(uploaded.getvalue())
            temp_path = Path(handle.name)
        try:
            repo.backup(ROOT / "data" / "backups" / f"pre-restore-{stamp}.db")
            repo.restore(temp_path)
            st.success("恢复完成；恢复前版本已自动备份。")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))
        finally:
            temp_path.unlink(missing_ok=True)


def main() -> None:
    with st.sidebar:
        st.header("Investment OS")
        st.caption("本地投资研究与日频监控")
        page = st.radio(
            "导航",
            ["总览", "持仓与收益", "观察池与研究", "事件与预警", "设置与健康"],
            label_visibility="collapsed",
        )
        st.divider()
        st.caption("不预测股价 · 不自动交易 · 数据可追溯")

    if page == "总览":
        render_overview()
    elif page == "持仓与收益":
        render_portfolio()
    elif page == "观察池与研究":
        render_research()
    elif page == "事件与预警":
        render_events()
    else:
        render_settings()


if __name__ == "__main__":
    main()
