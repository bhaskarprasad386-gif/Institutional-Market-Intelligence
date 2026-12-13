"""Research-only positional signal validation from point-in-time NSE EOD archives.

No orders, no intraday execution claims. Entry is next session cash close.
Thresholds are hypotheses, not optimized or certified trading parameters.
"""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median, mean
try:
    from .positional_execution import simulate, bar_valid
    from .positional_data_audit import audit as archive_audit, sensitivity as discontinuity_sensitivity
    from .positional_oi_integrity import audit as oi_integrity_audit
    from .positional_common_oi import audit as common_oi_audit
    from .positional_rollover_intelligence import run as rollover_research
    from .positional_early_accumulation import run as early_accumulation_research
    from .positional_master_validation import build as master_validation
    from .positional_portfolio import simulate as portfolio_simulate
    from .positional_portfolio_stress import stress as portfolio_stress
    from .positional_sector_rollover import profiles as rollover_profiles,aggregate as aggregate_rollover,summarize as summarize_rollover
    from .positional_rollover_confluence import overlay as rollover_overlay
    from .positional_adjusted_comparison import compare as compare_adjusted
    from .positional_corporate_actions import load_actions, reconcile, adjusted_path, structure_diagnostics, participation_diagnostics, summarize as summarize_actions
    from .positional_statistics import path_quality, research_report
    from .positional_options import snapshot as option_snapshot, candidates as option_candidates, VARIANTS as OPTION_VARIANTS
    from .positional_volatility import candidates as volatility_candidates, realized_context, VARIANTS as VOLATILITY_VARIANTS
    from .positional_exits import exit_paths, summarize_exits, exposure_diagnostic
    from .positional_accumulation import candidates as accumulation_candidates, VARIANTS as ACCUMULATION_VARIANTS
    from .build_fo_sector_membership import observed_memberships
    from .positional_sector_leadlag import report as sector_leadlag_report
    from .positional_sector_persistence import persistence, summarize as summarize_persistence
    from .positional_sector_rank import rank_stocks, candidates as ranked_candidates, calibration, VARIANTS as RANK_VARIANTS
    from .positional_sector import snapshot as sector_snapshot, stock_candidates as sector_candidates, forward_outcome, summarize_outcomes, VARIANTS as SECTOR_VARIANTS
    from .positional_regime import research_candidates, VARIANTS as REGIME_VARIANTS
    from .positional_structure import structure_candidates, entry_geometry_at_price, VARIANTS as STRUCTURE_VARIANTS
except ImportError:
    from positional_execution import simulate, bar_valid
    from positional_data_audit import audit as archive_audit, sensitivity as discontinuity_sensitivity
    from positional_oi_integrity import audit as oi_integrity_audit
    from positional_common_oi import audit as common_oi_audit
    from positional_rollover_intelligence import run as rollover_research
    from positional_early_accumulation import run as early_accumulation_research
    from positional_master_validation import build as master_validation
    from positional_portfolio import simulate as portfolio_simulate
    from positional_portfolio_stress import stress as portfolio_stress
    from positional_sector_rollover import profiles as rollover_profiles,aggregate as aggregate_rollover,summarize as summarize_rollover
    from positional_rollover_confluence import overlay as rollover_overlay
    from positional_adjusted_comparison import compare as compare_adjusted
    from positional_corporate_actions import load_actions, reconcile, adjusted_path, structure_diagnostics, participation_diagnostics, summarize as summarize_actions
    from positional_statistics import path_quality, research_report
    from positional_options import snapshot as option_snapshot, candidates as option_candidates, VARIANTS as OPTION_VARIANTS
    from positional_volatility import candidates as volatility_candidates, realized_context, VARIANTS as VOLATILITY_VARIANTS
    from positional_exits import exit_paths, summarize_exits, exposure_diagnostic
    from positional_accumulation import candidates as accumulation_candidates, VARIANTS as ACCUMULATION_VARIANTS
    from build_fo_sector_membership import observed_memberships
    from positional_sector_leadlag import report as sector_leadlag_report
    from positional_sector_persistence import persistence, summarize as summarize_persistence
    from positional_sector_rank import rank_stocks, candidates as ranked_candidates, calibration, VARIANTS as RANK_VARIANTS
    from positional_sector import snapshot as sector_snapshot, stock_candidates as sector_candidates, forward_outcome, summarize_outcomes, VARIANTS as SECTOR_VARIANTS
    from positional_regime import research_candidates, VARIANTS as REGIME_VARIANTS
    from positional_structure import structure_candidates, entry_geometry_at_price, VARIANTS as STRUCTURE_VARIANTS

