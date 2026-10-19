"""Strategy definitions — price/volume only, no fundamentals we cannot verify point-in-time.

Three hypotheses, each corresponding to a different market behaviour:

  * ``momentum``        — 中期趋势延续（20/40 日涨幅排名）
  * ``low_vol``         — 低波动防御（20 日已实现波动最低）
  * ``mean_reversion``  — 短期超跌反弹（5 日跌幅排名）

All three are *rankings*, computed from a window that ends on the signal date. No
strategy may look at a bar after the signal date; ``Series.window`` enforces the as-of
boundary.
"""

from __future__ import annotations

import math
from statistics import pstdev
from typing import Callable

from investment_os.research.backtest import Series

SignalFn = Callable[[str, dict[str, Series], list[str]], list[str]]


def _ranked(series: dict[str, Series], date: str, items: list[tuple[float, str]], top_k: int, *, reverse: bool) -> list[str]:
    items.sort(key=lambda x: x[0], reverse=reverse)
    return [symbol for _, symbol in items[:top_k]]


def momentum_signal(lookback: int = 20, top_k: int = 20) -> SignalFn:
    def signal(date: str, series: dict[str, Series], universe: list[str]) -> list[str]:
        scored: list[tuple[float, str]] = []
        for symbol in universe:
            window = series[symbol].window(date, lookback + 1)
            if not window or len(window) < lookback + 1 or window[0] <= 0:
                continue
            scored.append((window[-1] / window[0] - 1, symbol))
        return _ranked(series, date, scored, top_k, reverse=True)

    signal.__name__ = f"momentum_{lookback}"
    return signal


def low_vol_signal(window: int = 20, top_k: int = 20) -> SignalFn:
    def signal(date: str, series: dict[str, Series], universe: list[str]) -> list[str]:
        scored: list[tuple[float, str]] = []
        for symbol in universe:
            prices = series[symbol].window(date, window + 1)
            if not prices or len(prices) < window + 1:
                continue
            rets = [prices[i] / prices[i - 1] - 1 for i in range(1, len(prices)) if prices[i - 1] > 0]
            if len(rets) < 5:
                continue
            scored.append((pstdev(rets) * math.sqrt(252), symbol))
        return _ranked(series, date, scored, top_k, reverse=False)

    signal.__name__ = f"low_vol_{window}"
    return signal


def mean_reversion_signal(lookback: int = 5, top_k: int = 20, trend_floor: int = 60) -> SignalFn:
    """Buy the largest short-term drawdowns *inside* an intact medium-term uptrend.

    Without the trend floor this is just catching falling knives; the floor is part of the
    hypothesis, not a post-hoc filter.
    """

    def signal(date: str, series: dict[str, Series], universe: list[str]) -> list[str]:
        scored: list[tuple[float, str]] = []
        for symbol in universe:
            short = series[symbol].window(date, lookback + 1)
            medium = series[symbol].window(date, trend_floor + 1)
            if not short or len(short) < lookback + 1 or short[0] <= 0:
                continue
            if not medium or len(medium) < trend_floor + 1:
                continue
            trend = medium[-1] / medium[0] - 1
            if trend <= 0:
                continue  # only within an uptrend
            scored.append((short[-1] / short[0] - 1, symbol))
        return _ranked(series, date, scored, top_k, reverse=False)

    signal.__name__ = f"mean_reversion_{lookback}"
    return signal


STRATEGIES: dict[str, dict] = {
    "momentum": {
        "label": "趋势动量",
        "description": "按过去 N 个交易日涨幅排名买入前列，假设中期趋势延续。",
        "factory": lambda lookback, top_k: momentum_signal(lookback, top_k),
        "lookbacks": (20, 40),
        "default_lookback": 20,
    },
    "low_vol": {
        "label": "低波动防御",
        "description": "按 20 日已实现波动率从低到高排名，假设低波动组合回撤更小。",
        "factory": lambda lookback, top_k: low_vol_signal(20, top_k),
        "lookbacks": (20,),
        "default_lookback": 20,
    },
    "mean_reversion": {
        "label": "超跌均值回归",
        "description": "在 60 日趋势为正的股票中，买入近 5 日跌幅最大者，假设短期过度反应。",
        "factory": lambda lookback, top_k: mean_reversion_signal(5, top_k),
        "lookbacks": (5,),
        "default_lookback": 5,
    },
}


def equal_weight_benchmark(date: str, series: dict[str, Series], universe: list[str]) -> list[str]:
    return list(universe)
