"""Post-expiry retained-contract evidence and stock rollover research overlay.

No inferred transfer of accounts, no unit conversion or directional OI claim.
Never promote a base-ineligible stock or substitute missing sector evidence.
"""
from math import isfinite
try:
    from .positional_oi_integrity import continuity
except ImportError:
    from positional_oi_integrity import continuity

def number(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v)

def post_expiry(days,rows,blocked_dates=()):
    if len(days)!=len(rows) or len(days)<2 or days!=sorted(set(days)):
        return dict(status="INSUFFICIENT_HISTORY")
    # Identify the most recent near-contract transition, never a future expiry.
    switch=None
    for i in range(len(days)-1,0,-1):
        a,b=rows[i-1],rows[i]
        if not a or not b:return dict(status="MISSING_RETAINED_CONTRACT_HISTORY")
        if a.get("expiry")!=b.get("expiry"):
            switch=i
            break
    if switch is None:return dict(status="NO_RECENT_EXPIRY_TRANSITION")
    i=switch;old,new=rows[i-1],rows[i]
    expiry=new.get("expiry")
    if not expiry or not old.get("expiry") or old.get("next_expiry")!=expiry:
        return dict(status="UNVERIFIED_EXPIRY_TRANSITION")
    if not (days[i-1]<=old["expiry"]<days[i]):
        return dict(status="UNVERIFIED_EXPIRY_TRANSITION")
    if any(days[i-1]<d<=days[-1] for d in blocked_dates):
        return dict(status="CORPORATE_ACTION_BOUNDARY")
    if any(not r or r.get("expiry")!=expiry for r in rows[i:]):
        return dict(status="MISSING_RETAINED_CONTRACT_HISTORY")
    contracts=[(r or {}).get("contract_oi",{}).get(expiry) for r in rows[i-1:]]
    if any(not c for c in contracts):return dict(status="MISSING_RETAINED_CONTRACT_HISTORY")
    for a,b in zip(contracts,contracts[1:]):
        state=continuity({"contract_oi":{expiry:a}},{"contract_oi":{expiry:b}})
        if state!="SAME_EXPIRY_REPORTED_OI_CONTINUOUS":return dict(status=state)
    start=contracts[0]["oi"]
    if start<=0:return dict(status="ZERO_BASE_OI")
    changes=[100*(c["oi"]/start-1) for c in contracts[1:]]
    result=dict(expiry=expiry,transition_date=days[i],observations=len(changes),
        retained_oi_change_pct=changes[-1],minimum_retained_oi_change_pct=min(changes),
        positive_changes=sum(b["oi"]>a["oi"] for a,b in zip(contracts,contracts[1:])))
    if len(changes)<3:return dict(result,status="MATURING")
    status="RETAINED_OI_PERSISTENT" if min(changes)>=-2 and changes[-1]>=0 else "RETAINED_OI_WEAKENED" if changes[-1]<-2 else "RETAINED_OI_MIXED"
    return dict(result,status=status)

def overlay(ranked,sector_rollover,current,previous,days,futures,events):
    result={}
    boundaries={}
    for e in events:boundaries.setdefault(e["symbol"],[]).append(e["date"])
    for name,rows in ranked.items():
        sector=sector_rollover.get("sectors",{}).get(name,{})
        covered=set(sector.get("symbols",[]))
        items=[]
        for r in rows:
            s=r["symbol"];p=current.get(s);q=previous.get(s)
            persistence=post_expiry(days[-11:],[d.get(s) for d in futures[-11:]],boundaries.get(s,[]))
            reasons=[]
            if r["status"]!="RESEARCH_ELIGIBLE":reasons.append("BASE_NOT_ELIGIBLE")
            if sector.get("status")!="RESEARCH_ONLY" or s not in covered:
                reasons.append("MISSING_MATCHED_SECTOR_ROLLOVER")
            elif sector.get("rotation_watch")!="PRICE_ROLLOVER_ROTATION_WATCH":
                reasons.append("SECTOR_ROLLOVER_NOT_ALIGNED")
            if not p or not q:reasons.append("MISSING_STOCK_ROLLOVER")
            elif not (p["roll_percentile"]>=75 and p["cost_percentile"]>=75 and p["cost"]>0 and p["roll_percentile"]>=q["roll_percentile"]):
                reasons.append("STOCK_ROLLOVER_UNCONFIRMED")
            if persistence["status"]=="RETAINED_OI_WEAKENED":reasons.append("POST_EXPIRY_OI_WEAKENED")
            # A recent expiry transition needs actual retained-contract evidence;
            # no recent transition is not a positive confirmation.
            if persistence["status"] not in ("NO_RECENT_EXPIRY_TRANSITION","RETAINED_OI_PERSISTENT","RETAINED_OI_WEAKENED"):
                reasons.append("POST_EXPIRY_OI_UNCONFIRMED")
            items.append(dict(symbol=s,base_rank=r["rank"],status="ROLLOVER_CONFLUENCE_WATCH" if not reasons else "WATCH_ONLY",
                reasons=reasons,expiry=p.get("expiry") if p else None,roll_percentile=p["roll_percentile"] if p else None,
                cost_percentile=p["cost_percentile"] if p else None,
                roll_percentile_change=p["roll_percentile"]-q["roll_percentile"] if p and q else None,
                positioning_state=p["state"] if p else None,post_expiry=persistence))
        items.sort(key=lambda r:(r["status"]!="ROLLOVER_CONFLUENCE_WATCH",r["base_rank"],r["symbol"]))
        result[name]=items
    return dict(status="RESEARCH_ONLY" if result else "INSUFFICIENT_HISTORY",sectors=result,
        production_certified=False,limitations="Separate overlay, never promotes base-ineligible stocks. Retained OI persistence uses observed same expiry, unchanged lot and reported OI continuity. Not institutional buyer attribution; exploratory thresholds.")
