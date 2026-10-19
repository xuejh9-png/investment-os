"""Deterministic market-state rules.

No model, no LLM: every label is the output of a rule you can read and re-run. The point
is not to predict the market but to make the *evidence* explicit — the UI must show which
observations produced "偏防御" so it can be argued with.

Inputs are daily bars only. Breadth needs a pool of stocks; sector strength is proxied by
sector ETFs because the free feed carries no industry classification.
"""

from __future__ import annotations

import math
from statistics import fmean, pstdev
from typing import Sequence

BAR = dict


# ------------------------------------------------------------------ primitives
def closes(bars: Sequence[BAR]) -> list[float]:
    return [b["close"] for b in bars]


def sma(values: Sequence[float], window: int) -> float | None:
    if len(values) < window:
        return None
    return fmean(values[-window:])


def returns(values: Sequence[float], window: int) -> float | None:
    if len(values) <= window or values[-window - 1] <= 0:
        return None
    return values[-1] / values[-window - 1] - 1


def annualized_vol(values: Sequence[float], window: int = 20) -> float | None:
    if len(values) <= window:
        return None
    rets = []
    for prev, cur in zip(values[-window - 1 : -1], values[-window:]):
        if prev > 0:
            rets.append(cur / prev - 1)
    if len(rets) < 2:
        return None
    return pstdev(rets) * math.sqrt(252)


def percentile_rank(series: Sequence[float], value: float) -> float | None:
    """Share of observations at or below ``value`` — a rank, not a z-score."""
    if not series:
        return None
    below = sum(1 for x in series if x <= value)
    return below / len(series)


def _vol_history(values: Sequence[float], window: int = 20, lookback: int = 250) -> list[float]:
    out: list[float] = []
    start = max(window + 1, len(values) - lookback)
    for end in range(start, len(values) + 1):
        vol = annualized_vol(values[:end], window)
        if vol is not None:
            out.append(vol)
    return out


# ------------------------------------------------------------------ states
def classify(
    *,
    trend_score: int,
    breadth_ratio: float | None,
    vol_level: str,
    volume_level: str,
) -> tuple[str, str]:
    """Map rule outputs to one label. Order matters and is documented in ``RULES``."""
    breadth_strong = breadth_ratio is not None and breadth_ratio >= 0.55
    breadth_weak = breadth_ratio is not None and breadth_ratio <= 0.35

    if trend_score <= -2 and vol_level == "高":
        return "risk_off", "风险释放"
    if trend_score <= -2:
        return "defensive", "偏防御"
    if trend_score >= 2 and vol_level == "高":
        return "overheated", "上行过热"
    if trend_score >= 2 and not breadth_weak:
        return "trend_up", "趋势上行"
    if trend_score >= 1 and breadth_strong:
        return "trend_up", "趋势上行"
    if trend_score >= 0 and breadth_strong and volume_level != "缩量":
        return "risk_on_recovery", "风险偏好修复"
    if trend_score <= -1 and breadth_weak:
        return "defensive", "偏防御"
    return "range", "震荡"


RULES = [
    "趋势分 = (收盘>MA20 ? +1 : -1) + (MA20>MA60 ? +1 : -1)，取值 -2..+2",
    "波动高 = 20日年化波动处于近250日 70% 分位以上；低 = 30% 分位以下",
    "量能放量/缩量 = 近5日成交额均值 / 近20日均值 > 1.15 / < 0.85",
    "宽度 = 股票池中收盘价高于 MA20 的占比",
    "状态按固定优先级判定，见 classify()；同一输入永远得到同一标签",
]


