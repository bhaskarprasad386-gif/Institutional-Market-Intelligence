"""Point-in-time leading indicators for stock sector research.

All structured facts must be sourced and independently verified upstream.
No inference of beneficial owner identity from unsigned OI or anonymous volume.
Institutional transactions remain evidence, not a prediction.
"""
from collections import defaultdict
from datetime import timedelta
from statistics import median,mean
from urllib.parse import urlparse
try:
    from .positional_catalysts import time,number,validate,direction
except ImportError:
    from positional_catalysts import time,number,validate,direction

TYPES=("EARNINGS_GROWTH","ORDER_BOOK_GROWTH","PROMOTER_NET_PURCHASE",
       "INSTITUTIONAL_DISCLOSED_NET_PURCHASE","BULK_BLOCK_NET_PURCHASE",
       "GLOBAL_SECTOR_RETURN")
COMPARISON_TYPES=("EARNINGS_GROWTH","ORDER_BOOK_GROWTH")
FLOW_TYPES=("PROMOTER_NET_PURCHASE","INSTITUTIONAL_DISCLOSED_NET_PURCHASE","BULK_BLOCK_NET_PURCHASE")

def validate_leading(r):
    kind=r["kind"]
    if kind not in TYPES or r.get("rights")!="PUBLIC_FACTS" or r.get("verified") is not True:
        raise ValueError("Unsupported or unverified leading fact")
    for k in ("source","source_url","published_at","observed_at","metric","period","unit","event_id"):
        if not isinstance(r.get(k),str) or not r[k].strip():
            raise ValueError("Missing provenance")
    u=urlparse(r["source_url"])
    if u.scheme!="https" or not u.hostname or u.username or u.password:
        raise ValueError("Invalid source URL")
    if time(r["observed_at"])<time(r["published_at"]):
        raise ValueError("Invalid observation chronology")
    if kind=="GLOBAL_SECTOR_RETURN":
        if not isinstance(r.get("sector"),str) or not r["sector"].strip():
            raise ValueError("Sector mapping required")
    elif not isinstance(r.get("symbol"),str) or not r["symbol"].strip():
        raise ValueError("Stock symbol required")
    if kind in COMPARISON_TYPES:
        if not number(r.get("old")) or not number(r.get("new")):
            raise ValueError("Comparable growth rates required")
        if r["unit"]!="PCT" or r.get("comparison_basis")!="YOY_GROWTH_RATE":
            raise ValueError("Like-for-like growth rates required")
    elif kind in FLOW_TYPES:
        if not number(r.get("net_value")) or r["unit"]!="INR" or not r.get("actor"):
            raise ValueError("Signed disclosed net purchase required")
        if r.get("transaction_basis")!="DISCLOSED_NET_BUY_MINUS_SELL":
            raise ValueError("Net disclosure not established")
    elif not number(r.get("value")) or r["unit"]!="PCT" or r.get("period")!="5_SESSIONS":
        raise ValueError("Comparable global return required")
    return r

