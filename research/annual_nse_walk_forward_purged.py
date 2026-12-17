"""Purged walk-forward validation for six-month positional stock research.

Training trades must have fully exited before test starts; signals from the
test window cannot influence model selection. No synthetic trade generation.
"""
from collections import defaultdict
from datetime import date

def walk_forward(trades,*,train_years=2,test_years=1,min_train_closed=30,
                 min_test_closed=10):
    if train_years<1 or test_years<1 or min_train_closed<1 or min_test_closed<1:
        raise ValueError("Invalid walk-forward configuration")
    cleaned=[]
    for t in trades:
        required=("strategy","symbol","signal_date","entry_date","exit_date","net_pct")
        if any(k not in t for k in required):raise ValueError("Missing trade fields")
        if t["exit_date"] is None or t["net_pct"] is None:continue
        signal=date.fromisoformat(t["signal_date"])
        entry=date.fromisoformat(t["entry_date"])
        exit_=date.fromisoformat(t["exit_date"])
        if not(signal<entry<=exit_):raise ValueError("Invalid trade chronology")
        cleaned.append({**t,"_signal":signal,"_entry":entry,"_exit":exit_})
    if not cleaned:return {"folds":[],"eligible_folds":0,"selected_strategy":None,
                           "warning":"No closed audited trades"}
    years=sorted({x["_signal"].year for x in cleaned})
    start=min(years);end=max(years)
    folds=[]
    for test_start in range(start+train_years,end-test_years+2,test_years):
        train_start=date(test_start-train_years,1,1)
        boundary=date(test_start,1,1)
        test_end=date(test_start+test_years,1,1)
        training=defaultdict(list)
        for t in cleaned:
            if train_start<=t["_signal"]<boundary and t["_exit"]<boundary:
                training[t["strategy"]].append(t)
        candidates=[]
        for name,ts in training.items():
            if len(ts)<min_train_closed:continue
            avg=sum(t["net_pct"] for t in ts)/len(ts)
            candidates.append((avg,len(ts),name))
        candidates.sort(key=lambda x:(-x[0],-x[1],x[2]))
        selected=candidates[0][2] if candidates else None
        held=[t for t in cleaned if selected is not None and t["strategy"]==selected
              and boundary<=t["_signal"]<test_end and t["_entry"]<test_end]
        # Only outcomes completed by end of evaluation fold are measurable.
        closed=[t for t in held if t["_exit"]<test_end]
        test_avg=sum(t["net_pct"] for t in closed)/len(closed) if closed else None
        folds.append({"train_start":train_start.isoformat(),
                      "test_start":boundary.isoformat(),"test_end_exclusive":test_end.isoformat(),
                      "selected_strategy":selected,
                      "train_closed":candidates[0][1] if candidates else 0,
                      "test_closed":len(closed),
                      "test_incomplete_at_boundary":len(held)-len(closed),
                      "test_mean_net_pct":round(test_avg,3) if test_avg is not None else None,
                      "eligible":selected is not None and len(closed)>=min_test_closed})
    eligible=[f for f in folds if f["eligible"]]
    return {"folds":folds,"eligible_folds":len(eligible),
            "selected_strategy":None,
            "limitations":["Training trades purged if exit overlaps test start",
                           "Test outcomes after fold boundary excluded",
                           "Survivorship bias, corporate actions and portfolio overlap still require review",
                           "No global winner inferred from in-sample performance"]}
