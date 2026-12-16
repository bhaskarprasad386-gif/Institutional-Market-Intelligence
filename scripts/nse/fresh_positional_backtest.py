#!/usr/bin/env python3
"""Fresh research replay independent of old signal list, with honest denominators."""
import argparse
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path
from replay_positional_parity import replay,iso
from positional_rsi import RESEARCH_ENGINES, LEGACY_ENGINES, RSI35_ENGINES, TRIPLE_RS_ENGINES
ENGINES=RESEARCH_ENGINES
from fetch_positional_indices import atomic
from positional_filter_audit import audit as filter_audit

def wilson_lower_pct(wins, total, z=1.96):
    """Conservative 95% binomial lower bound; descriptive, not predictive."""
    if not isinstance(wins,int) or not isinstance(total,int) or total<=0 or wins<0 or wins>total:
        return None
    p=wins/total
    z2=z*z
    center=p+z2/(2*total)
    margin=z*math.sqrt(p*(1-p)/total+z2/(4*total*total))
    return 100*(center-margin)/(1+z2/total)

def cohort_independence(observed):
    """Count unique underlying stock/confirmation events, not engine duplicates."""
    keys={(k[1], k[3]) for k in observed}
    signals={k[1:4] for k in observed}
    symbols={k[1] for k in observed}
    dates={k[3] for k in observed}
    return {"engineSignalRows":len(observed),"uniqueStockEvents":len(keys),
            "uniqueSignalEvents":len(signals),"uniqueSymbols":len(symbols),"uniqueConfirmationDates":len(dates),
            "overlappingEngineRows":len(observed)-len(keys)}

def research_readiness(target, *, min_decided=30, min_mature_coverage=80, min_unique_stocks=10, min_confirmation_dates=10):
    """Report-only gate; never authorizes orders or claims predictive accuracy."""
    reasons=[]
    events = target["matureDecidedEvents"]
    if events < min_decided:
        reasons.append("INSUFFICIENT_DECIDED_SAMPLE")
    coverage = target["matureEventCoveragePct"]
    if coverage is None or coverage < min_mature_coverage:
        reasons.append("INSUFFICIENT_MATURE_COVERAGE")
    if target.get("distinctStocks",0)<min_unique_stocks:
        reasons.append("INSUFFICIENT_STOCK_DIVERSITY")
    if target.get("distinctConfirmationDates",0)<min_confirmation_dates:
        reasons.append("INSUFFICIENT_TEMPORAL_DIVERSITY")
    if target.get("matureLossProfile", {}).get("conflictingEventsExcluded"):
        reasons.append("CONFLICTING_EVENT_OUTCOMES")
    if target["review"] or target["matureReview"]:
        reasons.append("UNRESOLVED_REVIEW")
    return {"status":"RESEARCH_SAMPLE_READY" if not reasons else "INSUFFICIENT_EVIDENCE",
            "reasons":reasons,"activationAuthorized":False,
            "matureDecidedEvents":events,"matureEventCoveragePct":coverage,
            "distinctStocks":target.get("distinctStocks",0),
            "distinctConfirmationDates":target.get("distinctConfirmationDates",0),
            "minDecidedSample":min_decided,"minMatureDecidedCoveragePct":min_mature_coverage,
            "minUniqueStocks":min_unique_stocks,"minConfirmationDates":min_confirmation_dates}

def horizon_readiness_matrix(strategies):
    """Expose all six research gates for each strategy; never rank unready strategies."""
    result={}
    for name, data in strategies.items():
        horizons={}
        for horizon, targets in data["horizons"].items():
            horizons[horizon]={target:values["researchReadiness"] for target,values in targets.items()}
        result[name]=horizons
    return result

def mature_loss_profile(entries):
    """One observation per stock/confirmation, with risk frozen at exit."""
    outcomes = []
    conflicts = 0
    for versions in entries.values():
        if len(versions) != 1:
            conflicts += 1
            continue
        outcomes.append(next(iter(versions)))
    exits = [r for _, r, *_ in outcomes if r is not None]
    closes = [c for _, _, c, _, _ in outcomes if c is not None]
    lows = [low for _, _, _, low, _ in outcomes if low is not None]
    wins = [c for status, _, c, _, _ in outcomes if status == "HIT" and c is not None]
    losing_paths = [row for row in outcomes if row[2] is not None and row[2] < -1e-9]
    losses = [r for r in exits if r < -1e-9]
    return {
        "events": len(outcomes),
        "conflictingEventsExcluded": conflicts,
        "exitReturnsObserved": len(exits),
        "negativeExits": len(losses),
        "negativeExitPct": 100 * len(losses) / len(exits) if exits else None,
        "worstExitReturnPct": min(exits, default=None),
        "medianNegativeExitPct": statistics.median(losses) if losses else None,
        "closePathsObserved": len(closes),
        "intradayPathsObserved": len(lows),
        "worstCloseLossPct": min(closes, default=None),
        "worstIntradayLossPct": min(lows, default=None),
        "belowCostAtClose": len(losing_paths),
        "recoveredAtCloseAfterLoss": sum(bool(row[4]) for row in losing_paths),
        "winningClosePathsObserved": len(wins),
        "winsAfterLosingClose": sum(c < -1e-9 for c in wins),
        "worstWinningCloseLossPct": min(wins, default=None),
    }


