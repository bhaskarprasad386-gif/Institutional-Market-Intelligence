"""Reproducible positional strategy comparison; no market data is fabricated.

CSV input columns: strategy,symbol,entry_date,exit_date,entry_price,
exit_price,status,adjusted,universe_id. Dates ISO YYYY-MM-DD.
Closed trades only enter realized return metrics. Compare strategies only
when their declared universe_id matches; no forced matching of trade counts.
"""
import csv
import datetime as dt
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Trade:
    strategy: str
    symbol: str
    entry_date: dt.date
    exit_date: dt.date | None
    entry_price: float
    exit_price: float | None
    status: str
    universe_id: str

def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)

def load_trades(path: str | Path) -> list[Trade]:
    result = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        required = {"strategy","symbol","entry_date","exit_date","entry_price",
                    "exit_price","status","adjusted","universe_id"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing required CSV columns")
        for n, row in enumerate(reader, 2):
            if row["adjusted"].strip().lower() not in {"true","false"}:
                raise ValueError(f"Row {n}: adjusted must be true/false")
            if row["adjusted"].strip().lower() != "true":
                continue  # quarantined, not counted as wins
            status = row["status"].strip().upper()
            if status not in {"CLOSED", "OPEN"}:
                raise ValueError(f"Row {n}: invalid status")
            entry = float(row["entry_price"])
            exit_price = float(row["exit_price"]) if row["exit_price"] else None
            exit_date = _date(row["exit_date"]) if row["exit_date"] else None
            if not all([row["strategy"],row["symbol"],row["universe_id"]]):
                raise ValueError(f"Row {n}: missing identity")
            if not math.isfinite(entry) or entry <= 0:
                raise ValueError(f"Row {n}: invalid entry")
            if status == "CLOSED":
                if exit_price is None or not math.isfinite(exit_price) or exit_price <= 0 or exit_date is None:
                    raise ValueError(f"Row {n}: closed trade needs valid exit")
                if exit_date < _date(row["entry_date"]):
                    raise ValueError(f"Row {n}: exit before entry")
            elif exit_price is not None or exit_date is not None:
                raise ValueError(f"Row {n}: open trade cannot have realized exit")
            result.append(Trade(row["strategy"], row["symbol"], _date(row["entry_date"]),
                                exit_date, entry, exit_price, status, row["universe_id"]))
    return result

def evaluate(trades: list[Trade], *, round_trip_cost_pct: float = 0.0) -> dict:
    if not math.isfinite(round_trip_cost_pct) or round_trip_cost_pct < 0:
        raise ValueError("Invalid cost")
    if not trades:
        return {"eligible": False, "reason": "NO_VERIFIED_TRADES"}
    universe_ids = {t.universe_id for t in trades}
    if len(universe_ids) != 1:
        return {"eligible": False, "reason": "MIXED_UNIVERSE"}
    groups = defaultdict(list)
    for t in trades:
        groups[t.strategy].append(t)
    output = {}
    for strategy, rows in sorted(groups.items()):
        closed = [t for t in rows if t.status == "CLOSED"]
        returns = [(t.exit_price / t.entry_price - 1) * 100 - round_trip_cost_pct for t in closed]
        wins = sum(x > 0 for x in returns)
        losses = [-x for x in returns if x < 0]
        gains = [x for x in returns if x > 0]
        output[strategy] = {
            "trades": len(rows), "closed": len(closed), "open_censored": len(rows)-len(closed),
            "win_rate_pct": round(100*wins/len(closed), 2) if closed else None,
            "average_net_return_pct": round(sum(returns)/len(returns), 3) if returns else None,
            "worst_closed_return_pct": round(min(returns), 3) if returns else None,
            "profit_factor": round(sum(gains)/sum(losses), 3) if losses else None,
            "profit_factor_note": "NO_LOSSES_OBSERVED" if not losses else None,
            "sample_warning": len(closed) < 30,
        }
    return {"eligible": True, "universe_id": next(iter(universe_ids)),
            "round_trip_cost_pct": round_trip_cost_pct, "strategies": output,
            "caution": "Trade-level statistics only; not portfolio drawdown or annualized returns."}

def compare_csv(path: str | Path, *, round_trip_cost_pct: float = 0.0) -> dict:
    return evaluate(load_trades(path), round_trip_cost_pct=round_trip_cost_pct)
