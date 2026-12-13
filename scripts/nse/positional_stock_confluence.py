"""Current EOD stock evidence overlay, separate from the historical ranking.

No missing data substituted with a score; no headlines interpreted as revisions.
Only exact stock and cohort matches can contribute. IV is contextual, not a
bullish vote. Thresholds are research hypotheses, not calibrated signals.
"""
from datetime import timedelta,timezone
from math import isfinite
try:
    from .positional_catalysts import time
except ImportError:
    from positional_catalysts import time

def finite(x):
    return isinstance(x,(float,int)) and not isinstance(x,bool) and isfinite(x)

def overlay(sector,derivatives,catalyst):
    day=sector.get("market_date")
    key=sector.get("membership_key")
    matched=bool(day and key and derivatives.get("market_date")==day and
        derivatives.get("membership_key")==key and derivatives.get("membership_mode")==sector.get("membership_mode"))
    try:
        same_day=time(catalyst["asof"]).astimezone(timezone(timedelta(hours=5,minutes=30))).date().isoformat()==day
    except (ValueError,TypeError,KeyError,AttributeError):
        same_day=False
    rows={}
    for name,ranking in sector.get("stock_ranking",{}).items():
        cohort=set(sector.get("sectors",{}).get(name,{}).get("symbols",[]))
        votes=catalyst.get("sectors",{}).get(name,{}).get("stock_directions",{}) if same_day else {}
        results=[]
        for r in ranking:
            symbol=r["symbol"]
            if symbol not in cohort:continue
            o=derivatives.get("stocks",{}).get(symbol,{}) if matched else {}
            p,put,call=(o.get(k) for k in ("pcr_change","put_oi_change_pct","call_oi_change_pct"))
            iv=o.get("atm_iv_pct")
            if not all(finite(x) for x in (p,put,call)):
                option="MISSING"
            elif p>=.05 and (put>=3 or call<=-3):
                option="SUPPORTIVE_HYPOTHESIS"
            elif p<=-.05 and (call>=3 or put<=-3):
                option="OPPOSING_HYPOTHESIS"
            else:
                option="UNCONFIRMED"
            fundamental=votes.get(symbol,"MISSING")
            if fundamental not in ("POSITIVE","NEGATIVE","MIXED","UNCHANGED"):fundamental="MISSING"
            if r["status"]!="RESEARCH_ELIGIBLE":
                status="BASE_WATCH_ONLY"
            elif option=="OPPOSING_HYPOTHESIS" or fundamental in ("NEGATIVE","MIXED"):
                status="CONFLICT"
            elif option=="SUPPORTIVE_HYPOTHESIS" and finite(iv) and iv>0 and fundamental=="POSITIVE":
                status="ALIGNED_RESEARCH_WATCH"
            else:
                status="UNCONFIRMED_RESEARCH_WATCH"
            results.append(dict(symbol=symbol,base_rank=r["rank"],status=status,
                options=option,iv_status="MODEL_AVAILABLE" if finite(iv) and iv>0 else "MISSING",
                pcr_change=p if finite(p) else None,atm_iv_pct=iv if finite(iv) and iv>0 else None,
                fundamental=fundamental))
        results.sort(key=lambda r:({"ALIGNED_RESEARCH_WATCH":0,"UNCONFIRMED_RESEARCH_WATCH":1,"CONFLICT":2,"BASE_WATCH_ONLY":3}[r["status"]],r["base_rank"]))
        rows[name]=results
    return dict(market_date=day,membership_key=key,options_matched=matched,
        catalyst_same_session_date=same_day,sectors=rows,production_certified=False,
        limitations="Current EOD research only. PCR is unsigned; model IV availability is not direction. Same-date verified post-close facts are next-session context. No combined historical validation.")
