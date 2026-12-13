"""Stock-options Black-76 research estimates from observed same-expiry futures.

European model; constant explicitly configured rate; calendar-day tenor.
No broker-native IV, dealer sign, order-flow or executable-price claims.
"""
import math
from statistics import stdev

VARIANTS=("option_skew_shift","option_wall_release","option_volatility_repricing","option_low_iv_compression")

def cdf(x):
    return .5*(1+math.erf(x/math.sqrt(2)))

def pdf(x):
    return math.exp(-x*x/2)/math.sqrt(2*math.pi)

def price(f,k,t,r,sigma,side):
    if min(f,k,t,sigma)<=0 or side not in ("CE","PE"):
        raise ValueError("Invalid model input")
    d1=(math.log(f/k)+.5*sigma*sigma*t)/(sigma*math.sqrt(t))
    d2=d1-sigma*math.sqrt(t)
    disc=math.exp(-r*t)
    if side=="CE":
        return disc*(f*cdf(d1)-k*cdf(d2))
    return disc*(k*cdf(-d2)-f*cdf(-d1))

def implied(f,k,t,r,premium,side):
    if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (f,k,t,r,premium)):
        return None
    if min(f,k,t,premium)<=0 or side not in ("CE","PE") or abs(r)>.25:
        return None
    disc=math.exp(-r*t)
    lower=disc*max(0,f-k if side=="CE" else k-f)
    upper=disc*(f if side=="CE" else k)
    if not lower<premium<upper:
        return None
    lo,hi=.0001,5.
    if not price(f,k,t,r,lo,side)<premium<price(f,k,t,r,hi,side):
        return None
    for _ in range(48):
        mid=(lo+hi)/2
        if price(f,k,t,r,mid,side)<premium:
            lo=mid
        else:
            hi=mid
    iv=(lo+hi)/2
    d1=(math.log(f/k)+.5*iv*iv*t)/(iv*math.sqrt(t))
    gamma=disc*pdf(d1)/(f*iv*math.sqrt(t))
    delta=disc*(cdf(d1) if side=="CE" else cdf(d1)-1)
    vega=disc*f*pdf(d1)*math.sqrt(t)/100
    return dict(iv=iv,delta_futures=delta,gamma_futures=gamma,vega_per_vol_point=vega)

def surface(band,f,dte,r=.06):
    if not isinstance(f,(int,float)) or not math.isfinite(f) or f<=0 or dte<5:
        return None
    t=dte/365
    disc=math.exp(-r*t)
    pairs={}
    for k,sides in band.items():
        ce,pe=sides["CE"],sides["PE"]
        if min(ce["volume"],pe["volume"])<=0:
            continue
        c,p=ce.get("closePrice"),pe.get("closePrice")
        if not all(isinstance(x,(int,float)) and math.isfinite(x) and x>0 for x in (c,p)):
            continue
        # Closing prices are not synchronous. Reject large parity disagreement
        # rather than interpreting it as a volatility signal.
        if abs(c-p-disc*(f-k))>max(.0025*f,.15*(c+p)):
            continue
        a,b=implied(f,k,t,r,c,"CE"),implied(f,k,t,r,p,"PE")
        if a is not None and b is not None:
            pairs[k]=(a,b,ce,pe)
    if len(pairs)<3:
        return None
    atm=min(pairs,key=lambda k:abs(k-f))
    if abs(atm/f-1)>.025:
        return None
    # Symmetric moneyness wing comparisons, not exact 25-delta RR.
    puts=[k for k in pairs if .01<=1-k/f<=.05]
    calls=[k for k in pairs if .01<=k/f-1<=.05]
    skew=None
    if puts and calls:
        pk,ck=min(((p,c) for p in puts for c in calls),
                  key=lambda pc:abs((1-pc[0]/f)-(pc[1]/f-1)))
        if abs((1-pk/f)-(ck/f-1))<=.015:
            skew=100*(pairs[pk][1]["iv"]-pairs[ck][0]["iv"])
    a,b,_,_=pairs[atm]
    gamma={k:(a["gamma_futures"]*ce["openInterest"]+
              b["gamma_futures"]*pe["openInterest"]) for k,(a,b,ce,pe) in pairs.items()}
    return dict(model="BLACK76_EOD_ESTIMATE",rate_assumption=r,valid_pairs=len(pairs),
        atm_strike=atm,atm_iv_pct=50*(a["iv"]+b["iv"]),wing_skew_vol_points=skew,
        unsigned_gamma_peak_strike=max(gamma,key=gamma.get),
        unsigned_gamma_peak_share=max(gamma.values())/sum(gamma.values()) if sum(gamma.values())>0 else None)

def wall_change(band,spot):
    """Same-contract reconstructed previous OI, not moving ATM comparison."""
    result={}
    for side,label in (("CE","call"),("PE","put")):
        strikes=list(band)
        current=max(strikes,key=lambda k:(band[k][side]["openInterest"],-abs(k-spot),-k))
        prior=max(strikes,key=lambda k:(band[k][side]["openInterest"]-band[k][side]["changeOpenInterest"],-abs(k-spot),-k))
        old=band[prior][side]
        prior_oi=old["openInterest"]-old["changeOpenInterest"]
        result[label+"_wall_shift_pct"]=100*(current-prior)/spot
        result[label+"_prior_wall_oi_change_pct"]=100*old["changeOpenInterest"]/prior_oi if prior_oi>0 else None
    return result

def realized_context(features,cash,history):
    """Trailing 20 log returns, annualized. IV-RV gap is descriptive, not
    a forward realized volatility premium. Reject discontinuities."""
    if len(history)!=20:
        return
    for symbol,x in features.items():
        if "volatility_model" not in x:
            continue
        p=[d.get(symbol,{}).get("close") for d in history]+[cash.get(symbol,{}).get("close")]
        if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for v in p):
            continue
        returns=[math.log(b/a) for a,b in zip(p,p[1:])]
        if any(abs(b/a-1)>=.25 for a,b in zip(p,p[1:])):
            continue
        rv=100*stdev(returns)*math.sqrt(252)
        x["realized_vol_20_pct"]=rv
        x["iv_minus_trailing_rv_vol_points"]=x["volatility_model"]["atm_iv_pct"]-rv


def candidates(current,prior,futures,cash,previous_cash):
    for s,x in current.items():
        p=previous_cash.get(s,{}).get("close")
        if not p or p<=0 or not .1<=100*(cash[s]["close"]/p-1)<=3:
            continue
        f=futures[s]
        fresh=f["oi_pct"]>=.5 and not (f["near_delta"]<0<f["deferred_delta"])
        if not fresh:
            continue
        y=prior.get(s)
        a=x.get("volatility_model")
        b=y.get("volatility_model") if y and y["expiry"]==x["expiry"] else None
        if x.get("call_wall_shift_pct",0)>0 and (x.get("call_prior_wall_oi_change_pct") or 0)<-5:
            yield s,VARIANTS[1]
        if a and b:
            av,bv=a["wing_skew_vol_points"],b["wing_skew_vol_points"]
            if av is not None and bv is not None and av-bv<=-1 and x["pcr_change"]>0:
                yield s,VARIANTS[0]
            if a["atm_iv_pct"]-b["atm_iv_pct"]>=2 and x["pcr_change"]>0:
                yield s,VARIANTS[2]
        if a and x.get("iv_minus_trailing_rv_vol_points") is not None and x["iv_minus_trailing_rv_vol_points"]<=-3 and x["pcr_change"]>0:
            yield s,VARIANTS[3]
