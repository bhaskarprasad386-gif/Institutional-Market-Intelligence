"""Daily stock-sector rotation research; no index trades or fund-flow attribution.

Membership must be known on the signal date for historical evaluation.
Current-constituent preview is separately labeled and never used in backtests.
"""
from collections import defaultdict
from statistics import median, mean
import math
try:
    from .positional_oi_integrity import continuity
except ImportError:
    from positional_oi_integrity import continuity

HORIZONS=(3,5,10,20)
VARIANTS=("sector_emerging_stock","sector_leading_stock")


def valid(x):
    return isinstance(x,(int,float)) and math.isfinite(x) and x>0


def ret(a,b):
    return 100*(a/b-1)


def stock_features(symbol,cash_history,fo_history):
    if len(cash_history)!=26 or len(fo_history)!=6:
        return None
    rows=[d.get(symbol) for d in cash_history]
    if any(not r or not valid(r.get("close")) for r in rows):
        return None
    p=[r["close"] for r in rows]
    if any(abs(ret(b,a))>=25 for a,b in zip(p,p[1:])):
        return None
    x={"returns":{h:ret(p[-1],p[-1-h]) for h in HORIZONS},
       "previous5":ret(p[-6],p[-11]),"above20":p[-1]>mean(p[-21:-1]),
       "near20high":p[-1]>=.97*max(p[-21:-1])}
    recent,base=rows[-5:],rows[-25:-5]
    if all(valid(r.get("volume")) and valid(r.get("delivery")) and
           r["delivery"]<=r["volume"] for r in recent+base):
        x["delivery_value_ratio"]=mean(r["delivery"]*r["close"] for r in recent)/median(r["delivery"]*r["close"] for r in base)
        x["delivery_share_pp"]=100*(sum(r["delivery"] for r in recent)/sum(r["volume"] for r in recent)-sum(r["delivery"] for r in base)/sum(r["volume"] for r in base))
        x["turnover_ratio"]=mean(r["volume"]*r["close"] for r in recent)/median(r["volume"]*r["close"] for r in base)
    f=[d.get(symbol) for d in fo_history]
    if all(r and valid(r.get("oi")) and r.get("expiry_set") for r in f) and len({tuple(r["expiry_set"]) for r in f})==1:
        continuous=all(r["oi_pct"]>-100 and abs(r["oi"]/(1+r["oi_pct"]/100)-old["oi"])<=max(1,.005*old["oi"]) for old,r in zip(f,f[1:]))
        migration=any(r["near_delta"]<0<r["deferred_delta"] for r in f[1:])
        contracts_ok=all(continuity(old,r)=="SAME_EXPIRY_REPORTED_OI_CONTINUOUS" for old,r in zip(f,f[1:]))
        if continuous and contracts_ok and not migration:
            x["oi5"]=ret(f[-1]["oi"],f[0]["oi"])
            x["oi_positive_days"]=sum(r["oi_pct"]>0 for r in f[1:])
            x["basis_shift"]=f[-1]["basis"]-f[0]["basis"]
    return x


def classify(x):
    # Fixed exploratory conditions; deliberately permit neutral/unconfirmed.
    r=x["relative"]
    breadth=x["breadth5"]
    if r[5]<0 and x["acceleration"]<0 and breadth<.45:
        return "WEAKENING" if r[20]>0 else "LAGGING"
    if r[5]>0 and r[10]>0 and r[20]>0 and breadth>=.6 and x["above20"]>=.6:
        return "LEADING"
    if r[20]<=0 and r[5]>0 and x["acceleration"]>=.75 and breadth>=.6:
        return "EMERGING"
    if r[20]>0 and r[5]<=0:
        return "WEAKENING"
    return "NEUTRAL"


def rotation_watch(x):
    """Descriptive rotation priority, not a calibrated probability."""
    if x["phase"]=="LEADING":
        return "LEADER_ACCELERATING" if x["acceleration"]>=.75 else "LEADER_FADING" if x["acceleration"]<=-.75 else "LEADER_STEADY"
    if x["phase"]=="EMERGING":
        return "EARLY_ROTATION_WATCH"
    if x["phase"]=="WEAKENING":
        return "LEADERSHIP_LOSS_WATCH"
    if x["phase"]=="LAGGING":
        return "LAGGING_NO_CONFIRMATION"
    if x["relative"][5]>0 and x["acceleration"]>=.75 and x["rank_improvement"]>=1 and x["breadth5"]>=.6:
        return "REACCELERATION_WATCH"
    return "NO_CLEAR_ROTATION"


