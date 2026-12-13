"""Stock-specific fundamental confluence, from authorized normalized facts only.

Upstream verified assertions are not independent verification by this engine.
No headlines, inferred fund flows, or target prices alone can qualify a stock.
All evidence is available at the EOD observation cutoff, not retroactive.
"""
from collections import defaultdict,Counter
from datetime import timedelta,timezone
try:
    from .positional_catalysts import validate,direction,time,BROKERS
    from .positional_fundamental_leaders import validate_leading,COMPARISON_TYPES,FLOW_TYPES
except ImportError:
    from positional_catalysts import validate,direction,time,BROKERS
    from positional_fundamental_leaders import validate_leading,COMPARISON_TYPES,FLOW_TYPES

IST=timezone(timedelta(hours=5,minutes=30))
def broker_name(value):
    s=" ".join(value.upper().split())
    return {"JP MORGAN":"JPMORGAN","J.P. MORGAN":"JPMORGAN","CITIGROUP":"CITI"}.get(s,s)

def state(values):
    if not values:return "MISSING"
    if any(v>0 for v in values) and any(v<0 for v in values):return "MIXED"
    if any(v>0 for v in values):return "POSITIVE"
    if any(v<0 for v in values):return "NEGATIVE"
    return "UNCHANGED"

def facts_for_cohort(revisions,leading,membership,asof):
    cutoff=time(asof)
    latest={}; conflicts=set(); rejected=0
    for records,is_leading in ((revisions,False),(leading,True)):
        for r in records:
            try:
                if is_leading:
                    validate_leading(r)
                    if r["kind"] not in COMPARISON_TYPES+FLOW_TYPES:continue
                else:validate(r)
                if r.get("symbol") not in membership:continue
                pub,obs=time(r["published_at"]),time(r["observed_at"])
                if not cutoff-timedelta(days=30)<=pub<=obs<=cutoff:continue
                source=broker_name(r["source"])
                k=(r["symbol"],r["kind"],r["metric"],r["period"],r["unit"],
                   r.get("actor") if is_leading else source)
                value=(r["new"]-r["old"] if r["kind"] in COMPARISON_TYPES else r["net_value"]) if is_leading else direction(r)
                old=latest.get(k)
                if old is None or pub>old[0]:
                    latest[k]=(pub,value,source,r)
                    conflicts.discard(k)
                elif pub==old[0] and any(r.get(f)!=old[3].get(f) for f in ("old","new","net_value","favorable_direction")):
                    conflicts.add(k)
            except (ValueError,KeyError,TypeError,AttributeError):rejected+=1
    groups=defaultdict(list)
    ambiguous=defaultdict(set)
    for k,(pub,v,source,r) in latest.items():
        if k in conflicts:
            ambiguous[k[0]].add(k[1])
            continue
        groups[k[0]].append((r["kind"],source,v))
    result={}
    for s in sorted(set(groups)|set(ambiguous)):
        rows=groups[s]
        layers={}
        for k in sorted({k for k,_,_ in rows}|ambiguous[s]):
            layers[k]="MIXED" if k in ambiguous[s] else state([v for kind,_,v in rows if kind==k])
        # Require EPS revisions specifically from identified broker sources.
        eps=defaultdict(list)
        for k,source,v in rows:
            if k=="EPS_REVISION" and source in BROKERS:eps[source].append(v)
        result[s]=dict(layers=layers,broker_eps_state="MIXED" if "EPS_REVISION" in ambiguous[s] else state([v for vs in eps.values() for v in vs]),
            positive_eps_brokers=sorted(k for k,vs in eps.items() if state(vs)=="POSITIVE"),
            conflicting_records=bool(ambiguous[s]))
    return result,rejected,len(conflicts)

def overlay(sector,derivatives_overlay,revisions,leading,asof):
    day=sector.get("market_date");key=sector.get("membership_key")
    matched=bool(day and key and sector.get("membership_mode") and
        derivatives_overlay.get("market_date")==day and derivatives_overlay.get("membership_key")==key and
        derivatives_overlay.get("options_matched") is True and time(asof).astimezone(IST).date().isoformat()==day)
    membership={};duplicates=set()
    for name,x in sector.get("sectors",{}).items():
        for s in x.get("symbols",[]):
            if s in membership and membership[s]!=name:duplicates.add(s)
            membership[s]=name
    for s in duplicates:membership.pop(s,None)
    evidence,rejected,conflicts=facts_for_cohort(revisions,leading,membership,asof)
    out={};counts=Counter()
    for name,ranking in sector.get("stock_ranking",{}).items():
        technical={r["symbol"]:r for r in derivatives_overlay.get("sectors",{}).get(name,[])} if matched else {}
        items=[]
        for base in ranking:
            s=base["symbol"]
            if membership.get(s)!=name:continue
            tech=technical.get(s,{})
            f=evidence.get(s,{})
            layers=f.get("layers",{})
            reasons=[]
            if base["status"]!="RESEARCH_ELIGIBLE":reasons.append("BASE_NOT_ELIGIBLE")
            if not matched:reasons.append("UNMATCHED_EOD_BUNDLE")
            if tech.get("status")!="ROLLOVER_OPTIONS_RESEARCH_WATCH":reasons.append("ROLLOVER_OPTIONS_UNCONFIRMED")
            conflict=f.get("conflicting_records") or any(v in ("NEGATIVE","MIXED") for v in layers.values())
            if conflict:reasons.append("FUNDAMENTAL_CONFLICT")
            # Positive EPS OR guidance/surprise/growth; target/rating/flows
            # are context, never standalone confirmation.
            driver=(f.get("broker_eps_state")=="POSITIVE" or any(layers.get(k)=="POSITIVE" for k in
                ("GUIDANCE_REVISION","EARNINGS_SURPRISE","EARNINGS_GROWTH","ORDER_BOOK_GROWTH")))
            if not driver:reasons.append("NO_POSITIVE_EARNINGS_DRIVER")
            status=("BASE_WATCH_ONLY" if "BASE_NOT_ELIGIBLE" in reasons else
                    "FUNDAMENTAL_CONFLICT" if conflict else
                    "MULTI_LAYER_RESEARCH_WATCH" if not reasons else "UNCONFIRMED_WATCH")
            counts[status]+=1
            items.append(dict(symbol=s,base_rank=base["rank"],status=status,reasons=reasons,
                technical_status=tech.get("status","MISSING"),fundamental_layers=layers,
                broker_eps_state=f.get("broker_eps_state","MISSING"),
                positive_eps_brokers=f.get("positive_eps_brokers",[])))
        items.sort(key=lambda r:(r["status"]!="MULTI_LAYER_RESEARCH_WATCH",r["base_rank"],r["symbol"]))
        out[name]=items
    return dict(market_date=day,membership_key=key,asof=asof,status="RESEARCH_ONLY" if matched else "UNMATCHED_EOD_BUNDLE",
        counts=dict(counts),fundamental_covered_stocks=len(evidence),rejected=rejected,conflicting_records=conflicts,
        sectors=out,production_certified=False,
        limitations="Upstream verified normalized facts only; no independent source verification. Target/rating/flows contextual. Post-close observations are next-session context; no historical profitability certification.")
