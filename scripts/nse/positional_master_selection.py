"""Strict EOD research shortlist, separate from portfolio research.
No confidence score, automatic trade or claim of historical certification.
Missing ownership and breakout-quality evidence are not positive votes.
"""
from collections import Counter
from datetime import timedelta,timezone
from math import isfinite
try:
    from .positional_catalysts import time
    from .positional_structure import entry_geometry_at_price
except ImportError:
    from positional_catalysts import time
    from positional_structure import entry_geometry_at_price
IST=timezone(timedelta(hours=5,minutes=30))
def finite(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)
def index(rows):
    result={};duplicates=set()
    for r in rows:
        s=r["symbol"]
        if s in result:duplicates.add(s)
        result[s]=r
    for s in duplicates:result.pop(s,None)
    return result

def build(sector,technical,fundamental,asof,cost=.3):
    day=sector.get("market_date");key=sector.get("membership_key")
    matched=bool(day and key and sector.get("membership_mode") and
        technical.get("options_matched") is True and
        fundamental.get("status")=="RESEARCH_ONLY" and
        technical.get("market_date")==fundamental.get("market_date")==day and
        technical.get("membership_key")==fundamental.get("membership_key")==key and
        fundamental.get("asof")==asof and time(asof).astimezone(IST).date().isoformat()==day)
    members={};duplicate=set()
    for name,group in sector.get("sectors",{}).items():
        for s in group.get("symbols",[]):
            if s in members and members[s]!=name:duplicate.add(s)
            members[s]=name
    result={};counts=Counter()
    for name,ranking in sector.get("stock_ranking",{}).items():
        t=index(technical.get("sectors",{}).get(name,[])) if matched else {}
        f=index(fundamental.get("sectors",{}).get(name,[])) if matched else {}
        rows=[]
        for s,b in index(ranking).items():
            if members.get(s)!=name or s in duplicate:continue
            a=t.get(s,{});z=f.get(s,{})
            reasons=[]
            if not matched:reasons.append("UNMATCHED_EOD_BUNDLE")
            if b.get("status")!="RESEARCH_ELIGIBLE":reasons.append("BASE_NOT_ELIGIBLE")
            persistence=sector.get("rotation_persistence",{}).get(name,{}).get("state")
            if persistence in ("LEADERSHIP_LOSS_WATCH","EXHAUSTION_WATCH","PERSISTENT_WEAKNESS"):
                reasons.append("SECTOR_LEADERSHIP_EXHAUSTION")
            elif persistence not in ("EARLY_ROTATION_WATCH","PERSISTENT_STRENGTH"):
                reasons.append("SECTOR_PERSISTENCE_UNCONFIRMED")
            if a.get("status")!="ROLLOVER_OPTIONS_RESEARCH_WATCH":reasons.append("ROLLOVER_OPTIONS_UNCONFIRMED")
            if z.get("status")!="MULTI_LAYER_RESEARCH_WATCH":reasons.append("FUNDAMENTAL_UNCONFIRMED")
            if a.get("status")=="OPTIONS_CONFLICT" or z.get("status")=="FUNDAMENTAL_CONFLICT":
                reasons.append("CONFLICT")
            quality=sector.get("breakout_quality",{}).get(name,{}).get(s,{}).get("status","MISSING")
            if quality!="PASS":reasons.append("BREAKOUT_QUALITY_"+quality)
            g=b.get("geometry") or {}
            if g.get("source")!="OHLC_PIVOTS":
                reasons.append("OHLC_GEOMETRY_REQUIRED")
            else:
                try:
                    if not finite(g.get("risk_pct")) or not .5<=g["risk_pct"]<=3 or entry_geometry_at_price(g,g["reference"],cost)!="VALID":
                        reasons.append("INVALID_RISK_GEOMETRY")
                    if entry_geometry_at_price(g,g["reference"],max(cost,.6))!="VALID":
                        reasons.append("COST_STRESS_GEOMETRY_UNCONFIRMED")
                except (KeyError,TypeError,ValueError,ZeroDivisionError):
                    reasons.append("INVALID_RISK_GEOMETRY")
            status=("CONFLICT" if "CONFLICT" in reasons else "MASTER_RESEARCH_WATCH" if not reasons else "WATCH_ONLY")
            counts[status]+=1
            rows.append(dict(symbol=s,base_rank=b.get("rank"),status=status,reasons=reasons,
                sector_persistence=persistence or "MISSING",technical_status=a.get("status","MISSING"),fundamental_status=z.get("status","MISSING"),
                ownership_status="PRIVATE_OVERLAY_REQUIRED",breakout_quality_status=quality,
                production_eligible=False))
        rows.sort(key=lambda r:(r["status"]!="MASTER_RESEARCH_WATCH",r["base_rank"] if type(r["base_rank"])==int else 10**9,r["symbol"]))
        result[name]=rows
    return dict(status="RESEARCH_ONLY" if matched else "UNMATCHED_EOD_BUNDLE",market_date=day,membership_key=key,asof=asof,
        counts=dict(counts),sectors=result,production_certified=False,
        limitations="Strict current EOD technical, earnings, accumulation quality and OHLC geometry overlay. Private ownership overlay required separately; no trade eligibility, inferred fund flows, validated forecast or historical combined returns.")