def summarize_leading(records,membership,asof):
    cutoff=time(asof)
    facts={}
    rejected=0
    conflict=set()
    for r in records:
        try:
            validate_leading(r)
            pub,obs=time(r["published_at"]),time(r["observed_at"])
            if not cutoff-timedelta(days=30)<=pub<=cutoff or obs>cutoff: continue
            if r["kind"]!="GLOBAL_SECTOR_RETURN" and r["symbol"] not in membership: continue
            if r["kind"]=="GLOBAL_SECTOR_RETURN" and r["sector"] not in set(membership.values()): continue
            # Stable disclosure ID is shared across duplicate reporting sources.
            key=(r["kind"],r.get("symbol",r.get("sector")),r["event_id"],r["metric"],r["period"],r.get("actor"))
            if key in facts:
                fields=("old","new","net_value","value","unit")
                if any(facts[key].get(k)!=r.get(k) for k in fields):
                    conflict.add(key)
                continue
            facts[key]=r
        except (ValueError,KeyError,TypeError,AttributeError): rejected+=1
    for key in conflict: facts.pop(key,None)
    # Latest like-for-like metric per issuer, and flow per actor/period to avoid
    # summing overlapping disclosures. No cross-actor monetary aggregation.
    latest={}
    for r in facts.values():
        key=(r["kind"],r.get("symbol",r.get("sector")),r["metric"],r["period"],r.get("actor"),r.get("source") if r["kind"]=="GLOBAL_SECTOR_RETURN" else None)
        if key not in latest or time(r["published_at"])>time(latest[key]["published_at"]): latest[key]=r
    groups=defaultdict(list)
    for r in latest.values(): groups[r["sector"] if r["kind"]=="GLOBAL_SECTOR_RETURN" else membership[r["symbol"]]].append(r)
    out={}
    for sector,rs in groups.items():
        layers={}
        for kind in TYPES:
            selected=[r for r in rs if r["kind"]==kind]
            if not selected: continue
            if kind=="GLOBAL_SECTOR_RETURN":
                layers[kind]={"source_count":len({r["source"] for r in selected}),"median_5d_pct":median(r["value"] for r in selected)}
                continue
            votes=defaultdict(list)
            for r in selected:
                value=r["new"]-r["old"] if kind in COMPARISON_TYPES else r["net_value"]
                votes[r["symbol"]].append(value)
            positive=sum(any(v>0 for v in vs) and not any(v<0 for v in vs) for vs in votes.values())
            negative=sum(any(v<0 for v in vs) and not any(v>0 for v in vs) for vs in votes.values())
            mixed=sum(any(v>0 for v in vs) and any(v<0 for v in vs) for vs in votes.values())
            layers[kind]=dict(covered_stocks=len(votes),positive_stocks=positive,negative_stocks=negative,mixed_stocks=mixed,
                status="MIXED" if mixed or (positive and negative) else "POSITIVE_WATCH" if positive>=2 else "NEGATIVE_WATCH" if negative>=2 else "LIMITED_EVIDENCE")
        out[sector]=dict(layers=layers,mapped_stocks=sum(v==sector for v in membership.values()),
            recent_events=[{k:r[k] for k in ("symbol","sector","kind","source","source_url","published_at","metric","period","unit","old","new","net_value","value","actor") if k in r} for r in sorted(rs,key=lambda r:time(r["published_at"]),reverse=True)[:15]])
    return dict(asof=asof,sectors=out,rejected=rejected,conflicting_disclosures=len(conflict),
      limitations="Verified normalized facts only; missing layers are unknown. Disclosed transactions do not measure total sector flows. Global returns are contextual, not causal.")


def revision_momentum(records,membership,asof):
    """Compare 0–10 day and 10–30 day distinct-stock net revision breadth.
    No inference when either window has fewer than two covered stocks.
    """
    cutoff=time(asof)
    buckets=defaultdict(lambda: [defaultdict(list),defaultdict(list)])
    for r in records:
        try:
            validate(r)
            if r["kind"] not in ("EPS_REVISION","GUIDANCE_REVISION") or r["symbol"] not in membership: continue
            age=(cutoff-time(r["published_at"])).total_seconds()/86400
            if not 0<=age<=30 or time(r["observed_at"])>cutoff: continue
            index=0 if age<=10 else 1
            key=(r["source"].upper(),r["kind"],r["metric"],r["period"],r["unit"])
            buckets[membership[r["symbol"]]][index][r["symbol"]].append((key,r))
        except (ValueError,KeyError,TypeError,AttributeError): continue
    out={}
    for sector,(recent,prior) in buckets.items():
        def balance(group):
            if len(group)<2: return None
            votes=[]
            for rows in group.values():
                latest={}
                for key,r in rows:
                    if key not in latest or time(r["published_at"])>time(latest[key]["published_at"]): latest[key]=r
                values=[direction(r) for r in latest.values()]
                votes.append(1 if any(v>0 for v in values) and not any(v<0 for v in values) else -1 if any(v<0 for v in values) and not any(v>0 for v in values) else 0)
            return mean(votes)
        a,b=balance(recent),balance(prior)
        out[sector]=dict(recent_stocks=len(recent),prior_stocks=len(prior),recent_balance=a,prior_balance=b,
                         acceleration=a-b if a is not None and b is not None else None)
    return out
