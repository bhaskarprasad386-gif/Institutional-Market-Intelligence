"""Compare pre-breakout and triggered accumulation, with rollover ablation.

Close-only research, no intraday order or institutional identity inference.
Signal thresholds are fixed hypotheses; next-session close is a proxy.
"""
from collections import Counter,defaultdict
from statistics import median,mean
from math import isfinite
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
GUARDED_ARMS=("TRIGGER_PARTICIPATION_GUARD","TRIGGER_PERSISTENT_ROLLOVER",
              "TRIGGER_NEXT_CLOSE_HOLD","TRIGGER_HOLD_PERSISTENT_ROLLOVER")
ALL_ARMS=ARMS+GUARDED_ARMS

def positive(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>0

def breakout_guard(rows,g,f,fo_rows):
    """Signal-close-only participation; fixed hypotheses, not buyer identity."""
    if g.get("state")!="TRIGGER":return "NOT_TRIGGER"
    if len(rows)!=26 or any(not r for r in rows):return "MISSING_CASH"
    if any(not all(positive(r.get(k)) for k in ("close","volume","delivery")) or
           r["delivery"]>r["volume"] for r in rows):return "INVALID_CASH"
    pivot=g.get("pivot")
    if not positive(pivot):return "MISSING_PIVOT"
    now=rows[-1]
    distance=100*(now["close"]/pivot-1)
    if not .2<=distance<=1.5:return "WEAK_OR_EXTENDED_BREAKOUT"
    base=rows[1:21]
    if now["volume"]*now["close"]<1.2*median(r["volume"]*r["close"] for r in base):
        return "NO_TRIGGER_TURNOVER_EXPANSION"
    if now["delivery"]*now["close"]<1.2*median(r["delivery"]*r["close"] for r in base):
        return "NO_TRIGGER_DELIVERY_EXPANSION"
    if sum(r["delivery"]/r["volume"]>median(b["delivery"]/b["volume"] for b in base)
           for r in rows[-5:])<3:return "DELIVERY_NOT_PERSISTENT"
    # Compare only the same previously validated common expiry cohort.
    keys=f.get("common_expiries")
    if not keys or len(fo_rows)!=6:return "MISSING_COMMON_OI"
    totals=[]
    for row in fo_rows[-3:]:
        contracts=(row or {}).get("contract_oi",{})
        vals=[contracts.get(k,{}).get("oi") for k in keys]
        if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not isfinite(v) or v<0 for v in vals):
            return "MISSING_COMMON_OI"
        total=sum(vals)
        if total<=0:return "MISSING_COMMON_OI"
        totals.append(total)
    if not (totals[-1]>totals[-2] and totals[-1]>totals[-3]):
        return "TRIGGER_OI_NOT_EXPANDING"
    return "PASS"

def persistent_rollover(history):
    """Three consecutive prior/current profiles; never bridge expiry/bucket changes."""
    if len(history)!=3 or any(not p for p in history):return "MISSING_ROLLOVER_HISTORY"
    if any(not p.get("expiry") or not p.get("bucket") for p in history):return "MISSING_ROLLOVER_IDENTITY"
    if len({(p["expiry"],p["bucket"]) for p in history})!=1:return "ROLLOVER_REGIME_CHANGED"
    for p in history:
        if not all(positive(p.get(k)) for k in ("roll_percentile","cost_percentile","cost")):
            return "WEAK_OR_INVALID_ROLLOVER"
        if not (75<=p["roll_percentile"]<=100 and 75<=p["cost_percentile"]<=100):
            return "WEAK_OR_INVALID_ROLLOVER"
    return "PASS"

def next_close_guard(g,entry,action_boundary):
    """Conditional next-close proxy; no outcome inspection."""
    if action_boundary:return "ACTION_BOUNDARY"
    if not positive(entry) or not positive(g.get("pivot")):return "MISSING_ENTRY"
    distance=100*(entry/g["pivot"]-1)
    if distance<0:return "BREAKOUT_LOST"
    if distance>2:return "ENTRY_OVEREXTENDED"
    return "PASS"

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
        unresolved_outcomes=sum(r["unresolved_jump"] for r in rows),
        no_positive_first3_pct=100*mean(r["no_positive_close_first3"] for r in rows) if n else None,
        positive3_negative15_pct=100*mean(r["net3"]>0 and r["net15"]<0 for r in rows) if n else None,
        positive3_positive15_pct=100*mean(r["net3"]>0 and r["net15"]>0 for r in rows) if n else None,
        net15_positive_pct=100*mean(r["net15"]>0 for r in rows) if n else None)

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
                guard=breakout_guard([r.get(s) for r in cash[i-25:i+1]],g,f,[r.get(s) for r in futures[i-5:i+1]])
                if g["state"]=="TRIGGER":c["signal_guard_"+guard]+=1
                prepared.setdefault(i,[]).append((s,g,guard))
    requested={days[j] for i in prepared for j in range(max(0,i-2),i+1)}
    # Accepted action dates also reset profile history.
    roll_events=events+[dict(symbol=s,date=d) for s,d in actions]
    rolls=profiles(days,futures,roll_events,requested) if prepared else {}
    result={}
    for label,(start,end) in zip(("development","validation","holdout"),splits):
        c=counts[label];rows={a:[] for a in ALL_ARMS};blocked={a:{} for a in ALL_ARMS}
        for i in range(max(25,start),end-16):
            for s,g,guard in prepared.get(i,()):
                arms=[ARMS[0] if g["state"]=="PRE" else ARMS[1]]
                p=rolls.get(days[i],{}).get(s)
                if p and p["roll_percentile"]>=75 and p["cost_percentile"]>=75 and p["cost"]>0:
                    arms.append(ARMS[2] if g["state"]=="PRE" else ARMS[3])
                if guard=="PASS":
                    arms.append(GUARDED_ARMS[0])
                    persistent=persistent_rollover([rolls.get(days[j],{}).get(s) for j in range(i-2,i+1)])
                    c["persistent_rollover_"+persistent]+=1
                    if persistent=="PASS":arms.append(GUARDED_ARMS[1])
                    entry=next_close_guard(g,cash[i+1].get(s,{}).get("close"),days[i+1] in boundaries.get(s,()))
                    c["next_close_guard_"+entry]+=1
                    if entry=="PASS":
                        arms.append(GUARDED_ARMS[2])
                        if persistent=="PASS":arms.append(GUARDED_ARMS[3])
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
        result[label]=dict(counts=dict(c),variants={a:summarize(rows[a]) for a in ARMS},
            guarded_variants={a:summarize(rows[a]) for a in GUARDED_ARMS})
    return dict(status="EXPLORATORY",production_certified=False,splits=result,
        guarded_policy="Fixed signal-close turnover/delivery/common-OI gates; three same-expiry and same-bucket rollover observations; conditional next-close hold is an optimistic observation/fill proxy. All arms independently non-overlapping, no future outcome gate.",
        limitations="Close-only setup and next-close fill proxy; no intraday execution or proof of institutional accumulation. Independent arms, fixed thresholds, previously inspected archive. No historical disclosed deals, options or fundamentals assumed.")
