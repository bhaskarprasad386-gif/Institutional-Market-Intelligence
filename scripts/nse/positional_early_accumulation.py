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
    from .positional_breakout_quality import candle_acceptance,participation_persistence,rollover_cost_alignment,compare as quality_compare
except ImportError:
    from positional_accumulation import cash_features
    from positional_common_oi import common_contract_features
    from positional_sector_rollover import profiles
    from positional_adjusted_comparison import outcome
    from positional_breakout_quality import candle_acceptance,participation_persistence,rollover_cost_alignment,compare as quality_compare

ARMS=("PRE_BREAKOUT_ACCUMULATION","TRIGGERED_ACCUMULATION",
      "PRE_BREAKOUT_ROLLOVER","TRIGGERED_ROLLOVER")
GUARDED_ARMS=("TRIGGER_PARTICIPATION_GUARD","TRIGGER_PERSISTENT_ROLLOVER",
              "TRIGGER_NEXT_CLOSE_HOLD","TRIGGER_HOLD_PERSISTENT_ROLLOVER")
SECTOR_ARMS=("PRE_EMERGING_LEADER","TRIGGER_EMERGING_LEADER","PRE_LEADING_SECTOR",
             "TRIGGER_LEADING_SECTOR","SECTOR_FADING_CONTROL",
             "SECTOR_ALIGNED_ROLLOVER","SECTOR_ALIGNED_ROLLOVER_PCR")
MIGRATION_ARMS=("EARLY_ROTATION_PAIR","ROTATION_PAIR_DELIVERY_DIVERGENCE",
                "ROTATION_PAIR_ROLLOVER_ACCELERATION")
ALL_ARMS=ARMS+GUARDED_ARMS+SECTOR_ARMS+MIGRATION_ARMS

def migration_context(symbol,features,membership,universe,current_roll,prior_roll):
    """Cross-sector relative rotation proxies, not observed capital transfers."""
    own=membership.get(symbol)
    if not own or symbol not in features:return None,"MISSING_CANDIDATE"
    broad=[x for t,x in features.items() if t!=symbol]
    if len(broad)<30 or len(broad)<.7*max(1,len(universe)-1):
        return None,"INSUFFICIENT_MARKET"
    market=median(x["ret5"] for x in broad)
    old_market=median(x["previous5"] for x in broad)
    groups=defaultdict(list)
    for t in universe:
        name=membership.get(t)
        if t!=symbol and isinstance(name,str) and name.strip():groups[name].append(t)
    sectors={}
    for name,members in groups.items():
        cohort=[t for t in members if t in features]
        if len(cohort)<4 or len(cohort)<.7*len(members):continue
        peers=[features[t] for t in cohort]
        rel=median(x["ret5"] for x in peers)-market
        old=median(x["previous5"] for x in peers)-old_market
        breadth=mean(x["ret5"]>market for x in peers)
        delivery=mean(x["delivery"] for x in peers)
        shifts=[]
        for t in cohort:
            a,b=prior_roll.get(t),current_roll.get(t)
            if not a or not b or not a.get("expiry") or not a.get("bucket"):continue
            if (a["expiry"],a["bucket"])!=(b.get("expiry"),b.get("bucket")):continue
            x,y=a.get("roll_percentile"),b.get("roll_percentile")
            if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and 0<=v<=100 for v in (x,y)):continue
            shifts.append(y-x)
        roll_shift=median(shifts) if len(shifts)>=3 and len(shifts)>=.6*len(cohort) else None
        sectors[name]=dict(relative=rel,old=old,acceleration=rel-old,breadth=breadth,
            delivery=delivery,roll_shift=roll_shift,covered=len(cohort))
    receiver=sectors.get(own)
    if not receiver:return None,"INSUFFICIENT_RECEIVER"
    if len(sectors)<2:return None,"INSUFFICIENT_SECTORS"
    if not (receiver["old"]<=0 and receiver["relative"]>=.5 and
            receiver["acceleration"]>=.75 and receiver["breadth"]>=.6 and receiver["delivery"]>=.4):
        return None,"RECEIVER_NOT_EMERGING"
    donors=[(name,x) for name,x in sectors.items() if name!=own and
        x["old"]>0 and x["relative"]<=0 and x["acceleration"]<=-.75 and x["breadth"]<=.4]
    if not donors:return None,"NO_FADING_SECTOR"
    donor_name,donor=min(donors,key=lambda a:(a[1]["acceleration"],a[0]))
    delivery_divergence=receiver["delivery"]-donor["delivery"]
    a,b=receiver["roll_shift"],donor["roll_shift"]
    roll_aligned=a is not None and b is not None and a>=5 and b<=-5
    return dict(receiver=own,donor=donor_name,receiver_acceleration=receiver["acceleration"],
        donor_acceleration=donor["acceleration"],delivery_divergence=delivery_divergence,
        rollover_aligned=roll_aligned,rollover_covered=a is not None and b is not None),"OK"

