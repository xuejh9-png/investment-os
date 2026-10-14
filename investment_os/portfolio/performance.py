from __future__ import annotations

from typing import Iterable


def max_drawdown(values: Iterable[float]) -> float | None:
    series = [float(value) for value in values]
    if len(series) < 2:
        return None
    peak = series[0]
    worst = 0.0
    for value in series:
        peak = max(peak, value)
        if peak > 0:
            worst = min(worst, value / peak - 1.0)
    return worst


def time_weighted_return(points: Iterable[dict[str, float]]) -> float | None:
    """Compute TWR where each point has nav and external_flow since prior point.

    Flow is assumed to occur immediately before the ending valuation. This explicit
    convention is suitable for daily MVP records and must be kept consistent.
    """
    rows = list(points)
    if len(rows) < 2:
        return None
    compounded = 1.0
    for previous, current in zip(rows, rows[1:]):
        start = float(previous["nav"])
        if start <= 0:
            return None
        period_return = (float(current["nav"]) - float(current.get("external_flow", 0))) / start - 1.0
        compounded *= 1.0 + period_return
    return compounded - 1.0

