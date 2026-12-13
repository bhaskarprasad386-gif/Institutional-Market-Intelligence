"""Conservative current-session sector confluence, never a probability model.

Price/positioning, options and verified stock revisions are separate evidence
layers. Free news discovery never contributes a directional vote.
"""
from datetime import timedelta,timezone
from collections import Counter
try:
    from .positional_catalysts import time
except ImportError:
    from positional_catalysts import time

def combine(sector,derivatives,catalyst):
    day=sector.get("market_date")
    key=sector.get("membership_key")
    matched=bool(day and key and derivatives.get("market_date")==day and derivatives.get("membership_key")==key and derivatives.get("membership_mode")==sector.get("membership_mode"))
    ist=timezone(timedelta(hours=5,minutes=30))
    try: same_day=time(catalyst["asof"]).astimezone(ist).date().isoformat()==day
    except (ValueError,KeyError,TypeError,AttributeError): same_day=False
    out={}
    for name,x in sector.get("sectors",{}).items():
        d=derivatives.get("sectors",{}).get(name,{}) if matched else {}
        c=catalyst.get("sectors",{}).get(name,{}) if same_day else {}
        symbols=set(x.get("symbols",[]))
        votes=Counter(v for s,v in c.get("stock_directions",{}).items() if s in symbols)
        n=sum(votes.values())
        fundamental="INSUFFICIENT_DATA"
        if n>=2 and n>=.3*len(symbols):
            fundamental="CONFLICT" if votes["MIXED"] or (votes["POSITIVE"] and votes["NEGATIVE"]) else "POSITIVE" if votes["POSITIVE"]>=2 else "NEGATIVE" if votes["NEGATIVE"]>=2 else "UNCONFIRMED"
        option="INSUFFICIENT_DATA"
        pcr=d.get("median_pcr_change")
        wall=d.get("call_wall_release_breadth")
        if pcr is not None and wall is not None:
            option="POSITIONING_WATCH" if pcr>0 and wall>=.3 else "UNCONFIRMED"
        market=x.get("phase") in ("LEADING","EMERGING") or x.get("rotation_watch")=="REACCELERATION_WATCH"
        positioning=x.get("confirmation")=="SUPPORTED"
        if market and fundamental in ("NEGATIVE","CONFLICT"):
            status="FUNDAMENTAL_CONFLICT"
        elif market and positioning and option=="POSITIONING_WATCH" and fundamental=="POSITIVE":
            status="MULTI_LAYER_RESEARCH_WATCH"
        elif market:
            status="MARKET_WATCH_UNCONFIRMED"
        else:
            status="NO_ALIGNED_WATCH"
        out[name]=dict(status=status,market_phase=x.get("phase"),positioning=x.get("confirmation"),
                       options=option,fundamental=fundamental,revision_covered_stocks=n,
                       cohort_members=len(symbols))
    return dict(market_date=day,derivatives_matched=matched,catalyst_same_session_date=same_day,
                sectors=out,production_certified=False,
                limitations="Uncalibrated descriptive watch. Same-date post-close facts are for next-session research only. Missing sources never become positive votes.")
