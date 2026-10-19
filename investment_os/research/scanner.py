"""Opportunity radar: real cross-sectional factor ranking with an explicit quality gate.

The old endpoint returned ``opportunities: []`` unconditionally. This module replaces it
with a computation that can be wrong in public: every candidate carries the factors that
produced its score, the data date it was computed on, and the condition that would
invalidate it.

What it deliberately does **not** do:
  * no demo rows to fill an empty table — an empty result is reported as empty;
  * no "catalyst" invented from nothing: event data is not connected this round, and the
    field says so;
  * no claim of a whole-market ranking: the universe is the top-N turnover list, and the
    coverage note travels with the result.
"""

from __future__ import annotations

import math
from statistics import fmean, pstdev
from typing import Sequence

from investment_os.research import dataset as dataset_mod
from investment_os.research.backtest import Series
from investment_os.research.store import ResearchStore


def _pct_rank(values: Sequence[float], value: float) -> float:
    if not values:
        return 0.0
    below = sum(1 for v in values if v <= value)
    return below / len(values)


def _safe_ret(closes: list[float], n: int) -> float | None:
    if len(closes) <= n or closes[-1 - n] <= 0:
        return None
    return closes[-1] / closes[-1 - n] - 1


def _vol(closes: list[float], n: int = 20) -> float | None:
    if len(closes) <= n:
        return None
    rets = [closes[i] / closes[i - 1] - 1 for i in range(len(closes) - n, len(closes)) if closes[i - 1] > 0]
    if len(rets) < 5:
        return None
    return pstdev(rets) * math.sqrt(252)


