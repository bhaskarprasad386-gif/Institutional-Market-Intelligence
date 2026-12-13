"""Causal long-only, cash-funded EOD portfolio simulation.
Next-close fills are proxies, not actual execution; missing active marks censor
the entire performance path. No selection using complete forward outcomes.
"""
from collections import Counter,defaultdict
from math import isfinite
from statistics import mean

def valid(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x) and x>0

def simulate(days,cash,signals,memberships=None,actions=None,discontinuities=(),
             initial=1000000.0,max_slots=5,sector_slots=2,holding=15,cost_pct=.3,
             stop_pct=2,target_pct=4):
    if len(days)!=len(cash) or not days or days!=sorted(set(days)):raise ValueError("Invalid session alignment")
    if not valid(initial) or type(max_slots)!=int or max_slots<1 or type(sector_slots)!=int or not 1<=sector_slots<=max_slots or holding not in (10,15):
        raise ValueError("Invalid portfolio parameters")
    if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) for v in (cost_pct,stop_pct,target_pct)) or not 0<=cost_pct<100 or not 0<stop_pct<100 or target_pct<=0:
        raise ValueError("Invalid costs or barriers")
    memberships=memberships or {};actions=actions or {};bad=set(discontinuities)
    dayset=set(days);queue=defaultdict(set)
    for signal in signals:
        if signal["signal_date"] not in dayset or not isinstance(signal["symbol"],str) or not signal["symbol"]:
            raise ValueError("Invalid signal identity")
        queue[signal["signal_date"]].add(signal["symbol"])
    free=float(initial);active={};trades=[];counts=Counter();curve=[];peak=initial;drawdown=0.0
    exposure=[];max_positions=0;max_sector_exposure=0.0;turnover=0.0;fee_rate=cost_pct/200
    missing=None
    for i,day in enumerate(days):
        marks={}
        # Missing marks or unresolved actions censor the path; never silently
        # drop an open position, substitute a stale close, or restart capital.
        for symbol,p in active.items():
            mark=cash[i].get(symbol,{}).get("close")
            if not valid(mark):
                missing=dict(date=day,symbol=symbol,reason="MISSING_ACTIVE_MARK");break
            a=actions.get((symbol,day))
            if a:
                factor=a.get("factor")
                if not valid(factor) or factor<=1:
                    missing=dict(date=day,symbol=symbol,reason="INVALID_ACTION_FACTOR");break
                p["shares"]*=factor;p["entry"]/=factor
            elif (symbol,day) in bad:
                missing=dict(date=day,symbol=symbol,reason="UNRESOLVED_CORPORATE_ACTION");break
            marks[symbol]=mark
        if missing:break
        # Pending exits are decisions from the previous session close.
        # Time exits are scheduled in advance on the fixed holding horizon.
        for symbol,p in list(active.items()):
            if not p["pending"] and i-p["entry_index"]<holding:continue
            gross=p["shares"]*marks[symbol];fee=gross*fee_rate
            free+=gross-fee;turnover+=gross
            trades.append(dict(net_pct=100*((gross-fee)/p["cash_cost"]-1),
                pnl=gross-fee-p["cash_cost"],reason=p["pending"] or "TIME_CLOSE",holding=i-p["entry_index"]))
            del active[symbol]
        # The prior signal day's membership is frozen for position allocation.
        # Unknown sectors share a conservative slot bucket; no present-day fill.
        candidates=sorted(queue.get(days[i-1],())) if i else []
        for symbol in candidates:
            counts["candidate_attempts"]+=1
            if symbol in active:counts["already_held"]+=1;continue
            if len(active)>=max_slots:counts["slot_veto"]+=1;continue
            sector=memberships.get(days[i-1],{}).get(symbol) or "UNKNOWN"
            if sum(p["sector"]==sector for p in active.values())>=sector_slots:
                counts["sector_slot_veto"]+=1;continue
            mark=cash[i].get(symbol,{}).get("close")
            if not valid(mark):
                missing=dict(date=day,symbol=symbol,reason="MISSING_SELECTED_ENTRY");break
            if (symbol,day) in bad and (symbol,day) not in actions:
                missing=dict(date=day,symbol=symbol,reason="UNRESOLVED_ENTRY_ACTION");break
            equity=free+sum(p["shares"]*marks[s] for s,p in active.items())
            budget=min(free,equity/max_slots)
            if budget<=1e-8:counts["cash_veto"]+=1;continue
            gross=budget/(1+fee_rate)
            active[symbol]=dict(shares=gross/mark,entry=mark,entry_index=i,sector=sector,
                pending=None,cash_cost=budget)
            marks[symbol]=mark;free-=budget;turnover+=gross;counts["entries"]+=1
            if sector=="UNKNOWN":counts["unknown_sector_entries"]+=1
        if missing:break
        invested=sum(p["shares"]*marks[s] for s,p in active.items())
        equity=free+invested
        if not valid(equity):raise ValueError("Invalid equity")
        peak=max(peak,equity);drawdown=max(drawdown,100*(1-equity/peak))
        curve.append(equity);exposure.append(100*invested/equity)
        max_positions=max(max_positions,len(active))
        sector_values=defaultdict(float)
        for s,p in active.items():sector_values[p["sector"]]+=p["shares"]*marks[s]
        max_sector_exposure=max(max_sector_exposure,max((100*v/equity for v in sector_values.values()),default=0))
        for s,p in active.items():
            ret=100*(marks[s]/p["entry"]-1)
            if ret<=-stop_pct:p["pending"]="STOP_DECISION_NEXT_CLOSE"
            elif ret>=target_pct:p["pending"]="TARGET_DECISION_NEXT_CLOSE"
    # No pretend liquidation of unresolved or still-open trades.
    status="CENSORED" if missing else "OPEN_AT_END" if active else "NO_TRADES" if not trades else "RESEARCH_EVALUATED"
    complete=status=="RESEARCH_EVALUATED"
    return dict(status=status,production_certified=False,initial_capital=initial,max_slots=max_slots,
        sector_slots=sector_slots,holding_sessions=holding,cost_pct_roundtrip_assumption=cost_pct,
        counts=dict(counts),completed_trades=len(trades),open_positions=len(active),
        evaluated_sessions=len(curve),censor=missing,
        final_equity=curve[-1] if complete else None,
        net_return_pct=100*(curve[-1]/initial-1) if complete else None,
        maximum_drawdown_pct=drawdown if complete else None,
        mean_exposure_pct=mean(exposure) if complete else None,max_positions=max_positions,
        maximum_sector_bucket_exposure_pct=max_sector_exposure if complete else None,
        gross_turnover_to_initial_capital=turnover/initial if complete else None,
        completed_trade_win_pct=100*mean(t["pnl"]>0 for t in trades) if complete else None,
        exit_reasons=dict(Counter(t["reason"] for t in trades)),
        limitations="Next-close proxy; fractional shares, no liquidity/slippage beyond assumed fees, same-close exits fund entries. Unknown sector bucket is not measured sector diversification. Daily closing drawdown misses intraday losses. Partial split/bonus ledger only; no dividends. No fresh independent validation.")