def rotation_features(window,universe,day_start,day_end,boundaries):
    """Same stock cohort over both five-session windows; action-aware."""
    out={}
    for s in universe:
        if any(day_start<d<=day_end for d in boundaries.get(s,())):continue
        rows=[d.get(s) for d in window]
        if len(rows)!=26 or any(not r for r in rows):continue
        x=cash_features(rows[:-1],rows[-1])
        if x is None:continue
        old=100*(rows[-6]["close"]/rows[-11]["close"]-1)
        out[s]=dict(ret5=x["ret5"],ret20=x["ret20"],previous5=old,
            delivery=x["delivery_value_ratio"]>=1.2 and x["delivery_share_change_pp"]>=3)
    return out

def rotation_context(symbol,features,membership,universe,min_market=30,min_peers=4):
    """Exclude candidate from both benchmark and sector peer confirmation."""
    sector=membership.get(symbol)
    if not isinstance(sector,str) or not sector.strip():return None,"MISSING_MEMBERSHIP"
    if symbol not in features:return None,"MISSING_STOCK_FEATURES"
    broad=[x for s,x in features.items() if s!=symbol]
    if len(broad)<min_market or len(broad)<.7*max(1,len(universe)-1):
        return None,"INSUFFICIENT_MARKET"
    peers=[s for s in universe if s!=symbol and membership.get(s)==sector]
    cohort=[features[s] for s in peers if s in features]
    if len(cohort)<min_peers or len(cohort)<.7*len(peers):return None,"INSUFFICIENT_PEERS"
    market5=median(x["ret5"] for x in broad)
    peer5=median(x["ret5"] for x in cohort)
    rel=peer5-market5
    old=median(x["previous5"] for x in cohort)-median(x["previous5"] for x in broad)
    rel20=median(x["ret20"] for x in cohort)-median(x["ret20"] for x in broad)
    accel=rel-old
    breadth=mean(x["ret5"]>market5 for x in cohort)
    participation=mean(x["delivery"] for x in cohort)
    phase="NEUTRAL"
    if old>0 and rel<=0 and accel<=-.75 and breadth<=.4:phase="FADING"
    elif rel>=.5 and accel>=.75 and breadth>=.6 and participation>=.4:
        phase="EMERGING" if rel20<=0 else "LEADING"
    elif rel>=.5 and rel20>0 and accel>=0 and breadth>=.6 and participation>=.4:
        phase="LEADING"
    return dict(phase=phase,relative5=rel,previous_relative5=old,relative20=rel20,
        acceleration=accel,breadth=breadth,delivery_breadth=participation,
        stock_relative5=features[symbol]["ret5"]-peer5,peer_count=len(cohort)),"OK"

def pcr_context(option):
    """Matched archive snapshot only; unsigned positioning hypothesis."""
    if not option:return "MISSING"
    p,put,call=(option.get(k) for k in ("pcr_change","put_oi_change_pct","call_oi_change_pct"))
    if not all(isinstance(v,(float,int)) and not isinstance(v,bool) and isfinite(v) for v in (p,put,call)):
        return "MISSING"
    if p>=.05 and (put>=3 or call<=-3):return "SUPPORTIVE"
    if p<=-.05 and (call>=3 or put<=-3):return "OPPOSING"
    return "NEUTRAL"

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

