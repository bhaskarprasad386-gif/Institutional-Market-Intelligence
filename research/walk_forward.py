"""Time-split validation for positional trade research.

Never train or choose thresholds using out-of-sample results. Splits use
entry date; an embargo prevents positions overlapping the test boundary.
This module evaluates already generated trades, not signal generation.
"""
from datetime import date, timedelta
from typing import Sequence
from strategy_comparison import Trade, evaluate

def walk_forward(trades: Sequence[Trade], *, boundaries: Sequence[date],
                 embargo_days: int = 5, round_trip_cost_pct: float = 0.0) -> dict:
    if embargo_days < 0 or not boundaries or list(boundaries) != sorted(set(boundaries)):
        raise ValueError("Boundaries must be sorted unique; embargo nonnegative")
    if len({t.universe_id for t in trades}) > 1:
        raise ValueError("Cannot compare different universes")
    folds = []
    for idx, boundary in enumerate(boundaries):
        train_end = boundary - timedelta(days=embargo_days)
        test_end = boundaries[idx + 1] if idx + 1 < len(boundaries) else None
        train = [t for t in trades if t.entry_date < train_end and
                 t.status == "CLOSED" and t.exit_date is not None and t.exit_date < train_end]
        test = [t for t in trades if t.entry_date >= boundary and
                (test_end is None or t.entry_date < test_end) and
                (t.status == "OPEN" or (t.exit_date is not None and
                 (test_end is None or t.exit_date < test_end)))]
        folds.append({
            "boundary": boundary.isoformat(),
            "test_end_exclusive": test_end.isoformat() if test_end else None,
            "train": evaluate(train, round_trip_cost_pct=round_trip_cost_pct),
            "test": evaluate(test, round_trip_cost_pct=round_trip_cost_pct),
            "train_trades": len(train), "test_trades": len(test),
        })
    return {"embargo_days": embargo_days, "folds": folds,
            "warning": "Do not choose strategy using test folds; no survivorship-bias correction."}
