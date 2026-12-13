"""Separate paired raw-feature / adjusted-feature positional research rerun.

Both arms use identical fixed rules and partially reconciled forward prices.
No parameter fitting, no order placement, no historical options or earnings
fabrication. Cash close entry is a proxy, not an executable limit fill.
"""
from collections import Counter,defaultdict
from statistics import mean
try:
    from .positional_corporate_actions import cash_participation_window,adjusted_path
    from .positional_accumulation import cash_features,futures_features
    from .positional_structure import structure,entry_geometry_at_price
except ImportError:
    from positional_corporate_actions import cash_participation_window,adjusted_path
    from positional_accumulation import cash_features,futures_features
    from positional_structure import structure,entry_geometry_at_price

ARMS=("RAW_FEATURES","ADJUSTED_FEATURES")
def eligibility(rows,positioning,cost):
    if len(rows)!=61 or not positioning:return None
    x=cash_features(rows[-26:-1],rows[-1])
    if not x or not (0<=x["ret5"]<=5 and x["ret20"]<=15 and
        x["delivery_value_ratio"]>=1.2 and x["delivery_share_change_pp"]>=3
        and not x["failed_breakout"]):
        return None
    if positioning["oi_change5_pct"]<2 or positioning["oi_positive_days"]<3:return None
    g=structure(rows[:-1],rows[-1],cost)
    if not g or g["risk_pct"]<.5 or entry_geometry_at_price(g,g["reference"],cost)!="VALID":
        return None
    return g

def outcome(symbol,days,closes,actions,cost):
    adjusted,applied=adjusted_path(symbol,days,closes,actions)
    if not adjusted or len(adjusted)!=16:return None
    p=adjusted[0]
    r=[100*(x/p-1) for x in adjusted[1:]]
    unresolved=any(abs(b/a-1)>=.25 for a,b in zip(adjusted,adjusted[1:]))
    return dict(net3=r[2]-cost,net10=r[9]-cost,net15=r[-1]-cost,
        raw_net15=100*(closes[-1]/closes[0]-1)-cost,
        mae3=min(0,*r[:3]),mae15=min(0,*r),mfe3=max(0,*r[:3]),
        early_adverse=min(r[:3])<=-2,unresolved_jump=unresolved,actions_applied=len(applied))

def summarize(rows,counts):
    n=len(rows)
    return dict(counts=dict(counts),completed=n,signal_dates=len({r["signal_date"] for r in rows}),
        **{k:mean(r[k] for r in rows) if n else None for k in
           ("net3","net10","net15","raw_net15","mae3","mae15","mfe3")},
        early_adverse_pct=100*mean(r["early_adverse"] for r in rows) if n else None,
        unresolved_outcomes=sum(r["unresolved_jump"] for r in rows))

def compare(days,cash,futures,accepted,unresolved_events,cost=.3):
    n=len(days)
    boundaries=(0,int(n*.6),int(n*.8),n)
    actions_by_symbol=defaultdict(list)
    for symbol,ex in accepted:actions_by_symbol[symbol].append(ex)
    boundaries_by_symbol=defaultdict(list)
    for symbol,ex in accepted:boundaries_by_symbol[symbol].append(ex)
    for e in unresolved_events:boundaries_by_symbol[e["symbol"]].append(e["date"])
    splits={}
    for label,start,end in zip(("development","validation","holdout"),boundaries,boundaries[1:]):
        counts={a:Counter() for a in ARMS}
        rows={a:[] for a in ARMS}
        blocked={a:{} for a in ARMS}
        difference=Counter()
        guarded_rows={a:[] for a in ARMS}
        guarded_counts={a:Counter() for a in ARMS}
        guarded_blocked={a:{} for a in ARMS}
        for i in range(max(60,start),end-16):
            day=days[i]
            for symbol,current in futures[i].items():
                # Known-by-signal boundary only, no future event veto.
                if any(days[i-5]<ex<=day for ex in boundaries_by_symbol[symbol]):continue
                f=futures_features([d.get(symbol) for d in futures[i-5:i]],current)
                if not f or f["oi_change5_pct"]<2 or f["oi_positive_days"]<3:continue
                raw=[d.get(symbol) for d in cash[i-60:i+1]]
                if any(r is None for r in raw):continue
                g=eligibility(raw,f,cost)
                normalized=g
                if any(days[i-60]<ex<=day for ex in actions_by_symbol[symbol]):
                    adjusted,_=cash_participation_window(symbol,days[i-60:i+1],raw,accepted)
                    normalized=eligibility(adjusted,f,cost)
                difference["both_eligible"]+=bool(g and normalized)
                difference["adjusted_only"]+=bool(normalized and not g)
                difference["raw_only"]+=bool(g and not normalized)
                for arm,geom in zip(ARMS,(g,normalized)):
                    if not geom:continue
                    c=counts[arm]
                    c["eligible"]+=1
                    # Independent next-close conditional-entry proxy. Decide
                    # using only the next observed close, before reading outcomes.
                    gc=guarded_counts[arm]
                    gc["eligible"]+=1
                    if guarded_blocked[arm].get(symbol,-1)>=i:
                        gc["overlap_skipped"]+=1
                    else:
                        entry=cash[i+1].get(symbol,{}).get("close")
                        status=("ACTION_BOUNDARY" if (symbol,days[i+1]) in accepted else
                                entry_geometry_at_price(geom,entry,cost))
                        gc["entry_"+status]+=1
                        if status=="VALID":
                            guarded_blocked[arm][symbol]=i+16
                            path=[d.get(symbol,{}).get("close") for d in cash[i+1:i+17]]
                            value=outcome(symbol,days[i+1:i+17],path,accepted,cost)
                            if value is None:gc["missing_forward_path"]+=1
                            else:guarded_rows[arm].append(dict(value,symbol=symbol,signal_date=day))
                    if blocked[arm].get(symbol,-1)>=i:
                        c["overlap_skipped"]+=1
                        continue
                    blocked[arm][symbol]=i+16
                    prices=[d.get(symbol,{}).get("close") for d in cash[i+1:i+17]]
                    result=outcome(symbol,days[i+1:i+17],prices,accepted,cost)
                    if result is None:
                        c["missing_forward_path"]+=1
                        continue
                    # Entry geometry is reported, not used to retrospectively
                    # discard an outcome. An ex-date entry has changed units.
                    if (symbol,days[i+1]) in accepted:
                        c["entry_geometry_action_boundary"]+=1
                    else:
                        c["next_close_"+entry_geometry_at_price(geom,prices[0],cost)]+=1
                    rows[arm].append(dict(result,symbol=symbol,signal_date=day))
        splits[label]=dict(signal_difference=dict(difference),
            arms={a:summarize(rows[a],counts[a]) for a in ARMS},
            conditional_entry_arms={a:summarize(guarded_rows[a],guarded_counts[a]) for a in ARMS})
    return dict(status="EXPLORATORY_PARTIAL_ADJUSTMENT",production_certified=False,
        entry="next-session close proxy",cost_pct=cost,splits=splits,
        conditional_entry_policy="Independent next-close validity decision, no future outcome filter; assumes close observation and fill coincide. Not executable intraday or a validated limit order model.",
        limitations="Fixed exploratory geometry plus cash participation and OI rules, not all 28 variants. Both arms use the same partial forward adjustment. Unresolved price jumps remain included. Missing OHLC, historical options, fundamentals and complete corporate actions prevent certification.")
