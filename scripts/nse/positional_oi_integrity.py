"""Audit same-expiry reported OI continuity, without assuming OI units.

Corporate actions and lot changes invalidate raw OI comparisons. No division
or multiplication by lot size until a source-specific unit contract is verified.
"""
from collections import Counter
from math import isfinite

def valid(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)

def continuity(previous,current,corporate_action=False):
    if corporate_action:return "CORPORATE_ACTION_BOUNDARY"
    a=previous.get("contract_oi",{})
    b=current.get("contract_oi",{})
    if not a or not b:return "MISSING_CONTRACT_METADATA"
    if set(a)!=set(b):return "EXPIRY_SET_CHANGED"
    for expiry in sorted(a):
        old,new=a[expiry],b[expiry]
        lo,ln=old.get("lot"),new.get("lot")
        if not valid(lo) or not valid(ln) or min(lo,ln)<=0:return "MISSING_LOT_SIZE"
        if lo!=ln:return "LOT_SIZE_CHANGED"
        x,y,d=old.get("oi"),new.get("oi"),new.get("delta")
        if not all(valid(v) for v in (x,y,d)) or min(x,y,y-d)<0:return "INVALID_REPORTED_OI"
        if abs(y-d-x)>max(1,.005*x):return "REPORTED_OI_MISMATCH"
    return "SAME_EXPIRY_REPORTED_OI_CONTINUOUS"

def audit(days,futures,actions,events):
    counts=Counter();by_year={};examples={}
    boundaries=set(actions)|{(r["symbol"],r["date"]) for r in events}
    for i in range(1,len(days)):
        year=days[i][:4]
        yc=by_year.setdefault(year,Counter())
        for s,x in futures[i].items():
            old=futures[i-1].get(s)
            if old is None:status="MISSING_PREVIOUS"
            else:status=continuity(old,x,(s,days[i]) in boundaries)
            counts[status]+=1;yc[status]+=1
            if status!="SAME_EXPIRY_REPORTED_OI_CONTINUOUS" and len(examples.setdefault(status,[]))<5:
                examples[status].append(dict(symbol=s,date=days[i],previous_date=days[i-1]))
    return dict(counts=dict(counts),by_year={k:dict(v) for k,v in by_year.items()},examples=examples,
        units_verified=False,production_certified=False,
        limitations="Reported same-unit arithmetic only. Lot changes and possible corporate actions are not normalized. OI is unsigned participation, not buyer identity.")
