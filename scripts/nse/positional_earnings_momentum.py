"""Current EOD earnings and revision acceleration diagnostics.
Official extracted actuals remain review-required; never promote them into
verified forecasts. No network access, backdated facts or order signals.
"""
from collections import defaultdict
from datetime import date,timedelta
from calendar import monthrange
from math import isfinite
from urllib.parse import urlparse
try:
    from .positional_catalysts import time,validate,direction,BROKERS
    from .positional_fundamental_confluence import broker_name
    from .positional_earnings_extract import official_link
except ImportError:
    from positional_catalysts import time,validate,direction,BROKERS
    from positional_fundamental_confluence import broker_name
    from positional_earnings_extract import official_link

METRICS=("revenue_inr","profit_inr","eps_inr")

def finite(x):
    return isinstance(x,(float,int)) and not isinstance(x,bool) and isfinite(x)

def shift(d,months):
    year,month=divmod(d.year*12+d.month-1+months,12)
    month+=1
    day=monthrange(year,month)[1] if d.day==monthrange(d.year,d.month)[1] else min(d.day,monthrange(year,month)[1])
    return date(year,month,day)

def actuals(records,membership,asof):
    cutoff=time(asof)
    groups=defaultdict(dict);conflicts=set();rejected=0
    for r in records:
        try:
            if r["symbol"] not in membership:continue
            if (r["status"]!="EXTRACTED_ACTUALS_REVIEW_REQUIRED" or r["period_column"]!="EXPLICIT_QUARTER"
                or r["currency"]!="INR" or r["basis"] not in ("standalone","consolidated")
                or not official_link(r["source_url"])):raise ValueError("Unsupported filing")
            if not time(r["published_at"])<=time(r["observed_at"])<=cutoff:raise ValueError("Unavailable filing")
            start,end=date.fromisoformat(r["period_start"]),date.fromisoformat(r["period_end"])
            if not 80<=(end-start).days<=100 or end>cutoff.date():raise ValueError("Invalid quarter")
            if not all(finite(r.get(k)) for k in METRICS) or r["revenue_inr"]<0:raise ValueError("Invalid metrics")
            sha=r["source_sha256"]
            if not isinstance(sha,str) or len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):raise ValueError("Missing digest")
            key=(r["symbol"],r["basis"]);period=(start,end)
            values=tuple(r[k] for k in METRICS)
            existing=groups[key].get(period)
            if existing is not None and existing[0]!=values:conflicts.add((key,period))
            elif existing is None or time(r["observed_at"])<time(existing[1]["observed_at"]):
                groups[key][period]=(values,r)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError):rejected+=1
    out=defaultdict(dict)
    for key,periods in sorted(groups.items()):
        latest=max(periods,key=lambda p:(p[1],p[0]))
        start,end=latest
        wanted=[latest]+[(shift(start,-m),shift(end,-m)) for m in (12,3,15)]
        if any((key,p) in conflicts for p in wanted):
            out[key[0]][key[1]]=dict(status="CONFLICTING_QUARTER")
            continue
        selected=[periods.get(p) for p in wanted]
        metrics={}
        for i,k in enumerate(METRICS):
            a,b,c,d=[v[0][i] if v else None for v in selected]
            growth=lambda x,y:100*(x/y-1) if x is not None and y is not None and y>0 else None
            yoy= growth(a,b); previous= growth(c,d)
            metrics[k]=dict(actual=a,yoy_pct=yoy,previous_quarter_yoy_pct=previous,
                acceleration_pp=yoy-previous if yoy is not None and previous is not None else None,
                yoy_absolute_change=a-b if b is not None else None,
                yoy_profitability_transition=("LOSS_TO_PROFIT" if b is not None and b<0<a else
                    "PROFIT_TO_LOSS" if b is not None and a<0<b else None) if k!="revenue_inr" else None)
        out[key[0]][key[1]]=dict(status="REVIEW_REQUIRED_COMPARISON" if selected[1] else "MISSING_COMPARABLE_QUARTER",
            period_end=end.isoformat(),metrics=metrics,source_urls=[v[1]["source_url"] for v in selected if v],
            source_sha256=[v[1]["source_sha256"] for v in selected if v])
    return dict(stocks=dict(out),rejected=rejected,conflicting_quarters=len(conflicts),
        limitations="Actuals only, same basis and matched quarters. No verified guidance or surprise inferred. Negative/zero baseline growth percentage omitted.")

