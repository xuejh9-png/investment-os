"""Research engine unit tests — synthetic data, no network.

The point of these tests is not "the numbers look nice"; it is that the engine cannot
cheat: no signal may fill on its own bar, no buy may exceed a round lot, cash cannot go
negative, a limit-up open cannot be bought, and an excluded symbol must say why.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from investment_os.research import backtest, dataset, regime
from investment_os.research.store import ResearchStore


def trading_days(n: int, start: date = date(2024, 1, 1)) -> list[str]:
    days: list[str] = []
    cursor = start
    while len(days) < n:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return days


def make_bars(prices: list[float], *, start_price: float | None = None, volume: float = 10_000) -> list[dict]:
    dates = trading_days(len(prices))
    bars = []
    prev = start_price or prices[0]
    for day, close in zip(dates, prices):
        bars.append(
            {
                "date": day,
                "open": prev,
                "close": close,
                "high": max(prev, close) * 1.01,
                "low": min(prev, close) * 0.99,
                "volume": volume,
            }
        )
        prev = close
    return bars


def rising(n: int, rate: float = 0.002, start: float = 10.0) -> list[float]:
    return [start * (1 + rate) ** i for i in range(n)]


# ------------------------------------------------------------------ backtest
def test_no_lookahead_signal_fills_next_session():
    """A signal on day T must fill at day T+1's open, never on T itself."""
    n = 120
    panel = {"sh600000": make_bars(rising(n))}
    calendar = [b["date"] for b in panel["sh600000"]]

    seen_dates: list[str] = []

    def signal(date, series, universe):
        seen_dates.append(date)
        return ["sh600000"]

    result = backtest.run_backtest(
        panel,
        calendar=calendar,
        signal_fn=signal,
        rebalance_days=10,
        top_k=1,
        warmup=60,
    )
    buys = [t for t in result["trades"] if t["action"] == "buy"]
    assert buys, "expected at least one fill"
    index_of = {d: i for i, d in enumerate(calendar)}
    # The first fill is exactly one session after the first signal.
    first_signal = min(index_of[s] for s in seen_dates)
    assert min(index_of[t["date"]] for t in buys) == first_signal + 1
    # No fill ever lands on the bar that produced its signal.
    assert all(t["date"] not in set(seen_dates) for t in buys)


def test_round_lots_and_cash_constraint():
    n = 160
    panel = {f"sh60000{i}": make_bars(rising(n, rate=0.001 * (i + 1)), start_price=10 + i * 5) for i in range(5)}
    calendar = [b["date"] for b in panel["sh600000"]]

    result = backtest.run_backtest(
        panel,
        calendar=calendar,
        signal_fn=lambda date, series, universe: universe[:3],
        rebalance_days=20,
        top_k=3,
        initial_cash=100_000,
        warmup=60,
    )
    buys = [t for t in result["trades"] if t["action"] == "buy"]
    assert buys
    assert all(t["shares"] % 100 == 0 for t in buys)
    assert all(point["cash"] >= -1e-6 for point in result["equity_curve"])
    assert result["status"] == "OK"


def test_limit_up_open_blocks_buy():
    """When the next open is at the 10% limit, the buy must be skipped and reported."""
    n = 130
    prices = rising(n)
    bars = make_bars(prices)
    calendar = [b["date"] for b in bars]
    # Signal on session 70 (a rebalance day: 70 % 5 == 0), fill on 71. Force that open to
    # the 10% limit so the order cannot be filled.
    bars[71]["open"] = bars[70]["close"] * 1.10
    panel = {"sh600000": bars}

    def signal(date, series, universe):
        return ["sh600000"] if date == calendar[70] else []

    result = backtest.run_backtest(
        panel, calendar=calendar, signal_fn=signal, rebalance_days=5, top_k=1, warmup=60
    )
    blocked = [t for t in result["trades"] if t["action"] == "blocked"]
    assert any(t["reason"] == "limit_up" for t in blocked)
    assert not any(t["action"] == "buy" and t["date"] == calendar[71] for t in result["trades"])


def test_costs_are_charged():
    n = 140
    panel = {"sh600000": make_bars(rising(n))}
    calendar = [b["date"] for b in panel["sh600000"]]
    result = backtest.run_backtest(
        panel,
        calendar=calendar,
        signal_fn=lambda d, s, u: ["sh600000"],
        rebalance_days=10,
        top_k=1,
        warmup=60,
    )
    assert result["metrics"]["total_fees"] > 0


