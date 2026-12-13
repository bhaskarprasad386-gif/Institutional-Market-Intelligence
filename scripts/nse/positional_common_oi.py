"""Six-session fixed common-contract OI research, not an order signal.

New or expired contracts do not enter the comparison. Require at least two
common expiries, 80% reported OI coverage on every observation, stable lot
sizes, reconciled per-contract deltas, and no observed near/deferred migration.
No inference about OI units or direction of institutional flow.
"""
from collections import Counter
from math import isfinite
try:
    from .positional_oi_integrity import continuity
    from .positional_accumulation import futures_features
except ImportError:
    from positional_oi_integrity import continuity
    from positional_accumulation import futures_features

def number(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)

def common_contract_features(rows,min_coverage=.8):
    if len(rows)!=6 or any(not r for r in rows):
        return None,"MISSING_SNAPSHOT"
    contracts=[r.get("contract_oi",{}) for r in rows]
    if any(not c for c in contracts):return None,"MISSING_CONTRACT_METADATA"
    common=set.intersection(*(set(c) for c in contracts))
    if len(common)<2:return None,"INSUFFICIENT_COMMON_EXPIRIES"
    ordered=sorted(common)
    totals=[];coverage=[]
    for c in contracts:
        if any(not number(v.get("oi")) or v["oi"]<0 for v in c.values()):
            return None,"INVALID_REPORTED_OI"
        full=sum(v["oi"] for v in c.values())
        sub=sum(c[k]["oi"] for k in ordered)
        if full<=0 or sub<=0:return None,"ZERO_OI"
        coverage.append(sub/full)
        totals.append(sub)
    if min(coverage)<min_coverage:return None,"INSUFFICIENT_COMMON_OI_COVERAGE"
    for i in range(1,6):
        # Keep migration veto on full observed near/deferred positions as well
        # as the common cohort. Excluded expiries must not hide a rollover.
        if not all(number(rows[i].get(k)) for k in ("near_delta","deferred_delta")):
            return None,"MISSING_MIGRATION_FIELDS"
        if rows[i]["near_delta"]<0<rows[i]["deferred_delta"]:
            return None,"NEAR_DEFERRED_MIGRATION"
        a={k:contracts[i-1][k] for k in ordered}
        b={k:contracts[i][k] for k in ordered}
        status=continuity({"contract_oi":a},{"contract_oi":b})
        if status!="SAME_EXPIRY_REPORTED_OI_CONTINUOUS":return None,status
        if b[ordered[0]]["delta"]<0<sum(b[k]["delta"] for k in ordered[1:]):
            return None,"COMMON_COHORT_MIGRATION"
    return dict(oi_change5_pct=100*(totals[-1]/totals[0]-1),
        oi_positive_days=sum(b>a for a,b in zip(totals,totals[1:])),
        min_oi_coverage=min(coverage),common_expiries=ordered,
        expiry_set_changed=any(set(c)!=common for c in contracts),
        units_verified=False),"COMPARABLE_COMMON_COHORT"

def audit(days,futures,events):
    if len(days)!=len(futures):raise ValueError("Archive alignment mismatch")
    boundaries={}
    for e in events:boundaries.setdefault(e["symbol"],set()).add(e["date"])
    counts=Counter();rejections=Counter();strict_rejections=Counter()
    for i in range(5,len(days)):
        for s,now in futures[i].items():
            counts["examined"]+=1
            if any(days[i-5]<d<=days[i] for d in boundaries.get(s,())):
                counts["boundary_excluded"]+=1
                continue
            rows=[f.get(s) for f in futures[i-5:i+1]]
            strict=futures_features(rows[:-1],now)
            common,status=common_contract_features(rows)
            if strict:counts["strict_comparable"]+=1
            if common:
                counts["common_comparable"]+=1
                if not strict:
                    counts["common_only"]+=1
                    if common["oi_change5_pct"]>=2 and common["oi_positive_days"]>=3:
                        counts["common_only_participation"]+=1
            else:rejections[status]+=1
            if strict and not common:counts["strict_only"]+=1
            if not strict:
                if any(not r for r in rows):reason="MISSING_SNAPSHOT"
                elif len({tuple(r.get("expiry_set",())) for r in rows})!=1:reason="EXPIRY_SET_CHANGED"
                elif any(r["near_delta"]<0<r["deferred_delta"] for r in rows[1:]):reason="NEAR_DEFERRED_MIGRATION"
                else:
                    reason=next((v for a,b in zip(rows,rows[1:]) if (v:=continuity(a,b))!="SAME_EXPIRY_REPORTED_OI_CONTINUOUS"),"OTHER_STRICT_REJECTION")
                strict_rejections[reason]+=1
    return dict(counts=dict(counts),common_rejections=dict(rejections),strict_first_rejections=dict(strict_rejections),
        coverage_threshold=.8,production_certified=False,
        limitations="Research-only common expiry cohort; 80% reported OI coverage is an exploratory threshold. No normalized units, price/basis return, or direction inferred. Not substituted for production or existing strategy.")
