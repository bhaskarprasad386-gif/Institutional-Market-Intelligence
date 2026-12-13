"""Partial, source-verified split/bonus reconciliation for cash close research.

Never overwrite raw prices or change signal selection. Forward paths are
expressed in entry-share units; an ex-date on entry itself is not adjusted.
No dividend, demerger, tax, fractional entitlement or actual fill model.
"""
import json
from pathlib import Path
from datetime import date
from math import isfinite
from urllib.parse import urlparse

def load_actions(path=None):
    path=path or Path(__file__).with_name("verified_corporate_actions.json")
    data=json.loads(path.read_text())
    if data.get("schema_version")!=1:raise ValueError("Invalid ledger schema")
    out={}
    for r in data["records"]:
        key=(r["symbol"],r["ex_date"])
        f=r["factor"]
        url=urlparse(r["source_url"])
        if (key in out or not r["symbol"] or r["kind"] not in ("BONUS","SPLIT","SPLIT_AND_BONUS")
            or not isinstance(f,(int,float)) or isinstance(f,bool) or not isfinite(f) or f<=1
            or date.fromisoformat(r["published_date"])>=date.fromisoformat(r["ex_date"])
            or url.scheme!="https" or url.hostname!="nsearchives.nseindia.com"
            or url.username or url.password or not url.path.startswith("/content/circulars/")
            or not r["circular"].startswith("NSE/FAOP/")):
            raise ValueError("Invalid or duplicate corporate action: "+str(key))
        if r["kind"]=="SPLIT_AND_BONUS":
            components=r.get("components",{})
            if not isinstance(components,dict) or set(components)!={"split_factor","bonus_factor"}:
                raise ValueError("Missing combined action components")
            values=list(components.values())
            if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not isfinite(v) or v<=1 for v in values) or abs(values[0]*values[1]-f)>1e-9:
                raise ValueError("Combined adjustment factor mismatch")
        out[key]=r
    return out

def reconcile(events,actions):
    result=[];accepted={}
    for event in events:
        x=dict(event)
        key=(x["symbol"],x["date"])
        a=actions.get(key)
        if a:
            residual=100*(x["close"]*a["factor"]/x["previous_close"]-1)
            x.update(verified_action=a,adjusted_change_pct=residual)
            if abs(residual)<25 and x["previous_date"]>=a["published_date"]:
                x["status"]="VERIFIED_ACTION_MATCH"
                accepted[key]=a
            else:x["status"]="VERIFIED_ACTION_RESIDUAL_UNRESOLVED"
        result.append(x)
    return dict(total_flagged=len(events),matched=len(accepted),remaining=len(events)-len(accepted),
        events=result,ledger_records=len(actions),limitations="Partial reviewed ledger; a matching event is not proof that the remaining price series is fully adjusted."),accepted

def adjusted_path(symbol,days,closes,accepted):
    if len(days)!=len(closes) or not days or days!=sorted(set(days)):
        raise ValueError("Invalid path alignment")
    if any(not isinstance(p,(int,float)) or not isfinite(p) or p<=0 for p in closes):
        return None,[]
    factor=1;result=[];applied=[]
    for i,(d,p) in enumerate(zip(days,closes)):
        a=accepted.get((symbol,d))
        if i and a:
            factor*=a["factor"]
            applied.append(a)
        result.append(p*factor)
    return result,applied

def summarize(rows):
    n=len(rows);affected=[r for r in rows if r["action_count"]]
    def avg(seq,key):return sum(r[key] for r in seq)/len(seq) if seq else None
    return dict(n=n,affected=len(affected),raw_mean_net15=avg(rows,"raw_r15"),
        adjusted_mean_net15=avg(rows,"adjusted_r15"),
        affected_raw_mean_net15=avg(affected,"raw_r15"),
        affected_adjusted_mean_net15=avg(affected,"adjusted_r15"),
        adjusted_paths_with_large_jump=sum(r["adjusted_large_jump"] for r in rows),
        limitations="Same raw-selected signals, partial adjustment of forward close outcomes only. Not a fully adjusted strategy rerun or total-return model.")


