"""Exploratory statistical entry quality and chronological selection.

Close-price proxy only. No calibrated probabilities, actual fills, or portfolio
returns. The previously inspected archive is not an independent final test.
"""
from collections import Counter, defaultdict
from statistics import mean, median
import math

COSTS = (.15, .30, .60, 1.0)


def quantile(values, q):
    values = sorted(values)
    if not values:
        return None
    pos = (len(values)-1)*q
    lo = int(pos)
    hi = min(lo+1,len(values)-1)
    return values[lo]+(values[hi]-values[lo])*(pos-lo)


def path_quality(returns):
    """15 subsequent gross close returns, relative to entry close."""
    if len(returns)!=15 or any(not math.isfinite(x) for x in returns):
        raise ValueError("Expected 15 finite close returns")
    first_good = next((i for i,r in enumerate(returns,1) if r>=2),None)
    first_bad = next((i for i,r in enumerate(returns,1) if r<=-2),None)
    return dict(mae3=min(0,*returns[:3]),mfe3=max(0,*returns[:3]),
        good_first=first_good is not None and (first_bad is None or first_good<first_bad),
        early_good_first=first_good is not None and first_good<=3 and
            (first_bad is None or first_good<first_bad),
        first_good_day=first_good,first_bad_day=first_bad)


def daily_means(rows, field):
    groups=defaultdict(list)
    for r in rows:
        groups[r["signal_date"]].append(r[field])
    return [mean(groups[d]) for d in sorted(groups)]


def stats(rows, base_cost=.3):
    if not rows:
        return {"n":0}
    n=len(rows)
    exits=[r["exit_net"] for r in rows]
    winners=[x for x in exits if x>0]
    losers=[x for x in exits if x<0]
    day_returns=daily_means(rows,"exit_net")
    gross=[x+base_cost for x in exits]
    stress={}
    for cost in sorted(set(COSTS+(base_cost,))):
        net=[x-cost for x in gross]
        stress[str(cost)]=dict(mean_net=mean(net),win_pct=100*mean(x>0 for x in net))
    return dict(n=n,signal_dates=len(day_returns),symbols=len({r["symbol"] for r in rows}),
        mean_exit_net=mean(exits),date_weighted_exit_net=mean(day_returns),
        median_exit_net=median(exits),p10_exit_net=quantile(exits,.1),
        average_win=mean(winners) if winners else None,
        average_loss=mean(losers) if losers else None,
        profit_factor=sum(winners)/-sum(losers) if losers else None,
        mean_day1=mean(r["r1"] for r in rows),mean_day3=mean(r["r3"] for r in rows),
        win_day3_pct=100*mean(r["r3"]>0 for r in rows),
        early_good_first_pct=100*mean(r["early_good_first"] for r in rows),
        good_first_pct=100*mean(r["good_first"] for r in rows),
        adverse3_pct=100*mean(r["mae3"]<=-2 for r in rows),
        adverse15_pct=100*mean(r["mae"]<=-2 for r in rows),
        mae3_p10=quantile([r["mae3"] for r in rows],.1),
        exit_reason_counts=dict(Counter(r["exit_reason"] for r in rows)),
        large_jump_count=sum(r["large_jump"] for r in rows),
        losing_exit_reasons=dict(Counter(r["exit_reason"] for r in rows if r["exit_net"]<0)),
        cost_stress=stress)


def gate(s):
    """Predeclared research gates, not estimated optimal parameters."""
    if s["n"]<40:
        return ["INSUFFICIENT_TRADES"]
    reasons=[]
    if s["signal_dates"]<20:
        reasons.append("INSUFFICIENT_SIGNAL_DATES")
    if s["large_jump_count"]:
        reasons.append("UNRECONCILED_PRICE_DISCONTINUITY")
    if s["date_weighted_exit_net"]<=0 or s["cost_stress"]["0.6"]["mean_net"]<=0:
        reasons.append("NONPOSITIVE_NET_EXPECTANCY")
    if s["mean_day3"]<=0:
        reasons.append("WEAK_EARLY_MOMENTUM")
    if s["adverse3_pct"]>30 or s["adverse15_pct"]>50:
        reasons.append("EXCESSIVE_ADVERSE_MOVEMENT")
    return reasons


def walk_forward(days, by_variant, base_cost=.3, training=180, step=40):
    """Select at each fold start using only labels fully matured BEFORE it.

    Test observations require complete outcomes inside each fold. Previously
    inspected historical rules remain exploratory even when chronology is valid.
    """
    if training<20 or step<17:
        raise ValueError("Insufficient fold lengths")
    folds=[]
    selected_rows=[]
    for i in range(training,len(days),step):
        end=min(i+step,len(days))
        if end-i<17:
            break
        cutoff=days[i]
        start=days[i-training]
        last=days[end-1]
        train={}
        eligible=[]
        for v,rows in sorted(by_variant.items()):
            history=[r for r in rows if start<=r["signal_date"]<cutoff and r["last_date"]<cutoff]
            st=stats(history,base_cost)
            reasons=gate(st)
            train[v]=dict(stats=st,rejections=reasons)
            if not reasons:
                eligible.append((st["date_weighted_exit_net"],v))
        chosen=max(eligible)[1] if eligible else None
        test=[r for r in by_variant[chosen] if cutoff<=r["signal_date"] and r["last_date"]<=last] if chosen else []
        selected_rows.extend(test)
        folds.append(dict(train_from=start,selection_date=cutoff,test_through=last,
            selected=chosen,eligible_count=len(eligible),
            train_rejections={v:x["rejections"] for v,x in train.items()},
            selected_train_stats=train[chosen]["stats"] if chosen else None,
            test=stats(test,base_cost)))
    return dict(folds=folds,fold_count=len(folds),selected_folds=sum(f["selected"] is not None for f in folds),
        selected_outcomes=stats(selected_rows,base_cost),
        limitations=["Input observations use fixed nonoverlap and original split purges; fold boundaries purge incomplete paths.",
                      "Same-date average is a concentration diagnostic, not a confidence interval or portfolio return.",
                      "No selection is a valid research outcome. No actual fills or fresh untouched data."])


def research_report(days, by_variant, base_cost=.3):
    return dict(research_only=True,production_certified=False,
        gate_parameters=dict(min_trades=40,min_signal_dates=20,max_adverse3_pct=30,
            max_adverse15_pct=50,stress_cost_pct=.6),
        variants={v:dict(stats=stats(rows,base_cost),rejections=gate(stats(rows,base_cost)))
                  for v,rows in by_variant.items()},
        walk_forward=walk_forward(days,by_variant,base_cost))
