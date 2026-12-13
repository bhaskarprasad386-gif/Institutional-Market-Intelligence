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
        if (key in out or not r["symbol"] or r["kind"] not in ("BONUS","SPLIT")
            or not isinstance(f,(int,float)) or isinstance(f,bool) or not isfinite(f) or f<=1
            or date.fromisoformat(r["published_date"])>=date.fromisoformat(r["ex_date"])
            or url.scheme!="https" or url.hostname!="nsearchives.nseindia.com"
            or url.username or url.password or not url.path.startswith("/content/circulars/")
            or not r["circular"].startswith("NSE/FAOP/")):
            raise ValueError("Invalid or duplicate corporate action: "+str(key))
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
