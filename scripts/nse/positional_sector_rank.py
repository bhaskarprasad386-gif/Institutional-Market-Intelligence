"""Stock-only positional ranking and causal sector outcome calibration.

Ordinal research priority, not a trading recommendation or probability.
No future prices or current constituent backfill in ranking.
"""
from collections import defaultdict
from statistics import median,mean
from math import sqrt
try:
    from .positional_structure import structure,entry_geometry_at_price
except ImportError:
    from positional_structure import structure,entry_geometry_at_price

VARIANTS=("sector_ranked_geometry",)

def rank_stocks(sectors,features,cash_history,options=None,cost_pct=.3):
    if len(cash_history)!=61:
        return {}
    result={}
    for name,sector in sectors.items():
        rows=[]
        for s in sector["symbols"]:
            f=features.get(s)
            if not f: continue
            peers=[features[t]["returns"][5] for t in sector["symbols"] if t!=s and t in features]
            if len(peers)<4:continue
            rs=f["returns"][5]-median(peers)
            g=structure([d.get(s) for d in cash_history[:-1]],cash_history[-1].get(s),cost_pct)
            reasons=[]
            if sector["phase"] not in ("LEADING","EMERGING") and sector.get("rotation_watch")!="REACCELERATION_WATCH":
                reasons.append("SECTOR_NOT_ALIGNED")
            if sector["confirmation"]!="SUPPORTED":reasons.append("SECTOR_POSITIONING_UNCONFIRMED")
            if not 0<=f["returns"][5]<=5 or f["returns"][20]>15:reasons.append("EXTENDED_OR_WEAK_PRICE")
            if rs<0 or not f["above20"]:reasons.append("WEAK_PEER_TREND")
            if f.get("oi5") is None or f.get("delivery_value_ratio") is None:reasons.append("MISSING_POSITIONING")
            elif f["oi5"]<2 or f["oi_positive_days"]<3 or f["delivery_value_ratio"]<1.2 or f["delivery_share_pp"]<3:
                reasons.append("POSITIONING_UNCONFIRMED")
            if not g:reasons.append("MISSING_GEOMETRY")
            else:
                status=entry_geometry_at_price(g,g["reference"],cost_pct)
                if status!="VALID" or g["risk_pct"]<.5:reasons.append("GEOMETRY_"+(status if status!="VALID" else "RISK_TOO_NARROW"))
            o=(options or {}).get(s,{})
            rows.append(dict(symbol=s,sector=name,relative5_pp=rs,return5_pct=f["returns"][5],
                return20_pct=f["returns"][20],oi5_pct=f.get("oi5"),delivery_value_ratio=f.get("delivery_value_ratio"),
                pcr_change=o.get("pcr_change"),atm_iv_pct=o.get("volatility_model",{}).get("atm_iv_pct"),
                geometry=g,status="RESEARCH_ELIGIBLE" if not reasons else "WATCH_ONLY",reasons=reasons))
        # No weighted invented confidence score: first filter, then rank by
        # cost-adjusted reward/risk, peer strength, and deterministic symbol.
        rows.sort(key=lambda r:(r["status"]!="RESEARCH_ELIGIBLE",
            -(r["geometry"]["reward_risk"] if r["geometry"] and r["geometry"]["reward_risk"] is not None else -1),
            -r["relative5_pp"],r["symbol"]))
        for i,r in enumerate(rows,1):r["rank"]=i
        result[name]=rows
    return result

def candidates(ranked):
    for rows in ranked.values():
        eligible=[r for r in rows if r["status"]=="RESEARCH_ELIGIBLE"]
        if eligible:
            r=eligible[0]
            yield r["symbol"],VARIANTS[0],r["geometry"]

def wilson(wins,n):
    if not n:return None
    z=1.96;p=wins/n;den=1+z*z/n
    c=(p+z*z/(2*n))/den
    h=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,c-h),min(1,c+h)]

def calibration(records,min_samples=30):
    """Prequential, per-sector and phase, 17-session spaced matured outcomes.

    Endpoint: positive relative return at 15 sessions. The outcome is sector
    median stock return minus broad stock median, not actual stock profit.
    Wilson interval is descriptive; residual serial dependence is possible.
    """
    groups=defaultdict(list)
    predictions=[]
    selected=defaultdict(list)
    for r in sorted(records,key=lambda x:(x["session"],x["sector"])):
        key=(r["sector"],r["phase"])
        # At most one observation per sector per nonoverlapping outcome window,
        # regardless of phase. Neither current nor immature labels are used.
        previous=selected[r["sector"]]
        if previous and r["session"]-previous[-1]["session"]<17:continue
        history=[x for x in groups[key] if x["session"]+16<r["session"]]
        if len(history)>=min_samples:
            wins=sum(x["relative15"]>0 for x in history)
            p=(wins+1)/(len(history)+2)
            predictions.append(dict(sector=r["sector"],phase=r["phase"],session=r["session"],
                p=p,actual=int(r["relative15"]>0),n=len(history)))
        previous.append(r)
        groups[key].append(r)
    summaries=[]
    for (sector,phase),rows in sorted(groups.items()):
        n=len(rows);wins=sum(x["relative15"]>0 for x in rows)
        summaries.append(dict(sector=sector,phase=phase,n=n,
            historical_frequency=wins/n if n>=min_samples else None,
            descriptive_interval=wilson(wins,n) if n>=min_samples else None))
    return dict(status="EXPLORATORY_EVALUATED" if predictions else "INSUFFICIENT_HISTORY",
        minimum_nonoverlapping_samples=min_samples,observations=sum(len(x) for x in groups.values()),
        evaluated_predictions=len(predictions),
        brier_score=mean((x["p"]-x["actual"])**2 for x in predictions) if predictions else None,
        summaries=summaries,production_certified=False,
        limitations="Historical frequency is not a validated forecast. No fresh independent test, corporate-action adjustment incomplete, phase rules previously inspected.")