def revisions(records,membership,asof):
    cutoff=time(asof); latest={};conflicts=set();rejected=0
    for r in records:
        try:
            validate(r)
            if r["symbol"] not in membership or r["kind"] not in ("EPS_REVISION","GUIDANCE_REVISION"):continue
            pub,obs=time(r["published_at"]),time(r["observed_at"])
            if not cutoff-timedelta(days=30)<=pub<=obs<=cutoff:continue
            u=urlparse(r["source_url"])
            if u.username or u.password:raise ValueError("Invalid URL")
            source=broker_name(r["source"])
            if r["kind"]=="EPS_REVISION" and source not in BROKERS:continue
            key=(r["symbol"],r["kind"],r["metric"],r["period"],r["unit"],source)
            old=latest.get(key)
            signature=(r["old"],r["new"],r.get("favorable_direction"))
            if old is None or pub>old[0]:
                latest[key]=(pub,signature,r);conflicts.discard(key)
            elif pub==old[0] and signature!=old[1]:conflicts.add(key)
        except (ValueError,KeyError,TypeError,AttributeError):rejected+=1
    groups=defaultdict(list)
    for k,(pub,sig,r) in latest.items():groups[k[:5]].append((k[-1],r,k in conflicts))
    out=defaultdict(list)
    for k,rows in sorted(groups.items()):
        pos=[];neg=[];flat=[];amb=[]
        recent=[];prior=[]
        for source,r,conflict in rows:
            if conflict:amb.append(source);continue
            v=direction(r)
            (pos if v>0 else neg if v<0 else flat).append(source)
            age=(cutoff-time(r["published_at"])).total_seconds()/86400
            (recent if age<=10 else prior).append(1 if v>0 else -1 if v<0 else 0)
        state=("CONFLICT" if amb or (pos and neg) else
            "MULTI_BROKER_POSITIVE" if k[1]=="EPS_REVISION" and len(pos)>=2 else
            "POSITIVE_CONTEXT" if pos else "NEGATIVE_CONTEXT" if neg else "UNCHANGED")
        out[k[0]].append(dict(kind=k[1],metric=k[2],period=k[3],unit=k[4],status=state,
            positive_sources=sorted(pos),negative_sources=sorted(neg),unchanged_sources=sorted(flat),
            conflicting_sources=sorted(amb),recent_source_count=len(recent),prior_source_count=len(prior),
            revision_breadth_change=(sum(recent)/len(recent)-sum(prior)/len(prior)
                if len(recent)>=2 and len(prior)>=2 else None)))
    return dict(stocks=dict(out),rejected=rejected,conflicting_comparisons=len(conflicts),
        limitations="Authorized normalized facts only. Distinct broker names, latest comparison per exact period/metric/unit. No headline-derived direction, target-price vote, or independent upstream verification.")

def build(actual_records,revision_records,membership,asof):
    a=actuals(actual_records,membership,asof)
    r=revisions(revision_records,membership,asof)
    groups=defaultdict(list)
    for s in sorted(set(a["stocks"])|set(r["stocks"])):
        facts=r["stocks"].get(s,[])
        positive=any(x["status"]=="MULTI_BROKER_POSITIVE" for x in facts)
        conflict=any(x["status"] in ("CONFLICT","NEGATIVE_CONTEXT") for x in facts)
        groups[membership[s]].append(dict(symbol=s,broker_eps_context="CONFLICT" if conflict else
            "MULTI_BROKER_POSITIVE" if positive else "UNCONFIRMED" if facts else "MISSING",
            actuals=a["stocks"].get(s,{}),revision_groups=facts))
    return dict(asof=asof,status="RESEARCH_ONLY",production_certified=False,sectors=dict(groups),
        actual_covered_stocks=len(a["stocks"]),revision_covered_stocks=len(r["stocks"]),
        actual_conflicts=a["conflicting_quarters"],revision_conflicts=r["conflicting_comparisons"],
        actual_rejected=a["rejected"],revision_rejected=r["rejected"],
        limitations=[a["limitations"],r["limitations"],"No historical archive or automatic trade eligibility assumed."])
