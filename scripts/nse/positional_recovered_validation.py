"""Summarize recovered data utility by chronological evaluation split.
Session file coverage is not the same as usable option or executable trade coverage.
No raw data emitted; the input is the existing aggregate backtest report.
"""
from collections import Counter

def summarize(report):
    out={}
    for label,split in report["splits"].items():
        executions=split.get("ohlc_execution",{})
        structure=split.get("structure_geometry",{})
        counts=Counter()
        for row in executions.values():
            counts.update(row.get("status_counts",{}))
        out[label]=dict(ohlc_completed_variant_observations=sum(x["completed"] for x in executions.values()),
            geometry_completed_variant_observations=sum(x["completed"] for x in structure.values()),
            ohlc_status_counts=dict(counts),
            ambiguous_bars=sum(x.get("ambiguous_bars",0) for x in executions.values()),
            models_with_ohlc_outcomes=sum(x["completed"]>0 for x in executions.values()),
            models_with_geometry_outcomes=sum(x["completed"]>0 for x in structure.values()))
    return dict(sessions=report["sessions"],cash_ohlc_symbol_days=report["cash_ohlc_symbol_days"],
        options_coverage=report["options_coverage"],volatility_coverage=report["volatility_coverage"],
        historical_sector_coverage=report["early_accumulation_timing_research"]["sector_coverage"],
        master_screen_pass_count=report["master_confluence_validation"]["screen_pass_count"],
        chronological_data_coverage=report.get("chronological_data_coverage",{}),
        execution_coverage=out,production_certified=False,
        limitations="Variant observations may overlap across models. Counts do not establish realized executions or profitability. No current-sector backfill.")