def compute_market_state(
    *,
    index_bars: dict[str, list[BAR]],
    pool_bars: dict[str, list[BAR]],
    sector_bars: dict[str, list[BAR]],
    sector_names: dict[str, str],
    as_of: str | None = None,
) -> dict:
    """Full state object; ``available=false`` when the primary index has no data."""
    primary = index_bars.get("sh000300") or []
    if len(primary) < 70:
        return {
            "available": False,
            "reason": "沪深300 日线不足 70 根，无法计算市场状态",
            "as_of": primary[-1]["date"] if primary else None,
        }

    dates = [b["date"] for b in primary]
    end = dates.index(as_of) if as_of in dates else len(dates) - 1
    primary = primary[: end + 1]
    values = closes(primary)

    close = values[-1]
    ma20 = sma(values, 20)
    ma60 = sma(values, 60)
    ma20_prev = sma(values[:-5], 20) if len(values) > 25 else None
    ret20 = returns(values, 20)
    ret60 = returns(values, 60)

    trend_terms = []
    trend_score = 0
    if ma20 is not None:
        trend_terms.append(("收盘价 vs MA20", f"{close:.2f} / {ma20:.2f}", "上" if close > ma20 else "下"))
        trend_score += 1 if close > ma20 else -1
    if ma20 is not None and ma60 is not None:
        trend_terms.append(("MA20 vs MA60", f"{ma20:.2f} / {ma60:.2f}", "上" if ma20 > ma60 else "下"))
        trend_score += 1 if ma20 > ma60 else -1

    vol = annualized_vol(values, 20)
    vol_hist = _vol_history(values, 20, 250)
    vol_pct = percentile_rank(vol_hist, vol) if (vol is not None and vol_hist) else None
    if vol_pct is None:
        vol_level = "未知"
    elif vol_pct >= 0.70:
        vol_level = "高"
    elif vol_pct <= 0.30:
        vol_level = "低"
    else:
        vol_level = "中"

    amounts = [b.get("amount") for b in primary if b.get("amount") is not None]
    # The feed's day rows carry volume only (hands). Amount is derived as close*volume*100
    # and labelled "估算" in the UI — it is a ratio input, never quoted as exact turnover.
    if not amounts:
        amounts = [b["close"] * b["volume"] * 100 for b in primary if b.get("volume")]
    amount_5 = fmean(amounts[-5:]) if len(amounts) >= 5 else None
    amount_20 = fmean(amounts[-20:]) if len(amounts) >= 20 else None
    vol_ratio = (amount_5 / amount_20) if (amount_5 and amount_20) else None
    if vol_ratio is None:
        volume_level = "未知"
    elif vol_ratio > 1.15:
        volume_level = "放量"
    elif vol_ratio < 0.85:
        volume_level = "缩量"
    else:
        volume_level = "平量"

    above20 = total = 0
    above60 = 0
    for bars in pool_bars.values():
        series = bars[: len(bars)]
        if as_of:
            series = [b for b in bars if b["date"] <= as_of]
        if len(series) < 20:
            continue
        v = closes(series)
        m20 = sma(v, 20)
        if m20 is not None and v[-1] > 0:
            total += 1
            if v[-1] > m20:
                above20 += 1
        if len(v) >= 60:
            m60 = sma(v, 60)
            if m60 is not None:
                above60 += 1 if v[-1] > m60 else 0
    breadth = (above20 / total) if total else None
    breadth60 = (above60 / total) if total else None

    sectors = []
    for symbol, bars in sector_bars.items():
        series = [b for b in bars if not as_of or b["date"] <= as_of]
        if len(series) < 25:
            continue
        r20 = returns(closes(series), 20)
        r5 = returns(closes(series), 5)
        if r20 is None:
            continue
        sectors.append(
            {
                "symbol": symbol,
                "name": sector_names.get(symbol, symbol),
                "ret5": round(r5, 4) if r5 is not None else None,
                "ret20": round(r20, 4),
                "above_ma20": (closes(series)[-1] > (sma(closes(series), 20) or 0)),
            }
        )
    sectors.sort(key=lambda s: s["ret20"], reverse=True)
    for i, s in enumerate(sectors, 1):
        s["rank"] = i
        s["relative"] = "强于大盘" if (ret20 is not None and s["ret20"] > ret20) else "弱于大盘"

    label, label_text = classify(
        trend_score=trend_score,
        breadth_ratio=breadth,
        vol_level=vol_level,
        volume_level=volume_level,
    )

    evidence = []
    for name, observed, direction in trend_terms:
        evidence.append({"rule": name, "observed": observed, "verdict": direction})
    evidence.append(
        {
            "rule": "20日年化波动 vs 近250日分位",
            "observed": f"{vol:.2%} / 分位 {vol_pct:.0%}" if vol is not None and vol_pct is not None else "数据不足",
            "verdict": vol_level,
        }
    )
    evidence.append(
        {
            "rule": "5日均额 / 20日均额",
            "observed": f"{vol_ratio:.2f}" if vol_ratio is not None else "数据不足",
            "verdict": volume_level,
        }
    )
    evidence.append(
        {
            "rule": "股票池站上 MA20 占比",
            "observed": f"{breadth:.0%}（{above20}/{total}）" if breadth is not None else "样本不足",
            "verdict": "强" if (breadth or 0) >= 0.55 else ("弱" if (breadth or 1) <= 0.35 else "中"),
        }
    )

    # Cross-index context. Each index is trimmed to the same as-of date so a missing bar
    # cannot leak a later close into today's state.
    indices: dict[str, dict] = {}
    for symbol, name in (
        ("sh000300", "沪深300"),
        ("sh000905", "中证500"),
        ("sz399006", "创业板指"),
    ):
        bars = [b for b in (index_bars.get(symbol) or []) if not as_of or b["date"] <= as_of]
        if len(bars) < 21:
            continue
        indices[symbol] = {
            "name": name,
            "ret20": _safe(returns(closes(bars), 20)),
            "last": round(bars[-1]["close"], 2),
        }

    return {
        "available": True,
        "as_of": primary[-1]["date"],
        "data_dates": {"start": dates[0], "end": primary[-1]["date"], "bars": len(primary)},
        "label": label,
        "label_text": label_text,
        "trend_score": trend_score,
        "metrics": {
            "close": round(close, 2),
            "ma20": round(ma20, 2) if ma20 else None,
            "ma60": round(ma60, 2) if ma60 else None,
            "ma20_slope_5d": round((ma20 - ma20_prev) / ma20_prev, 4) if ma20 and ma20_prev else None,
            "ret20": round(ret20, 4) if ret20 is not None else None,
            "ret60": round(ret60, 4) if ret60 is not None else None,
            "vol20_annual": round(vol, 4) if vol is not None else None,
            "vol_percentile_1y": round(vol_pct, 3) if vol_pct is not None else None,
            "vol_level": vol_level,
            "amount_ratio_5_20": round(vol_ratio, 3) if vol_ratio is not None else None,
            "volume_level": volume_level,
            "breadth_ma20": round(breadth, 3) if breadth is not None else None,
            "breadth_ma60": round(breadth60, 3) if breadth60 is not None else None,
            "breadth_sample": total,
            "indices": indices,
            "sectors": sectors[:8],
            "sectors_weak": sectors[-4:][::-1] if len(sectors) > 8 else [],
        },
        "evidence": evidence,
        "rules": RULES,
        "computed_at": primary[-1]["date"],
    }


