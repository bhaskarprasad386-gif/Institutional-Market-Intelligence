"""Coverage-based research blocker report. No trading approval or data acquisition."""
SPLITS=("development","validation","holdout")
def count(value,name):
    if type(value) is not int or value<0:raise ValueError("Invalid count: "+name)
    return value
def ratio(n,d):
    return round(100*n/d,4) if d else None
def build(backtest,recovery):
    n=count(backtest["sessions"],"sessions")
    if count(recovery["sessions"],"recovery sessions")!=n:raise ValueError("Archive report session mismatch")
    stocks=count(recovery["matched_futures_stock_days"],"futures stock days")
    missing=count(recovery["missing_ohlc_stock_days"],"missing OHLC")
    if missing>stocks:raise ValueError("OHLC gaps exceed universe")
    opt_missing=count(recovery["missing_options_file_sessions"],"missing options files")
    usable=count(backtest["options_coverage"]["usable_sessions"],"usable options")
    sector=backtest["early_accumulation_timing_research"]["sector_coverage"]
    dated=count(sector.get("archived_membership_sessions",0),"dated memberships")
    proxy=count(sector.get("observed_proxy_membership_sessions",0),"proxy memberships")
    if max(opt_missing,usable,dated+proxy)>n:raise ValueError("Coverage exceeds sessions")
    groups={}
    blockers=[]
    for label in SPLITS:
        r=backtest["chronological_data_coverage"][label]
        total=count(r["futures_stock_days"],label)
        sessions=count(r["signal_eligible_sessions"],label)
        if sessions>n or total>stocks:raise ValueError("Split coverage exceeds archive")
        fields={name:count(r[k],label+" "+k) for name,k in (
            ("cash_ohlc","matched_cash_ohlc_stock_days"),("options","matched_option_stock_days"),
            ("sector","matched_sector_stock_days"),("joint_options_sector","matched_joint_options_sector_stock_days"))}
        if any(v>total for v in fields.values()) or fields["joint_options_sector"]>min(fields["options"],fields["sector"]):
            raise ValueError("Invalid matched coverage")
        gaps=[name for name,v in fields.items() if not v or v<total]
        if not sessions or not total:gaps.append("NO_ELIGIBLE_SIGNAL_UNIVERSE")
        groups[label]=dict(signal_eligible_sessions=sessions,futures_stock_days=total,
            matched_stock_days=fields,coverage_pct={k:ratio(v,total) for k,v in fields.items()},
            incomplete_inputs=gaps,basis="SIGNAL_DATE_ONLY_NOT_FORWARD_PATH")
        blockers.extend(label.upper()+"_"+x.upper() for x in gaps)
    if missing:blockers.append("HISTORICAL_CASH_OHLC_GAPS")
    if opt_missing:blockers.append("OPTIONS_FILE_GAPS")
    if usable<n:blockers.append("USABLE_OPTIONS_SESSION_GAPS")
    if dated<n:blockers.append("DATED_SECTOR_MEMBERSHIP_GAPS")
    return dict(status="DATA_GAPS_PRESENT" if blockers else "SIGNAL_INPUT_COVERAGE_ONLY",
        sessions=n,matched_futures_stock_days=stocks,matched_cash_ohlc_stock_days=stocks-missing,
        cash_ohlc_coverage_pct=ratio(stocks-missing,stocks),options_file_gap_sessions=opt_missing,
        usable_options_sessions=usable,dated_sector_membership_sessions=dated,observed_proxy_membership_sessions=proxy,
        splits=groups,blockers=blockers,production_certified=False,
        limitations="Structural coverage diagnostic only. Full signal-date coverage does not validate forward outcomes, calendar, ownership, fundamentals, execution or profitability.")
