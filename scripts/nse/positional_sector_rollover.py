"""Sector rollover rotation, using only preceding expiry-cycle observations.

Current classification is a latest preview; dated membership is required
for historical evaluations. Equal-stock medians are unsigned positioning
descriptors, not verified fund flows or forecasts.
"""
from collections import defaultdict,deque
from statistics import median,mean
try:
    from .positional_rollover_intelligence import bucket,percentile,transition,finite
except ImportError:
    from positional_rollover_intelligence import bucket,percentile,transition,finite

VALID_STATES={"MIGRATION_NET_FLAT","MIGRATION_WITH_NET_EXPANSION",
              "MIGRATION_WITH_NET_CONTRACTION","NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION",
              "NET_CONTRACTION","NET_FLAT"}

def profiles(days,futures,events,requested):
    if len(days)!=len(futures) or days!=sorted(set(days)):
        raise ValueError("Misaligned rollover archive")
    boundaries={(e["symbol"],e["date"]) for e in events}
    history=defaultdict(deque)
    result={}
    for i,day in enumerate(days):
        out={}
        for s,f in futures[i].items():
            if (s,day) in boundaries:
                for k in ("0_5","6_12","13_20","21_PLUS"):history.pop((s,k),None)
                continue
            k=bucket(day,f["expiry"])
            roll,spread=f.get("full_roll"),f.get("cost")
            if not k or not all(finite(v) for v in (roll,spread)) or not 0<=roll<=100:continue
            state=transition(futures[i-1].get(s),f) if i else "MISSING_PREVIOUS"
            if state not in VALID_STATES:continue
            # Avoid comparing reported quantities across heterogeneous lots.
            lots=[r.get("lot") for r in f.get("contract_oi",{}).values()]
            if not lots or any(not finite(v) or v<=0 for v in lots) or len(set(lots))!=1:continue
            h=history[(s,k)]
            while h and i-h[0][0]>252:h.popleft()
            rp=percentile(roll,[r[1] for r in h])
            cp=percentile(spread,[r[2] for r in h])
            h.append((i,roll,spread))
            if day in requested and rp is not None and cp is not None:
                out[s]=dict(roll_percentile=rp,cost_percentile=cp,roll=roll,
                    cost=spread,state=state,bucket=k,expiry=f["expiry"],prior_observations=len(h)-1)
        if day in requested:result[day]=out
    return result

def aggregate(sectors,features,current,previous,min_market=30,min_members=3):
    cohort=sorted(set(features)&set(current)&set(previous))
    if len(cohort)<min_market:
        return dict(status="INSUFFICIENT_MATCHED_MARKET",market_covered=len(cohort),sectors={})
    def med(symbols,field,source):return median(source[s][field] for s in symbols)
    benchmark_now=med(cohort,"roll_percentile",current)
    benchmark_old=med(cohort,"roll_percentile",previous)
    cost_benchmark=med(cohort,"cost_percentile",current)
    broad=set(cohort)
    result={}
    for name,x in sectors.items():
        members=set(x["symbols"])
        covered=sorted(members&broad)
        base=dict(members=len(members),covered=len(covered),symbols=covered,
            price_phase=x.get("phase"),price_rotation_watch=x.get("rotation_watch"))
        if not members or len(covered)<min_members or len(covered)/len(members)<.6:
            result[name]=dict(base,status="INSUFFICIENT_COVERAGE")
            continue
        relative=med(covered,"roll_percentile",current)-benchmark_now
        old=med(covered,"roll_percentile",previous)-benchmark_old
        accel=relative-old
        breadth=mean(current[s]["roll_percentile"]>benchmark_now for s in covered)
        migration=mean(current[s]["state"].startswith("MIGRATION_") for s in covered)
        expansion=mean(current[s]["state"]=="NET_EXPANSION_NO_NEAR_TO_DEFERRED_MIGRATION" for s in covered)
        cost_relative=med(covered,"cost_percentile",current)-cost_benchmark
        high_cost=mean(current[s]["cost"]>0 and current[s]["cost_percentile"]>=75 for s in covered)
        watch="NO_CLEAR_ALIGNMENT"
        if relative>0 and accel>=5 and breadth>=.6:
            watch="PRICE_ROLLOVER_ROTATION_WATCH" if x.get("phase") in ("LEADING","EMERGING") else "ROLLOVER_ACCELERATION_WATCH"
        elif relative>0 and accel<=-5:watch="ROLLOVER_LEADERSHIP_FADING"
        result[name]=dict(base,status="RESEARCH_ONLY",relative_roll_percentile=relative,
            previous_relative_roll_percentile=old,acceleration_pp=accel,
            relative_cost_percentile=cost_relative,high_positive_cost_breadth=high_cost,
            outperform_breadth=breadth,migration_breadth=migration,net_expansion_breadth=expansion,
            rotation_watch=watch)
    ranked=[(n,x) for n,x in result.items() if x["status"]=="RESEARCH_ONLY"]
    for rank,(_,x) in enumerate(sorted(ranked,key=lambda item:(-item[1]["relative_roll_percentile"],item[0])),1):x["relative_rank"]=rank
    return dict(status="RESEARCH_ONLY" if ranked else "INSUFFICIENT_SECTOR_COVERAGE",market_covered=len(cohort),
        market_roll_percentile=benchmark_now,market_previous_roll_percentile=benchmark_old,
        market_cost_percentile=cost_benchmark,sectors=result,
        limitations="Fixed five-session matched stock cohort, prior-only same-DTE percentiles. Not verified flow or directional forecast.")

def summarize(records):
    groups=defaultdict(list)
    last={}
    for r in sorted(records,key=lambda r:(r["session"],r["sector"])):
        name=r["sector"]
        if r["session"]-last.get(name,-100)<17:continue
        last[name]=r["session"]
        groups[r["watch"]].append(r)
    return dict(status="DESCRIPTIVE_ONLY" if groups else "INSUFFICIENT_HISTORY",
        observations=sum(len(v) for v in groups.values()),
        groups={k:dict(n=len(v),median_relative10=median(r["relative10"] for r in v),
            median_relative15=median(r["relative15"] for r in v)) for k,v in groups.items()},
        production_certified=False,limitations="Sector observations sampled at least 17 sessions apart within sector; cross-sector dependence remains. No calibrated probability.")