def compute_candidates(
    *,
    store: ResearchStore,
    dataset: dict,
    top_n: int = 8,
    persist: bool = True,
) -> dict:
    payload = dataset.get("payload") or {}
    usable: list[str] = payload.get("usable") or []
    if not usable:
        return {
            "available": False,
            "reason": "数据集没有通过质量门的标的",
            "candidates": [],
        }

    panel = store.load_bars(usable, start=dataset.get("start_date"), end=dataset.get("end_date"))
    names = {row["symbol"]: row["name"] for row in store.load_universe()}

    rows: list[dict] = []
    excluded: list[dict] = []
    as_of = None

    for symbol, bars in panel.items():
        if len(bars) < 80:
            excluded.append({"symbol": symbol, "reason": f"日线仅 {len(bars)} 根"})
            continue
        gate = dataset_mod.quality_gate(symbol, bars)
        if not gate["usable"]:
            excluded.append({"symbol": symbol, "reason": "；".join(gate["reasons"])})
            continue
        ser = Series(symbol, bars)
        last_date = bars[-1]["date"]
        as_of = max(as_of or last_date, last_date)
        closes = ser.closes
        price = closes[-1]

        mom20 = _safe_ret(closes, 20)
        ret5 = _safe_ret(closes, 5)
        vol20 = _vol(closes, 20)
        ma20 = fmean(closes[-20:]) if len(closes) >= 20 else None
        high60 = max(closes[-60:]) if len(closes) >= 60 else None
        amount5 = fmean([b["close"] * b["volume"] * 100 for b in bars[-5:]])
        amount20 = fmean([b["close"] * b["volume"] * 100 for b in bars[-20:]])
        if None in (mom20, vol20, ma20):
            excluded.append({"symbol": symbol, "reason": "关键因子缺失"})
            continue

        bar = bars[-1]
        rows.append(
            {
                "symbol": symbol,
                "name": names.get(symbol, symbol),
                "date": last_date,
                "price": round(price, 2),
                "mom20": mom20,
                "ret5": ret5,
                "vol20": vol20,
                "ma20_gap": price / ma20 - 1 if ma20 else None,
                "drawdown60": (price / high60 - 1) if high60 else None,
                "amount_ratio": (amount5 / amount20) if amount20 else None,
                "amount_5d": amount5,
                "suspended": bar["volume"] <= 0,
            }
        )

    if not rows:
        return {"available": False, "reason": "没有可计算因子的标的", "candidates": [], "excluded": excluded[:20]}

    mom_pool = [r["mom20"] for r in rows]
    vol_pool = [r["vol20"] for r in rows]
    trend_pool = [r["ma20_gap"] for r in rows if r["ma20_gap"] is not None]
    amount_pool = [r["amount_ratio"] for r in rows if r["amount_ratio"] is not None]

    for row in rows:
        p_mom = _pct_rank(mom_pool, row["mom20"])
        p_vol = _pct_rank(vol_pool, row["vol20"])
        p_trend = _pct_rank(trend_pool, row["ma20_gap"]) if row["ma20_gap"] is not None else 0.5
        p_amount = _pct_rank(amount_pool, row["amount_ratio"]) if row["amount_ratio"] is not None else 0.5
        # Momentum carries the thesis; low volatility is a penalty, not a signal; trend
        # position and volume confirm. Weights are fixed and documented on the page.
        score = 0.40 * p_mom + 0.25 * (1 - p_vol) + 0.20 * p_trend + 0.15 * p_amount
        if row["suspended"]:
            score *= 0.5  # cannot be traded today: keep it visible but ranked down
        row.update(
            {
                "score": round(score, 4),
                "p_mom": round(p_mom, 3),
                "p_vol": round(p_vol, 3),
                "p_trend": round(p_trend, 3),
                "p_amount": round(p_amount, 3),
            }
        )

    rows.sort(key=lambda r: r["score"], reverse=True)
    selected = rows[:top_n]
    for i, row in enumerate(selected, 1):
        row["rank"] = i
        row["factors"] = [
            {"key": "mom20", "label": "20日动量", "value": round(row["mom20"], 4), "percentile": row["p_mom"]},
            {"key": "vol20", "label": "20日波动", "value": round(row["vol20"], 4), "percentile": row["p_vol"], "direction": "low_better"},
            {"key": "ma20_gap", "label": "距MA20", "value": round(row["ma20_gap"], 4) if row["ma20_gap"] is not None else None, "percentile": row["p_trend"]},
            {"key": "amount_ratio", "label": "5日量能比", "value": round(row["amount_ratio"], 3) if row["amount_ratio"] is not None else None, "percentile": row["p_amount"]},
            {"key": "drawdown60", "label": "距60日高点", "value": round(row["drawdown60"], 4) if row["drawdown60"] is not None else None},
        ]
        row["window"] = "5–20 个交易日"
        row["tradable"] = {
            "status": "停牌/无成交" if row["suspended"] else "可交易（按下一交易日开盘）",
            "note": "回测假设 T+1 开盘成交；涨停或停牌时无法买入",
        }
        row["thesis"] = (
            f"20 日动量位于池内前 {round((1 - row['p_mom']) * 100)}%，"
            f"距 MA20 {round((row['ma20_gap'] or 0) * 100, 1)}%，"
            f"波动处于池内最低 {round((1 - row['p_vol']) * 100)}% 区间。"
        )
        row["risk"] = (
            f"若市场转弱，{round(abs(row['drawdown60'] or 0) * 100, 1)}% 的距高点回撤可能继续扩大；"
            f"该分数不含基本面与事件信息。"
        )
        row["invalidation"] = "收盘跌破 MA20 且 20 日动量转负，或成交额萎缩至池内后 30%"
        row["catalyst"] = None
        row["catalyst_note"] = "本轮未接入事件数据，不提供催化判断"
        row["research_link"] = f"#/research/{row['symbol']}"
        row["data_as_of"] = row["date"]
        row.pop("p_mom", None)
        row.pop("p_vol", None)
        row.pop("p_trend", None)
        row.pop("p_amount", None)

    universe_meta = store.get_meta("universe") or {}
    result = {
        "available": True,
        "as_of": as_of,
        "computed_at": as_of,
        "candidates": selected,
        "coverage": {
            "universe_size": len(usable),
            "eligible": len(rows),
            "excluded": len(excluded),
            "excluded_sample": excluded[:10],
            "coverage_note": universe_meta.get("coverage_note")
            or f"候选来自 {len(usable)} 只通过质量门的标的，不是全市场。",
            "method": "20日动量 40% + 低波动 25% + 距MA20 20% + 5日量能 15%，横截面百分位打分",
        },
        "source": dataset.get("source"),
        "dataset_id": dataset.get("id"),
        "risk_note": "候选是研究起点，不是买入建议；不含基本面、估值与事件证据。",
    }
    if persist and selected:
        store.save_candidates(as_of or "", selected)
        store.set_meta("last_scan", {k: v for k, v in result.items() if k != "candidates"})
    return result