def _safe(value: float | None) -> float | None:
    return round(value, 4) if value is not None else None


def state_history(
    index_bars: dict[str, list[BAR]],
    *,
    step: int = 5,
    lookback: int = 250,
) -> list[dict]:
    """Back-fill the label over recent history using the *index-only* rules.

    Breadth is excluded here because reconstructing a per-day pool snapshot for two years
    would require point-in-time constituents we do not have. The series is therefore
    explicitly labelled "index-only" in the UI — it is a trend/volatility reconstruction,
    not a replay of the full state.
    """
    primary = index_bars.get("sh000300") or []
    if len(primary) < 90:
        return []
    out: list[dict] = []
    values = closes(primary)
    start = max(60, len(primary) - lookback)
    for end in range(start, len(primary) + 1, step):
        window = values[:end]
        ma20, ma60 = sma(window, 20), sma(window, 60)
        if ma20 is None or ma60 is None:
            continue
        score = (1 if window[-1] > ma20 else -1) + (1 if ma20 > ma60 else -1)
        vol = annualized_vol(window, 20)
        hist = _vol_history(window, 20, 120)
        pct = percentile_rank(hist, vol) if (vol is not None and hist) else None
        vol_level = "未知" if pct is None else ("高" if pct >= 0.7 else "低" if pct <= 0.3 else "中")
        label, text = classify(trend_score=score, breadth_ratio=None, vol_level=vol_level, volume_level="未知")
        out.append(
            {
                "date": primary[end - 1]["date"],
                "label": label,
                "label_text": text,
                "close": round(window[-1], 2),
                "trend_score": score,
                "vol_annual": round(vol, 4) if vol is not None else None,
            }
        )
    return out