def test_equal_weight_benchmark_is_reported():
    n = 140
    panel = {f"sh60000{i}": make_bars(rising(n, rate=0.001 * (i + 1))) for i in range(4)}
    calendar = [b["date"] for b in panel["sh600000"]]
    result = backtest.run_backtest(
        panel,
        calendar=calendar,
        signal_fn=lambda d, s, u: u[:2],
        rebalance_days=20,
        top_k=2,
        warmup=60,
    )
    assert "equal_weight_total_return" in result["metrics"]
    assert "excess_vs_equal_weight" in result["metrics"]


def test_insufficient_universe_is_reported_not_faked():
    panel = {"sh600000": make_bars(rising(50))}
    result = backtest.run_backtest(
        panel,
        calendar=[b["date"] for b in panel["sh600000"]],
        signal_fn=lambda d, s, u: u,
        rebalance_days=10,
        top_k=10,
        warmup=60,
    )
    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["equity_curve"] == []


# ------------------------------------------------------------------ quality gate
def test_quality_gate_rejects_short_and_stale_series():
    short = make_bars(rising(40))
    verdict = dataset.quality_gate("sh600000", short)
    assert verdict["usable"] is False
    assert any("历史长度不足" in reason for reason in verdict["reasons"])

    long = make_bars(rising(200))
    ok = dataset.quality_gate("sh600000", long, reference_date=long[-1]["date"])
    assert ok["usable"] is True


def test_quality_gate_flags_suspension():
    bars = make_bars(rising(200))
    for bar in bars[-10:]:
        bar["volume"] = 0
    verdict = dataset.quality_gate("sh600000", bars)
    assert verdict["usable"] is False
    assert any("停牌" in reason for reason in verdict["reasons"])


def test_quality_gate_rejects_empty():
    verdict = dataset.quality_gate("sh600000", [])
    assert verdict["usable"] is False
    assert verdict["last_date"] is None


# ------------------------------------------------------------------ regime
@pytest.mark.parametrize(
    "trend,breadth,vol,volume,expected",
    [
        (-2, 0.2, "高", "放量", "risk_off"),
        (-2, 0.2, "低", "缩量", "defensive"),
        (-1, 0.2, "中", "平量", "defensive"),
        (2, 0.7, "中", "放量", "trend_up"),
        (2, 0.7, "高", "放量", "overheated"),
        (0, 0.7, "中", "平量", "risk_on_recovery"),
        (0, 0.4, "中", "平量", "range"),
    ],
)
def test_regime_labels_follow_rules(trend, breadth, vol, volume, expected):
    label, _ = regime.classify(
        trend_score=trend, breadth_ratio=breadth, vol_level=vol, volume_level=volume
    )
    assert label == expected


def test_market_state_unavailable_when_history_short():
    state = regime.compute_market_state(
        index_bars={"sh000300": make_bars(rising(30))},
        pool_bars={},
        sector_bars={},
        sector_names={},
    )
    assert state["available"] is False
    assert "不足" in state["reason"]


def test_market_state_is_deterministic():
    bars = make_bars(rising(300, rate=0.001))
    kwargs = dict(
        index_bars={"sh000300": bars},
        pool_bars={"sh600000": bars},
        sector_bars={},
        sector_names={},
    )
    first = regime.compute_market_state(**kwargs)
    second = regime.compute_market_state(**kwargs)
    assert first["label"] == second["label"]
    assert first["trend_score"] == second["trend_score"]
    assert math.isclose(first["metrics"]["close"], second["metrics"]["close"])


# ------------------------------------------------------------------ store isolation
def test_store_writes_only_its_own_file(tmp_path):
    store = ResearchStore(tmp_path / "research.db")
    bars = make_bars(rising(10))
    store.upsert_bars("sh600000", bars, "test", "2026-01-01T00:00:00+08:00")
    assert store.bar_stats()["rows"] == 10
    assert (tmp_path / "research.db").exists()
    # No ledger file is created next to it.
    assert not (tmp_path / "investment_os.db").exists()


def test_store_rejects_mixing_sources_silently(tmp_path):
    store = ResearchStore(tmp_path / "research.db")
    store.upsert_bars("sh600000", make_bars(rising(10)), dataset.SOURCE, "2026-01-01T00:00:00+08:00")
    assert store.symbol_has_source("sh600000", "前复权")
    assert not store.symbol_has_source("sh600000", "不复权")
