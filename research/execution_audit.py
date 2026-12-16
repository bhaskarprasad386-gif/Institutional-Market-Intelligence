"""Chronological long-only EOD execution simulator.

Uses next-session open entries and daily OHLC. If stop and target are touched
within the same candle, assumes stop first (conservative, not tick reconstruction).
Gap-through stops fill at the opening price, not the intended stop.
"""
from dataclasses import dataclass
from typing import Optional, Sequence

@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float

@dataclass(frozen=True)
class Execution:
    status: str
    entry: float
    exit_price: Optional[float]
    exit_bar: Optional[int]
    gross_pct: Optional[float]
    net_pct: Optional[float]
    max_adverse_pct: float
    max_favorable_pct: float

def simulate_long(bars: Sequence[Bar], *, stop_pct: float,
                  target_pct: float, round_trip_cost_pct: float = 0.0,
                  max_bars: Optional[int] = None) -> Execution:
    if not bars or stop_pct <= 0 or target_pct <= 0 or round_trip_cost_pct < 0:
        raise ValueError("Bars, stop and target required; costs cannot be negative")
    if max_bars is not None and max_bars <= 0:
        raise ValueError("max_bars must be positive")
    for b in bars:
        if b.low <= 0 or not (b.low <= b.open <= b.high and b.low <= b.close <= b.high):
            raise ValueError("Invalid OHLC")
    entry = bars[0].open
    stop = entry * (1 - stop_pct / 100)
    target = entry * (1 + target_pct / 100)
    adverse, favorable = 0.0, 0.0
    window = bars[:max_bars] if max_bars is not None else bars
    for i, b in enumerate(window):
        # Opening gaps determine fill before the day's high/low.
        if b.open <= stop:
            price, status = b.open, "STOP_GAP"
        elif b.open >= target:
            price, status = b.open, "TARGET_GAP"
        elif b.low <= stop:
            price, status = stop, "STOP"  # also resolves same-bar collision
        elif b.high >= target:
            price, status = target, "TARGET"
        else:
            price, status = None, "OPEN_CENSORED"
        if price is None:
            adverse = min(adverse, (b.low / entry - 1) * 100)
            favorable = max(favorable, (b.high / entry - 1) * 100)
        else:
            # Intrabar ordering unknown: don't claim post-exit extrema.
            move = (price / entry - 1) * 100
            adverse = min(adverse, move)
            favorable = max(favorable, move)
            return Execution(status, entry, price, i, move,
                             move - round_trip_cost_pct, adverse, favorable)
    if max_bars is not None and len(window) == max_bars:
        # The holding horizon has genuinely elapsed: realize the last close.
        price = window[-1].close
        move = (price / entry - 1) * 100
        adverse = min(adverse, move)
        favorable = max(favorable, move)
        return Execution("TIME_EXIT", entry, price, len(window)-1, move,
                         move - round_trip_cost_pct, adverse, favorable)
    return Execution("OPEN_CENSORED", entry, None, None, None, None,
                     adverse, favorable)
