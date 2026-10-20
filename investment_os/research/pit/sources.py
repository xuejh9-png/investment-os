"""Adapters for the two free sources that survived the G1 probe.

BaoStock (``baostock``) is the primary source because it is the only free option found
that ships all four things a survivorship-free backtest needs at once:

* a security master with **IPO date, delisting date and status** (5,563 stocks, incl. 339
  delisted), so a 2018 universe is not built from 2026 survivors;
* daily bars going back to 1990 with ``tradestatus`` (suspension) and ``isST`` per day;
* quarterly fundamentals stamped with ``pubDate`` — the **actual announcement date**;
* adjustment factors and dividend records.

EastMoney's datacenter is the secondary source: absolute cash-flow and profit figures
with ``NOTICE_DATE``, used to cross-check BaoStock's numbers. It has no delisted coverage
and its per-date valuation series only starts in 2018, so it cannot be the primary source
for a 2012–2025 study.

Neither source is an exchange feed, neither has an SLA, and neither is licensed for
redistribution. That is a G1 finding, not a footnote: see ``docs/G1_DATA_SOURCE_AUDIT.html``.
"""

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from typing import Any, Iterable

import requests

SOURCE_BAOSTOCK = "baostock"
SOURCE_EASTMONEY = "东财数据中心"

_EM_BASE = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_EM_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) InvestmentOS-Research/1.0"
    )
}


class SourceUnavailable(RuntimeError):
    """Raised when a source cannot be reached or its library is missing."""