def summarize(observed,asof):
    result={}
    for engine in ENGINES:
        trades=[(k,v) for k,v in observed.items() if k[0]==engine]
        events = {(k[1], k[3]) for k, _ in trades}
        horizons={}
        for horizon in ("sixMonths","oneYear"):
            targets={}
            for n in ("10","20","30"):
                counts=Counter(); mature=Counter(); durations=[]; returns=[]; excess=[]; loss_at_exit=0; failed_returns=[]; failed_recovery=0; failed_recovery_unknown=0
                mature_events = {}
                for k,v in trades:
                    h=v.get(horizon)
                    status=(h or {}).get("targets",{}).get(n,{}).get("status")
                    category={"HIT":"WIN","NOT_HIT":"FAIL","PENDING":"PENDING"}.get(status,"REVIEW")
                    counts[category]+=1
                    if h and h.get("deadline") and h["deadline"]<=asof:
                        mature[category]+=1
                        if category in ("WIN", "FAIL"):
                            outcome = h["targets"][n]
                            exit_return = outcome.get("returnPct") if status == "HIT" else h.get("lastReturnPct")
                            mature_events.setdefault((k[1], k[3]), set()).add((
                                status, exit_return, outcome.get("worstCloseLossPct"),
                                outcome.get("worstIntradayLossPct"), outcome.get("firstCloseRecovery")
                            ))
                    if category=="WIN":
                        durations.append(h["targets"][n]["calendarDays"])
                    if h and category in ("WIN","FAIL"):
                        target=h["targets"][n]
                        if target.get("excessReturnPct") is not None:
                            excess.append(target["excessReturnPct"])
                    if category=="FAIL" and h.get("lastReturnPct") is not None:
                        failed_returns.append(h["lastReturnPct"])
                        loss_at_exit+=int(h["lastReturnPct"]<0)
                        if h.get("firstLaterHighAtCost") or h.get("firstLaterCloseAtCost"):
                            failed_recovery+=1
                        elif not h.get("intradayCoverageComplete"):
                            failed_recovery_unknown+=1
                    if h and h.get("lastReturnPct") is not None and h["status"]=="MATURED":
                        returns.append(h["lastReturnPct"])
                decided=counts["WIN"]+counts["FAIL"]
                mature_decided=mature["WIN"]+mature["FAIL"]
                profile = mature_loss_profile(mature_events)
                targets[n]={"matureLossProfile":profile,"win":counts["WIN"],"fail":counts["FAIL"],"pending":counts["PENDING"],"review":counts["REVIEW"],
                            "decidedAccuracyPct":100*counts["WIN"]/decided if decided else None,
                            "decidedWilson95LowerPct":wilson_lower_pct(counts["WIN"],decided),
                            "decidedSampleSize":decided,
                            "matureSampleSize":mature_decided,
                            "matureWilson95LowerPct":wilson_lower_pct(mature["WIN"], mature_decided),
                            "matureDecidedEvents":len(mature_events),
                            "matureEventCoveragePct":100*len(mature_events)/len(events) if events else None,
                            "distinctStocks":len({symbol for symbol, _ in mature_events}),
                            "distinctConfirmationDates":len({date for _, date in mature_events}),
                            "matureCoveragePct":100*sum(mature.values())/len(trades) if trades else None,
                            "matureDecidedCoveragePct":100*mature_decided/len(trades) if trades else None,
                            "allSignalHitPct":100*counts["WIN"]/len(trades) if trades else None,
                            "matureWin":mature["WIN"],"matureFail":mature["FAIL"],"matureReview":mature["REVIEW"],
                            "matureAccuracyPct":100*mature["WIN"]/mature_decided if mature_decided else None,
                            "medianDaysToHit":statistics.median(durations) if durations else None,
                            "medianMatureHorizonReturnPct":statistics.median(returns) if returns else None,
                            "decidedBenchmarkCoverage":len(excess),"decidedOutperformedBenchmark":sum(x>0 for x in excess),
                            "medianExcessReturnPct":statistics.median(excess) if excess else None,
                            "failedTargetLossAtDeadline":loss_at_exit,"failedTargetReturnsObserved":len(failed_returns),
                            "failedTargetMedianReturnPct":statistics.median(failed_returns) if failed_returns else None,
                            "failedTargetLaterCostTouch":failed_recovery,"failedTargetCostTouchUnknown":failed_recovery_unknown}
                targets[n]["researchReadiness"] = research_readiness(targets[n])
            horizons[horizon]=targets
        result[engine]={"signals":len(trades),"distinctStocks":len({k[1] for k,_ in trades}),
                        "entriesWithPrice":sum(v.get("entryPrice") is not None for _,v in trades),
                        "horizons":horizons}
    return result

