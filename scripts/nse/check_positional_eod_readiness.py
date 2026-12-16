#!/usr/bin/env python3
"""Production EOD scanner readiness gate; no backtesting or broker actions."""
import json
import sys
from pathlib import Path

def inspect(snapshot, ledger):
    errors = []
    if snapshot.get("ordersEnabled") is not False or ledger.get("ordersEnabled") is not False:
        errors.append("ORDERS_MUST_REMAIN_OFF")
    if not snapshot.get("marketDate") or snapshot.get("marketDate") != ledger.get("marketDate"):
        errors.append("SNAPSHOT_LEDGER_DATE_MISMATCH")
    rows = snapshot.get("rows")
    if not isinstance(rows, list) or not rows:
        errors.append("NO_SCANNER_ROWS")
        rows = []
    symbols = [r.get("symbol") for r in rows]
    if len(symbols) != len(set(symbols)):
        errors.append("DUPLICATE_SYMBOLS")
    counts = {}
    for r in rows:
        state = r.get("status", "UNKNOWN")
        counts[state] = counts.get(state, 0) + 1
        if state == "SETUP" and not r.get("matches"):
            errors.append("SETUP_WITHOUT_EVIDENCE:" + str(r.get("symbol")))
        if state == "BLOCKED" and r.get("matches"):
            errors.append("BLOCKED_WITH_SIGNALS:" + str(r.get("symbol")))
    if not snapshot.get("eodScreen"):
        errors.append("EOD_SCREEN_MISSING")
    blocked = counts.get("BLOCKED", 0)
    if blocked:
        errors.append("SCANNER_INPUTS_BLOCKED:" + str(blocked))
    if snapshot.get("mode") == "RESEARCH_ONLY" or snapshot.get("activationAuthorized") is not True:
        errors.append("SIGNAL_ACTIVATION_NOT_AUTHORIZED")
    return {"marketDate": snapshot.get("marketDate"), "rows": len(rows),
            "states": counts, "ready": not errors, "errors": errors}

def main():
    root = Path("public/data")
    try:
        snapshot = json.loads((root / "positional-rsi-latest.json").read_text())
        ledger = json.loads((root / "positional-rsi-ledger.json").read_text())
        result = inspect(snapshot, ledger)
    except (OSError, ValueError, TypeError) as exc:
        result = {"ready": False, "errors": ["INPUT_UNAVAILABLE:" + str(exc)]}
    print(json.dumps(result, indent=2))
    return 0 if result["ready"] else 1

if __name__ == "__main__":
    sys.exit(main())
