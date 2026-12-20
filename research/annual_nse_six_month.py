"""Six-calendar-month target research with next-open fills and censoring.

Only consumes independently reviewed, adjusted and aligned daily bars.
Returns descriptive outcomes; does not optimize parameters on the test set.
"""
from calendar import monthrange
from datetime import date
from math import isfinite
from rsi_signal_research import Daily,rsi_wilder,relative_strength
from execution_audit import Bar,simulate_long

def six_month_deadline(iso):
    d=date.fromisoformat(iso)
    month=d.month+6
    year=d.year+(month-1)//12
    month=(month-1)%12+1
    return date(year,month,min(d.day,monthrange(year,month)[1])).isoformat()

def run_six_month_targets(rows,*,rsi_threshold=35,rs_windows=(20,60),
                          targets=(10,20,30),stop_pct=8,cost_pct=0.5):
    if rsi_threshold not in (30,35) or not rs_windows or any(w<=0 for w in rs_windows):
        raise ValueError("Unsupported RSI/RS configuration")
    if not targets or any(t<=0 for t in targets) or stop_pct<=0 or cost_pct<0:
        raise ValueError("Invalid target/stop/cost")
    dates=[r.date for r in rows]
    if dates!=sorted(set(dates)):raise ValueError("Dates must be unique and sorted")
    for r in rows:
        date.fromisoformat(r.date)
        vals=(r.open,r.high,r.low,r.close,r.benchmark_close)
        if not all(isfinite(v) and v>0 for v in vals) or not(
            r.low<=r.open<=r.high and r.low<=r.close<=r.high):
            raise ValueError("Invalid adjusted OHLC")
    rsis=rsi_wilder([r.close for r in rows])
    outcomes={str(t):[] for t in targets}
    next_allowed={str(t):0 for t in targets}
    for i in range(max(14,*rs_windows),len(rows)-1):
        if rsis[i] is None or rsis[i]>rsi_threshold:continue
        rs=[relative_strength(rows,i,w) for w in rs_windows]
        if any(v is None or v<=0 for v in rs):continue
        entry_index=i+1
        entry_date=rows[entry_index].date
        deadline=six_month_deadline(entry_date)
        end=entry_index
        while end<len(rows) and rows[end].date<=deadline:end+=1
        window=rows[entry_index:end]
        if not window:continue
        complete=end<len(rows) or rows[-1].date>=deadline
        bars=[Bar(r.open,r.high,r.low,r.close) for r in window]
        for target in targets:
            key=str(target)
            if entry_index<next_allowed[key]:continue
            result=simulate_long(bars,stop_pct=stop_pct,target_pct=target,
                                 round_trip_cost_pct=cost_pct,
                                 max_bars=len(bars) if complete else None)
            status=result.status
            if status=="OPEN_CENSORED":
                next_allowed[key]=len(rows)
            elif result.exit_bar is not None:
                next_allowed[key]=entry_index+result.exit_bar+1
            outcomes[key].append({"signal_date":rows[i].date,"entry_date":entry_date,
                                  "deadline":deadline,"status":status,
                                  "exit_date":rows[entry_index+result.exit_bar].date
                                  if result.exit_bar is not None else None,
                                  "net_pct":result.net_pct,
                                  "entry":result.entry,"exit_price":result.exit_price})
    summary={}
    for key,trades in outcomes.items():
        closed=[x for x in trades if x["net_pct"] is not None]
        wins=[x for x in closed if x["net_pct"]>=float(key)]
        # Target-hit count uses gross exit status; net return can be below gross target.
        target_hits=[x for x in closed if x["status"] in ("TARGET","TARGET_GAP")]
        summary[key]={"signals":len(trades),"closed":len(closed),
                      "censored":len(trades)-len(closed),
                      "target_hits":len(target_hits),
                      "target_hit_rate_closed_pct":round(100*len(target_hits)/len(closed),2)
                      if closed else None,
                      "average_net_pct":round(sum(x["net_pct"] for x in closed)/len(closed),3)
                      if closed else None,
                      "sample_warning":len(closed)<30}
    return {"rsi_threshold":rsi_threshold,"rs_windows":list(rs_windows),
            "holding":"six_calendar_months","targets":summary,"trades":outcomes,
            "limitations":["Target hit rates are conditional on closed trades",
                           "Open/censored trades are excluded from closed-trade rates",
                           "Historical constituent selection and adjustment audit required"]}