def _to_float(raw: Any) -> float | None:
    """Empty strings are unknown, not zero — this is the whole contract."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _to_int(raw: Any) -> int | None:
    value = _to_float(raw)
    return None if value is None else int(value)


def classify_board(symbol: str) -> str:
    if symbol.startswith(("sh.688", "sh.689")):  # 689 = STAR-market CDR
        return "科创板"
    if symbol.startswith("sz.30"):
        return "创业板"
    if symbol.startswith(("sh.60", "sz.00")):
        return "主板"
    return "其他"


@dataclass
class Fact:
    period_end: str
    field: str
    value: float | None
    unit: str
    announced_at: str | None = None

    def as_dict(self) -> dict:
        return {
            "period_end": self.period_end,
            "field": self.field,
            "value": self.value,
            "unit": self.unit,
            "announced_at": self.announced_at,
        }


class BaoStockSource:
    """Thin wrapper; the library is optional so the desktop build is unaffected."""

    name = SOURCE_BAOSTOCK

    def __init__(self, pause: float = 0.05) -> None:
        self.pause = pause
        self._bs = None

    # ------------------------------------------------------------- lifecycle
    def _import(self):
        if self._bs is not None:
            return self._bs
        lib_path = os.getenv("INVESTMENT_OS_BAOSTOCK_PATH")
        if lib_path and lib_path not in sys.path:
            sys.path.insert(0, lib_path)
        try:
            import baostock as bs  # type: ignore
        except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent
            raise SourceUnavailable(
                "未安装 baostock。G1 审计需要它；请 `pip install baostock` 或把安装目录写入 "
                "INVESTMENT_OS_BAOSTOCK_PATH。它不是桌面运行时依赖。"
            ) from exc
        self._bs = bs
        return bs

    def __enter__(self) -> "BaoStockSource":
        bs = self._import()
        result = bs.login()
        if result.error_code != "0":
            raise SourceUnavailable(f"baostock 登录失败: {result.error_msg}")
        return self

    def __exit__(self, *exc: Any) -> None:
        if self._bs is not None:
            self._bs.logout()

    # ---------------------------------------------------------------- reads
    def _collect(self, rs) -> list[list[str]]:
        rows: list[list[str]] = []
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        return rows

    def securities(self) -> list[dict]:
        bs = self._import()
        rs = bs.query_stock_basic()
        rows = self._collect(rs)
        out: list[dict] = []
        for row in rows:
            code, name, ipo, out_date, kind, status = row[:6]
            if kind != "1":  # 1 = 股票, 2 = 指数, 3 = 其他
                continue
            out.append(
                {
                    "symbol": code,
                    "name": name,
                    "exchange": code.split(".")[0],
                    "board": classify_board(code),
                    "ipo_date": ipo or None,
                    "out_date": out_date or None,
                    "is_delisted": status == "0",
                }
            )
        return out

    def bars(self, symbol: str, start: str, end: str) -> list[dict]:
        bs = self._import()
        fields = "date,close,volume,amount,tradestatus,isST"
        rs = bs.query_history_k_data_plus(
            symbol, fields, start_date=start, end_date=end,
            frequency="d", adjustflag="3",  # 3 = 不复权, on purpose
        )
        if rs.error_code != "0":
            raise SourceUnavailable(f"{symbol} 日线拉取失败: {rs.error_msg}")
        out = []
        for row in self._collect(rs):
            date, close, volume, amount, tradestatus, is_st = row[:6]
            out.append(
                {
                    "date": date,
                    "close": _to_float(close),
                    "volume": _to_float(volume),
                    "amount": _to_float(amount),
                    "tradestatus": _to_int(tradestatus),
                    "is_st": _to_int(is_st),
                }
            )
        if self.pause:
            time.sleep(self.pause)
        return out

    def index_bars(self, symbol: str, start: str, end: str) -> list[dict]:
        bs = self._import()
        rs = bs.query_history_k_data_plus(
            symbol, "date,close", start_date=start, end_date=end,
            frequency="d", adjustflag="3",
        )
        if rs.error_code != "0":
            raise SourceUnavailable(f"{symbol} 指数拉取失败: {rs.error_msg}")
        return [
            {"date": row[0], "close": _to_float(row[1])} for row in self._collect(rs)
        ]

    def industry_snapshot(self) -> list[dict]:
        """Current CSRC industry labels — a snapshot, not a history. Used to *prove* the gap."""
        bs = self._import()
        rs = bs.query_stock_industry()
        return [dict(zip(rs.fields, row)) for row in self._collect(rs)]

    def facts(self, symbol: str, start_year: int, end_year: int) -> list[Fact]:
        """Quarterly fundamentals stamped with the real announcement date."""
        bs = self._import()
        out: list[Fact] = []
        for year in range(start_year, end_year + 1):
            for quarter in (1, 2, 3, 4):
                out.extend(self._profit_facts(symbol, year, quarter))
                out.extend(self._cashflow_facts(symbol, year, quarter))
                out.extend(self._balance_facts(symbol, year, quarter))
                if self.pause:
                    time.sleep(self.pause)
        return out

    def _profit_facts(self, symbol: str, year: int, quarter: int) -> list[Fact]:
        bs = self._import()
        rs = bs.query_profit_data(code=symbol, year=year, quarter=quarter)
        out: list[Fact] = []
        for row in self._collect(rs):
            values = dict(zip(rs.fields, row))
            period_end = values.get("statDate") or ""
            announced = values.get("pubDate") or None
            if not period_end:
                continue
            for field, column, unit in (
                ("net_profit", "netProfit", "元"),
                ("eps_ttm", "epsTTM", "元/股"),
                ("total_share", "totalShare", "股"),
                ("roe_avg", "roeAvg", "比率"),
                ("net_margin", "npMargin", "比率"),
                ("gross_margin", "gpMargin", "比率"),
                ("main_revenue", "MBRevenue", "元"),
            ):
                if column not in values:
                    continue
                # A field present but empty means "the vendor has no number", which is
                # exactly what NULL is for. Only a missing column is skipped entirely.
                out.append(Fact(period_end, field, _to_float(values[column]), unit, announced))
        return out

    def _cashflow_facts(self, symbol: str, year: int, quarter: int) -> list[Fact]:
        bs = self._import()
        rs = bs.query_cash_flow_data(code=symbol, year=year, quarter=quarter)
        out: list[Fact] = []
        for row in self._collect(rs):
            values = dict(zip(rs.fields, row))
            period_end = values.get("statDate") or ""
            announced = values.get("pubDate") or None
            if not period_end:
                continue
            for field, column in (("cfo_to_np", "CFOToNP"), ("cfo_to_or", "CFOToOR")):
                if column not in values:
                    continue
                out.append(
                    Fact(period_end, field, _to_float(values[column]), "比率", announced)
                )
        return out

    def _balance_facts(self, symbol: str, year: int, quarter: int) -> list[Fact]:
        bs = self._import()
        rs = bs.query_balance_data(code=symbol, year=year, quarter=quarter)
        out: list[Fact] = []
        for row in self._collect(rs):
            values = dict(zip(rs.fields, row))
            period_end = values.get("statDate") or ""
            announced = values.get("pubDate") or None
            if not period_end:
                continue
            for field, column in (("liability_to_asset", "liabilityToAsset"), ("current_ratio", "currentRatio")):
                if column not in values:
                    continue
                out.append(
                    Fact(period_end, field, _to_float(values[column]), "比率", announced)
                )
        return out


class EastmoneySource:
    """Datacenter endpoints; used for absolute amounts and as a disclosure-date check."""

    name = SOURCE_EASTMONEY

    def __init__(self, timeout: float = 20.0, pause: float = 0.05) -> None:
        self.timeout = timeout
        self.pause = pause
        self._session = requests.Session()
        self._session.headers.update(_EM_HEADERS)

    def _query(self, **params: Any) -> list[dict]:
        rows: list[dict] = []
        page = 1
        while True:
            try:
                response = self._session.get(
                    _EM_BASE, params={**params, "pageNumber": page, "pageSize": 500},
                    timeout=self.timeout,
                )
                response.raise_for_status()
                payload = response.json()
            except (requests.RequestException, ValueError) as exc:
                raise SourceUnavailable(f"东财接口失败: {exc}") from exc
            result = payload.get("result") or {}
            batch = result.get("data") or []
            rows.extend(batch)
            pages = result.get("pages") or 0
            if page >= pages or not batch:
                break
            page += 1
            if self.pause:
                time.sleep(self.pause)
        return rows

    def profit_facts(self, code: str) -> list[dict]:
        rows = self._query(
            reportName="RPT_LICO_FN_CPD",
            columns=(
                "SECURITY_CODE,SECURITY_NAME_ABBR,REPORTDATE,NOTICE_DATE,"
                "BASIC_EPS,PARENT_NETPROFIT,WEIGHTAVG_ROE,TOTAL_OPERATE_INCOME"
            ),
            filter=f'(SECURITY_CODE="{code}")',
            sortColumns="REPORTDATE",
            sortTypes="-1",
        )
        return rows

    def cashflow_facts(self, code: str) -> list[dict]:
        rows = self._query(
            reportName="RPT_DMSK_FN_CASHFLOW",
            columns="SECURITY_CODE,REPORT_DATE,NOTICE_DATE,NETCASH_OPERATE",
            filter=f'(SECURITY_CODE="{code}")',
            sortColumns="REPORT_DATE",
            sortTypes="-1",
        )
        return rows

    def valuation_series(self, code: str, start: str, end: str) -> list[dict]:
        """Daily PE/PB history — probe confirmed it only covers 2018 onwards."""
        return self._query(
            reportName="RPT_VALUEANALYSIS_DET",
            columns="SECURITY_CODE,TRADE_DATE,PE_TTM,PB_MRQ,TOTAL_MARKET_CAP,CLOSE_PRICE",
            filter=(
                f'(SECURITY_CODE="{code}")'
                f"(TRADE_DATE>='{start}')(TRADE_DATE<='{end}')"
            ),
            sortColumns="TRADE_DATE",
            sortTypes="1",
        )

    def valuation_depth(self, code: str = "600519", years: Iterable[int] = range(2010, 2027)) -> dict:
        """Earliest year the per-date valuation series actually answers for.

        This is measured rather than documented: the endpoint returns HTTP 200 with an
        empty result for older dates, which is exactly the kind of silence that turns
        into a fake "no data = cheap" screen if nobody checks.
        """
        first_year = None
        for year in sorted(years):
            rows = self.valuation_series(code, f"{year}-06-01", f"{year}-06-10")
            if rows:
                first_year = year
                break
        latest = self.valuation_series(code, "2026-01-01", "2026-12-31")
        return {
            "probe_code": code,
            "first_year_with_rows": first_year,
            "rows_in_2026": len(latest),
        }
