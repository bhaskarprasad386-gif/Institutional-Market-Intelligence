"""Point-in-time options positioning research. OI does not identify buyer/seller.
Model IV is explicitly estimated from EOD prices; no dealer gamma sign or intraday order flow.
"""
from collections import defaultdict
from datetime import date
from statistics import median
import math
try:
    from .positional_volatility import surface, wall_change
except ImportError:
    from positional_volatility import surface, wall_change

VARIANTS=("option_put_oi_expansion","option_call_oi_reduction","option_futures_confluence")


def finite(x):
    return isinstance(x,(int,float)) and math.isfinite(x)


def ratio(a,b):
    return a/b if b>0 else None


def next_surface(contracts, expiry, reference, day, spot):
    if not expiry or not finite(reference) or reference<=0:
        return None
    band=defaultdict(dict)
    for r in contracts:
        if r.get("expiryDate")!=expiry:
            continue
        k=r.get("strike")
        side=r.get("optionType")
        if not finite(k) or k<=0 or side not in ("CE","PE"):
            return None
        if abs(k/spot-1)>.05:
            continue
        oi,vol=r.get("openInterest"),r.get("volume")
        if side in band[k] or not finite(oi) or not finite(vol) or min(oi,vol)<0:
            return None
        band[k][side]=r
    if any(set(v)!={"CE","PE"} for v in band.values()):
        return None
    return surface(band,reference,(date.fromisoformat(expiry)-date.fromisoformat(day)).days)


def snapshot(rows, day, cash, futures):
    grouped=defaultdict(list)
    for r in rows:
        if r.get("tradeDate")==day and r.get("instrumentType") in ("STO","OPTSTK"):
            grouped[r["symbol"]].append(r)
    out={}
    for s, contracts in grouped.items():
        spot=cash.get(s,{}).get("close")
        f=futures.get(s)
        if not finite(spot) or spot<=0 or not f:
            continue
        expiry=f["expiry"]
        dte=(date.fromisoformat(expiry)-date.fromisoformat(day)).days
        if dte<5:
            continue
        selected=[r for r in contracts if r.get("expiryDate")==expiry]
        seen=set()
        by_strike=defaultdict(dict)
        valid=True
        for r in selected:
            k=r.get("strike")
            side=r.get("optionType")
            oi,delta,vol=(r.get(x) for x in ("openInterest","changeOpenInterest","volume"))
            if not finite(k) or k<=0 or side not in ("CE","PE") or (k,side) in seen:
                valid=False
                break
            seen.add((k,side))
            if not all(finite(x) for x in (oi,delta,vol)) or oi<0 or oi-delta<0 or vol<0:
                valid=False
                break
            by_strike[k][side]=r
        if not valid:
            continue
        band={k:v for k,v in by_strike.items() if abs(k/spot-1)<=.05}
        if len(band)<3 or any(set(v)!={"CE","PE"} for v in band.values()):
            continue
        if not any(k<spot for k in band) or not any(k>spot for k in band):
            continue
        totals={}
        for side in ("CE","PE"):
            a=[v[side] for v in band.values()]
            oi=sum(r["openInterest"] for r in a)
            delta=sum(r["changeOpenInterest"] for r in a)
            vol=sum(r["volume"] for r in a)
            totals[side]=(oi,delta,vol)
        c,dc,vc=totals["CE"]
        p,dp,vp=totals["PE"]
        if min(c,p,c-dc,p-dp,vc,vp)<=0:
            continue
        # Compare current and reconstructed prior OI on the SAME contract set.
        # This prevents ATM band rotation from manufacturing PCR changes.
        pcr=p/c
        prior=(p-dp)/(c-dc)
        call_wall=max(band,key=lambda k:(band[k]["CE"]["openInterest"],-abs(k-spot)))
        put_wall=max(band,key=lambda k:(band[k]["PE"]["openInterest"],-abs(k-spot)))
        atm=min(band,key=lambda k:abs(k-spot))
        ce,pe=band[atm]["CE"],band[atm]["PE"]
        premiums=[ce.get("closePrice"),pe.get("closePrice")]
        straddle=(sum(premiums)/spot*100 if all(finite(x) and x>0 for x in premiums)
                   and ce["volume"]>0 and pe["volume"]>0 else None)
        lots=[r.get("lotSize") for pair in band.values() for r in pair.values()]
        lot_comparable=bool(lots) and all(finite(v) and not isinstance(v,bool) and v>0 for v in lots) and len(set(lots))==1
        out[s]=dict(expiry=expiry,dte=dte,paired_strikes=len(band),lot_comparable=lot_comparable,
            oi_pcr=pcr,prior_same_contract_pcr=prior,pcr_change=pcr-prior,
            volume_pcr=vp/vc,call_oi_change_pct=100*dc/(c-dc),
            put_oi_change_pct=100*dp/(p-dp),call_oi=c,put_oi=p,
            call_oi_concentration_strike=call_wall,put_oi_concentration_strike=put_wall,
            call_wall_distance_pct=100*(call_wall/spot-1),
            put_wall_distance_pct=100*(put_wall/spot-1),
            atm_straddle_pct=straddle)
        out[s].update(wall_change(band,spot))
        model=surface(band,f.get("futures_reference"),dte)
        if model:
            out[s]["volatility_model"]=model
            nxt=next_surface(contracts,f.get("next_expiry"),f.get("next_futures_reference"),day,spot)
            if nxt:
                out[s]["next_volatility_model"]=nxt
                out[s]["iv_term_slope_vol_points"]=nxt["atm_iv_pct"]-model["atm_iv_pct"]
    return out


def candidates(features, futures, cash, previous_cash):
    """Independent hypotheses; positive PCR is NOT a directional guarantee."""
    for s,x in features.items():
        f=futures[s]
        prev=previous_cash.get(s,{}).get("close")
        p=cash[s]["close"]
        if not finite(prev) or prev<=0:
            continue
        move=100*(p/prev-1)
        if not .1<=move<=3:
            continue
        put=x["put_oi_change_pct"]>=3 and x["pcr_change"]>=.05
        call=x["call_oi_change_pct"]<=-3 and x["pcr_change"]>=.05
        fresh=f["oi_pct"]>=.5 and not (f["near_delta"]<0<f["deferred_delta"])
        if put: yield s,VARIANTS[0]
        if call: yield s,VARIANTS[1]
        if (put or call) and fresh: yield s,VARIANTS[2]
