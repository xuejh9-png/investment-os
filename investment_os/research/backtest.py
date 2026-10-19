"""Event-driven daily backtester for A-share portfolios.

Hard constraints encoded here (AGENTS.md §7 / Issue #5 §B.5):

  * **No look-ahead.** A signal computed on close of day *T* is executed at the **open of
    day T+1**. The engine physically cannot fill on the signal bar.
  * **T+1 and round lots.** Buys are sized in multiples of 100 shares; a position bought
    today cannot be sold today because signals are only acted on the next session.
  * **Limit-up / limit-down / suspension.** A buy at the open is skipped when the open is
    at the limit-up price (10% main board, 20% STAR/ChiNext); a sell is skipped at the
    limit-down price; a bar with zero volume is untradable. Approximations (no ST 5%
    band, no intraday queue) are stated in the report, not hidden.
  * **Real costs.** Commission with a 5 CNY floor, 0.05% stamp duty on sells, and slippage
    on both sides. Cash can never go negative.
  * **Overlapping labels are not compounded.** Equity is marked daily from actual holdings,
    so a 20-day holding period produces one equity path — not an average of overlapping
    windows.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from statistics import mean, pstdev
from typing import Callable, Sequence


# ------------------------------------------------------------------ structures
@dataclass(frozen=True)
class Costs:
    commission_rate: float = 0.0003
    min_commission: float = 5.0
    stamp_duty_rate: float = 0.0005
    slippage_rate: float = 0.001

    def buy_total(self, price: float, shares: int) -> tuple[float, float]:
        gross = price * shares
        fee = max(gross * self.commission_rate, self.min_commission)
        return gross + fee, fee

    def sell_net(self, price: float, shares: int) -> tuple[float, float, float]:
        gross = price * shares
        fee = max(gross * self.commission_rate, self.min_commission)
        tax = gross * self.stamp_duty_rate
        return gross - fee - tax, fee, tax


@dataclass
class Position:
    shares: int = 0
    cost_basis: float = 0.0  # total cash spent, including fees


class Series:
    """Date-indexed OHLCV for one symbol, with O(log n) as-of lookup."""

    __slots__ = ("symbol", "dates", "opens", "closes", "highs", "lows", "volumes")

    def __init__(self, symbol: str, bars: Sequence[dict]) -> None:
        self.symbol = symbol
        self.dates = [b["date"] for b in bars]
        self.opens = [b["open"] for b in bars]
        self.closes = [b["close"] for b in bars]
        self.highs = [b["high"] for b in bars]
        self.lows = [b["low"] for b in bars]
        self.volumes = [b["volume"] for b in bars]

    def index(self, date: str) -> int:
        return bisect.bisect_right(self.dates, date) - 1

    def close_at(self, date: str | None) -> float | None:
        if not date:
            return None
        i = self.index(date)
        return self.closes[i] if i >= 0 else None

    def bar_at(self, date: str) -> dict | None:
        i = bisect.bisect_left(self.dates, date)
        if i < len(self.dates) and self.dates[i] == date:
            return {
                "date": date,
                "open": self.opens[i],
                "close": self.closes[i],
                "high": self.highs[i],
                "low": self.lows[i],
                "volume": self.volumes[i],
            }
        return None

    def window(self, date: str, n: int) -> list[float] | None:
        i = self.index(date)
        if i + 1 < n:
            return None
        return self.closes[i + 1 - n : i + 1]


def limit_pct(symbol: str) -> float:
    code = symbol[2:] if symbol[:2] in {"sh", "sz"} else symbol
    return 0.20 if code.startswith(("30", "68")) else 0.10


# ------------------------------------------------------------------ engine
SignalFn = Callable[[str, dict[str, Series], list[str]], list[str]]


def run_backtest(
    panel: dict[str, list[dict]],
    *,
    calendar: Sequence[str],
    signal_fn: SignalFn,
    rebalance_days: int,
    top_k: int,
    initial_cash: float = 1_000_000.0,
    costs: Costs = Costs(),
    warmup: int = 60,
    benchmark: Sequence[dict] | None = None,
    label: str = "strategy",
) -> dict:
    """Run one strategy. Returns a report dict; failures are returned, not raised."""
    series = {s: Series(s, bars) for s, bars in panel.items() if bars}
    usable = [s for s, ser in series.items() if len(ser.dates) >= warmup]
    if len(usable) < top_k:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": f"可用标的 {len(usable)} 只，少于目标持仓 {top_k} 只",
            "equity_curve": [],
            "trades": [],
            "metrics": {},
        }

    cash = float(initial_cash)
    positions: dict[str, Position] = {}
    curve: list[dict] = []
    trades: list[dict] = []
    pending_target: list[str] | None = None
    last_close: dict[str, float] = {}
    rebalance_dates: list[str] = []

    for i, date in enumerate(calendar):
        # ---- 1. fill yesterday's target at today's open -------------------------
        if pending_target is not None:
            cash = _execute(
                pending_target,
                date=date,
                series=series,
                positions=positions,
                cash=cash,
                top_k=top_k,
                costs=costs,
                trades=trades,
            )
            pending_target = None
            rebalance_dates.append(date)

        # ---- 2. mark to market at today's close --------------------------------
        equity = cash
        for symbol, pos in positions.items():
            if pos.shares <= 0:
                continue
            ser = series.get(symbol)
            price = ser.close_at(date) if ser else None
            if price is not None:
                last_close[symbol] = price
            else:
                price = last_close.get(symbol)  # suspended: carry the last known mark
                if price is None:
                    continue
            equity += pos.shares * price

        curve.append({"date": date, "equity": round(equity, 2), "cash": round(cash, 2)})

        # ---- 3. compute the next target on this close (executed next session) ---
        if i >= warmup and i % rebalance_days == 0 and i < len(calendar) - 1:
            try:
                picks = signal_fn(date, series, usable)
            except Exception as exc:  # a broken signal must be visible, not silent
                trades.append({"date": date, "action": "signal_error", "error": str(exc)[:160]})
                picks = []
            pending_target = [s for s in picks if s in series][:top_k]

    metrics = _metrics(curve, initial_cash, costs, trades)
    bench_curve = _benchmark_curve(benchmark, calendar, initial_cash) if benchmark else []
    equal_curve = _equal_weight_curve(panel, calendar, initial_cash)
    merged = _merge_benchmarks(curve, bench_curve, initial_cash, equal_curve)
    metrics.update(_excess_metrics(merged, initial_cash))

    return {
        "status": "OK",
        "label": label,
        "rebalance_days": rebalance_days,
        "top_k": top_k,
        "universe_used": len(usable),
        "rebalance_count": len(rebalance_dates),
        "equity_curve": merged,
        "trades": trades,
        "metrics": metrics,
        "assumptions": [
            "信号在 T 日收盘计算，T+1 开盘成交（无未来函数）",
            "买入按 100 股整手向下取整；T+1 当日不得卖出",
            "涨停（主板 9.8%/创业科创 19.8% 开盘）无法买入，跌停无法卖出，零成交视为停牌",
            "佣金 0.03%（最低 5 元）、卖出印花税 0.05%、双边滑点 0.1%",
            "未建模 ST 5% 涨跌幅、盘中排队与冲击成本；历史为前复权，除权日收益已还原",
        ],
    }


# ------------------------------------------------------------------ execution
def _execute(
    target: list[str],
    *,
    date: str,
    series: dict[str, Series],
    positions: dict[str, Position],
    cash: float,
    top_k: int,
    costs: Costs,
    trades: list[dict],
) -> float:
    target_set = set(target)

    # Mark the book at today's open so position sizing uses tradable prices.
    def open_price(symbol: str) -> float | None:
        ser = series.get(symbol)
        bar = ser.bar_at(date) if ser else None
        return bar["open"] if bar else None

    equity_open = cash
    for symbol, pos in positions.items():
        price = open_price(symbol) or (series[symbol].close_at(date) if symbol in series else None)
        if price:
            equity_open += pos.shares * price

    per_name = equity_open / max(top_k, 1)

    # ---- sells first (frees cash) ------------------------------------------
    for symbol in list(positions.keys()):
        pos = positions[symbol]
        if pos.shares <= 0:
            continue
        desired = _desired_shares(symbol, per_name, date, series, costs) if symbol in target_set else 0
        if desired >= pos.shares:
            continue
        qty = pos.shares - desired
        price, reason = _sell_price(symbol, date, series, costs)
        if price is None:
            trades.append(
                {"date": date, "symbol": symbol, "action": "blocked", "side": "sell",
                 "shares": qty, "reason": reason}
            )
            continue
        net, fee, tax = costs.sell_net(price, qty)
        pnl = net - pos.cost_basis * (qty / pos.shares)
        cash += net
        remaining = pos.shares - qty
        pos.cost_basis = pos.cost_basis * (remaining / pos.shares) if pos.shares else 0.0
        pos.shares = remaining
        trades.append(
            {
                "date": date,
                "symbol": symbol,
                "action": "sell",
                "shares": qty,
                "price": round(price, 3),
                "fee": round(fee, 2),
                "tax": round(tax, 2),
                "pnl": round(pnl, 2),
                "reason": reason,
            }
        )
        if pos.shares <= 0:
            positions.pop(symbol, None)

    # ---- buys ---------------------------------------------------------------
    for symbol in target:
        price, reason = _buy_price(symbol, date, series, costs)
        if price is None:
            trades.append(
                {"date": date, "symbol": symbol, "action": "blocked", "side": "buy",
                 "shares": 0, "reason": reason}
            )
            continue
        desired = int((per_name / price) // 100) * 100
        current = positions[symbol].shares if symbol in positions else 0
        qty = desired - current
        if qty <= 0:
            continue
        # Cash constraint: shrink to what the account can actually pay for.
        while qty > 0:
            total, fee = costs.buy_total(price, qty)
            if total <= cash:
                break
            qty -= 100
        if qty <= 0:
            continue
        total, fee = costs.buy_total(price, qty)
        cash -= total
        pos = positions.setdefault(symbol, Position())
        pos.shares += qty
        pos.cost_basis += total
        trades.append(
            {
                "date": date,
                "symbol": symbol,
                "action": "buy",
                "shares": qty,
                "price": round(price, 3),
                "fee": round(fee, 2),
                "tax": 0.0,
                "reason": reason,
            }
        )
    return cash


def _desired_shares(
    symbol: str, per_name: float, date: str, series: dict[str, Series], costs: Costs
) -> int:
    price, _ = _buy_price(symbol, date, series, costs)
    if price is None or price <= 0:
        return 0
    raw = per_name / price
    return int(raw // 100) * 100


def _buy_price(symbol: str, date: str, series: dict[str, Series], costs: Costs) -> tuple[float | None, str]:
    ser = series.get(symbol)
    if ser is None:
        return None, "missing"
    bar = ser.bar_at(date)
    if bar is None:
        return None, "suspended"
    if bar["volume"] <= 0:
        return None, "zero_volume"
    prev = ser.close_at(_prev_date(ser, date))
    if prev and bar["open"] >= prev * (1 + limit_pct(symbol) - 0.002):
        return None, "limit_up"
    return bar["open"] * (1 + costs.slippage_rate), "open"


def _sell_price(symbol: str, date: str, series: dict[str, Series], costs: Costs) -> tuple[float | None, str]:
    ser = series.get(symbol)
    if ser is None:
        return None, "missing"
    bar = ser.bar_at(date)
    if bar is None:
        return None, "suspended"
    if bar["volume"] <= 0:
        return None, "zero_volume"
    prev = ser.close_at(_prev_date(ser, date))
    if prev and bar["open"] <= prev * (1 - limit_pct(symbol) + 0.002):
        return None, "limit_down"
    return bar["open"] * (1 - costs.slippage_rate), "open"


def _prev_date(ser: Series, date: str) -> str:
    i = bisect.bisect_left(ser.dates, date)
    return ser.dates[i - 1] if i > 0 else ""


# ------------------------------------------------------------------ metrics
def _drawdown(curve: Sequence[dict]) -> tuple[float, str | None, str | None]:
    peak = 0.0
    peak_date = None
    worst = 0.0
    worst_peak = None
    worst_trough = None
    for point in curve:
        value = point["equity"]
        if value > peak:
            peak, peak_date = value, point["date"]
        if peak > 0:
            dd = value / peak - 1
            if dd < worst:
                worst, worst_peak, worst_trough = dd, peak_date, point["date"]
    return worst, worst_peak, worst_trough


def _metrics(curve: list[dict], initial_cash: float, costs: Costs, trades: list[dict]) -> dict:
    if len(curve) < 2:
        return {"status": "NO_CURVE"}
    equities = [p["equity"] for p in curve]
    total_return = equities[-1] / initial_cash - 1
    days = len(curve)
    years = days / 252
    cagr = (equities[-1] / initial_cash) ** (1 / years) - 1 if years > 0 and equities[-1] > 0 else None

    rets = [equities[i] / equities[i - 1] - 1 for i in range(1, len(equities)) if equities[i - 1] > 0]
    vol = pstdev(rets) * math.sqrt(252) if len(rets) > 1 else None
    sharpe = (mean(rets) / pstdev(rets) * math.sqrt(252)) if len(rets) > 1 and pstdev(rets) > 0 else None

    dd, dd_peak, dd_trough = _drawdown(curve)
    traded = [t for t in trades if t.get("action") in {"buy", "sell"}]
    turnover_value = sum(t["shares"] * t["price"] for t in traded)
    avg_equity = mean(equities) if equities else 0
    turnover = turnover_value / avg_equity / years if avg_equity > 0 and years > 0 else None

    sells = [t for t in traded if t["action"] == "sell"]
    wins = [t for t in sells if t.get("pnl", 0) > 0]
    win_rate = len(wins) / len(sells) if sells else None
    blocked = sum(1 for t in trades if t.get("action") not in {"buy", "sell", "signal_error"})

    return {
        "start": curve[0]["date"],
        "end": curve[-1]["date"],
        "trading_days": days,
        "initial_cash": initial_cash,
        "final_equity": round(equities[-1], 2),
        "total_return": round(total_return, 4),
        "cagr": round(cagr, 4) if cagr is not None else None,
        "annual_vol": round(vol, 4) if vol is not None else None,
        "sharpe": round(sharpe, 3) if sharpe is not None else None,
        "max_drawdown": round(dd, 4),
        "max_drawdown_peak": dd_peak,
        "max_drawdown_trough": dd_trough,
        "trade_count": len(traded),
        "turnover_annual": round(turnover, 3) if turnover is not None else None,
        "win_rate": round(win_rate, 3) if win_rate is not None else None,
        "total_fees": round(sum(t.get("fee", 0) + t.get("tax", 0) for t in traded), 2),
        "blocked_fills": blocked,
    }


def _equal_weight_curve(
    panel: dict[str, list[dict]], calendar: Sequence[str], initial_cash: float
) -> list[dict]:
    """Daily-rebalanced equal-weight basket of the *same* universe.

    This is the decisive fairness check. When the universe is "top turnover today", the
    basket itself is a survivor-selected portfolio that may rise far more than the index;
    comparing a strategy only to 沪深300 would launder that selection bias into "alpha".
    Costs are excluded here (it is a yardstick, not a tradable strategy) and the label
    says so.
    """
    closes = {s: Series(s, bars) for s, bars in panel.items() if bars}
    if not closes or len(calendar) < 2:
        return []
    equity = initial_cash
    out = [{"date": calendar[0], "equity": round(equity, 2)}]
    for prev, cur in zip(calendar[:-1], calendar[1:]):
        rets = []
        for ser in closes.values():
            a, b = ser.close_at(prev), ser.close_at(cur)
            if a and b and a > 0:
                rets.append(b / a - 1)
        if rets:
            equity *= 1 + mean(rets)
        out.append({"date": cur, "equity": round(equity, 2)})
    return out


def _benchmark_curve(benchmark: Sequence[dict], calendar: Sequence[str], initial_cash: float) -> list[dict]:
    if not benchmark:
        return []
    ser = Series("bench", benchmark)
    base = ser.close_at(calendar[0])
    if not base:
        return []
    out = []
    for date in calendar:
        price = ser.close_at(date)
        if price is None:
            continue
        out.append({"date": date, "equity": round(initial_cash * price / base, 2)})
    return out


def _merge_benchmarks(
    curve: list[dict], bench: list[dict], initial_cash: float, equal: list[dict] | None = None
) -> list[dict]:
    by_date = {p["date"]: p for p in bench}
    eq_date = {p["date"]: p for p in (equal or [])}
    merged = []
    for point in curve:
        item = dict(point)
        b = by_date.get(point["date"])
        if b:
            item["benchmark"] = b["equity"]
            item["excess"] = round(point["equity"] - b["equity"], 2)
            item["excess_ratio"] = round(point["equity"] / b["equity"] - 1, 4) if b["equity"] else None
        e = eq_date.get(point["date"])
        if e:
            item["equal_weight"] = e["equity"]
            item["excess_vs_equal"] = round(
                point["equity"] / e["equity"] - 1, 4
            ) if e["equity"] else None
        merged.append(item)
    return merged


def _excess_metrics(curve: list[dict], initial_cash: float) -> dict:
    """Index and equal-weight comparisons are independent; either may be absent."""
    if not curve:
        return {}
    last = curve[-1]
    out: dict = {}
    if "benchmark" in last:
        out["benchmark_total_return"] = round(last["benchmark"] / initial_cash - 1, 4)
        out["excess_total_return"] = round((last["equity"] - last["benchmark"]) / initial_cash, 4)
        out["final_excess_ratio"] = last.get("excess_ratio")
    if "equal_weight" in last:
        out["equal_weight_total_return"] = round(last["equal_weight"] / initial_cash - 1, 4)
        out["excess_vs_equal_weight"] = last.get("excess_vs_equal")
    return out


def split_by_regime(curve: Sequence[dict], history: Sequence[dict]) -> dict[str, dict]:
    """Attribute daily returns to the market state that was *known on that day*.

    ``history`` entries carry ``date`` and ``label``; a label is applied from its own
    date forward until the next entry, so a state observed on Friday never rewrites
    Monday's return.
    """
    if not curve or not history:
        return {}
    labels = [(h["date"], h["label"], h.get("label_text", h["label"])) for h in history]
    labels.sort()
    out: dict[str, dict] = {}
    for prev, cur in zip(curve[:-1], curve[1:]):
        if prev["equity"] <= 0:
            continue
        ret = cur["equity"] / prev["equity"] - 1
        idx = bisect.bisect_right([x[0] for x in labels], cur["date"]) - 1
        if idx < 0:
            continue
        _, code, text = labels[idx]
        bucket = out.setdefault(code, {"label": text, "days": 0, "sum": 0.0, "compounded": 1.0})
        bucket["days"] += 1
        bucket["sum"] += ret
        bucket["compounded"] *= 1 + ret
    for bucket in out.values():
        bucket["avg_daily"] = round(bucket["sum"] / bucket["days"], 5) if bucket["days"] else None
        bucket["cumulative"] = round(bucket["compounded"] - 1, 4)
        bucket.pop("sum", None)
        bucket.pop("compounded", None)
    return out
