"""Conservative, dependency-free risk audit for completed positional trades.

Prices are adjusted and strictly positive; paths are chronological, starting at entry.
Never treat an unobserved target as a win. Targets are evaluated against the
high/low path only when supplied, otherwise close-only (conservative).
"""
from dataclasses import dataclass
from typing import Optional, Sequence

@dataclass(frozen=True)
class TradeAudit:
    status: str
    return_pct: Optional[float]
    max_adverse_pct: Optional[float]
    max_favorable_pct: Optional[float]
    target_10: bool
    target_20: bool
    target_30: bool

def audit_trade(entry: float, closes: Sequence[float], *, exited: bool,
                adjusted: bool, highs: Optional[Sequence[float]] = None,
                lows: Optional[Sequence[float]] = None) -> TradeAudit:
    if not adjusted:
        return TradeAudit("UNVERIFIED_CORPORATE_ACTION", None, None, None, False, False, False)
    if not closes or entry <= 0 or any(p <= 0 for p in closes):
        raise ValueError("Entry and all prices must be positive, with at least one observation")
    if (highs is None) != (lows is None):
        raise ValueError("Highs and lows must both be provided")
    if highs is not None:
        if len(highs) != len(closes) or len(lows) != len(closes):
            raise ValueError("OHLC lengths must match")
        if any(l <= 0 or h < l or not l <= c <= h for l, c, h in zip(lows, closes, highs)):
            raise ValueError("Invalid OHLC prices")
    peaks = highs if highs is not None else closes
    troughs = lows if lows is not None else closes
    favorable = (max(peaks) / entry - 1) * 100
    adverse = (min(troughs) / entry - 1) * 100
    realized = (closes[-1] / entry - 1) * 100 if exited else None
    return TradeAudit("CLOSED" if exited else "OPEN_CENSORED", realized,
                      min(0.0, adverse), max(0.0, favorable),
                      favorable >= 10, favorable >= 20, favorable >= 30)

def summarize(trades: Sequence[TradeAudit]) -> dict:
    verified = [t for t in trades if t.status in ("CLOSED", "OPEN_CENSORED")]
    closed = [t for t in verified if t.status == "CLOSED"]
    def ratio(n: int, d: int) -> Optional[float]:
        return round(100 * n / d, 2) if d else None
    return {
        "total": len(trades),
        "verified": len(verified),
        "closed": len(closed),
        "open_censored": len(verified) - len(closed),
        "unverified": len(trades) - len(verified),
        "closed_win_rate_pct": ratio(sum(t.return_pct > 0 for t in closed), len(closed)),
        "target_10_observed_pct": ratio(sum(t.target_10 for t in verified), len(verified)),
        "target_20_observed_pct": ratio(sum(t.target_20 for t in verified), len(verified)),
        "target_30_observed_pct": ratio(sum(t.target_30 for t in verified), len(verified)),
        "worst_adverse_pct": min((t.max_adverse_pct for t in verified), default=None),
    }
