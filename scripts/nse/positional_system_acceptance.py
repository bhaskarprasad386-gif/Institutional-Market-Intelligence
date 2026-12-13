"""Aggregate system acceptance: distinguish executed research from certification."""
import argparse,json
from pathlib import Path
try:
    from .positional_data_readiness import build as data_readiness
except ImportError:
    from positional_data_readiness import build as data_readiness

def build(backtest,recovery,readiness,catalysts):
    master=backtest["master_confluence_validation"]
    selection=catalysts.get("master_selection",{})
    matched=bool(selection.get("market_date") and selection.get("market_date")==readiness.get("market_date"))
    checks={
        "historical_cash_ohlc": "AVAILABLE_PARTIAL" if backtest.get("cash_ohlc_symbol_days",0)>0 else "MISSING",
        "historical_options": "AVAILABLE_PARTIAL" if backtest.get("options_coverage",{}).get("usable_sessions",0)>0 else "MISSING",
        "historical_sector_membership": "AVAILABLE_PARTIAL" if backtest["early_accumulation_timing_research"]["sector_coverage"].get("membership_sessions",0)>0 else "MISSING",
        "eod_publication_integrity":readiness.get("status","MISSING"),
        "master_research_bundle":selection.get("status","MISSING") if matched else "UNMATCHED",
        "private_ownership_execution":"NOT_VERIFIED",
        "prospective_archive_execution":"NOT_VERIFIED",
        "historical_strategy_certification":"NOT_CERTIFIED",
    }
    evidence=data_readiness(backtest,recovery) if "chronological_data_coverage" in backtest and "sessions" in recovery else {"status":"COVERAGE_DETAIL_UNAVAILABLE","production_certified":False}
    return dict(data_readiness=evidence,status="RESEARCH_ACCEPTANCE_ONLY",production_certified=False,
        sessions=backtest["sessions"],checks=checks,
        recovery={k:recovery[k] for k in ("cash_recovery_sessions","missing_options_file_sessions","missing_ohlc_stock_days")},
        historical_models=master["model_count"],models_meeting_research_screen=master["screen_pass_count"],
        eod_market_date=readiness.get("market_date"),eod_stock_universe=readiness.get("stock_universe"),
        master_counts=selection.get("counts",{}) if matched else None,
        readiness_warnings=readiness.get("warnings",[]),readiness_errors=readiness.get("errors",[]),
        limitations="Aggregate of research outputs, not deployment evidence or independent validation. No raw holdings or candidate data.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("backtest","recovery","readiness","catalysts","output"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:p.error("Research CI report only")
    report=build(*(json.loads(getattr(a,k).read_text()) for k in ("backtest","recovery","readiness","catalysts")))
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=="__main__":main()
