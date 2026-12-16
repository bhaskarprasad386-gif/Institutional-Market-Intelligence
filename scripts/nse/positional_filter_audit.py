"""Matched weekly sector filters. Diagnostic only, never choose a rule by its outcomes."""
import argparse
import csv
import datetime as dt
import hashlib
import math
from collections import defaultdict
from pathlib import Path

from fetch_positional_indices import atomic
from positional_rsi import WATCH_ENGINES
from replay_positional_parity import TARGETS, finite, flag, iso, key

FILTERS = {"RS20": ("20",), "RS5_RS20": ("5", "20"),
           "RS20_RS60": ("20", "60"), "RS5_RS20_RS60": ("5", "20", "60")}


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return value
    return None


def classify(rs, periods):
    """Only confirmation-time inputs may reach the selection function."""
    values = [number(rs.get(p)) for p in periods]
    if None in values:
        return "unknown"
    return "kept" if all(v > 0 for v in values) else "excluded"


def metrics(rows, limit):
    losses = [r for r in rows if r[1] < -1e-9]
    known = [r for r in rows if r[2] is not None]
    breaches = [r for r in known if r[2] <= -limit + 1e-9]
    return {
        "entries": len(rows),
        "distinctStocks": len({r[3] for r in rows}),
        "distinctConfirmationDates": len({r[4] for r in rows}),
        "hits": sum(r[0] for r in rows),
        "negativeExits": len(losses),
        "negativeExitPct": 100 * len(losses) / len(rows) if rows else None,
        "intradayPathsObserved": len(known),
        "largeLossPaths": len(breaches),
        "largeLossPathPct": 100 * len(breaches) / len(known) if known else None,
        "hitsAfterLargeLoss": sum(r[0] for r in breaches),
        "hitsWithoutLargeLoss": sum(r[0] and r[2] > -limit + 1e-9 for r in known),
        "worstIntradayLossPct": min((r[2] for r in known), default=None),
    }


def outcome(row, horizon, target, asof):
    h = row.get(horizon) or {}
    if not h.get("deadline"):
        return "review"
    if iso(h["deadline"]) > asof:
        return "immature"
    t = h.get("targets", {}).get(target, {})
    hit = t.get("status") == "HIT"
    if not hit and (t.get("status") != "NOT_HIT" or h.get("status") != "MATURED"):
        return "review"
    ret = number(t.get("returnPct") if hit else h.get("lastReturnPct"))
    low = number(t.get("worstIntradayLossPct"))
    if ret is None or (hit and ret + 1e-9 < int(target)):
        return "review"
    if low is not None and (low < -100 or low > min(0, ret) + 1e-9):
        low = None
    return hit, ret, low


def audit(observed, asof, limit=10, *, engines=WATCH_ENGINES, horizons=("sixMonths", "oneYear")):
    iso(asof)
    if number(limit) is None or not 0 < limit <= 100:
        raise ValueError("loss threshold must be in (0,100]")
    result = {"activationAuthorized": False, "lossThresholdPct": limit,
              "scope": "DESCRIPTIVE_SAME_ENTRY_COMPARISON", "strategies": {}}
    for engine in sorted(engines):
        groups = defaultdict(list)
        for k, row in observed.items():
            if k[0] == engine:
                if iso(k[3]) > asof:
                    raise ValueError("confirmation after cutoff")
                groups[k[1], k[3]].append(row)
        reports = result["strategies"][engine] = {}
        for horizon in horizons:
            targets = reports[horizon] = {}
            for target in TARGETS:
                partitions = {name: defaultdict(list) for name in FILTERS}
                counts = {"immature": 0, "review": 0, "conflict": 0}
                baseline = []
                details = []
                for (symbol, date), rows in sorted(groups.items()):
                    outcomes = {outcome(r, horizon, target, asof) for r in rows}
                    signals = {tuple(number((r.get("rs") or {}).get(p)) for p in ("5", "20", "60"))
                               for r in rows}
                    if len(outcomes) != 1 or len(signals) != 1:
                        counts["conflict"] += 1
                        continue
                    value = outcomes.pop()
                    if isinstance(value, str):
                        counts[value] += 1
                        continue
                    value = (*value, symbol, date)
                    baseline.append(value)
                    rs = rows[0].get("rs") or {}
                    detail = {"symbol": symbol, "confirmationDate": date, "hit": value[0],
                              "exitReturnPct": value[1], "lossPct": value[2],
                              "largeLoss": None if value[2] is None else value[2] <= -limit + 1e-9,
                              "rs": {p: number(rs.get(p)) for p in ("5", "20", "60")}, "selection": {}}
                    details.append(detail)
                    for name, periods in FILTERS.items():
                        bucket = classify(rs, periods)
                        detail["selection"][name] = bucket
                        partitions[name][bucket].append((date[:4], value))
                rules = {}
                for name, buckets in partitions.items():
                    years = sorted({year for items in buckets.values() for year, _ in items})
                    def summary(year=None):
                        return {label: metrics([v for y, v in buckets[label] if year is None or y == year], limit)
                                for label in ("kept", "excluded", "unknown")}
                    rules[name] = {**summary(), "byConfirmationYear": {y: summary(y) for y in years}}
                targets[target] = {"totalEvents": len(groups), **counts,
                                   "baseline": metrics(baseline, limit), "rules": rules, "events": details}
    return result


