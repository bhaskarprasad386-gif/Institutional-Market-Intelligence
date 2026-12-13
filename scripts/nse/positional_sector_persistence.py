"""Fixed-cohort multi-week sector rotation diagnostics; no index instruments.

Uses the current signal-date cohort, with four disjoint five-session return
blocks. Not a reconstruction of past sector membership or past live phases.
"""
from statistics import median,mean
from collections import defaultdict
from math import isfinite

def blocks(rows,s):
    p=[d.get(s,{}).get("close") for d in rows]
    if len(p)!=21 or any(not isinstance(v,(int,float)) or not isfinite(v) or v<=0 for v in p):
        return None
    if any(abs(b/a-1)>=.25 for a,b in zip(p,p[1:])):
        return None
    return [100*(p[i+5]/p[i]-1) for i in (0,5,10,15)]

def persistence(sectors,features,cash_history):
    if len(cash_history)<21:return {}
    history=cash_history[-21:]
    all_blocks={s:b for s in features if (b:=blocks(history,s)) is not None}
    if len(all_blocks)<30:return {}
    market=[median(b[i] for b in all_blocks.values()) for i in range(4)]
    out={}
    for name,x in sectors.items():
        symbols=x["symbols"]
        cohort=[all_blocks[s] for s in symbols if s in all_blocks]
        # Require exactly the sector cohort; don't silently change denominators.
        if len(cohort)!=len(symbols) or len(cohort)<3:continue
        absolute=[median(b[i] for b in cohort) for i in range(4)]
        relative=[a-m for a,m in zip(absolute,market)]
        breadth=[mean(b[i]>market[i] for b in cohort) for i in range(4)]
        streak=0
        for r in reversed(relative):
            if r<=0:break
            streak+=1
        accel=relative[-1]-relative[-2]
        breadth_change=breadth[-1]-breadth[-2]
        if relative[-2]>0 and relative[-1]<=0 and breadth_change<=-.15:
            state="LEADERSHIP_LOSS_WATCH"
        elif relative[-2]>0 and relative[-1]>0 and accel<=-.75 and breadth_change<=-.15:
            state="EXHAUSTION_WATCH"
        elif relative[-2]<=0 and relative[-1]>0 and accel>=.75 and breadth[-1]>=.6:
            state="EARLY_ROTATION_WATCH"
        elif streak>=2 and breadth[-1]>=.6:
            state="PERSISTENT_STRENGTH"
        elif relative[-1]<0 and relative[-2]<0:
            state="PERSISTENT_WEAKNESS"
        else:state="MIXED_OR_NEUTRAL"
        out[name]=dict(state=state,relative_blocks_pp=relative,absolute_blocks_pct=absolute,
            outperform_breadth_blocks=breadth,positive_block_streak=streak,
            positive_blocks=sum(r>0 for r in relative),acceleration_pp=accel,
            breadth_change_pp=100*breadth_change,cohort_members=len(cohort),
            benchmark_members=len(all_blocks),
            positioning=x["confirmation"],scope="FIXED_SIGNAL_DATE_COHORT")
    return out

def summarize(records):
    """Descriptive matured outcomes by persistence state. No forecast."""
    groups=defaultdict(list)
    for r in records:
        if r.get("persistence_state"):groups[r["persistence_state"]].append(r)
    out={}
    for name,rows in groups.items():
        # Space outcomes per sector to reduce overlapping path dependence.
        sampled=[];last={}
        for r in sorted(rows,key=lambda x:(x["session"],x["sector"])):
            s=r["sector"];i=r["session"]
            if i-last.get(s,-100)<17:continue
            sampled.append(r);last[s]=i
        out[name]=dict(observations=len(rows),nonoverlapping_sector_observations=len(sampled),
            dates=len({r["date"] for r in sampled}),
            median_relative10=median(r["relative10"] for r in sampled),
            median_relative15=median(r["relative15"] for r in sampled),
            outperform15_pct=100*mean(r["relative15"]>0 for r in sampled) if len(sampled)>=30 else None)
    return out
