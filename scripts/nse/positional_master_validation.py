"""Evidence readiness for positional accumulation models, not a trading signal.
Fixed conservative sample screens; no tuning or ranking on holdout outcomes.
A passing screen never constitutes production certification.
"""
from math import isfinite

GROUPS=("variants","guarded_variants","sector_variants","migration_variants")
SPLITS=("development","validation","holdout")
def finite(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v)

def build(report,min_observations=30,min_dates=30):
    research=report["early_accumulation_timing_research"]
    splits=research["splits"]
    coverage=research["sector_coverage"]
    missing=[]
    if not coverage.get("membership_sessions"):missing.append("HISTORICAL_SECTOR_MEMBERSHIP")
    if not coverage.get("option_sessions"):missing.append("HISTORICAL_OPTIONS")
    if not report.get("cash_ohlc_symbol_days"):missing.append("MATCHED_CASH_OHLC")
    if coverage.get("historical_fundamentals")!="VALIDATED_POINT_IN_TIME_ARCHIVE":missing.append("HISTORICAL_FUNDAMENTALS")
    missing.append("HISTORICAL_OWNERSHIP_AND_DISCLOSED_TRANSACTIONS_NOT_VALIDATED")
    out={}
    for group in GROUPS:
        names=sorted(set().union(*(set(splits[label].get(group,{})) for label in SPLITS)))
        for name in names:
            reasons=[];details={}
            if group in ("sector_variants","migration_variants") and not coverage.get("membership_sessions"):
                reasons.append("MISSING_SECTOR_HISTORY")
            if "PCR" in name and not coverage.get("option_sessions"):reasons.append("MISSING_OPTIONS_HISTORY")
            for label in SPLITS:
                matched=report.get("chronological_data_coverage",{}).get(label)
                if matched is not None:
                    if group in ("sector_variants","migration_variants") and not matched.get("sector_signal_sessions"):
                        reasons.append(label.upper()+"_NO_MATCHED_SECTOR_SIGNAL_DATES")
                    if "PCR" in name and not matched.get("joint_options_sector_signal_sessions"):
                        reasons.append(label.upper()+"_NO_JOINT_OPTIONS_SECTOR_SIGNAL_DATES")
                x=splits[label].get(group,{}).get(name,{})
                n=x.get("n",0); dates=x.get("signal_dates",0)
                if not isinstance(n,int) or isinstance(n,bool) or not isinstance(dates,int) or isinstance(dates,bool) or not 0<=dates<=n:
                    reasons.append(label.upper()+"_INVALID_COUNTS");continue
                details[label]={k:x.get(k) for k in ("n","signal_dates","net3","net10","net15","mae3","early_favorable_pct","adverse3_pct","unresolved_outcomes")}
                if n<min_observations or dates<min_dates:
                    reasons.append(label.upper()+"_INSUFFICIENT_SAMPLE")
                if n:
                    if not all(finite(x.get(k)) for k in ("net3","net10","net15","mae3","early_favorable_pct","adverse3_pct")):
                        reasons.append(label.upper()+"_MISSING_OUTCOMES")
                    elif x["net15"]<=0:reasons.append(label.upper()+"_NONPOSITIVE_NET15")
                    if x.get("unresolved_outcomes")!=0:reasons.append(label.upper()+"_UNRESOLVED_OUTCOMES")
            out[name]=dict(group=group,status="EVIDENCE_SCREEN_ONLY" if not reasons else "NOT_VALIDATED",
                reasons=reasons,splits=details)
    return dict(status="MASTER_CONFLUENCE_NOT_CERTIFIED",production_certified=False,
        minimum_observations_per_split=min_observations,minimum_signal_dates_per_split=min_dates,
        data_gaps=missing,model_count=len(out),screen_pass_count=sum(x["status"]=="EVIDENCE_SCREEN_ONLY" for x in out.values()),
        chronological_data_coverage=report.get("chronological_data_coverage",{}),
        models=out,limitations="Previously inspected archive; distinct signal dates still share market dependence. Close-only fill proxy. No causal comparison, tuning, model ranking or fresh prospective validation. Sample floors are diagnostic policy, not calibrated statistical power.")
