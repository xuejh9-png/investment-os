"""WP1 verification: official announcement dates, filing text, and unit checks.

Everything here is **read-only** with respect to ``pit.db`` and the real ledger. The module
exists because two third-party vendors agreeing with each other is not evidence: the date
of a filing has to come from the disclosure platform, and the number has to come from the
filing itself.

Two independent checks live here:

``date_check``
    Compares every annual ``announced_at`` stored in ``pit.db`` with the announcement date
    published by cninfo (巨潮资讯, the official disclosure platform).

``filing_check``
    Parses an original filing (PDF) and compares 归母净利润 / 基本每股收益 / 经营现金流 /
    总股本 against what ``pit.db`` stored. The unit printed in the filing is captured,
    because 中国石油 reports in 百万元 while 贵州茅台 reports in 元 — mixing them silently
    produces a 1,000,000× error.

Network notes (2026-11-05, this machine): cninfo's *query* API is reachable but its PDF
host ``static.cninfo.com.cn`` is blocked by network policy, as are the SSE/SZSE sites and
``pdf.dfcfw.com``. ``notice.10jqka.com.cn`` mirrors filings and is reachable, so the PDF
path uses that mirror and records the mirror URL plus the original filing title. Nothing
here bypasses a paywall, a captcha or an anti-bot challenge.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime
from typing import Any, Sequence

CNINFO_QUERY = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
CNINFO_SEARCH = "http://www.cninfo.com.cn/new/information/topSearch/query"
THS_FINANCE = "http://basic.10jqka.com.cn/{code}/finance.html"

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

#: Banks say 本行, insurers say 母公司, ordinary issuers say 上市公司. All mean 归母.
NP_LABELS = (
    "归属于上市公司股东的净利润",
    "归属于母公司股东的净利润",
    "归属于母公司所有者的净利润",
    "归属于本行股东的净利润",
)
EPS_LABELS = ("基本每股收益（元/股）", "基本每股收益(元/股)", "基本每股收益")
CFO_LABELS = ("经营活动产生的现金流量净额",)
SHARE_LABELS = ("期末总股本", "总股本", "股份总数")

_NUMBER = r"[（(]?-?[\d,]+(?:\.\d+)?[)）]?"


class FilingSourceError(RuntimeError):
    """Raised when a disclosure source answers with something that is not a filing."""


# --------------------------------------------------------------------------- parsing


def normalize_cn(text: str) -> str:
    """Collapse whitespace that a PDF puts **inside** a Chinese label or a number.

    ``归属于上市 公司股东的 净利润`` is one label split over three lines. Whitespace
    between two CJK characters is an artefact; whitespace between a label and a number is
    a column boundary and must be preserved. Numbers such as ``134, 778`` also arrive split
    after the thousands separator — that one is safe to rejoin, because a comma followed by
    digits can only belong to the same number.
    """
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    return re.sub(r",\s+(?=\d)", ",", text)


def parse_amount(token: str) -> float | None:
    """Parse a Chinese filing number. Parentheses mean negative, dashes mean unknown."""
    raw = token.strip().replace("\u3000", "").replace("，", ",")
    if raw in {"", "-", "—", "–", "/"}:
        return None
    negative = raw.startswith(("(", "（"))
    raw = raw.strip("()（）").replace(",", "")
    try:
        value = float(raw)
    except ValueError:
        return None
    return -value if negative else value


def _first_number(text: str, *, start: int = 0, window: int = 90) -> tuple[float | None, str]:
    chunk = text[start : start + window]
    match = re.search(_NUMBER, chunk)
    if not match:
        return None, ""
    token = match.group(0)
    # A bare year or a percentage is not the cell we want.
    tail = chunk[match.end() : match.end() + 1]
    if tail in {"年", "月", "日", "%", "％"}:
        return None, token
    return parse_amount(token), token


def detect_unit(text: str) -> tuple[str, float]:
    """Return (label, factor-to-CNY) for the unit declared inside the table."""
    flat = normalize_cn(text)
    if "人民币百万元" in flat or "单位：百万元" in flat or "单位:百万元" in flat:
        return "百万元", 1_000_000.0
    if "人民币千元" in flat or "单位：千元" in flat:
        return "千元", 1_000.0
    if "人民币万元" in flat or "单位：万元" in flat:
        return "万元", 10_000.0
    if "人民币亿元" in flat or "单位：亿元" in flat:
        return "亿元", 100_000_000.0
    return "元", 1.0


def _priority_order(pages: Sequence[str]) -> list[int]:
    """Pages that hold the 主要会计数据 table come first; the rest follow."""
    table_pages = [
        i for i, text in enumerate(pages)
        if "主要会计数据" in text or "主要财务数据" in text
    ]
    rest = [i for i in range(len(pages)) if i not in set(table_pages)]
    return table_pages + rest


def _looks_like_sentence(after: str) -> bool:
    """``净利润除以…`` / ``净利润为…元`` is prose, not a table row."""
    head = after[:14]
    return head.startswith(("除以", "为", "较", "占", "比", "是", "的", "率"))


def _share_factor(text: str) -> float:
    """``总股本（千股）`` is 1,000 shares per unit; ``（亿股）`` is 100,000,000."""
    head = text[:16]
    for word, factor in (("百万股", 1e6), ("亿股", 1e8), ("万股", 1e4), ("千股", 1e3)):
        if word in head:
            return factor
    return 1.0


def _label_unit(text: str) -> tuple[str, float] | None:
    """A unit printed inside the label itself always beats the page-level default."""
    head = text[:16]
    for word, factor in (("百万元", 1e6), ("亿元", 1e8), ("千元", 1e3), ("万元", 1e4)):
        if word in head:
            return word, factor
    return None


def extract_fields(pages: Sequence[str]) -> dict[str, Any]:
    """Pull the four fields this project actually consumes out of a filing's text.

    Returns ``{field: {value, value_cny, raw, page, label, unit, factor, snippet}}``; a
    field that cannot be located is simply absent — never zero-filled. ``page`` is 1-based.

    Two traps this handles, both seen in real filings: 中国石油 prints the table in
    百万元, and its MD&A contains the sentence "归属于母公司股东的净利润除以…1,830.21 亿股"
    which is *not* the number; 招商银行's PDF has no usable ToUnicode map, so nothing is
    extracted and the sample is reported as unreadable instead of guessed.
    """
    out: dict[str, Any] = {}
    specs = {
        "parent_net_profit": (NP_LABELS, 1e6),
        "eps_basic": (EPS_LABELS, None),
        "cfo": (CFO_LABELS, 1e6),
        "total_share": (SHARE_LABELS, 1e5),
    }
    for index in _priority_order(pages):
        page_text = normalize_cn(pages[index])
        for name, (labels, minimum) in specs.items():
            if name in out:
                continue
            for label in labels:
                pos = page_text.find(label)
                while pos >= 0:
                    tail = page_text[pos + len(label) :]
                    if not _looks_like_sentence(tail):
                        value, token = _first_number(page_text, start=pos + len(label))
                        if value is not None:
                            if name == "total_share":
                                factor = _share_factor(tail)
                                unit_label = (
                                    "亿股" if factor == 1e8 else "万股" if factor == 1e4
                                    else "千股" if factor == 1e3 else "股"
                                )
                            elif name == "eps_basic":
                                factor, unit_label = 1.0, "元/股"
                            else:
                                inline = _label_unit(label + tail)
                                if inline:
                                    unit_label, factor = inline
                                else:
                                    unit_label, factor = detect_unit(page_text)
                            scaled = value * factor if name != "eps_basic" else value
                            if minimum is None or abs(scaled) >= minimum:
                                out[name] = {
                                    "value": value,
                                    "value_cny": scaled,
                                    "raw": token,
                                    "label": label,
                                    "page": index + 1,
                                    "unit": unit_label,
                                    "factor": factor,
                                    "snippet": page_text[max(0, pos - 24) : pos + 120],
                                }
                                break
                    pos = page_text.find(label, pos + len(label))
                if name in out:
                    break
    return out


def parse_report_period(title: str) -> str | None:
    """``贵州茅台2024年年度报告`` → ``2024-12-31``; first-quarter → ``2024-03-31``."""
    flat = re.sub(r"\s+", "", title)
    year = re.search(r"(20\d{2})年", flat)
    if not year:
        return None
    y = year.group(1)
    if "第一季度" in flat or "一季度" in flat:
        return f"{y}-03-31"
    if "半年度" in flat or "中期" in flat:
        return f"{y}-06-30"
    if "第三季度" in flat or "三季度" in flat:
        return f"{y}-09-30"
    if "年度报告" in flat or "年年报" in flat:
        return f"{y}-12-31"
    return None


def _clean_title(title: str) -> str:
    return re.sub(r"</?em>", "", title).strip()


def _is_summary(title: str) -> bool:
    return any(word in title for word in ("摘要", "英文", "已取消", "（更新后）", "(更新后)"))


#: Words that mean "a document *about* the annual report", not the report itself.
_NOT_THE_REPORT = (
    "公告", "制度", "问询", "回复", "进展", "说明", "工作", "意见", "审计", "推介",
    "路演", "摘要", "英文", "通知", "提示", "核查", "专项", "摘要",
)


def _looks_like_annual_report(title: str) -> bool:
    """``2021年年度报告（更正后）`` yes; ``2019年度报告补充公告`` no."""
    if not re.search(r"(20\d{2})\s*年?(年度报告|年报)", title):
        return False
    return not any(word in title for word in _NOT_THE_REPORT)


# --------------------------------------------------------------------------- clients


class CninfoClient:
    """Official disclosure metadata: who filed what, on which day."""

    def __init__(self, *, min_interval: float = 0.25, timeout: float = 20.0) -> None:
        import requests

        self._session = requests.Session()
        self._session.headers.update({"User-Agent": _UA, "Referer": "http://www.cninfo.com.cn/"})
        self._min_interval = min_interval
        self._timeout = timeout
        self._last = 0.0
        self._org: dict[str, str | None] = {}

    def _wait(self) -> None:
        gap = time.monotonic() - self._last
        if gap < self._min_interval:
            time.sleep(self._min_interval - gap)
        self._last = time.monotonic()

    def org_id(self, code: str) -> str | None:
        if code in self._org:
            return self._org[code]
        self._wait()
        try:
            response = self._session.post(
                CNINFO_SEARCH, data={"keyWord": code, "maxNum": "10"}, timeout=self._timeout
            )
            rows = response.json() if response.status_code == 200 else []
        except Exception:
            rows = []
        org = None
        for row in rows if isinstance(rows, list) else []:
            if str(row.get("code")) == code and row.get("orgId"):
                org = str(row["orgId"])
                break
        self._org[code] = org
        return org

    def annual_reports(self, code: str, *, start: date, end: date) -> list[dict[str, Any]]:
        """Every annual report filed by ``code`` in the window, newest first.

        cninfo returns 30 rows per page and sorts newest-first, so a wide window needs
        pagination — otherwise the oldest years silently disappear and look "missing".
        """
        org = self.org_id(code)
        if not org:
            return []
        column = "sse" if code.startswith(("6", "9")) else "szse"
        rows: list[dict[str, Any]] = []
        for page in range(1, 8):
            payload = {
                "pageNum": page,
                "pageSize": 30,
                "column": column,
                "tabName": "fulltext",
                "plate": "",
                "stock": f"{code},{org}",
                "searchkey": "年度报告",
                "secdate": "",
                "tdate": "",
                "type": "",
                "trade": "",
                "seDate": f"{start.isoformat()}~{end.isoformat()}",
                "sortName": "",
                "sortType": "",
                "isHLtitle": "true",
            }
            self._wait()
            response = self._session.post(CNINFO_QUERY, data=payload, timeout=self._timeout)
            if response.status_code != 200:
                raise FilingSourceError(f"cninfo {code}: HTTP {response.status_code}")
            body = response.json()
            batch = body.get("announcements") or []
            for item in batch:
                title = _clean_title(str(item.get("announcementTitle") or ""))
                if not _looks_like_annual_report(title):
                    continue
                period_end = parse_report_period(title)
                if not period_end:
                    continue
                filed = datetime.fromtimestamp(int(item["announcementTime"]) / 1000).date()
                rows.append(
                    {
                        "code": code,
                        "title": title,
                        "period_end": period_end,
                        "filed_at": filed.isoformat(),
                        "corrected": "更正" in title,
                        "url": f"http://static.cninfo.com.cn/{item.get('adjunctUrl')}",
                    }
                )
            total = int(body.get("totalRecordNum") or 0)
            if not batch or page * 30 >= total:
                break
        rows.sort(key=lambda r: (r["period_end"], r["filed_at"]), reverse=True)
        return rows


class ThsFilingClient:
    """Original filings mirrored by 同花顺 F10 (reachable when the official host is not)."""

    def __init__(self, *, timeout: float = 40.0) -> None:
        import requests

        self._session = requests.Session()
        self._session.headers.update({"User-Agent": _UA, "Referer": "http://basic.10jqka.com.cn/"})
        self._timeout = timeout

    def periodic_reports(self, code: str) -> list[dict[str, Any]]:
        from bs4 import BeautifulSoup

        response = self._session.get(THS_FINANCE.format(code=code), timeout=self._timeout)
        response.encoding = response.apparent_encoding
        soup = BeautifulSoup(response.text, "lxml")
        rows = []
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"]
            if "notice.10jqka.com.cn/api/pdf" not in href:
                continue
            title = _clean_title(anchor.get("title") or "")
            if not title or _is_summary(title):
                continue
            period_end = parse_report_period(title)
            if not period_end:
                continue
            rows.append({"code": code, "title": title, "period_end": period_end, "url": href})
        return rows

    def download(self, url: str) -> bytes:
        response = self._session.get(url, timeout=self._timeout)
        if response.status_code != 200 or not response.content.startswith(b"%PDF"):
            raise FilingSourceError(f"not a PDF: {url} ({response.status_code})")
        return response.content

    def read_pages(self, payload: bytes) -> list[str]:
        """Extract per-page text. ``pypdf`` is optional: without it we return nothing."""
        import io

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(payload))
        return [(page.extract_text() or "") for page in reader.pages]


# --------------------------------------------------------------------------- checks


def _latest_annual(store, symbol: str) -> list[dict[str, Any]]:
    with store.connect() as con:
        rows = con.execute(
            """SELECT period_end, value, announced_at, available_from, version
                 FROM pit_facts
                WHERE symbol=? AND field='net_profit' AND period_end LIKE '%-12-31'
                  AND superseded_by IS NULL
                ORDER BY period_end""",
            (symbol,),
        ).fetchall()
    return [dict(r) for r in rows]


def date_check(store, symbols: Sequence[str] | None = None, *, client=None) -> dict[str, Any]:
    """Compare stored announcement dates with the official cninfo filing date."""
    client = client or CninfoClient()
    symbols = list(symbols) if symbols else sorted({s["symbol"] for s in store.load_securities()})
    matched: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    mismatched: list[dict[str, Any]] = []
    corrections: list[dict[str, Any]] = []
    for symbol in symbols:
        facts = _latest_annual(store, symbol)
        if not facts:
            continue
        code = symbol.split(".")[1]
        years = [int(f["period_end"][:4]) for f in facts]
        try:
            reports = client.annual_reports(
                code, start=date(min(years), 1, 1), end=date(max(years) + 1, 12, 31)
            )
        except Exception as exc:  # a blocked source is reported, never guessed
            missing.append({"symbol": symbol, "reason": f"query failed: {type(exc).__name__}"})
            continue
        corrections.extend(
            {"symbol": symbol, "period_end": r["period_end"], "title": r["title"],
             "filed_at": r["filed_at"]}
            for r in reports
            if r.get("corrected")
        )
        original = {r["period_end"]: r for r in reports if not r.get("corrected")}
        corrected_at = {r["period_end"]: r["filed_at"] for r in reports if r.get("corrected")}
        for fact in facts:
            official = original.get(fact["period_end"])
            if not official:
                missing.append(
                    {"symbol": symbol, "period_end": fact["period_end"],
                     "reason": "no annual report found on cninfo"}
                )
                continue
            stored = (fact["announced_at"] or "")[:10]
            row = {
                "symbol": symbol,
                "period_end": fact["period_end"],
                "stored": stored,
                "official": official["filed_at"],
                "title": official["title"],
                "corrected_at": corrected_at.get(fact["period_end"]),
                "url": official["url"],
            }
            if stored == official["filed_at"]:
                matched.append(row)
                continue
            if stored and official["filed_at"]:
                delta = (
                    date.fromisoformat(stored) - date.fromisoformat(official["filed_at"])
                ).days
                row["delta_days"] = delta
            else:
                row["delta_days"] = None
            mismatched.append(row)
    return {
        "symbols_checked": len({m["symbol"] for m in matched} | {m["symbol"] for m in mismatched}),
        "pairs": len(matched) + len(mismatched),
        "exact": len(matched),
        "mismatched": len(mismatched),
        "exact_rate": (
            len(matched) / (len(matched) + len(mismatched)) if matched or mismatched else None
        ),
        "corrections": corrections,
        "missing": missing[:50],
        "differences": mismatched[:80],
    }


def unit_check(store) -> dict[str, Any]:
    """Prove 合并净利润 ≠ 归母净利润 using epsTTM × 期末股本 as the bridge."""
    rows: list[dict[str, Any]] = []
    with store.connect() as con:
        raw = con.execute(
            """SELECT symbol, period_end,
                      MAX(CASE WHEN field='net_profit' THEN value END)  AS net_profit,
                      MAX(CASE WHEN field='eps_ttm'    THEN value END)  AS eps_ttm,
                      MAX(CASE WHEN field='total_share' THEN value END) AS total_share
                 FROM pit_facts
                WHERE period_end LIKE '%-12-31' AND superseded_by IS NULL
                GROUP BY symbol, period_end"""
        ).fetchall()
    for row in raw:
        net, eps, shares = row["net_profit"], row["eps_ttm"], row["total_share"]
        if not net or not eps or not shares:
            continue
        implied = eps * shares
        if implied == 0:
            continue
        rel = (net - implied) / abs(implied)
        rows.append(
            {
                "symbol": row["symbol"],
                "period_end": row["period_end"],
                "net_profit": net,
                "implied_parent": implied,
                "minority_gap": net - implied,
                "rel_gap": rel,
            }
        )
    total = len(rows)
    over_2pct = [r for r in rows if abs(r["rel_gap"]) > 0.02]
    over_10pct = [r for r in rows if abs(r["rel_gap"]) > 0.10]
    sign_flip = [
        r for r in rows if (r["net_profit"] > 0) != (r["implied_parent"] > 0)
        and abs(r["rel_gap"]) > 0.02
    ]
    examples = sorted(rows, key=lambda r: abs(r["rel_gap"]), reverse=True)[:10]
    return {
        "pairs": total,
        "over_2pct": len(over_2pct),
        "over_10pct": len(over_10pct),
        "sign_flip": len(sign_flip),
        "median_rel_gap": (
            sorted(abs(r["rel_gap"]) for r in rows)[total // 2] if total else None
        ),
        "examples": examples,
        "sign_flip_rows": sign_flip[:10],
    }


def time_machine_check(store, days: Sequence[str]) -> dict[str, Any]:
    """Re-run the time machine on the stored database and report what each day could see."""
    calendar = store.trading_calendar()
    out: dict[str, Any] = {}
    for day in days:
        visible = 0
        leaks: list[dict[str, Any]] = []
        newest: dict[str, str] = {}
        for security in store.load_securities():
            symbol = security["symbol"]
            facts = store.facts_as_of(symbol, day)
            if not facts:
                continue
            visible += len(facts)
            period = max(f["period_end"] for f in facts.values())
            newest[symbol] = period
            for name, fact in facts.items():
                if fact["announced_at"] and fact["announced_at"] > day:
                    leaks.append(
                        {"symbol": symbol, "field": name, "announced_at": fact["announced_at"]}
                    )
                # The rule is "first trading day after the announcement", so the stored
                # availability must be strictly later than the announcement date.
                if fact["announced_at"] and fact["available_from"] <= fact["announced_at"]:
                    leaks.append(
                        {"symbol": symbol, "field": name, "reason": "same-day availability",
                         "available_from": fact["available_from"]}
                    )
        out[day] = {
            "symbols_visible": len(newest),
            "facts_visible": visible,
            "leak_count": len(leaks),
            "leaks": leaks[:10],
            "newest_period_end": max(newest.values()) if newest else None,
            "trading_day": day in set(calendar),
        }
    return out


def delisting_check(store) -> dict[str, Any]:
    """Facts whose **reporting period starts after** the security stopped trading.

    BaoStock keeps returning fundamentals for delisted tickers — the numbers come from
    the NEEQ (三板) filing of the same company, not from the A-share listing. The bars
    stop on ``out_date``; the facts do not. Screened without a guard, a dead ticker can
    look like a fresh candidate.

    ``period_end > out_date`` is the test, not ``announced_at > out_date``: the final
    annual report of a company that delists in January is legitimately filed in April.
    """
    with store.connect() as con:
        rows = con.execute(
            """SELECT f.symbol, s.name, s.out_date,
                      COUNT(*) AS facts_after,
                      MIN(f.period_end) AS first_period,
                      MAX(f.period_end) AS last_period
                 FROM pit_facts f
                 JOIN pit_securities s ON s.symbol = f.symbol
                WHERE s.is_delisted = 1 AND f.period_end > s.out_date
                GROUP BY f.symbol
                ORDER BY facts_after DESC"""
        ).fetchall()
        total = con.execute(
            "SELECT COUNT(*) n FROM pit_facts f JOIN pit_securities s ON s.symbol=f.symbol "
            "WHERE s.is_delisted=1"
        ).fetchone()["n"]
    after = sum(r["facts_after"] for r in rows)
    return {
        "delisted_symbols_with_facts_after_out_date": len(rows),
        "facts_after_out_date": after,
        "delisted_facts_total": total,
        "share_after_out_date": (after / total) if total else None,
        "rows": [dict(r) for r in rows],
    }


def revision_check(store, *, client=None, symbols: Sequence[str] | None = None) -> dict[str, Any]:
    """Show whether any restatement history exists, and ask cninfo for 更正 filings."""
    with store.connect() as con:
        versions = con.execute(
            "SELECT version, COUNT(*) n FROM pit_facts GROUP BY version ORDER BY version"
        ).fetchall()
        superseded = con.execute(
            "SELECT COUNT(*) n FROM pit_facts WHERE superseded_by IS NOT NULL"
        ).fetchone()["n"]
        dated = con.execute(
            "SELECT COUNT(*) n FROM pit_facts WHERE announced_at IS NOT NULL"
        ).fetchone()["n"]
        total = con.execute("SELECT COUNT(*) n FROM pit_facts").fetchone()["n"]
    payload: dict[str, Any] = {
        "facts": total,
        "with_announced_at": dated,
        "superseded_rows": superseded,
        "versions": {str(r["version"]): r["n"] for r in versions},
        "corrections_on_cninfo": [],
    }
    client = client or CninfoClient()
    for symbol in list(symbols or [])[:8]:
        code = symbol.split(".")[1]
        org = client.org_id(code)
        if not org:
            continue
        column = "sse" if code.startswith(("6", "9")) else "szse"
        payload_ = {
            "pageNum": 1, "pageSize": 30, "column": column, "tabName": "fulltext",
            "plate": "", "stock": f"{code},{org}", "searchkey": "更正", "secdate": "",
            "tdate": "", "type": "", "trade": "", "seDate": "2012-01-01~2026-12-31",
            "sortName": "", "sortType": "", "isHLtitle": "true",
        }
        try:
            client._wait()
            response = client._session.post(CNINFO_QUERY, data=payload_, timeout=client._timeout)
            rows = response.json().get("announcements") or []
        except Exception:
            continue
        for item in rows[:10]:
            title = _clean_title(str(item.get("announcementTitle") or ""))
            filed = datetime.fromtimestamp(int(item["announcementTime"]) / 1000).date()
            payload["corrections_on_cninfo"].append(
                {"symbol": symbol, "title": title, "filed_at": filed.isoformat()}
            )
    return payload


def filing_check(
    reports: Sequence[dict[str, Any]], *, client=None, store=None
) -> list[dict[str, Any]]:
    """Download each filing, extract the four fields, and compare with ``pit.db``."""
    client = client or ThsFilingClient()
    rows: list[dict[str, Any]] = []
    for report in reports:
        record: dict[str, Any] = {
            "code": report["code"],
            "title": report["title"],
            "period_end": report["period_end"],
            "url": report["url"],
        }
        try:
            payload = client.download(report["url"])
            pages = client.read_pages(payload)
            fields = extract_fields(pages)
            record["pages"] = len(pages)
            record["fields"] = fields
            record["status"] = "parsed" if fields else "no-fields"
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"
            rows.append(record)
            continue
        if store is not None:
            symbol = f"{'sh' if report['code'].startswith(('6', '9')) else 'sz'}.{report['code']}"
            with store.connect() as con:
                fact_rows = con.execute(
                    """SELECT field, value, unit FROM pit_facts
                        WHERE symbol=? AND period_end=? AND superseded_by IS NULL""",
                    (symbol, report["period_end"]),
                ).fetchall()
            stored = {r["field"]: r["value"] for r in fact_rows}
            comparisons = {}
            pdf_parent = (fields.get("parent_net_profit") or {}).get("value_cny")
            pdf_eps = (fields.get("eps_basic") or {}).get("value")
            pdf_share = (fields.get("total_share") or {}).get("value")
            if pdf_parent is not None and stored.get("net_profit") is not None:
                comparisons["net_profit_vs_parent"] = {
                    "pit_net_profit": stored["net_profit"],
                    "pdf_parent_net_profit": pdf_parent,
                    "gap": stored["net_profit"] - pdf_parent,
                    "rel_gap": (stored["net_profit"] - pdf_parent) / abs(pdf_parent)
                    if pdf_parent else None,
                }
            if pdf_eps is not None and stored.get("eps_ttm") is not None:
                comparisons["eps"] = {
                    "pit_eps_ttm": stored["eps_ttm"],
                    "pdf_eps_basic": pdf_eps,
                }
            if pdf_share is not None and stored.get("total_share") is not None:
                comparisons["total_share"] = {
                    "pit": stored["total_share"],
                    "pdf": pdf_share,
                    "rel_gap": (stored["total_share"] - pdf_share) / pdf_share
                    if pdf_share else None,
                }
            record["comparisons"] = comparisons
        rows.append(record)
    return rows