def run(days,cash,futures,actions,events,cost=.3,memberships=None,option_days=None):
    if not len(days)==len(cash)==len(futures) or days!=sorted(set(days)):
        raise ValueError("Misaligned history")
    memberships=memberships or {}
    if option_days is not None and len(option_days)!=len(days):
        raise ValueError("Misaligned options history")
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
                quality=dict(CANDLE_ACCEPTANCE=candle_acceptance([r.get(s) for r in cash[i-25:i+1]],g),
                    PARTICIPATION_PERSISTENCE=participation_persistence([r.get(s) for r in cash[i-25:i+1]],
                        [r.get(s) for r in futures[i-5:i+1]],f))
                prepared.setdefault(i,[]).append((s,g,guard,quality))
    requested={days[j] for i in prepared for j in range(max(0,i-2),i+1)}
    # Accepted action dates also reset profile history.
    roll_events=events+[dict(symbol=s,date=d) for s,d in actions]
    rolls=profiles(days,futures,roll_events,requested) if prepared else {}
    result={}
    for label,(start,end) in zip(("development","validation","holdout"),splits):
        c=counts[label];rows={a:[] for a in ALL_ARMS};blocked={a:{} for a in ALL_ARMS}
        quality_rows={"PRE":[],"TRIGGER":[]}
        for i in range(max(25,start),end-16):
            candidates=prepared.get(i,())
            membership=memberships.get(days[i],{})
            features=(rotation_features(cash[i-25:i+1],futures[i],days[i-25],days[i],boundaries)
                      if candidates and membership else {})
            for s,g,guard,quality in candidates:
                quality=dict(quality,ROLLOVER_COST_ALIGNMENT=rollover_cost_alignment(
                    [rolls.get(days[j],{}).get(s) for j in range(i-2,i+1)]))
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
                ctx,reason=rotation_context(s,features,membership,futures[i])
                c["rotation_context_"+reason]+=1
                if ctx:
                    phase=ctx["phase"]
                    c["rotation_phase_"+phase]+=1
                    if phase=="FADING":arms.append(SECTOR_ARMS[4])
                    if phase in ("EMERGING","LEADING") and ctx["stock_relative5"]>=.5:
                        arms.append(SECTOR_ARMS[(0 if phase=="EMERGING" else 2)+(g["state"]=="TRIGGER")])
                        persistent=persistent_rollover([rolls.get(days[j],{}).get(s) for j in range(i-2,i+1)])
                        c["sector_rollover_"+persistent]+=1
                        opt=pcr_context((option_days[i] or {}).get(s) if option_days is not None else None)
                        c["sector_pcr_"+opt]+=1
                        if persistent=="PASS":
                            arms.append(SECTOR_ARMS[5])
                            if opt=="SUPPORTIVE":arms.append(SECTOR_ARMS[6])
                if ctx and ctx["stock_relative5"]>=.5 and g["state"]=="PRE":
                    migration,reason=migration_context(s,features,membership,futures[i],
                        rolls.get(days[i],{}),rolls.get(days[i-2],{}))
                    c["migration_"+reason]+=1
                    if migration:
                        arms.append(MIGRATION_ARMS[0])
                        c["migration_rollover_covered"]+=migration["rollover_covered"]
                        if migration["delivery_divergence"]>=.25:arms.append(MIGRATION_ARMS[1])
                        if migration["rollover_aligned"]:arms.append(MIGRATION_ARMS[2])
                for a in arms:
                    c[a+"_eligible"]+=1
                    if blocked[a].get(s,-1)>=i:
                        c[a+"_overlap"]+=1;continue
                    blocked[a][s]=i+16
                    prices=[d.get(s,{}).get("close") for d in cash[i+1:i+17]]
                    v=outcome(s,days[i+1:i+17],prices,actions,cost)
                    if a in ARMS[:2]:
                        quality_rows[g["state"]].append(dict(gates=quality,
                            outcome=dict(v,symbol=s,signal_date=days[i]) if v is not None else None))
                    if v is None:
                        c[a+"_missing_path"]+=1;continue
                    rows[a].append(dict(v,symbol=s,signal_date=days[i]))
        result[label]=dict(counts=dict(c),variants={a:summarize(rows[a]) for a in ARMS},
            guarded_variants={a:summarize(rows[a]) for a in GUARDED_ARMS},
            sector_variants={a:summarize(rows[a]) for a in SECTOR_ARMS},
            migration_variants={a:summarize(rows[a]) for a in MIGRATION_ARMS},
            breakout_quality_comparison={k:quality_compare(v,summarize) for k,v in quality_rows.items()})
    return dict(status="EXPLORATORY",production_certified=False,splits=result,
        sector_coverage=dict(membership_sessions=sum(bool(memberships.get(d)) for d in days),
            option_sessions=sum(bool(x) for x in option_days) if option_days is not None else 0,
            historical_fundamentals="NOT_INTEGRATED_NO_POINT_IN_TIME_ARCHIVE"),
        migration_policy="Pre-breakout only. Candidate excluded from benchmark and peer groups. Same-session emerging/fading sector pair; delivery breadth divergence and matched two-session rollover percentile shift tested separately. No inferred transfer of funds or historical earnings votes.",
        sector_policy="Leave-one-out candidate and fixed peer/market cohort, 70% coverage, dated membership only, no current-list backfill. Fading control is descriptive, not causal. PCR is optional unsigned context. No missing-source positive votes.",
        guarded_policy="Fixed signal-close turnover/delivery/common-OI gates; three same-expiry and same-bucket rollover observations; conditional next-close hold is an optimistic observation/fill proxy. All arms independently non-overlapping, no future outcome gate.",
        limitations="Close-only setup and next-close fill proxy; no intraday execution or proof of institutional accumulation. Independent arms, fixed thresholds, previously inspected archive. Historical options only when archived and matched; no historical disclosed deals or fundamentals assumed.")
