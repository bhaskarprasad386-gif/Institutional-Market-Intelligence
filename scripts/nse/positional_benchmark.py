"""Benchmark returns for each independently evaluated research target."""
from positional_rsi import positive

def annotate_horizon(horizon, entry_date, benchmark_opens, benchmark_closes, sessions):
    if not horizon:
        return None
    out={**horizon,"targets":{}}
    for name,t in horizon["targets"].items():
        result=dict(t)
        end=t.get("date") if t["status"]=="HIT" else horizon.get("lastObservation")
        result["benchmarkReturnPct"]=None
        result["excessReturnPct"]=None
        result["comparisonDate"]=end
        result["benchmarkStatus"]="UNAVAILABLE"
        if end and entry_date and end>=entry_date:
            try:
                days=[d for d in sessions if entry_date<=d<=end]
                if not days or days[0]!=entry_date or days[-1]!=end or any(d not in benchmark_closes for d in days):
                    raise ValueError("benchmark coverage gap")
                opening=positive(benchmark_opens[entry_date])
                closing=positive(benchmark_closes[end])
                ret=(closing/opening-1)*100
                stock=t.get("returnPct") if t["status"]=="HIT" else horizon.get("lastReturnPct")
                result["benchmarkReturnPct"]=ret
                if stock is not None:
                    result["excessReturnPct"]=stock-ret
                result["benchmarkStatus"]="AVAILABLE"
            except (ValueError,KeyError,TypeError):
                pass
        out["targets"][name]=result
    return out
