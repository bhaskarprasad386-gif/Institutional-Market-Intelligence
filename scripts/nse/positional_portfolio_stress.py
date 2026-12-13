"""Fixed portfolio cost stress, never select a model from inspected holdout."""
from math import isfinite
try:
    from .positional_portfolio import simulate
except ImportError:
    from positional_portfolio import simulate

def stress(days,cash,signals,baseline,base_cost=.3,**kwargs):
    if not isinstance(base_cost,(int,float)) or isinstance(base_cost,bool) or not isfinite(base_cost) or not 0<=base_cost<100:
        raise ValueError("Invalid baseline cost")
    costs=sorted({base_cost,max(base_cost,.6),max(base_cost,1.0)})
    result={}
    for cost in costs:
        row=baseline if cost==base_cost else simulate(days,cash,signals,cost_pct=cost,**kwargs)
        result[str(cost)]={k:row.get(k) for k in ("status","completed_trades","net_return_pct",
            "maximum_drawdown_pct","mean_exposure_pct","counts","censor")}
    rows=list(result.values())
    comparable=all(r["status"]=="RESEARCH_EVALUATED" for r in rows)
    return dict(scenarios=result,all_evaluated=comparable,
        positive_all_costs=all(r["net_return_pct"]>0 for r in rows) if comparable else None,
        worst_net_return_pct=min(r["net_return_pct"] for r in rows) if comparable else None,
        maximum_drawdown_across_costs_pct=max(r["maximum_drawdown_pct"] for r in rows) if comparable else None,
        production_certified=False,
        limitations="Fixed round-trip cost scenarios; each reruns cash accounting on the same causal candidate list. Not measured brokerage or market impact. No optimization or holdout selection.")
