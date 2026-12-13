"""Point-in-time fundamental catalyst aggregation for positional stock sectors.

Discovery headlines never become numerical earnings or broker revisions.
Structured records require source, symbol, time and explicit numeric comparison.
Only public or redistribution-authorized normalized facts may enter public output.
"""
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from urllib.parse import urlparse
import math

BROKERS=("JEFFERIES","MORGAN STANLEY","GOLDMAN SACHS","JPMORGAN","UBS","CITI","CLSA","MACQUARIE","NOMURA","HSBC")
KINDS=("EPS_REVISION","TARGET_REVISION","RATING_REVISION","GUIDANCE_REVISION","EARNINGS_SURPRISE")
RATINGS={"SELL":-1,"UNDERPERFORM":-1,"HOLD":0,"NEUTRAL":0,"BUY":1,"OUTPERFORM":1}
def time(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None: raise ValueError("Timezone required")
    return t.astimezone(timezone.utc)
def number(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def direction(r):
    kind=r["kind"]
    a,b=r["old"],r["new"]
    if kind=="RATING_REVISION":
        if a not in RATINGS or b not in RATINGS: raise ValueError("Unknown rating")
        return RATINGS[b]-RATINGS[a]
    if not number(a) or not number(b): raise ValueError("Numeric comparison required")
    if kind=="TARGET_REVISION" and min(a,b)<=0: raise ValueError("Invalid target")
    if kind in ("GUIDANCE_REVISION","EARNINGS_SURPRISE"):
        polarity=r.get("favorable_direction")
        if polarity not in ("HIGHER","LOWER"):
            raise ValueError("Explicit metric polarity required")
        return b-a if polarity=="HIGHER" else a-b
    return b-a
def validate(r):
    if r.get("kind") not in KINDS: raise ValueError("Unknown event type")
    if r.get("rights")!="PUBLIC_FACTS" or r.get("verified") is not True: raise ValueError("Unverified or private")
    if not all(isinstance(r.get(k),str) and r[k].strip() for k in ("symbol","source","source_url","published_at","observed_at","metric","period","unit")): raise ValueError("Missing provenance")
    if urlparse(r["source_url"]).scheme!="https" or not urlparse(r["source_url"]).hostname: raise ValueError("HTTPS source required")
    if time(r["observed_at"])<time(r["published_at"]): raise ValueError("Observation precedes publication")
    direction(r)
    return r
def summarize(records,membership,asof):
    cutoff=time(asof)
    latest={}
    rejected=0
    for r in records:
        try:
            validate(r)
            pub,obs=time(r["published_at"]),time(r["observed_at"])
            if not cutoff-timedelta(days=30)<=pub<=cutoff or obs>cutoff: continue
            if r["symbol"] not in membership: continue
            # Latest comparison per broker/company, stock, metric and period.
            key=(r["symbol"],r["source"].upper(),r["kind"],r["metric"],r["period"],r["unit"])
            if key not in latest or pub>time(latest[key]["published_at"]): latest[key]=r
        except (ValueError,KeyError,TypeError,AttributeError): rejected+=1
    groups=defaultdict(list)
    for r in latest.values(): groups[membership[r["symbol"]]].append(r)
    result={}
    for sec,events in groups.items():
        stock_votes=defaultdict(list)
        for r in events: stock_votes[r["symbol"]].append(direction(r))
        pos=sum(any(v>0 for v in vs) and not any(v<0 for v in vs) for vs in stock_votes.values())
        neg=sum(any(v<0 for v in vs) and not any(v>0 for v in vs) for vs in stock_votes.values())
        mixed=sum(any(v>0 for v in vs) and any(v<0 for v in vs) for vs in stock_votes.values())
        stock_directions={s:("MIXED" if any(v>0 for v in vs) and any(v<0 for v in vs) else "POSITIVE" if any(v>0 for v in vs) else "NEGATIVE" if any(v<0 for v in vs) else "UNCHANGED") for s,vs in stock_votes.items()}
        total=sum(s==sec for s in membership.values())
        result[sec]=dict(covered_stocks=len(stock_votes),mapped_stocks=total,positive_stocks=pos,negative_stocks=neg,mixed_stocks=mixed,
          stock_directions=stock_directions,event_count=len(events),sources=sorted({r["source"] for r in events}),
          status="MIXED" if mixed or (pos and neg) else "POSITIVE_REVISION_WATCH" if pos>=2 else "NEGATIVE_REVISION_WATCH" if neg>=2 else "LIMITED_EVIDENCE",
          recent_events=[{k:r[k] for k in ("symbol","kind","source","source_url","published_at","metric","period","unit","old","new")} for r in sorted(events,key=lambda r:time(r["published_at"]),reverse=True)[:12]])
    return dict(asof=asof,sectors=result,rejected=rejected,limitations="Uncalibrated research context. No news headline is a verified numerical revision; missing events are not neutral evidence.")
