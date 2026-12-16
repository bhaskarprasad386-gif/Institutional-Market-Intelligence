"""Fail-closed EOD data validation for positional research.

Requires aligned ISO dates, adjusted-price provenance, and finite OHLC.
Does not claim corporate actions are correct merely because adjusted=True.
"""
from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Sequence

@dataclass(frozen=True)
class DataQuality:
    eligible: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    sessions: int

def validate_eod(rows: Sequence[dict], *, adjusted: bool,
                 adjustment_source: str, benchmark_source: str,
                 min_sessions: int = 75, max_gap_days: int = 10) -> DataQuality:
    errors, warnings = [], []
    if not adjusted or not adjustment_source.strip():
        errors.append("ADJUSTMENT_PROVENANCE_MISSING")
    if not benchmark_source.strip():
        errors.append("BENCHMARK_PROVENANCE_MISSING")
    if min_sessions < 1 or max_gap_days < 1:
        raise ValueError("Invalid quality thresholds")
    if len(rows) < min_sessions:
        errors.append("INSUFFICIENT_SESSIONS")
    previous = None
    for i, row in enumerate(rows):
        try:
            d = date.fromisoformat(str(row["date"]))
            values = [float(row[k]) for k in ("open","high","low","close","benchmark_close")]
            o,h,l,c,b = values
            if not all(isfinite(x) for x in values) or min(l,b) <= 0 or not (l <= o <= h and l <= c <= h):
                raise ValueError("bad price")
        except (KeyError,ValueError,TypeError,OverflowError):
            errors.append(f"INVALID_ROW:{i}")
            continue
        if previous is not None:
            if d <= previous:
                errors.append(f"NON_MONOTONIC_DATE:{i}")
            elif (d-previous).days > max_gap_days:
                warnings.append(f"LONG_CALENDAR_GAP:{i}")
        previous = d
    return DataQuality(not errors,tuple(errors),tuple(warnings),len(rows))
