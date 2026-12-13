"""Multi-session stock accumulation research.

All features use daily data available at the signal close. Delivery and OI
are participation proxies, not proof of institutional buying or absorption.
Sector membership must be point-in-time, supplied for the actual signal date.
"""
from collections import defaultdict
from statistics import median, mean
import math
try:
    from .positional_oi_integrity import continuity
except ImportError:
    from positional_oi_integrity import continuity

VARIANTS=("delivery_absorption","cash_futures_divergence","multiweek_accumulation",
          "failed_breakdown_reclaim","sector_rotation")


def positive(v):
    return isinstance(v,(int,float)) and math.isfinite(v) and v>0


def pct(a,b):
    return 100*(a/b-1)


def cash_features(history,current):
    """25 prior daily closes; nonoverlapping 20-session baseline and 5-session recent window."""
    if len(history)!=25 or current is None:
        return None
    rows=history+[current]
    if any(not r or not positive(r.get("close")) for r in rows):
        return None
    p=[r["close"] for r in rows]
    if any(abs(pct(b,a))>=25 for a,b in zip(p,p[1:])):
        return None
    # Last five sessions include the signal; baseline is the 20 before them.
    baseline, recent=rows[1:21],rows[21:]
    def valid(r):
        return (positive(r.get("volume")) and positive(r.get("delivery"))
                and r["delivery"]<=r["volume"])
    if not all(valid(r) for r in baseline+recent):
        return None
    base_delivery=median(r["delivery"]*r["close"] for r in baseline)
    base_turnover=median(r["volume"]*r["close"] for r in baseline)
    recent_delivery=mean(r["delivery"]*r["close"] for r in recent)
    recent_turnover=mean(r["volume"]*r["close"] for r in recent)
    base_share=sum(r["delivery"] for r in baseline)/sum(r["volume"] for r in baseline)
    recent_share=sum(r["delivery"] for r in recent)/sum(r["volume"] for r in recent)
    # Approximate value uses daily close, not exact traded value or VWAP.
    ret5=pct(p[-1],p[-6])
    ret20=pct(p[-1],p[-21])
    range5=pct(max(p[-5:]),min(p[-5:]))
    range20=pct(max(p[-25:-5]),min(p[-25:-5]))
    support=min(p[-22:-2])
    resistance=max(p[-22:-2])
    failed_down=p[-2]<support<=p[-1]
    failed_up=p[-2]>resistance>=p[-1]
    return dict(ret5=ret5,ret20=ret20,
        delivery_value_ratio=recent_delivery/base_delivery,
        turnover_ratio=recent_turnover/base_turnover,
        delivery_share_change_pp=100*(recent_share-base_share),
        range5_pct=range5,range20_pct=range20,
        trend_5session_blocks=median(p[-5:])>median(p[-10:-5])>median(p[-15:-10]),
        failed_breakdown=failed_down,failed_breakout=failed_up,
        support_proxy=support,resistance_proxy=resistance)


def futures_features(history,current):
    """Same listed expiry set throughout the six snapshots or no comparison."""
    if len(history)!=5 or not current:
        return None
    rows=history+[current]
    if any(not r or not r.get("expiry_set") or not positive(r.get("oi")) or
           not positive(r.get("futures_reference")) for r in rows):
        return None
    if len({tuple(r["expiry_set"]) for r in rows})!=1:
        return None
    if any(r["near_delta"]<0<r["deferred_delta"] for r in rows[1:]):
        return None
    # Reject large OI identity gaps; no inference across lot/symbol changes.
    for prev,now in zip(rows,rows[1:]):
        if continuity(prev,now)!="SAME_EXPIRY_REPORTED_OI_CONTINUOUS":
            return None
        reconstructed=now["oi"]/(1+now["oi_pct"]/100) if now["oi_pct"]>-100 else 0
        if abs(reconstructed-prev["oi"])>max(1,.005*prev["oi"]):
            return None
    return dict(oi_change5_pct=pct(rows[-1]["oi"],rows[0]["oi"]),
                oi_positive_days=sum(r["oi_pct"]>0 for r in rows[1:]),
                futures_return5_pct=pct(rows[-1]["futures_reference"],rows[0]["futures_reference"]),
                basis_change_pp=rows[-1]["basis"]-rows[0]["basis"])


def sector_context(features,membership):
    """Leave-one-out peer median; no fallback to present-day membership."""
    groups=defaultdict(list)
    for s,x in features.items():
        sector=membership.get(s)
        if isinstance(sector,str) and sector.strip():
            groups[sector].append((s,x))
    market=median(x["ret5"] for x in features.values()) if len(features)>=30 else None
    if market is None:
        return {}
    out={}
    for group in groups.values():
        if len(group)<6:
            continue
        for s,x in group:
            peers=[y["ret5"] for t,y in group if t!=s]
            peer=median(peers)
            out[s]=dict(peer_count=len(peers),peer_ret5=peer,market_ret5=market,
                        sector_strength=peer-market,stock_relative=x["ret5"]-peer)
    return out


def candidates(current,cash,fo_history,cash_history,membership=None):
    """Independent hypotheses, not probability estimates or recommendations."""
    if len(cash_history)!=25 or len(fo_history)!=5:
        return [],dict(cash_eligible=0,futures_eligible=0,sector_eligible=0)
    features={}
    for s in current:
        x=cash_features([d.get(s) for d in cash_history],cash.get(s))
        if x is not None:
            features[s]=x
    sectors=sector_context(features,membership or {})
    out=[]
    fo_count=0
    for s,x in features.items():
        f=futures_features([d.get(s) for d in fo_history],current[s])
        if f is None:
            continue
        fo_count+=1
        # False upside breakout veto applies to all new long hypotheses.
        if x["failed_breakout"] or not -2<=x["ret5"]<=5:
            continue
        fresh=f["oi_change5_pct"]>=2 and f["oi_positive_days"]>=3
        participation=x["delivery_value_ratio"]>=1.2 and x["delivery_share_change_pp"]>=3
        compression=x["range5_pct"]<=5 and x["range20_pct"]>0 and x["range5_pct"]<=.65*x["range20_pct"]
        absorption=participation and compression and -1<=x["ret5"]<=3
        divergence=(f["futures_return5_pct"]-x["ret5"]>=.5 and f["basis_change_pp"]>=.25)
        trend=x["trend_5session_blocks"] and x["ret20"]>0
        sec=sectors.get(s)
        tests=(absorption and fresh,
               divergence and fresh and participation,
               trend and fresh and participation and x["turnover_ratio"]>=1.1,
               x["failed_breakdown"] and fresh and participation,
               bool(sec and sec["sector_strength"]>=.5 and sec["stock_relative"]>=.5 and fresh and participation))
        out.extend((s,v) for v,ok in zip(VARIANTS,tests) if ok)
    return out,dict(cash_eligible=len(features),futures_eligible=fo_count,sector_eligible=len(sectors))
