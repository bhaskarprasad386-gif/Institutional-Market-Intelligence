"""Current EOD quality evidence using the same causal gates as historical research."""
try:
    from .positional_early_accumulation import setup
    from .positional_common_oi import common_contract_features
    from .positional_breakout_quality import candle_acceptance,participation_persistence,rollover_cost_alignment
except ImportError:
    from positional_early_accumulation import setup
    from positional_common_oi import common_contract_features
    from positional_breakout_quality import candle_acceptance,participation_persistence,rollover_cost_alignment

def build(days,cash,futures,ranked,rolls,events):
    if len(days)!=len(cash) or len(days)!=len(futures) or days!=sorted(set(days)):
        raise ValueError("Invalid history alignment")
    if len(days)<26:return {}
    boundaries={e["symbol"] for e in events if days[-26]<e["date"]<=days[-1]}
    out={}
    for name,ranking in ranked.items():
        rows={}
        for r in ranking:
            s=r["symbol"]
            if r["status"]!="RESEARCH_ELIGIBLE":continue
            if s in boundaries:
                rows[s]=dict(status="ACTION_BOUNDARY");continue
            history=[x.get(s) for x in cash[-26:]]
            frows=[x.get(s) for x in futures[-6:]]
            g=setup(history)
            f,reason=common_contract_features(frows)
            if not g:
                rows[s]=dict(status="NO_ACCUMULATION_SETUP");continue
            if not f:
                rows[s]=dict(status="COMMON_OI_UNCONFIRMED",oi_reason=reason);continue
            if f["oi_change5_pct"]<2 or f["oi_positive_days"]<3:
                rows[s]=dict(status="COMMON_OI_WEAK");continue
            gates=dict(CANDLE_ACCEPTANCE=candle_acceptance(history,g),
                PARTICIPATION_PERSISTENCE=participation_persistence(history,frows,f),
                ROLLOVER_COST_ALIGNMENT=rollover_cost_alignment([rolls.get(d,{}).get(s) for d in days[-3:]]))
            status=("PASS" if all(v=="PASS" for v in gates.values()) else
                "MISSING_EVIDENCE" if any(v.startswith(("MISSING","INVALID")) for v in gates.values()) else "REJECTED")
            rows[s]=dict(status=status,setup_state=g["state"],gates=gates)
        out[name]=rows
    return out