def historical_watch(path, asof):
    """Old CSV supplies only the weekly RSI30 baseline and 365-day paths."""
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for r in csv.DictReader(stream):
            if r["strategy_id"] != "2":
                continue
            k = key("RSI30_WATCH", r["symbol"], r["signal_date"], r["confirmation_date"], r["threshold"])
            entry, end, last = (iso(r[n]) for n in ("entry_date", "deadline", "last_observation"))
            if not (k[4] == 30 and k[2] <= k[3] < entry <= last <= min(end, asof)):
                raise ValueError("invalid legacy entry or cutoff")
            if (dt.date.fromisoformat(end) - dt.date.fromisoformat(entry)).days != 365:
                raise ValueError("expected 365-day horizon")
            if flag(r["mature"]) != (end <= asof):
                raise ValueError("legacy maturity disagrees with cutoff")
            rs = {}
            if r["sector_data_date"] == k[3]:
                for p in ("5", "20", "60"):
                    raw = r["sector_rs" + p].strip()
                    rs[p] = finite(raw) if raw else None
            h = {"deadline": end, "status": "MATURED" if end <= asof else "PENDING", "targets": {}}
            row = rows.setdefault(k, {"rs": rs, "entryDate": entry, "oneYear": h})
            if (row["rs"], row["entryDate"], row["oneYear"]["deadline"]) != (rs, entry, end):
                raise ValueError("inconsistent entry across targets")
            h = row["oneYear"]
            n = r["target_pct"]
            if n not in TARGETS or n in h["targets"]:
                raise ValueError("invalid or duplicate target")
            status = {"WIN": "HIT", "FAILED": "NOT_HIT", "PENDING": "PENDING", "REVIEW": "REVIEW"}[r["status"]]
            if status == "HIT" and not entry <= iso(r["target_date"]) <= last:
                raise ValueError("invalid hit date")
            ret = finite(r["return_pct"]) if r["return_pct"].strip() else None
            if status == "NOT_HIT":
                if "lastReturnPct" in h and h["lastReturnPct"] != ret:
                    raise ValueError("inconsistent deadline returns")
                h["lastReturnPct"] = ret
            h["targets"][n] = {"status": status, "returnPct": ret,
                               "worstIntradayLossPct": finite(r["drawdown_pct"]) if r["drawdown_pct"].strip() else None}
    if not rows or any(set(r["oneYear"]["targets"]) != set(TARGETS) for r in rows.values()):
        raise ValueError("incomplete legacy ledger")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", required=True, type=Path)
    parser.add_argument("--asof", required=True, type=iso)
    parser.add_argument("--loss-pct", type=float, default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if "public" in args.output.resolve().parts or args.output.resolve() == args.ledger.resolve():
        raise SystemExit("choose a private output separate from the ledger")
    report = audit(historical_watch(args.ledger, args.asof), args.asof, args.loss_pct,
                   engines=("RSI30_WATCH",), horizons=("oneYear",))
    report.update(status="UNCERTIFIED_LEGACY_LEDGER", asof=args.asof,
                  sourceSha256=hashlib.sha256(args.ledger.read_bytes()).hexdigest(),
                  lossSource="reported drawdown_pct, not independently reconstructed")
    atomic(args.output, report)