def signal_window(symbol,days,rows,accepted):
    """As-of signal close: restate earlier cash prices in signal-date units.
    No future ex-date affects this window. Raw quantities are deliberately
    not restated: use only price geometry, never OI/delivery calculations.
    """
    if not days or len(days)!=len(rows) or days!=sorted(set(days)):
        raise ValueError("Invalid signal window")
    factor=1.0
    result=[]
    applied=[]
    for day,row in reversed(list(zip(days,rows))):
        x=dict(row) if row is not None else None
        if x is not None:
            for key in ("open","high","low","close"):
                if x.get(key) is not None:
                    x[key]=x[key]/factor
        result.append(x)
        a=accepted.get((symbol,day))
        if a and day!=days[0] and a["published_date"]<day:
            factor*=a["factor"]
            applied.append(day)
    return list(reversed(result)),list(reversed(applied))


def structure_diagnostics(days,cash,futures,accepted,cost_pct=.3):
    """Compare raw and causal adjusted 60-session geometry near verified actions.
    This is a feature audit, not selection of trades or a strategy backtest.
    """
    try:
        from .positional_structure import structure,entry_geometry_at_price
    except ImportError:
        from positional_structure import structure,entry_geometry_at_price
    from collections import Counter
    counters=Counter()
    examples=[]
    by_symbol={}
    for symbol,ex in accepted:
        by_symbol.setdefault(symbol,[]).append(ex)
    for i in range(60,len(days)):
        for symbol,ex_dates in by_symbol.items():
            if symbol not in futures[i] or not any(days[i-60]<ex<=days[i] for ex in ex_dates):
                continue
            rows=[d.get(symbol) for d in cash[i-60:i+1]]
            adjusted,applied=signal_window(symbol,days[i-60:i+1],rows,accepted)
            if not applied:continue
            a=structure(rows[:-1],rows[-1],cost_pct)
            b=structure(adjusted[:-1],adjusted[-1],cost_pct)
            status=lambda g:entry_geometry_at_price(g,g["reference"],cost_pct) if g else "NO_GEOMETRY"
            x,y=status(a),status(b)
            counters["affected_stock_days"]+=1
            counters["raw_geometry_available"]+=bool(a)
            counters["adjusted_geometry_available"]+=bool(b)
            counters["new_geometry_available"]+=bool(b and not a)
            counters["raw_valid"]+=x=="VALID"
            counters["adjusted_valid"]+=y=="VALID"
            counters["status_changed"]+=x!=y
            if x!=y and len(examples)<25:
                examples.append(dict(symbol=symbol,signal_date=days[i],applied_ex_dates=applied,
                    raw_status=x,adjusted_status=y,adjusted_geometry=b))
    return dict(counts=dict(counters),examples=examples,production_certified=False,
        limitations="Partial verified ledger, causal cash price geometry only; no adjusted quantities, derivatives, entry fills, or new selected trades.")


def cash_participation_window(symbol,days,rows,accepted):
    """Split/bonus-equivalent cash share units, diagnostic only.

    Historical price / factor and quantity * factor preserve the approximate
    cash traded value. Fractional equivalent share units are not actual trades.
    """
    adjusted,applied=signal_window(symbol,days,rows,accepted)
    factor=1.0
    for i in range(len(days)-1,-1,-1):
        row=adjusted[i]
        if row is not None:
            for k in ("volume","delivery"):
                if row.get(k) is not None:row[k]*=factor
        if days[i] in applied:factor*=accepted[(symbol,days[i])]["factor"]
    return adjusted,applied


def participation_diagnostics(days,cash,futures,accepted):
    """Compare cash-only features around known actions; never adjust futures OI."""
    try:
        from .positional_accumulation import cash_features
    except ImportError:
        from positional_accumulation import cash_features
    from collections import Counter
    counts=Counter();examples=[]
    symbols={s for s,_ in accepted}
    for i in range(25,len(days)):
        for s in symbols:
            if s not in futures[i]:continue
            rows=[d.get(s) for d in cash[i-25:i+1]]
            normalized,applied=cash_participation_window(s,days[i-25:i+1],rows,accepted)
            if not applied:continue
            a=cash_features(rows[:-1],rows[-1])
            b=cash_features(normalized[:-1],normalized[-1])
            counts["affected_stock_days"]+=1
            counts["raw_features_available"]+=bool(a)
            counts["adjusted_features_available"]+=bool(b)
            if b and not a:
                counts["recovered_cash_features"]+=1
                if len(examples)<20:examples.append(dict(symbol=s,signal_date=days[i],applied_ex_dates=applied,features=b))
    return dict(counts=dict(counts),examples=examples,production_certified=False,
        limitations="Partial verified split/bonus adjustment of cash-only features. Approximate price times quantity, not actual traded value. No adjusted futures OI or strategy selection.")
