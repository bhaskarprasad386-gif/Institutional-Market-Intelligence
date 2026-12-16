#!/usr/bin/env python3
"""Fail-closed positional EOD research scanner. No broker or order transport."""
import datetime as dt
import math
from collections import defaultdict

# The original five engines are frozen for legacy parity. New RSI35 variants
# are experimental and must be evaluated against the same data and horizons.
LEGACY_ENGINES=("RSI30_WATCH","RSI30_RS20","RSI30_RS5_RS20","RSI30_RS20_RS60","RSI_SUPPORT_SC_RS20")
RSI35_ENGINES=("RSI35_WATCH","RSI35_RS20","RSI35_RS5_RS20","RSI35_RS20_RS60","RSI35_SUPPORT_SC_RS20")
TRIPLE_RS_ENGINES=("RSI30_RS5_RS20_RS60","RSI35_RS5_RS20_RS60")
RESEARCH_ENGINES=LEGACY_ENGINES+RSI35_ENGINES+TRIPLE_RS_ENGINES
WATCH_ENGINES=frozenset(("RSI30_WATCH","RSI35_WATCH"))

def threshold_crossed(previous,current,threshold):
    """A completed weekly downward crossing; exact unrounded RSI."""
    return previous>=threshold and current<threshold

def weekly_engine_matches(previous,current,rs):
    # Research inputs must be finite; missing/invalid RS cannot authorize a setup.
    if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v)
           for v in (previous,current)):
        return []
    if not isinstance(rs,dict):
        return []
    rs={k:(v if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) else None)
        for k,v in rs.items()}
    result=[]
    for level in (30,35):
        if not threshold_crossed(previous,current,level):
            continue
        prefix=f"RSI{level}_"
        result.append((prefix+"WATCH",level))
        if rs.get("20") is not None and rs["20"]>0:
            result.append((prefix+"RS20",level))
            if rs.get("5") is not None and rs["5"]>0:
                result.append((prefix+"RS5_RS20",level))
            if rs.get("60") is not None and rs["60"]>0:
                result.append((prefix+"RS20_RS60",level))
            if (rs.get("5") is not None and rs["5"]>0
                    and rs.get("60") is not None and rs["60"]>0):
                result.append((prefix+"RS5_RS20_RS60",level))
    return result


def day(s):
    return dt.date.fromisoformat(s)

def positive(v):
    if isinstance(v, bool):
        raise ValueError("boolean price")
    v = float(v)
    if not math.isfinite(v) or v <= 0:
        raise ValueError("invalid price")
    return v

def wilder(values, period=14):
    if len(values) <= period:
        return []
    changes = [b-a for a,b in zip(values, values[1:])]
    g = sum(max(x,0) for x in changes[:period])/period
    l = sum(max(-x,0) for x in changes[:period])/period
    def value():
        return 100-100/(1+g/l) if l else (100.0 if g else 50.0)
    out=[value()]
    for x in changes[period:]:
        g=(g*(period-1)+max(x,0))/period
        l=(l*(period-1)+max(-x,0))/period
        out.append(value())
    return out

def adjusted_rows(rows, actions, asof):
    """Use only reviewed events effective as of the evaluation date.
    Demerger restarts the series; no invented entitlement prices."""
    dates=[r["tradeDate"] for r in rows]
    if dates != sorted(set(dates)):
        raise ValueError("duplicate or unordered cash dates")
    events=sorted((e for e in actions if e["date"] <= asof),key=lambda e:e["date"])
    reset=max((e["date"] for e in events if e["kind"]=="RESET"),default="")
    out=[]
    for r in rows:
        d=r["tradeDate"]
        if d>asof or d<reset:
            continue
        factor=1.0
        for e in events:
            if e["kind"] not in ("RESET","SPLIT","BONUS"):
                raise ValueError("unsupported action")
            if e["kind"] != "RESET" and d<e["date"]:
                factor*=positive(e["priceFactor"])
        close=positive(r["closePrice"])*factor
        low=r.get("lowPrice")
        out.append({"date":d,"close":close,"low":positive(low)*factor if low is not None else None})
    return out