ROOT = Path("public/data")
HORIZONS = (1, 3, 10, 15)
VARIANTS = ("high_roll_high_cost", "early_positioning", "roll_positioning_confluence")


def number(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def change(now, prev):
    return 100 * (now / prev - 1) if prev and prev > 0 else None


def quartile(values):
    values = sorted(values)
    return values[math.ceil(len(values) * .75) - 1] if len(values) >= 5 else None


def futures_snapshot(rows, day, cash_spots=None):
    grouped = defaultdict(list)
    for row in rows:
        if row.get("tradeDate") == day and row.get("instrumentType") in ("STF", "FUTSTK"):
            grouped[row["symbol"]].append(row)
    result = {}
    for symbol, raw in grouped.items():
        a = sorted((r for r in raw if r.get("expiryDate", "") >= day), key=lambda r: r["expiryDate"])
        if len(a) < 2 or len({r["expiryDate"] for r in a}) != len(a):
            continue
        oi = [number(r.get("openInterest")) for r in a]
        delta = [number(r.get("changeOpenInterest")) for r in a]
        vol = [number(r.get("volume")) for r in a]
        price = [number(r.get("futuresClose")) for r in a]
        spot = number(a[0].get("spotClose"))
        if not spot or spot <= 0:
            spot = (cash_spots or {}).get(symbol)
        if any(v is None for v in oi + delta + vol + price) or not spot or spot <= 0:
            continue
        if any(o < 0 or o-d < 0 for o, d in zip(oi, delta)) or any(v < 0 for v in vol) or any(v <= 0 for v in price):
            continue
        if oi[0] <= 0 or oi[1] <= 0 or sum(oi)-sum(delta) <= 0:
            continue
        result[symbol] = dict(expiry=a[0]["expiryDate"], expiry_set=tuple(r["expiryDate"] for r in a), futures_reference=price[0], next_expiry=a[1]["expiryDate"], next_futures_reference=price[1], oi=sum(oi),
            contract_oi={r["expiryDate"]:dict(oi=o,delta=d,lot=number(r.get("lotSize"))) for r,o,d in zip(a,oi,delta)},
            oi_pct=100*sum(delta)/(sum(oi)-sum(delta)), near_delta=delta[0],
            deferred_delta=sum(delta[1:]), volume=sum(vol),
            roll=100*oi[1]/(oi[0]+oi[1]), full_roll=100*sum(oi[1:])/sum(oi),
            cost=100*(price[1]/price[0]-1), basis=100*(price[0]/spot-1))
    return result


def cash_snapshot(rows, day, symbols):
    out, duplicates, seen = {}, set(), set()
    for row in rows:
        s = row.get("symbol")
        if s not in symbols or row.get("series") != "EQ" or row.get("tradeDate") != day:
            continue
        if s in seen:
            duplicates.add(s)
        seen.add(s)
        p = number(row.get("closePrice"))
        if p is None or p <= 0:
            continue
        out[s] = dict(close=p, open=number(row.get("openPrice")), high=number(row.get("highPrice")), low=number(row.get("lowPrice")), volume=number(row.get("tradedQuantity")),
            delivery=number(row.get("deliveryQuantity")) if row.get("deliveryQuantityStatus") == "AVAILABLE" else None)
    return {s: r for s, r in out.items() if s not in duplicates}


def candidates(current, previous, cash, past):
    """All input dates end at signal day; past excludes today's observations."""
    rt = quartile([r["roll"] for r in current.values()])
    ct = quartile([r["cost"] for r in current.values() if r["cost"] > 0])
    for s, r in current.items():
        if s not in cash:
            continue
        baseline = rt is not None and ct is not None and r["roll"] >= rt and r["cost"] >= ct
        if baseline:
            yield s, VARIANTS[0]
        old = previous.get(s)
        hist = [d.get(s) for d in past]
        if old is None or old["expiry"] != r["expiry"] or len(hist) != 20 or any(x is None for x in hist):
            continue
        c = cash[s]
        vols = [x["volume"] for x in hist]
        deliveries = [x["delivery"] for x in hist]
        if any(x is None or x <= 0 for x in vols+deliveries) or not c["volume"] or not c["delivery"]:
            continue
        p = c["close"]
        prev = hist[-1]["close"]
        ret = change(p, prev)
        hi5 = max(x["close"] for x in hist[-5:])
        lo5 = min(x["close"] for x in hist[-5:])
        hi20 = max(x["close"] for x in hist)
        migration = r["near_delta"] < 0 < r["deferred_delta"]
        # Experimental early entry hypothesis: price advancing but not chasing,
        # meaningful total OI, participation, near-term consolidation and basis.
        qualifies = (0.25 <= ret <= 3 and r["oi_pct"] >= .5 and not migration
            and r["basis"] >= old["basis"] and c["volume"] >= 1.2*median(vols)
            and c["delivery"] >= 1.1*median(deliveries)
            and 100*(hi5/lo5-1) <= 6 and p >= .98*hi5 and p <= 1.03*hi20)
        if qualifies:
            yield s, VARIANTS[1]
            if baseline:
                yield s, VARIANTS[2]


def evaluate(closes, cost_pct=.3, stop_pct=2, target_pct=4):
    """16 closes: entry, then 15 observations. Stop/target fill at observed close only."""
    if len(closes) != 16 or any(p is None or p <= 0 for p in closes):
        return None
    entry = closes[0]
    ret = [100*(p/entry-1) for p in closes[1:]]
    exit_day = 15
    reason = "time"
    for i, value in enumerate(ret, 1):
        if value <= -stop_pct or value >= target_pct:
            exit_day, reason = i, "stop_close" if value <= -stop_pct else "target_close"
            break
    return dict(**{f"r{h}": ret[h-1]-cost_pct for h in HORIZONS},
        mae=min(0, *ret), mfe=max(0, *ret), gross_r15=ret[-1],
        exit_day=exit_day, exit_reason=reason, exit_net=ret[exit_day-1]-cost_pct,
        large_jump=any(abs(change(b,a)) >= 25 for a,b in zip(closes, closes[1:])),
        **path_quality(ret))


def summarize(rows):
    if not rows:
        return {"trades": 0}
    return dict(trades=len(rows), distinct_symbols=len({r["symbol"] for r in rows}),
        distinct_signal_dates=len({r["signal_date"] for r in rows}),
        **{f"mean_net_{h}": mean(r[f"r{h}"] for r in rows) for h in HORIZONS},
        **{f"win_net_{h}_pct": 100*mean(r[f"r{h}"] > 0 for r in rows) for h in HORIZONS},
        mean_mae=mean(r["mae"] for r in rows), mean_mfe=mean(r["mfe"] for r in rows),
        adverse_2_pct=100*mean(r["mae"] <= -2 for r in rows),
        mean_exit_net=mean(r["exit_net"] for r in rows),
        close_stop_count=sum(r["exit_reason"] == "stop_close" for r in rows),
        close_target_count=sum(r["exit_reason"] == "target_close" for r in rows),
        large_jump_count=sum(r["large_jump"] for r in rows))


def load(root):
    fo = root / "nse-fo-history"
    index = json.loads((fo / "index.json").read_text())
    items = sorted(index["dates"], key=lambda r:r["marketDate"])
    days = [r["marketDate"] for r in items]
    if len(set(days)) != len(days):
        raise ValueError("Duplicate session dates")
    futures, cash, missing = [], [], []
    symbols = set()
    for item in items:
        payload = json.loads((fo / item["path"]).read_text())
        if payload["marketDate"] != item["marketDate"]:
            raise ValueError("Futures archive date mismatch")
        symbols.update(row.get("symbol") for row in payload["rows"]
                       if row.get("instrumentType") in ("STF", "FUTSTK"))
    for item in items:
        day = item["marketDate"]
        payload = json.loads((fo / item["path"]).read_text())
        if payload["marketDate"] != day:
            raise ValueError("Futures archive date mismatch")
        path = root / "nse-cash-delivery" / (day+".json")
        if not path.exists():
            snapshot = {}
            missing.append(day)
        else:
            cash_payload = json.loads(path.read_text())
            if cash_payload["marketDate"] != day:
                raise ValueError("Cash archive date mismatch")
            snapshot = cash_snapshot(cash_payload["rows"], day, symbols)
        # Legacy FO reports often do not contain an underlying price. Use
        # only the same-session EQ cash close, never forward fill.
        cash_spots = {symbol: row["close"] for symbol, row in snapshot.items()}
        futures.append(futures_snapshot(payload["rows"], day, cash_spots))
        cash.append(snapshot)
    return days, futures, cash, missing


def run(root=ROOT, cost_pct=.3, stop_pct=2, target_pct=4):
    days, futures, cash, missing = load(root)
    n = len(days)
    boundaries = (int(n*.6), int(n*.8), n)
    splits = ((0,boundaries[0]),(boundaries[0],boundaries[1]),(boundaries[1],n))
    report = {"research_only": True, "entry": "next session EQ cash close proxy",
        "cost_pct_roundtrip":cost_pct, "stop_close_pct":stop_pct, "target_close_pct":target_pct,
        "sessions":n,"first_date":days[0],"last_date":days[-1],"missing_cash_dates":missing,
        "usable_futures_sessions":sum(bool(x) for x in futures),
        "usable_futures_symbol_days":sum(len(x) for x in futures),
        "cash_ohlc_symbol_days":sum(bar_valid(row) for snapshot in cash for row in snapshot.values()),
        "cash_symbol_days":sum(len(snapshot) for snapshot in cash),
        "execution_model":"Separate next-open OHLC simulation; conservative stop-first on ambiguous bars; gap veto 1%; early failure day 3 exits next open.",
        "limitations":["Unadjusted cash closes; corporate actions not independently reconciled.",
            "Close proxy and separate OHLC model are distinct. Missing OHLC is never synthesized; OHLC cannot establish actual fills or intraday event ordering.",
            "Signal observations not a capital-constrained portfolio. Thresholds are research hypotheses; no probability calibration.",
            "Missing forward paths are counted as censored, not wins. Fixed 16-session non-overlap per symbol and variant."],
        "splits":{}}
    all_variants = VARIANTS + REGIME_VARIANTS + STRUCTURE_VARIANTS + OPTION_VARIANTS + VOLATILITY_VARIANTS + ACCUMULATION_VARIANTS + SECTOR_VARIANTS + RANK_VARIANTS
    option_days=[]
    for i,day in enumerate(days):
        path=root / "nse-options-history" / (day+".json")
        if not path.exists():
            option_days.append(None)
            continue
        payload=json.loads(path.read_text())
        if payload["marketDate"]!=day:
            raise ValueError("Options archive date mismatch")
        snapshot=option_snapshot(payload["rows"],day,cash[i],futures[i])
        realized_context(snapshot,cash[i],cash[max(0,i-20):i])
        option_days.append(snapshot)
    report["archive_integrity"]=archive_audit(days,cash,futures,option_days)
    action_report,accepted_actions=reconcile(report["archive_integrity"]["events"],load_actions())
    report["corporate_action_research"]=action_report
    report["futures_oi_integrity"]=oi_integrity_audit(days,futures,load_actions(),report["archive_integrity"]["events"])
    report["common_expiry_oi_research"]=common_oi_audit(days,futures,report["archive_integrity"]["events"])
    report["advanced_rollover_research"]=rollover_research(days,cash,futures,accepted_actions,report["archive_integrity"]["events"],cost_pct)
    action_report["signal_price_structure_diagnostics"]=structure_diagnostics(days,cash,futures,accepted_actions,cost_pct)
    action_report["cash_participation_diagnostics"]=participation_diagnostics(days,cash,futures,accepted_actions)
    adjusted_outcomes={v:[] for v in all_variants}
    report["volatility_coverage"]={
        "model_symbol_days":sum(bool(x.get("volatility_model")) for d in option_days if d for x in d.values()),
        "skew_symbol_days":sum(x.get("volatility_model",{}).get("wing_skew_vol_points") is not None for d in option_days if d for x in d.values()),
        "term_structure_symbol_days":sum(x.get("iv_term_slope_vol_points") is not None for d in option_days if d for x in d.values()),
        "realized_context_symbol_days":sum("realized_vol_20_pct" in x for d in option_days if d for x in d.values()),
        "wall_migration_symbol_days":sum("call_wall_shift_pct" in x for d in option_days if d for x in d.values()),
        "model":"Black-76 European, futures settlement reference, constant 6% annual rate hypothesis",
        "limitations":"Model estimates from EOD prices; non-synchronous closes and stale settlement can affect results. Unsigned gamma concentration is not dealer exposure."
    }
    report["options_coverage"]={"archived_sessions":sum(x is not None for x in option_days),
        "usable_sessions":sum(bool(x) for x in option_days),
        "usable_symbol_days":sum(len(x) for x in option_days if x is not None),
        "status":"AVAILABLE_FOR_RESEARCH" if any(option_days) else "MISSING_OR_INSUFFICIENT",
        "limitations":"Matched nearest futures expiry; paired strikes within 5% of spot; no buyer/seller attribution or intraday flow."}
    sector_days={}
    for day in days:
        path=root / "nse-sector-history" / (day+".json")
        if not path.exists():
            continue
        payload=json.loads(path.read_text())
        if payload.get("marketDate")!=day or payload.get("asOf")!=day or not isinstance(payload.get("membership"),dict):
            raise ValueError("Invalid point-in-time sector membership: "+day)
        sector_days[day]=payload["membership"]
    dated_membership_count=len(sector_days)
    observed=observed_memberships(root,days)
    observed_only={day:m for day,m in observed.items() if day not in sector_days}
    sector_days.update(observed_only)
    report["early_accumulation_timing_research"]=early_accumulation_research(
        days,cash,futures,accepted_actions,report["archive_integrity"]["events"],cost_pct,
        memberships=sector_days,option_days=option_days)
    report["early_accumulation_timing_research"]["sector_coverage"].update(
        archived_membership_sessions=dated_membership_count,observed_proxy_membership_sessions=len(observed_only))
    report["chronological_data_coverage"]={}
    for label,(start,end) in zip(("development","validation","holdout"),splits):
        # A complete 15-session next-close outcome requires 16 forward bars.
        # Report only signal dates eligible for the accumulation timing study,
        # independently of whether a model actually fires.
        eligible=range(max(25,start),max(max(25,start),end-16))
        ids=list(eligible)
        stock_days=sum(len(futures[i]) for i in ids)
        cash_matches=sum(sum(s in cash[i] and bar_valid(cash[i][s]) for s in futures[i]) for i in ids)
        option_matches=sum(len(set(futures[i])&set(option_days[i] or {})) for i in ids)
        sector_matches=sum(len(set(futures[i])&set(sector_days.get(days[i],{}))) for i in ids)
        report["chronological_data_coverage"][label]=dict(
            signal_eligible_sessions=len(ids),futures_stock_days=stock_days,
            first_signal_date=days[ids[0]] if ids else None,last_signal_date=days[ids[-1]] if ids else None,
            matched_cash_ohlc_stock_days=cash_matches,
            matched_option_stock_days=option_matches,matched_sector_stock_days=sector_matches,
            option_signal_sessions=sum(bool(set(futures[i])&set(option_days[i] or {})) for i in ids),
            sector_signal_sessions=sum(bool(set(futures[i])&set(sector_days.get(days[i],{}))) for i in ids),
            joint_options_sector_signal_sessions=sum(bool(set(futures[i])&set(option_days[i] or {})&set(sector_days.get(days[i],{}))) for i in ids),
            matched_joint_options_sector_stock_days=sum(len(set(futures[i])&set(option_days[i] or {})&set(sector_days.get(days[i],{}))) for i in ids),
            coverage_basis="SIGNAL_DATE_MATCH_ONLY_NOT_FORWARD_EXECUTION")

    sector_report={"archived_membership_sessions":dated_membership_count,
        "observed_proxy_membership_sessions":len(observed_only),
        "observed_proxy_policy":"Latest observation known by signal close; maximum seven calendar days carry-forward. Not official historical effective membership.",
        "status":"MISSING_POINT_IN_TIME_MEMBERSHIP" if not sector_days else "RESEARCH_ONLY",
        "historical_splits":{},
        "limitations":"Stock-cohort median returns, not index returns or verified fund flows. Overlapping sector outcomes are descriptive and not independent. Raw close paths are unadjusted."}
    # Latest current-constituent diagnostic only. Never backfill memberships.
    current_file=root / "nifty50-constituents.json"
    if current_file.exists():
        current_payload=json.loads(current_file.read_text())
        current_map={x["symbol"]:x["sector"] for x in current_payload.get("stocks",[]) if x.get("symbol") and x.get("sector")}
        latest,_=sector_snapshot(current_map,cash[-26:],futures[-6:],min_members=3)
        sector_report["current_constituent_preview"]={
            "market_date":days[-1],"membership_updated_at":current_payload.get("updatedAt"),
            "scope":"Current NIFTY50 constituent STOCKS only, not full sector universe or historical membership",
            "benchmark":"All eligible F&O stocks; equal-stock median",
            "mapped_stocks":len(current_map),"eligible_sectors":len(latest),
            "sectors":latest,"research_only":True}
    requested_roll_days={days[j] for i,d in enumerate(days) if d in sector_days and i>=5 for j in (i-5,i)}
    historical_rollovers=rollover_profiles(days,futures,report['archive_integrity']['events'],requested_roll_days) if requested_roll_days else {}
    sector_rollover_splits={}
    stock_rollover_splits={}
    leadlag_splits={}
    accumulation_coverage=defaultdict(int)
    report["accumulation_research"]={"scope":"Individual stock daily EOD; 10/15 session horizons",
        "sector_archived_sessions":len(sector_days),
        "sector_status":"AVAILABLE_FOR_RESEARCH" if sector_days else "MISSING_POINT_IN_TIME_MEMBERSHIP",
        "limitations":"Delivery and OI are unsigned participation proxies; turnover is close times quantity, not exact traded value; five-session blocks are not calendar weeks. Sector peers exclude the stock itself."}
    pooled={v:[] for v in all_variants}
    report["structure_research"] = "Exploratory 60-session prior pivot geometry. Close-only levels are proxies. Next-close entry-zone diagnostics are descriptive, not executable fills. Separate OHLC geometry simulation uses frozen signal-day invalidation and resistance."
    report["regime_research"] = "Exploratory ablations of early positioning, using point-in-time futures-stock breadth (not NSE index). Previously inspected holdout is not fresh independent validation for these variants."
    report["portfolio_research"]={}
    report["portfolio_cost_sensitivity"]={}
    portfolio_variants=VARIANTS+RANK_VARIANTS
    discontinuities={(e["symbol"],e["date"]) for e in report["archive_integrity"]["events"]}
    for label,(start,end) in zip(("development","validation","holdout"), splits):
        portfolio_signals={v:[] for v in portfolio_variants}
        trades={v:[] for v in all_variants}
        censored=defaultdict(int)
        overlap=defaultdict(int)
        execution={v:[] for v in all_variants}
        execution_status={v:defaultdict(int) for v in all_variants}
        geometry_status={v:defaultdict(int) for v in STRUCTURE_VARIANTS + RANK_VARIANTS}
        geometry_source={v:defaultdict(int) for v in STRUCTURE_VARIANTS + RANK_VARIANTS}
        geometry_execution={v:[] for v in STRUCTURE_VARIANTS + RANK_VARIANTS}
        geometry_execution_status={v:defaultdict(int) for v in STRUCTURE_VARIANTS + RANK_VARIANTS}
        blocked={}
        sector_outcomes=[]
        sector_rollover_outcomes=[]
        stock_rollover_outcomes=[]
        stock_rollover_counts=defaultdict(int)
        stock_rollover_blocked={}
        sector_censored=0
        sector_evaluated=0
        for i in range(max(20,start),end-16):
            base = list(candidates(futures[i],futures[i-1],cash[i],cash[i-20:i]))
            early = {symbol for symbol, variant in base if variant == VARIANTS[1]}
            extra = list(research_candidates(futures[i],cash[i],futures[i-2:i],cash[i-20:i],early))
            rollover = {symbol for symbol, variant in base if variant == VARIANTS[0]}
            structures = list(structure_candidates(futures[i],cash[i],cash[max(0,i-60):i],early,rollover,cost_pct))
            geometry = {(symbol,variant):g for symbol,variant,g in structures}
            options=list(option_candidates(option_days[i] or {},futures[i],cash[i],cash[i-1]))
            vol=list(volatility_candidates(option_days[i] or {},option_days[i-1] or {},futures[i],cash[i],cash[i-1]))
            accum,coverage=accumulation_candidates(futures[i],cash[i],futures[i-5:i],
                cash[max(0,i-25):i],sector_days.get(days[i]))
            for k,v in coverage.items():
                accumulation_coverage[k]+=v
            accumulation_coverage["evaluated_sessions"]+=1
            rotations=[]
            ranked=[]
            if days[i] in sector_days:
                sectors,features=sector_snapshot(sector_days[days[i]],cash[max(0,i-25):i+1],futures[i-5:i+1])
                rotations=list(sector_candidates(sectors,features))
                roll_sector=aggregate_rollover(sectors,features,historical_rollovers.get(days[i],{}),historical_rollovers.get(days[i-5],{}))
                persistent=persistence(sectors,features,cash[max(0,i-20):i+1])
                ranking=rank_stocks(sectors,features,cash[max(0,i-60):i+1],option_days[i] or {},cost_pct)
                ranked=list(ranked_candidates(ranking))
                stock_overlay=rollover_overlay(ranking,roll_sector,historical_rollovers.get(days[i],{}),historical_rollovers.get(days[i-5],{}),days[max(0,i-10):i+1],futures[max(0,i-10):i+1],report["archive_integrity"]["events"])
                for rr in stock_overlay["sectors"].values():
                    for item in rr:
                        stock_rollover_counts[item["status"]]+=1
                    eligible=next((item for item in rr if item["status"]=="ROLLOVER_CONFLUENCE_WATCH"),None)
                    if not eligible:continue
                    symbol=eligible["symbol"]
                    if stock_rollover_blocked.get(symbol,-1)>=i:
                        stock_rollover_counts["overlap_skipped"]+=1
                        continue
                    stock_rollover_blocked[symbol]=i+16
                    prices=[d.get(symbol,{}).get("close") for d in cash[i+1:i+17]]
                    normalized,_=adjusted_path(symbol,days[i+1:i+17],prices,accepted_actions)
                    if normalized is None:
                        stock_rollover_counts["missing_forward_path"]+=1
                        continue
                    value=evaluate(normalized,cost_pct,stop_pct,target_pct)
                    if value is not None:stock_rollover_outcomes.append(dict(value,symbol=symbol,signal_date=days[i],last_date=days[i+16]))
                geometry.update({(s,v):g for s,v,g in ranked})
                sector_evaluated+=bool(sectors)
                for name,x in sectors.items():
                    a=forward_outcome(x,features,cash[i+1],cash[i+11],cash[i+1:i+12])
                    b=forward_outcome(x,features,cash[i+1],cash[i+16],cash[i+1:i+17])
                    if a is None or b is None:
                        sector_censored+=1
                        continue
                    rx=roll_sector["sectors"].get(name,{})
                    if rx.get("status")=="RESEARCH_ONLY":
                        sector_rollover_outcomes.append(dict(session=i,sector=name,watch=rx["rotation_watch"],relative10=a["relative_return"],relative15=b["relative_return"]))
                    sector_outcomes.append(dict(date=days[i],session=i,sector=name,phase=x["phase"],persistence_state=persistent.get(name,{}).get("state"),relative5=x["relative"][5],acceleration=x["acceleration"],
                        relative10=a["relative_return"],relative15=b["relative_return"]))
            for symbol,variant in base + extra + [(s,v) for s,v,_ in structures] + options + vol + accum + rotations + [(s,v) for s,v,_ in ranked]:
                key=(symbol,variant)
                if variant in portfolio_signals:
                    portfolio_signals[variant].append(dict(symbol=symbol,signal_date=days[i]))
                if blocked.get(key,-1)>=i:
                    overlap[variant]+=1
                    continue
                blocked[key]=i+16
                closes=[cash[j].get(symbol,{}).get("close") for j in range(i+1,i+17)]
                bars=[cash[j].get(symbol) for j in range(i+1,i+16)]
                fill=simulate(cash[i][symbol]["close"],bars,stop_pct,target_pct,cost_pct=cost_pct)
                execution_status[variant][fill["status"]]+=1
                if fill["status"]=="completed":
                    execution[variant].append(fill)
                if key in geometry:
                    g=geometry[key]
                    geometry_source[variant][g["source"]]+=1
                    geometry_status[variant][entry_geometry_at_price(g,closes[0],cost_pct)]+=1
                    if not bar_valid(bars[0]):
                        geometry_execution_status[variant]["missing_ohlc"]+=1
                    else:
                        entry=bars[0]["open"]
                        status=entry_geometry_at_price(g,entry,cost_pct)
                        if status!="VALID":
                            geometry_execution_status[variant][status]+=1
                        else:
                            stop=100*(entry-g["invalidation"])/entry
                            target=100*(g["resistance"]-entry)/entry
                            actual=simulate(g["reference"],bars,stop,target,cost_pct=cost_pct)
                            geometry_execution_status[variant][actual["status"]]+=1
                            if actual["status"]=="completed":
                                geometry_execution[variant].append(actual)
                result=evaluate(closes,cost_pct,stop_pct,target_pct)
                if result is None:
                    censored[variant]+=1
                    continue
                adjusted,applied=adjusted_path(symbol,days[i+1:i+17],closes,accepted_actions)
                adjusted_result=evaluate(adjusted,cost_pct,stop_pct,target_pct) if adjusted else None
                if adjusted_result is not None:
                    adjusted_outcomes[variant].append(dict(raw_r15=result["r15"],adjusted_r15=adjusted_result["r15"],adjusted_large_jump=adjusted_result["large_jump"],action_count=len(applied)))
                prior=[cash[j].get(symbol,{}).get("close") for j in range(i-20,i+1)]
                result["exit_policies"]=exit_paths(closes,prior,cost_pct)
                trades[variant].append(dict(symbol=symbol,signal_date=days[i],
                    entry_date=days[i+1],last_date=days[i+16],**result))
        report["portfolio_research"][label]={v:{
            str(h):portfolio_simulate(days[start:end],cash[start:end],portfolio_signals[v],
                memberships=sector_days,actions=accepted_actions,discontinuities=discontinuities,
                holding=h,cost_pct=cost_pct,stop_pct=stop_pct,target_pct=target_pct)
            for h in (10,15)} for v in portfolio_variants}
        report["portfolio_cost_sensitivity"][label]={v:{
            str(h):portfolio_stress(days[start:end],cash[start:end],portfolio_signals[v],
                report["portfolio_research"][label][v][str(h)],base_cost=cost_pct,
                memberships=sector_days,actions=accepted_actions,discontinuities=discontinuities,
                holding=h,stop_pct=stop_pct,target_pct=target_pct)
            for h in (10,15)} for v in portfolio_variants}
        leadlag_splits[label]=sector_outcomes
        sector_rollover_splits[label]=summarize_rollover(sector_rollover_outcomes)
        stock_rollover_splits[label]=dict(counts=dict(stock_rollover_counts),summary=summarize(stock_rollover_outcomes),production_certified=False)
        sector_report["historical_splits"][label]={"evaluated_sessions":sector_evaluated,"censored":sector_censored,"phase_outcomes":summarize_outcomes(sector_outcomes)}
        for v in all_variants:
            pooled[v].extend(trades[v])
        report["splits"][label]={"from":days[start],"to":days[end-1],
            "variants":{v:dict(**summarize(trades[v]),censored=censored[v],
                overlapping_skipped=overlap[v]) for v in all_variants},
            "ohlc_execution":{v:dict(status_counts=dict(execution_status[v]),
                completed=len(execution[v]),
                mean_net=mean(x["net_return"] for x in execution[v]) if execution[v] else None,
                win_pct=100*mean(x["net_return"]>0 for x in execution[v]) if execution[v] else None,
                mean_known_mae=mean(x["known_mae_lower_bound"] for x in execution[v]) if execution[v] else None,
                ambiguous_bars=sum(x["ambiguous_bar"] for x in execution[v])) for v in all_variants},
            "structure_geometry":{v:dict(level_sources=dict(geometry_source[v]),
                next_close_diagnostics=dict(geometry_status[v]),
                ohlc_status=dict(geometry_execution_status[v]),
                completed=len(geometry_execution[v]),
                mean_net=mean(x["net_return"] for x in geometry_execution[v]) if geometry_execution[v] else None,
                win_pct=100*mean(x["net_return"]>0 for x in geometry_execution[v]) if geometry_execution[v] else None) for v in STRUCTURE_VARIANTS + RANK_VARIANTS}}
    sector_report["rollover_research"]=sector_rollover_splits
    sector_report["stock_rollover_confluence"]=stock_rollover_splits
    sector_report["leadlag_research"]=sector_leadlag_report(leadlag_splits)
    sector_report["persistence_research"]={k:summarize_persistence(v) for k,v in leadlag_splits.items()}
    sector_report["probability_research"]=calibration([r for rows in leadlag_splits.values() for r in rows])
    report["sector_rotation_research"]=sector_report
    report["accumulation_research"]["coverage"]=dict(accumulation_coverage)
    report["statistical_research"]=research_report(days,pooled,cost_pct)
    report["corporate_action_research"]["forward_close_diagnostics"]={v:summarize_actions(rows) for v,rows in adjusted_outcomes.items()}
    report["adjusted_strategy_comparison"]=compare_adjusted(days,cash,futures,accepted_actions,action_report["events"],cost_pct)
    report["unreconciled_price_sensitivity"]={v:discontinuity_sensitivity(rows) for v,rows in pooled.items()}
    report["exit_policy_research"]={v:summarize_exits(rows) for v,rows in pooled.items()}
    report["exposure_diagnostics"]={v:exposure_diagnostic(rows) for v,rows in pooled.items()}
    report["exit_policy_limitations"]="Signal-close decisions execute at next observed close; not actual fills. Exposure diagnostic is not a portfolio backtest; complete paths only."
    report["master_confluence_validation"]=master_validation(report)
    return report


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--output",type=Path,default=Path("positional-backtest-report.json"))
    parser.add_argument("--cost-pct",type=float,default=.3)
    args=parser.parse_args()
    if not math.isfinite(args.cost_pct) or args.cost_pct < 0:
        parser.error("cost must be finite and non-negative")
    report=run(args.root,args.cost_pct)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
