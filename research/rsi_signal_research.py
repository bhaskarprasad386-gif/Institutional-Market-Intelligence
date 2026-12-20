"""Leakage-aware EOD RSI + relative-strength research signal generator.

Data must be adjusted and aligned to a benchmark on identical dates.
RS20/RS60 measure stock vs benchmark percentage change over N sessions.
RSI uses Wilder smoothing; all signals are computed at close and entered
at the next bar open. No signal is a recommendation or guaranteed win.
"""
from dataclasses import dataclass
from typing import Sequence
from execution_audit import Bar, simulate_long

@dataclass(frozen=True)
class Daily:
    date: str
    open: float
    high: float
    low: float
    close: float
    benchmark_close: float

def rsi_wilder(closes: Sequence[float], period: int = 14) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return out
    diffs = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gain = sum(max(x, 0) for x in diffs[:period]) / period
    loss = sum(max(-x, 0) for x in diffs[:period]) / period
    for i in range(period, len(closes)):
        if i > period:
            d = diffs[i - 1]
            gain = (gain * (period - 1) + max(d, 0)) / period
            loss = (loss * (period - 1) + max(-d, 0)) / period
        out[i] = 100.0 if loss == 0 and gain > 0 else (50.0 if loss == gain == 0
                 else 100 - 100 / (1 + gain / loss))
    return out

def relative_strength(rows: Sequence[Daily], i: int, lookback: int) -> float | None:
    if lookback <= 0 or i < lookback:
        return None
    stock = rows[i].close / rows[i-lookback].close
    benchmark = rows[i].benchmark_close / rows[i-lookback].benchmark_close
    return (stock / benchmark - 1) * 100

def research_signals(rows: Sequence[Daily], *, rsi_threshold: int = 35,
                     rs_windows: tuple[int, ...] = (20, 60),
                     max_holding_bars: int = 60,
                     stop_pct: float = 8, target_pct: float = 20,
                     cost_pct: float = 0.5) -> list[dict]:
    if rsi_threshold not in (30, 35) or not rs_windows or any(w <= 0 for w in rs_windows):
        raise ValueError("Supported RSI thresholds: 30/35; positive RS windows")
    if len({r.date for r in rows}) != len(rows) or [r.date for r in rows] != sorted(r.date for r in rows):
        raise ValueError("Dates must be sorted unique ISO dates")
    for r in rows:
        if min(r.low, r.benchmark_close) <= 0 or not (r.low <= r.open <= r.high and r.low <= r.close <= r.high):
            raise ValueError("Invalid adjusted OHLC/benchmark")
    rsis = rsi_wilder([r.close for r in rows])
    signals = []
    next_available = 0
    for i in range(max(14, *rs_windows), len(rows) - 1):
        if i < next_available or rsis[i] is None or rsis[i] > rsi_threshold:
            continue
        rs = {w: relative_strength(rows, i, w) for w in rs_windows}
        if any(v is None or v <= 0 for v in rs.values()):
            continue
        window = rows[i+1:i+1+max_holding_bars]
        result = simulate_long([Bar(r.open,r.high,r.low,r.close) for r in window],
                               stop_pct=stop_pct,target_pct=target_pct,
                               round_trip_cost_pct=cost_pct,max_bars=max_holding_bars)
        signals.append({"signal_date": rows[i].date, "entry_date": rows[i+1].date,
                        "rsi": round(rsis[i], 3), "rs": {str(k): round(v,3) for k,v in rs.items()},
                        "status": result.status, "net_pct": result.net_pct,
                        "entry": result.entry, "exit_price": result.exit_price,
                        "exit_date": rows[i+1+result.exit_bar].date if result.exit_bar is not None else None})
        # One position at a time; open positions block later signals through available data.
        next_available = (i + 2 + result.exit_bar) if result.exit_bar is not None else len(rows)
    return signals