def completed_week_dates(sessions, asof):
    """Calendar must include the remaining scheduled sessions in current week."""
    groups=defaultdict(list)
    for s in sessions:
        d=day(s)
        groups[d.isocalendar()[:2]].append(s)
    return sorted(max(g) for g in groups.values() if max(g)<=asof)

def relative_strength(index, benchmark, sessions, date, n):
    past=[s for s in sessions if s<=date]
    if len(past)<=n or past[-1]!=date:
        return None
    window=past[-n-1:]
    if any(s not in index or s not in benchmark for s in window):
        return None
    first=window[0]
    # Percentage change of sector/NIFTY, consistent with the historical ledger.
    sector_growth = positive(index[date]) / positive(index[first])
    benchmark_growth = positive(benchmark[date]) / positive(benchmark[first])
    return 100 * (sector_growth / benchmark_growth - 1)

def crossing_levels(prev, curr):
    return [n for n in (40,30,25) if threshold_crossed(prev,curr,n)]

def monthly_support(rows, sessions, signal):
    d=day(signal)
    first=d.replace(day=1)
    prior=[s for s in sessions if s<first.isoformat()]
    by={r["date"]:r for r in rows}
    for count in (1,3):
        m=first.year*12+first.month-1-count
        start=dt.date(m//12,m%12+1,1).isoformat()
        if not prior or prior[0]>start and day(prior[0]).month!=day(start).month:
            continue
        expected=[s for s in prior if s>=start]
        if not expected or any(s not in by or by[s]["low"] is None for s in expected):
            continue
        low=min(by[s]["low"] for s in expected)
        if 0<=by[signal]["close"]/low-1<=0.03:
            return True
    return False

def short_covering(current, previous, symbol, date, prior_date):
    """Use same nearest unexpired stock future, no expiry-switch OI comparison."""
    def valid(rows, d):
        return [r for r in rows if r.get("symbol")==symbol and r.get("tradeDate")==d
                and r.get("instrumentType") in ("STF","FUTSTK") and r.get("expiryDate","")>=date]
    a=valid(current,date); b=valid(previous,prior_date)
    if not a:
        return False
    expiry=min(r["expiryDate"] for r in a)
    a=[r for r in a if r["expiryDate"]==expiry]
    b=[r for r in b if r["expiryDate"]==expiry]
    if len(a)!=1 or len(b)!=1:
        return False
    try:
        return (positive(a[0]["lotSize"])==positive(b[0]["lotSize"])
                and positive(a[0]["futuresClose"])>positive(b[0]["futuresClose"])
                and 0<=float(a[0]["openInterest"])<positive(b[0]["openInterest"]))
    except (ValueError,KeyError,TypeError):
        return False

def evaluate(stock, raw, sessions, indices, review, asof, futures, *, include_rsi35=True):
    symbol=stock["symbol"]
    result={"symbol":symbol,"sector":stock.get("sector"),"status":"BLOCKED","reasons":[],
            "marketDate":asof,"strategies":[],"matches":[],"ordersEnabled":False}
    try:
        if not review or not review.get("source") or not review.get("verifiedFrom") or review.get("verifiedThrough","")<asof:
            raise ValueError("CORPORATE_ACTION_REVIEW_REQUIRED")
        dates=[s for s in sessions if s<=asof]
        if not dates or dates[-1]!=asof:
            raise ValueError("SESSION_CALENDAR_MISMATCH")
        if not raw or raw[-1]["tradeDate"]!=asof:
            raise ValueError("MISSING_LATEST_CASH")
        if raw[0]["tradeDate"]<review["verifiedFrom"]:
            raise ValueError("CORPORATE_ACTION_HISTORY_NOT_COVERED")
        rows=adjusted_rows(raw,review.get("actions",[]),asof)
        by={r["date"]:r for r in rows}
        if not rows or any(s not in by for s in dates if s>=rows[0]["date"]):
            raise ValueError("CASH_SESSION_GAP")
        weeks=[s for s in completed_week_dates(sessions,asof) if s>=rows[0]["date"]]
        if any(s not in by for s in weeks):
            raise ValueError("WEEKLY_SESSION_GAP")
        # Minimum 52 completed weeks to reduce seed sensitivity.
        if len(weeks)<52:
            raise ValueError("INSUFFICIENT_WEEKLY_WARMUP")
        rsis=wilder([by[s]["close"] for s in weeks])
        series=dict(zip(weeks[14:],rsis))
        latest=weeks[-1]
        result.update({"weeklyDate":latest,"rsi":series[latest],"previousRsi":series[weeks[-2]],
                       "referenceClose":by[asof]["close"]})
        sector=review.get("sectorIndex")
        idx=indices.get(sector,{})
        benchmark=indices.get("NIFTY 50",{})
        result["sectorIndex"]=sector
        def strengths(d):
            return {str(n):relative_strength(idx,benchmark,dates,d,n) for n in (5,20,60)}
        result["rs"]=strengths(asof)
        def pos(rs,n):
            return rs[str(n)] is not None and rs[str(n)]>0
        def add(engine, signal, level, rs):
            result["matches"].append({"strategy":engine,"signalDate":signal,
                    "confirmationDate":asof,"rsiLevel":level,"rsi":series[signal],
                    "rs":rs,"entryPolicy":"NEXT_SESSION_OPEN_UNFILLED",
                    "signalId":f"{symbol}:{signal}:{level}:{engine}"})
        if latest==asof:
            for name,level in weekly_engine_matches(series[weeks[-2]],series[latest],result["rs"]):
                if level!=35 or include_rsi35:
                    add(name,latest,level,result["rs"])
        # Delayed short covering: up to 20 sessions from next session after signal.
        # Do not repeat a setup already confirmed by a previous covering observation.
        for i, signal in enumerate(weeks[15:],15):
            elapsed=len([s for s in dates if signal<s<=asof])
            if not 1<=elapsed<=20:
                continue
            levels=crossing_levels(series[weeks[i-1]],series[signal])
            cross35=include_rsi35 and threshold_crossed(series[weeks[i-1]],series[signal],35)
            if not (levels or cross35) or not monthly_support(rows,dates,signal):
                continue
            window=[s for s in dates if signal<s<=asof]
            if any(s not in futures or dates[dates.index(s)-1] not in futures for s in window):
                result["reasons"].append("FUTURES_HISTORY_INCOMPLETE")
                continue
            first=next((s for s in window if short_covering(futures[s],futures[dates[dates.index(s)-1]],symbol,s,dates[dates.index(s)-1])),None)
            if first==asof and pos(result["rs"],20):
                # One crossing event, highest threshold first, retain actual level.
                if levels:
                    add("RSI_SUPPORT_SC_RS20",signal,max(levels),result["rs"])
                if cross35:
                    add("RSI35_SUPPORT_SC_RS20",signal,35,result["rs"])
        result["strategies"]=sorted(set(m["strategy"] for m in result["matches"]))
        if any(s is None for s in result["rs"].values()):
            result["reasons"].append("SECTOR_INDEX_HISTORY_INCOMPLETE")
        result["experimentalStrategies"]=[x for x in result["strategies"] if x in RSI35_ENGINES or x in TRIPLE_RS_ENGINES]
        result["status"]="SETUP" if any(x not in WATCH_ENGINES for x in result["strategies"]) else ("WATCH" if result["strategies"] else "NO_SETUP")
        if result["reasons"] and result["status"]=="NO_SETUP":
            result["status"]="PARTIAL"
    except (ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as exc:
        result["reasons"].append(str(exc))
        result["status"]="BLOCKED"
        result["strategies"]=[]
        result["matches"]=[]
        result["experimentalStrategies"]=[]
    return result
