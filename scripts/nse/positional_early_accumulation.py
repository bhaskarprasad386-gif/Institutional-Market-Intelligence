"""Compare pre-breakout and triggered accumulation, with rollover ablation.

Close-only research, no intraday order or institutional identity inference.
Signal thresholds are fixed hypotheses; next-session close is a proxy.
"""
from collections import Counter,defaultdict
from statistics import median,mean
try:
    from .positional_accumulation import cash_features
    from .positional_common_oi import common_contract_features
    from .positional_sector_rollover import profiles
    from .positional_adjusted_comparison import outcome
except ImportError:
    from positional_accumulation import cash_features
    from positional_common_oi import common_contract_features
    from positional_sector_rollover import profiles
    from positional_adjusted_comparison import outcome

ARMS=("PRE_BREAKOUT_ACCUMULATION","TRIGGERED_ACCUMULATION",
      "PRE_BREAKOUT_ROLLOVER","TRIGGERED_ROLLOVER")
def setup(rows):
    if len(rows)!=26 or any(not r for r in rows):return None
    x=cash_features(rows[:-1],rows[-1])
    if not x:return None
    p=[r["close"] for r in rows]
    # Freeze compression before the current signal close. The breakout
    # itself must not enlarge the range used to define compression.
    recent=p[-6:-1];baseline=p[-26:-6]
    width=100*(max(recent)/min(recent)-1)
    old_width=100*(max(baseline)/min(baseline)-1)
    if not (old_width>0 and width<=4 and width<=.65*old_width):
        return None
    if x["delivery_value_ratio"]<1.2 or x["delivery_share_change_pp"]<3 or x["failed_breakout"]:
        return None
    pivot=max(recent)
    distance=100*(p[-1]/pivot-1)
    if not (-1<=x["ret5"]<=5 and x["ret20"]<=15 and p[-1]>=median(p[-20:])):
        return None
    if -.75<=distance<0 and p[-1]>p[-2]:state="PRE"
    elif 0<=distance<=1.5 and p[-1]>p[-2]:state="TRIGGER"
    else:return None
    return dict(state=state,pivot=pivot,distance_pct=distance,compression_pct=width)

def summarize(rows):
    n=len(rows)
    fields=("net1","net3","net10","net15","mae3","mae15","mfe3")
    return dict(n=n,signal_dates=len({r["signal_date"] for r in rows}),
        **{k:mean(r[k] for r in rows) if n else None for k in fields},
        early_favorable_pct=100*mean(r["favorable_first_within3"] for r in rows) if n else None,
        adverse3_pct=100*mean(r["early_adverse"] for r in rows) if n else None,
        unresolved_outcomes=sum(r["unresolved_jump"] for r in rows))

def run(days,cash,futures,actions,events,cost=.3):
    if not len(days)==len(cash)==len(futures) or days!=sorted(set(days)):
        raise ValueError("Misaligned history")
    # Precompute only profiles on dates with cash setups. No future labels
    # enter setup, OI, percentile, or entry eligibility.
    boundaries=defaultdict(set)
    for s,d in actions:boundaries[s].add(d)
    for e in events:boundaries[e["symbol"]].add(e["date"])
    n=len(days)
    splits=((0,int(n*.6)),(int(n*.6),int(n*.8)),(int(n*.8),n))
    prepared={}
    counts={}
    for label,(start,end) in zip(("development","validation","holdout"),splits):
        c=Counter();counts[label]=c
        for i in range(max(25,start),end-16):
            for s in futures[i]:
                c["examined"]+=1
                if any(days[i-25]<d<=days[i] for d in boundaries.get(s,())):
                    c["action_boundary"]+=1;continue
                g=setup([r.get(s) for r in cash[i-25:i+1]])
                if not g:continue
                c["cash_setup"]+=1
                f,_=common_contract_features([r.get(s) for r in futures[i-5:i+1]])
                if not f or f["oi_change5_pct"]<2 or f["oi_positive_days"]<3:
                    c["oi_unconfirmed"]+=1;continue
                prepared.setdefault(i,[]).append((s,g))
    rolls=profiles(days,futures,events,{days[i] for i in prepared}) if prepared else {}
    result={}
    for label,(start,end) in zip(("development","validation","holdout"),splits):
        c=counts[label];rows={a:[] for a in ARMS};blocked={a:{} for a in ARMS}
        for i in range(max(25,start),end-16):
            for s,g in prepared.get(i,()):
                arms=[ARMS[0] if g["state"]=="PRE" else ARMS[1]]
                p=rolls.get(days[i],{}).get(s)
                if p and p["roll_percentile"]>=75 and p["cost_percentile"]>=75 and p["cost"]>0:
                    arms.append(ARMS[2] if g["state"]=="PRE" else ARMS[3])
                for a in arms:
                    c[a+"_eligible"]+=1
                    if blocked[a].get(s,-1)>=i:
                        c[a+"_overlap"]+=1;continue
                    blocked[a][s]=i+16
                    prices=[d.get(s,{}).get("close") for d in cash[i+1:i+17]]
                    v=outcome(s,days[i+1:i+17],prices,actions,cost)
                    if v is None:
                        c[a+"_missing_path"]+=1;continue
                    rows[a].append(dict(v,symbol=s,signal_date=days[i]))
        result[label]=dict(counts=dict(c),variants={a:summarize(r) for a,r in rows.items()})
    return dict(status="EXPLORATORY",production_certified=False,splits=result,
        limitations="Close-only setup and next-close fill proxy; no intraday execution or proof of institutional accumulation. Independent arms, fixed thresholds, previously inspected archive. No historical disclosed deals, options or fundamentals assumed.")
