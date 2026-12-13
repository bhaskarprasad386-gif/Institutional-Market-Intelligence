"""Historical price-structure research, not live entry recommendations.

All levels are computed from information available by the signal close.
Daily close pivots are explicitly proxies for intraday support/resistance.
Thresholds are fixed exploratory hypotheses, not calibrated probabilities.
"""
from statistics import median
import math

VARIANTS = ("structure_risk_space", "structure_breakout", "structure_pullback",
            "structure_rollover", "structure_fresh_positioning")


def positive(x):
    return isinstance(x, (float, int)) and math.isfinite(x) and x > 0


def pct(a, b):
    return 100 * (a / b - 1)


def structure(history, current, cost_pct=.3):
    """Prior 60 consecutive bars and current signal close.

    Confirmed pivots require two observations on either side, all prior to
    the signal day. No unobserved pivot or fabricated resistance in price discovery.
    """
    if len(history) != 60 or not current:
        return None
    rows = history + [current]
    if any(not row or not positive(row.get("close")) for row in rows):
        return None
    closes = [row["close"] for row in rows]
    if any(abs(pct(b, a)) >= 25 for a, b in zip(closes, closes[1:])):
        return None
    use_ohlc = all(all(positive(row.get(k)) for k in ("open","high","low")) and
                   row["low"] <= min(row["open"],row["close"]) <=
                   max(row["open"],row["close"]) <= row["high"] for row in rows)
    high = [r["high"] for r in history] if use_ohlc else closes[:-1]
    low = [r["low"] for r in history] if use_ohlc else closes[:-1]
    p = closes[-1]
    if use_ohlc:
        ranges = [max(rows[i]["high"]-rows[i]["low"],
                      abs(rows[i]["high"]-closes[i-1]),
                      abs(rows[i]["low"]-closes[i-1])) for i in range(47,61)]
        noise = median(ranges)
    else:
        noise = median(abs(b-a) for a,b in zip(closes[-21:-1], closes[-20:]))
    if noise <= 0:
        return None
    tops, bottoms = [], []
    for i in range(2,58):
        h = high[i]
        l = low[i]
        if all(h > high[j] for j in (i-2,i-1,i+1,i+2)):
            tops.append(h)
        if all(l < low[j] for j in (i-2,i-1,i+1,i+2)):
            bottoms.append(l)
    # A broken resistance can become a candidate support, not proof of a retest.
    recent_high = max(high[-10:])
    recent_low = min(low[-10:])
    support_options = [x for x in bottoms + tops + [recent_low] if x < p]
    resistance_options = [x for x in tops + [max(high)] if x > p]
    if not support_options:
        return None
    support = max(support_options)
    resistance = min(resistance_options) if resistance_options else None
    invalidation = support - .5*noise
    if invalidation <= 0:
        return None
    risk = 100*(p-invalidation)/p
    room = 100*(resistance-p)/p if resistance is not None else None
    rr = (room-cost_pct)/(risk+cost_pct) if room is not None else None
    upper = min(p+.5*noise, (resistance+2*invalidation)/(3*(1+cost_pct/100))) if resistance is not None else p+.5*noise
    breakout = closes[-2] <= recent_high < p <= recent_high+.75*noise
    trend = p > median(closes[-21:-1]) > median(closes[-41:-21])
    pullback = (trend and p>closes[-2] and p-support<=1.5*noise and p<recent_high)
    return dict(source="OHLC_PIVOTS" if use_ohlc else "CLOSE_PIVOT_PROXY",
                reference=p, support=support, resistance=resistance, noise=noise,
                invalidation=invalidation, risk_pct=risk, room_pct=room,
                reward_risk=rr, max_entry=upper,
                breakout=breakout, pullback=pullback, trend=trend,
                price_discovery=resistance is None)


def structure_candidates(current, cash, past, early, rollover, cost_pct=.3):
    """Test independent geometry and positioning combinations.
    Price discovery is reported separately and never assigned synthetic reward.
    """
    if len(past)!=60:
        return
    for symbol, f in current.items():
        row=cash.get(symbol)
        if row is None:
            continue
        g=structure([d.get(symbol) for d in past],row,cost_pct)
        if not g:
            continue
        risk_ok = .5 <= g["risk_pct"] <= 3 and g["max_entry"] >= g["reference"]
        space = risk_ok and g["reward_risk"] is not None and g["reward_risk"]>=2
        migration = f["near_delta"]<0<f["deferred_delta"]
        fresh = f["oi_pct"]>=.5 and not migration
        checks=(space and symbol in early,
                space and g["breakout"] and fresh,
                space and g["pullback"] and fresh,
                space and symbol in rollover,
                space and fresh and g["trend"])
        for v,ok in zip(VARIANTS,checks):
            if ok:
                yield symbol,v,g


def entry_geometry_at_price(g, entry, cost_pct=.3):
    """Observed price diagnostic only: no inferred executable limit fills."""
    if not positive(entry):
        return "MISSING"
    if entry<=g["invalidation"]:
        return "INVALIDATED"
    if entry>g["max_entry"]:
        return "CHASE"
    if 100*(entry-g["invalidation"])/entry > 3:
        return "RISK_TOO_WIDE"
    if g["resistance"] is None:
        return "NO_KNOWN_RESISTANCE"
    risk=entry-g["invalidation"]+entry*cost_pct/100
    reward=g["resistance"]-entry-entry*cost_pct/100
    return "VALID" if reward>=2*risk else "INSUFFICIENT_ROOM"
