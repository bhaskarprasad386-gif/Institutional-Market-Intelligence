"""Deterministic forward research ledger; no order placement or actual fills."""
import calendar
import datetime as dt
from positional_rsi import positive, WATCH_ENGINES, RSI35_ENGINES, TRIPLE_RS_ENGINES

def add_months(date, months):
    d=dt.date.fromisoformat(date)
    m=d.year*12+d.month-1+months
    return dt.date(m//12,m%12+1,min(d.day,calendar.monthrange(m//12,m%12+1)[1])).isoformat()

def register(previous, snapshot):
    """Register only confirmed EOD snapshots, not retroactively manufactured signals."""
    if not isinstance(previous,dict) or previous.get("schemaVersion")!=1 or previous.get("ordersEnabled") is not False:
        raise ValueError("invalid ledger schema")
    if not isinstance(previous.get("entries"),dict):
        raise ValueError("invalid ledger entries")
    entries={k:dict(v) for k,v in previous["entries"].items()}
    date=snapshot["marketDate"]
    for row in snapshot["rows"]:
        if row.get("status")!="SETUP":
            continue
        matches=[m for m in row.get("matches",[]) if m["confirmationDate"]==date and m["strategy"] not in WATCH_ENGINES]
        if not matches:
            continue
        key=row["symbol"]+":"+date
        ids=sorted(set(m["signalId"] for m in matches))
        if key in entries:
            if entries[key]["signalIds"]!=ids:
                raise ValueError("existing signal revision requires review: "+key)
            continue
        entries[key]={"symbol":row["symbol"],"confirmationDate":date,
                      "signalIds":ids,"strategies":sorted(set(m["strategy"] for m in matches)),
                      "entryPolicy":"SIMULATED_NEXT_NSE_OPEN","ordersEnabled":False,
                      "experimentalStrategies":sorted({m["strategy"] for m in matches if m["strategy"] in RSI35_ENGINES or m["strategy"] in TRIPLE_RS_ENGINES})}
    return entries

def path_metrics(rows, entry_date, entry_price, actions, end, asof):
    """Evaluate close targets on a split/bonus-normalized entry basis.
    Stop at a missing session or a demerger; do not infer a later target hit."""
    returns=[]; highs=[]; lows=[]; hits={}
    first_close=None; first_high=None
    first_loss = first_recovery = None
    worst_close = worst_low = 0.0

    def risk_snapshot():
        return {
            "worstCloseLossPct": worst_close if returns else None,
            "worstIntradayLossPct": worst_low if returns and len(lows) == len(returns) else None,
            "firstLosingClose": first_loss,
            "firstCloseRecovery": first_recovery,
            "riskThrough": last,
        }

    status="PENDING"
    factor=1.
    last=None
    for date,row in rows:
        if date>end or date>asof:
            break
        if any(e["date"]==date and e["kind"]=="RESET" and date>entry_date for e in actions):
            status="CORPORATE_ACTION_REVIEW";break
        for e in actions:
            if e["date"]==date and date>entry_date and e["kind"] in ("SPLIT","BONUS"):
                factor*=positive(e["priceFactor"])
        try:
            c=positive(row["closePrice"])/factor
        except (ValueError,KeyError,TypeError):
            status="DATA_GAP";break
        ret=(c/entry_price-1)*100
        returns.append(ret);last=date
        worst_close = min(worst_close, ret)
        if ret < -1e-9 and first_loss is None:
            first_loss = date
        if first_loss and first_recovery is None and ret >= -1e-9:
            first_recovery = date
        if date>entry_date and ret>=-1e-9 and first_close is None:
            first_close=date
        try:
            h=positive(row["highPrice"])/factor
            l=positive(row["lowPrice"])/factor
            if date == entry_date and not l <= entry_price <= h:
                raise ValueError("entry open outside reported range")
            if h<c or l>c or h<l:
                raise ValueError("invalid high low")
            highs.append((h/entry_price-1)*100)
            lows.append((l/entry_price-1)*100)
            worst_low = min(worst_low, lows[-1])
            if date>entry_date and h+1e-9>=entry_price and first_high is None:
                first_high=date
        except (ValueError,KeyError,TypeError):
            pass
        for n in (10,20,30):
            if n not in hits and ret+1e-9>=n:
                hits[n]={"date":date,"returnPct":ret,"calendarDays":(dt.date.fromisoformat(date)-dt.date.fromisoformat(entry_date)).days,
                         "minimumCloseReturnPctThroughHit":min(returns), **risk_snapshot()}
    if status=="PENDING" and asof>=end:
        status="MATURED"
    targets={str(n):{"status":"HIT",**hits[n]} if n in hits else
             {"status":"NOT_HIT" if status=="MATURED" else status, **risk_snapshot()} for n in (10,20,30)}
    return {"deadline":end,"status":status,"targets":targets,"lastObservation":last,
            "lastReturnPct":returns[-1] if returns else None,
            "maximumCloseReturnPct":max(returns) if returns else None,
            "minimumCloseReturnPct":min(returns) if returns else None,
            "firstLaterCloseAtCost":first_close,"firstLaterHighAtCost":first_high,
            "intradayCoverageComplete":bool(returns) and len(highs)==len(returns),
            "minimumIntradayReturnPct":min(lows) if returns and len(lows)==len(returns) else None}

def track(entry, history, sessions, review, asof):
    out={**entry,"status":"WAITING_NEXT_SESSION","ordersEnabled":False}
    date=entry["confirmationDate"]
    next_dates=[d for d in sessions if d>date]
    if not next_dates or next_dates[0]>asof:
        return out
    first=next_dates[0]
    out["entryDate"]=first
    if not review or review.get("verifiedFrom","9999")>first or review.get("verifiedThrough","")<asof:
        out["status"]="CORPORATE_ACTION_REVIEW";return out
    by={}
    for row in history:
        d=row["tradeDate"]
        if d in by:
            out["status"]="DATA_GAP";return out
        by[d]=row
    try:
        opening=positive(by[first]["openPrice"])
    except (ValueError,KeyError,TypeError):
        out["status"]="ENTRY_PRICE_UNAVAILABLE";return out
    out.update({"status":"TRACKED","simulatedEntryPrice":opening})
    actions=review["actions"]
    dates=[d for d in sessions if first<=d<=asof]
    rows=[(d,by.get(d,{})) for d in dates]
    out["sixMonths"]=path_metrics(rows,first,opening,actions,add_months(first,6),asof)
    end=(dt.date.fromisoformat(first)+dt.timedelta(days=365)).isoformat()
    out["oneYear"]=path_metrics(rows,first,opening,actions,end,asof)
    return out
