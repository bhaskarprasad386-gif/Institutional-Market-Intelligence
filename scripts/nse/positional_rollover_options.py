"""Independent stock rollover / PCR / IV research evidence.

Exact EOD date, sector membership key, membership mode and near expiry
are mandatory. No inferred buyer/seller direction. IV is context only.
Existing eligibility is never overridden. No order generation.
"""
from math import isfinite

def finite(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)

def option_evidence(o,expiry):
    if not expiry or not o:return "MISSING", "MISSING"
    if o.get("expiry")!=expiry:return "EXPIRY_MISMATCH","MISSING"
    if o.get("lot_comparable") is not True or not finite(o.get("paired_strikes")) or o["paired_strikes"]<3:
        return "CONTRACT_QUALITY_UNCONFIRMED","MISSING"
    p,put,call=(o.get(k) for k in ("pcr_change","put_oi_change_pct","call_oi_change_pct"))
    if not all(finite(x) for x in (p,put,call)):option="MISSING"
    elif p>=.05 and (put>=3 or call<=-3):option="SUPPORTIVE_HYPOTHESIS"
    elif p<=-.05 and (call>=3 or put<=-3):option="OPPOSING_HYPOTHESIS"
    else:option="UNCONFIRMED"
    iv=o.get("atm_iv_pct")
    model="MODEL_AVAILABLE" if o.get("iv_model")=="BLACK76_EOD_ESTIMATE" and finite(iv) and iv>0 else "MISSING"
    return option,model

def overlay(sector,derivatives):
    day=sector.get("market_date")
    key=sector.get("membership_key")
    mode=sector.get("membership_mode")
    matched=bool(day and key and mode and derivatives.get("market_date")==day
        and derivatives.get("membership_key")==key and derivatives.get("membership_mode")==mode
        and derivatives.get("status") in ("RESEARCH_ONLY","INSUFFICIENT_COVERAGE"))
    result={}
    for name,rows in sector.get("stock_rollover",{}).get("sectors",{}).items():
        cohort=set(sector.get("sectors",{}).get(name,{}).get("symbols",[]))
        ranking={r["symbol"]:r for r in sector.get("stock_ranking",{}).get(name,[])}
        covered=set(sector.get("sector_rollover",{}).get("sectors",{}).get(name,{}).get("symbols",[]))
        items=[]
        for r in rows:
            s=r["symbol"]
            if s not in cohort or s not in ranking:continue
            expiry=r.get("expiry")
            o=derivatives.get("stocks",{}).get(s,{}) if matched else {}
            option,iv=option_evidence(o,expiry)
            usable=option not in ("MISSING","EXPIRY_MISMATCH","CONTRACT_QUALITY_UNCONFIRMED")
            reasons=[]
            if ranking[s]["status"]!="RESEARCH_ELIGIBLE":reasons.append("BASE_NOT_ELIGIBLE")
            if r["status"]!="ROLLOVER_CONFLUENCE_WATCH" or s not in covered:reasons.append("ROLLOVER_UNCONFIRMED")
            if not matched:reasons.append("OPTIONS_BUNDLE_UNMATCHED")
            if option!="SUPPORTIVE_HYPOTHESIS":reasons.append("OPTIONS_"+option)
            if iv!="MODEL_AVAILABLE":reasons.append("IV_MODEL_UNAVAILABLE")
            status=("BASE_WATCH_ONLY" if "BASE_NOT_ELIGIBLE" in reasons else
                    "OPTIONS_CONFLICT" if option=="OPPOSING_HYPOTHESIS" else
                    "ROLLOVER_OPTIONS_RESEARCH_WATCH" if not reasons else "UNCONFIRMED_WATCH")
            items.append(dict(symbol=s,base_rank=ranking[s]["rank"],status=status,reasons=reasons,
                futures_expiry=expiry,options_expiry=o.get("expiry"),options=option,iv_status=iv,
                pcr_change=o["pcr_change"] if usable and finite(o.get("pcr_change")) else None,
                atm_iv_pct=o["atm_iv_pct"] if iv=="MODEL_AVAILABLE" else None,
                wing_skew_vol_points=o["wing_skew_vol_points"] if iv=="MODEL_AVAILABLE" and finite(o.get("wing_skew_vol_points")) else None,
                iv_term_slope_vol_points=o["iv_term_slope_vol_points"] if iv=="MODEL_AVAILABLE" and finite(o.get("iv_term_slope_vol_points")) else None))
        items.sort(key=lambda r:(r["status"]!="ROLLOVER_OPTIONS_RESEARCH_WATCH",r["base_rank"],r["symbol"]))
        result[name]=items
    return dict(status="RESEARCH_ONLY" if matched else "OPTIONS_BUNDLE_UNMATCHED",
        market_date=day,membership_key=key,options_matched=matched,sectors=result,production_certified=False,
        limitations="Unsigned PCR from reconstructed same-contract prior OI; equal reported lot size is not verified historical OI units. Black-76 IV, skew and term slope are contextual estimates, not directional votes. No combined historical certification.")
