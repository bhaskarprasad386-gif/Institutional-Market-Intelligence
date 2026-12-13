"""Daily OHLC research execution model (long only; no orders).

Open entry after prior close signal, fixed gap veto, conservative stop-first
when daily bars touch both barriers. No claim of actual fills.
"""
import math


def bar_valid(bar):
    if not bar:
        return False
    v = [bar.get(k) for k in ("open", "high", "low", "close")]
    if any(not isinstance(x,(int,float)) or not math.isfinite(x) or x <= 0 for x in v):
        return False
    o,h,l,c = v
    return l <= min(o,c) <= max(o,c) <= h


def simulate(signal_close, bars, stop_pct=2.0, target_pct=4.0,
             max_gap_pct=1.0, cost_pct=.3, early_failure_day=3):
    """Exactly 15 daily bars beginning the session after signal.

    Gap stops use opening price; gap targets use limit price conservatively.
    Missing bars before exit censor the path. No future bars used for entry.
    Early failure at day 3 close schedules exit at day 4 open, not same close.
    """
    if not isinstance(signal_close,(int,float)) or not math.isfinite(signal_close) or signal_close <= 0:
        raise ValueError("Invalid signal close")
    params = (stop_pct,target_pct,max_gap_pct,cost_pct)
    if any(not math.isfinite(x) for x in params) or not (0<stop_pct<100 and target_pct>0 and max_gap_pct>=0 and cost_pct>=0):
        raise ValueError("Invalid research parameters")
    if len(bars)!=15 or not bar_valid(bars[0]):
        return {"status":"missing_ohlc"}
    entry=bars[0]["open"]
    gap=100*(entry/signal_close-1)
    if abs(gap)>max_gap_pct:
        return {"status":"gap_veto","gap_pct":gap}
    stop=entry*(1-stop_pct/100)
    target=entry*(1+target_pct/100)
    pending_failure=False
    ambiguous=False
    mae=0.0
    mfe=0.0
    early={}
    for day, b in enumerate(bars,1):
        if not bar_valid(b):
            return {"status":"missing_ohlc","entry_observed":True,"missing_day":day}
        o,h,l,c=(b[k] for k in ("open","high","low","close"))
        if day>1 and pending_failure:
            price,reason=o,"early_failure_open"
        elif day>1 and o<=stop:
            price,reason=o,"gap_stop"
        elif day>1 and o>=target:
            price,reason=target,"gap_target_conservative"
        elif l<=stop and h>=target:
            price,reason=stop,"stop_first_ambiguous"
            ambiguous=True
        elif l<=stop:
            price,reason=stop,"stop"
        elif h>=target:
            price,reason=target,"target"
        elif day==15:
            price,reason=c,"time_close"
        else:
            price,reason=None,None
        # Excursions use completed holding bars plus known exit fill; exclude
        # other extremes of the exit bar because their intraday order is unknown.
        if price is None:
            mae=min(mae,100*(l/entry-1))
            mfe=max(mfe,100*(h/entry-1))
            if day in (1,3):
                early[str(day)]=100*(c/entry-1)-cost_pct
            if early_failure_day is not None and day==early_failure_day and c<=entry:
                pending_failure=True
            continue
        mae=min(mae,100*(price/entry-1))
        mfe=max(mfe,100*(price/entry-1))
        return dict(status="completed", entry=entry, gap_pct=gap, exit_price=price,
            exit_day=day, exit_reason=reason, net_return=100*(price/entry-1)-cost_pct,
            known_mae_lower_bound=mae, known_mfe_lower_bound=mfe,
            ambiguous_bar=ambiguous, early_net=early)
    raise AssertionError("Expected exit")
