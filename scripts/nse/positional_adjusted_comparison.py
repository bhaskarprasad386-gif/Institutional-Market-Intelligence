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
def eligibility(rows,positioning,cost,diagnostics=None):
    def reject(reason):
        if diagnostics is not None:diagnostics[reason]+=1
        return None
    if len(rows)!=61 or not positioning:return reject("MISSING_HISTORY_OR_POSITIONING")
    x=cash_features(rows[-26:-1],rows[-1])
    if not x:return reject("CASH_FEATURES_UNAVAILABLE")
    if not 0<=x["ret5"]<=5 or x["ret20"]>15:return reject("PRICE_RETURN_OUTSIDE_BAND")
    if x["delivery_value_ratio"]<1.2 or x["delivery_share_change_pp"]<3:
        return reject("DELIVERY_UNCONFIRMED")
    if x["failed_breakout"]:return reject("FAILED_BREAKOUT")
    if positioning["oi_change5_pct"]<2 or positioning["oi_positive_days"]<3:
        return reject("OI_PARTICIPATION_UNCONFIRMED")
    g=structure(rows[:-1],rows[-1],cost)
    if not g:return reject("PRICE_GEOMETRY_UNAVAILABLE")
    if g["risk_pct"]<.5:return reject("RISK_TOO_NARROW")
    status=entry_geometry_at_price(g,g["reference"],cost)
    if status!="VALID":return reject("GEOMETRY_"+status)
    if diagnostics is not None:diagnostics["ELIGIBLE"]+=1
    return g

def outcome(symbol,days,closes,actions,cost):
    adjusted,applied=adjusted_path(symbol,days,closes,actions)
    if not adjusted or len(adjusted)!=16:return None
    p=adjusted[0]
    r=[100*(x/p-1) for x in adjusted[1:]]
    unresolved=any(abs(b/a-1)>=.25 for a,b in zip(adjusted,adjusted[1:]))
    good=next((i for i,v in enumerate(r,1) if v>=2),None)
    bad=next((i for i,v in enumerate(r,1) if v<=-2),None)
    event="FAVORABLE_FIRST" if good is not None and (bad is None or good<bad) else "ADVERSE_FIRST" if bad is not None else "NEITHER"
    return dict(net1=r[0]-cost,net3=r[2]-cost,net10=r[9]-cost,net15=r[-1]-cost,
        first_favorable_session=good,first_adverse_session=bad,first_event=event,
        favorable_first_within3=event=="FAVORABLE_FIRST" and good<=3,
        no_positive_close_first3=max(r[:3])<=0,
        raw_net15=100*(closes[-1]/closes[0]-1)-cost,
        mae3=min(0,*r[:3]),mae15=min(0,*r),mfe3=max(0,*r[:3]),
        early_adverse=min(r[:3])<=-2,unresolved_jump=unresolved,actions_applied=len(applied))

def summarize(rows,counts):
    n=len(rows)
    return dict(counts=dict(counts),completed=n,signal_dates=len({r["signal_date"] for r in rows}),
        **{k:mean(r[k] for r in rows) if n else None for k in
           ("net1","net3","net10","net15","raw_net15","mae3","mae15","mfe3")},
        early_adverse_pct=100*mean(r["early_adverse"] for r in rows) if n else None,
        unresolved_outcomes=sum(r["unresolved_jump"] for r in rows),
        path_diagnostics=dict(first_event_counts=dict(Counter(r["first_event"] for r in rows)),
            favorable_first_within3_count=sum(r["favorable_first_within3"] for r in rows),
            no_positive_close_first3_count=sum(r["no_positive_close_first3"] for r in rows),
            positive_day3_negative_day15_count=sum(r["net3"]>0 and r["net15"]<0 for r in rows),
            negative_day3_positive_day15_count=sum(r["net3"]<0 and r["net15"]>0 for r in rows)),
        observations=[{k:r[k] for k in ("symbol","signal_date","net1","net3","net10","net15","mae3","mae15","mfe3","first_event","first_favorable_session","first_adverse_session","unresolved_jump")} for r in rows])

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
        prefilter=Counter()
        gate_reasons={a:Counter() for a in ARMS}
        guarded_rows={a:[] for a in ARMS}
        guarded_counts={a:Counter() for a in ARMS}
        guarded_blocked={a:{} for a in ARMS}
        for i in range(max(60,start),end-16):
            day=days[i]
            for symbol,current in futures[i].items():
                # Known-by-signal boundary only, no future event veto.
                prefilter["examined"]+=1
                if any(days[i-5]<ex<=day for ex in boundaries_by_symbol[symbol]):
                    prefilter["corporate_action_or_anomaly_boundary"]+=1
                    continue
                f=futures_features([d.get(symbol) for d in futures[i-5:i]],current)
                if not f:
                    prefilter["oi_history_unavailable"]+=1
                    continue
                if f["oi_change5_pct"]<2 or f["oi_positive_days"]<3:
                    prefilter["oi_participation_unconfirmed"]+=1
                    continue
                raw=[d.get(symbol) for d in cash[i-60:i+1]]
                if any(r is None for r in raw):
                    prefilter["cash_history_missing"]+=1
                    continue
                prefilter["reached_eligibility"]+=1
                raw_reasons=Counter()
                g=eligibility(raw,f,cost,raw_reasons)
                gate_reasons["RAW_FEATURES"].update(raw_reasons)
                normalized=g
                adjusted_reasons=raw_reasons
                if any(days[i-60]<ex<=day for ex in actions_by_symbol[symbol]):
                    adjusted,_=cash_participation_window(symbol,days[i-60:i+1],raw,accepted)
                    adjusted_reasons=Counter()
                    normalized=eligibility(adjusted,f,cost,adjusted_reasons)
                gate_reasons["ADJUSTED_FEATURES"].update(adjusted_reasons)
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
        splits[label]=dict(signal_difference=dict(difference),prefilter_counts=dict(prefilter),
            eligibility_first_rejections={a:dict(gate_reasons[a]) for a in ARMS},
            arms={a:summarize(rows[a],counts[a]) for a in ARMS},
            conditional_entry_arms={a:summarize(guarded_rows[a],guarded_counts[a]) for a in ARMS})
    return dict(status="EXPLORATORY_PARTIAL_ADJUSTMENT",production_certified=False,
        entry="next-session close proxy",cost_pct=cost,splits=splits,
        conditional_entry_policy="Independent next-close validity decision, no future outcome filter; assumes close observation and fill coincide. Not executable intraday or a validated limit order model.",
        failure_audit_limitations="Sequential first-rejection counts depend on gate order; not causal effects. Close-only first crossing does not reveal intraday stops or fills. Observations are descriptive, not new tuning evidence.",
        limitations="Fixed exploratory geometry plus cash participation and OI rules, not all 28 variants. Both arms use the same partial forward adjustment. Unresolved price jumps remain included. Missing OHLC, historical options, fundamentals and complete corporate actions prevent certification.")