def snapshot(membership,cash_history,fo_history,min_members=5,min_market=30):
    """Equal-stock robust sector medians vs broad eligible stock universe.

    All horizons use one complete stock cohort, reducing changing-composition
    effects. Coverage denominators include all supplied eligible members.
    """
    if len(cash_history)!=26 or len(fo_history)!=6:
        return {},{}
    universe=fo_history[-1]
    features={s:x for s in universe if (x:=stock_features(s,cash_history,fo_history)) is not None}
    if len(features)<min_market:
        return {},features
    market={h:median(x["returns"][h] for x in features.values()) for h in HORIZONS}
    market_prev=median(x["previous5"] for x in features.values())
    groups=defaultdict(list)
    for s in universe:
        sector=membership.get(s)
        if isinstance(sector,str) and sector.strip():
            groups[sector].append(s)
    result={}
    for sector,members in sorted(groups.items()):
        cohort=[s for s in members if s in features]
        if len(cohort)<min_members or len(cohort)/len(members)<.7:
            continue
        rows=[features[s] for s in cohort]
        returns={h:median(x["returns"][h] for x in rows) for h in HORIZONS}
        rel={h:returns[h]-market[h] for h in HORIZONS}
        previous5=median(x["previous5"] for x in rows)-market_prev
        deliveries=[x for x in rows if "delivery_value_ratio" in x]
        positioning=[x for x in rows if "oi5" in x]
        x=dict(members=len(members),covered=len(cohort),symbols=sorted(cohort),
            returns=returns,relative=rel,previous_relative5=previous5,
            acceleration=rel[5]-previous5,
            breadth5=mean(r["returns"][5]>0 for r in rows),
            outperform_breadth5=mean(r["returns"][5]>market[5] for r in rows),
            above20=mean(r["above20"] for r in rows),
            near20high=mean(r["near20high"] for r in rows),
            dispersion5=median(abs(r["returns"][5]-returns[5]) for r in rows),
            delivery_coverage=len(deliveries)/len(rows),oi_coverage=len(positioning)/len(rows),
            delivery_participation=mean(r["delivery_value_ratio"]>=1.2 and r["delivery_share_pp"]>=3 for r in deliveries) if len(deliveries)>=3 and len(deliveries)/len(rows)>=.6 else None,
            oi_participation=mean(r["oi5"]>=2 and r["oi_positive_days"]>=3 for r in positioning) if len(positioning)>=3 and len(positioning)/len(rows)>=.6 else None)
        x["phase"]=classify(x)
        # Positioning supports the phase; lack of data is not negative evidence.
        a,b=x["delivery_participation"],x["oi_participation"]
        x["confirmation"]="INSUFFICIENT_DATA" if a is None or b is None else "SUPPORTED" if a>=.4 and b>=.4 else "UNCONFIRMED"
        result[sector]=x
    for h in HORIZONS:
        for rank,(sector,x) in enumerate(sorted(result.items(),key=lambda t:(-t[1]["relative"][h],t[0])),1):
            x[f"relative{h}_rank"]=rank
    for rank,(sector,x) in enumerate(sorted(result.items(),key=lambda t:(-t[1]["previous_relative5"],t[0])),1):
        x["previous5_rank_same_cohort"]=rank
        x["rank_improvement"]=rank-x["relative5_rank"]
    for rank,(sector,x) in enumerate(sorted(result.items(),key=lambda t:(-t[1]["acceleration"],t[0])),1):
        x["acceleration_rank"]=rank
    for x in result.values():
        x["rotation_watch"]=rotation_watch(x)
    return result,features


def stock_candidates(sectors,features):
    for x in sectors.values():
        if x["phase"] not in ("EMERGING","LEADING") or x["confirmation"]!="SUPPORTED":
            continue
        for s in x["symbols"]:
            f=features[s]
            if "oi5" not in f or "delivery_value_ratio" not in f:
                continue
            peers=[features[t]["returns"][5] for t in x["symbols"] if t!=s]
            if len(peers)<4:
                continue
            if not (0<=f["returns"][5]<=5 and f["returns"][5]>=median(peers) and
                    f["oi5"]>=2 and f["oi_positive_days"]>=3 and
                    f["delivery_value_ratio"]>=1.2 and f["delivery_share_pp"]>=3):
                continue
            yield s,VARIANTS[0] if x["phase"]=="EMERGING" else VARIANTS[1]


def forward_outcome(sector,features,entry_cash,end_cash,path=None):
    """Fixed signal cohort, next-session close entry; no index instrument.
    Missing exits are reported; require 80% of sector and benchmark coverage.
    """
    def collect(symbols):
        out=[]
        for s in symbols:
            a=entry_cash.get(s,{}).get("close")
            b=end_cash.get(s,{}).get("close")
            if valid(a) and valid(b):
                if path is not None:
                    prices=[d.get(s,{}).get("close") for d in path]
                    if any(not valid(p) for p in prices) or any(abs(ret(y,x))>=25 for x,y in zip(prices,prices[1:])):
                        continue
                out.append(ret(b,a))
        return out
    members=sector["symbols"]
    own=collect(members)
    broad=collect(list(features))
    if len(own)<.8*len(members) or len(broad)<.8*len(features):
        return None
    return dict(sector_return=median(own),relative_return=median(own)-median(broad),
                member_coverage=len(own)/len(members),market_coverage=len(broad)/len(features))


def summarize_outcomes(records):
    groups=defaultdict(list)
    for r in records:
        groups[r["phase"]].append(r)
    return {p:dict(n=len(a),dates=len({r["date"] for r in a}),
        median_relative10=median(r["relative10"] for r in a),
        median_relative15=median(r["relative15"] for r in a),
        outperform10_pct=100*mean(r["relative10"]>0 for r in a),
        outperform15_pct=100*mean(r["relative15"]>0 for r in a)) for p,a in groups.items()}