def compare_threshold_families(observed,asof):
    """Compare like-for-like weekly families and explicitly label mixed support thresholds."""
    comparisons=[]
    for old,new in zip(LEGACY_ENGINES,RSI35_ENGINES):
        a={k[1:4] for k in observed if k[0]==old}
        b={k[1:4] for k in observed if k[0]==new}
        groups={"shared":a&b,"legacyOnly":a-b,"rsi35Only":b-a}
        counts={n:len(v) for n,v in groups.items()}
        cohort={}
        for name,keys in groups.items():
            subset={k:v for k,v in observed.items() if k[0] in (old,new) and k[1:4] in keys}
            summary=summarize(subset,asof)
            cohort[name]={old:summary[old],new:summary[new]}
        comparisons.append({"legacy":old,"rsi35":new,"legacySignals":len(a),"rsi35Signals":len(b),
                            "overlapBySymbolSignalConfirmation":counts,"cohorts":cohort,
                            "comparisonType":"MIXED_40_30_25_VS_35" if old==LEGACY_ENGINES[-1] else "LIKE_FOR_LIKE"})
    return comparisons

def compare_triple_rs(observed, asof):
    """Separate new triple-RS research from legacy parity; count overlapping signals once per cohort."""
    old, new = TRIPLE_RS_ENGINES
    a = {k[1:4] for k in observed if k[0] == old}
    b = {k[1:4] for k in observed if k[0] == new}
    groups = {"shared": a & b, "rsi30Only": a - b, "rsi35Only": b - a}
    cohorts = {}
    for label, keys in groups.items():
        subset = {k: v for k, v in observed.items() if k[0] in (old, new) and k[1:4] in keys}
        summary = summarize(subset, asof)
        cohorts[label] = {old: summary[old], new: summary[new]}
    return {"rsi30": old, "rsi35": new, "scope": "EXPERIMENTAL_NOT_LEGACY_PARITY",
            "rsi30Signals": len(a), "rsi35Signals": len(b),
            "overlapBySymbolSignalConfirmation": {k: len(v) for k, v in groups.items()},
            "cohorts": cohorts}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--bundle",required=True,type=Path)
    p.add_argument("--from",dest="start",required=True,type=iso)
    p.add_argument("--through",required=True,type=iso)
    p.add_argument("--asof",required=True,type=iso)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:
        raise SystemExit("Do not publish uncertified research output")
    raw=a.bundle.read_bytes()
    bundle=json.loads(raw)
    if bundle.get("asof")!=a.asof or bundle.get("requestedFrom")!=a.start:
        raise SystemExit("Bundle scope mismatch; rebuild for requested dates")
    obs,cov,counts=replay(bundle,a.start,a.through,a.asof,engines=ENGINES)
    reasons=Counter(reason for x in cov.values() for reason in x.get("reasons",[]))
    rows=[{"strategy":k[0],"symbol":k[1],"signalDate":k[2],"confirmationDate":k[3],"rsiLevel":k[4],**v}
          for k,v in sorted(obs.items())]
    strategies=summarize(obs,a.asof)
    output={"status":"UNCERTIFIED_RESEARCH","activationAuthorized":False,"ordersEnabled":False,
            "from":a.start,"through":a.through,"asof":a.asof,"universeMode":bundle["universeMode"],
            "bundleSha256":hashlib.sha256(raw).hexdigest(),"coverage":counts,"coverageReasons":dict(reasons),
            "inputCoverage":bundle.get("coverage"),"signalIndependence":cohort_independence(obs),
            "sectorFilterAudit":filter_audit(obs, a.asof),
            "strategies":strategies,"readinessMatrix":horizon_readiness_matrix(strategies),"thresholdComparison":compare_threshold_families(obs,a.asof),"tripleRSComparison":compare_triple_rs(obs,a.asof),"rows":rows,
            "limitations":["fixed universe; overlapping signals across engines are not independent trades",
                           "same stock across different dates may also be statistically dependent",
                           "gross price return; no costs/dividends","missing data and reviews excluded from decided accuracy",
                           "Wilson 95% lower bound describes sample uncertainty; not an out-of-sample win probability",
                           "not an independently verified historical membership or production parity result"]}
    atomic(a.output,output)
    print(json.dumps(output["strategies"],indent=2))

if __name__=="__main__":
    main()
