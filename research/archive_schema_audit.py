"""Audit actual repository NSE cash archive schema before running RSI backtests.

NSE cash-delivery JSON presently exposes closePrice and delivery, not daily
open/high/low or a benchmark index. Do not invent those missing fields.
"""
import json
from pathlib import Path

REQUIRED_OHLC = ("open", "high", "low", "close")
def audit_archive(root: str | Path, *, max_files: int | None = None) -> dict:
    folder = Path(root)
    paths = sorted(folder.glob("????-??-??.json"))
    if max_files is not None:
        if max_files <= 0:
            raise ValueError("max_files must be positive")
        paths = paths[:max_files]
    if not paths:
        return {"eligible_for_ohlc_backtest":False,"files":0,
                "errors":["NO_ARCHIVE_FILES"]}
    invalid, missing_ohlc, missing_benchmark = [], 0, 0
    sessions = []
    for path in paths:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(doc,dict) or not isinstance(doc.get("rows"),list):
                raise ValueError("rows missing")
            if doc.get("marketDate") != path.stem:
                raise ValueError("marketDate mismatch")
            rows = [x for x in doc["rows"] if isinstance(x,dict) and x.get("series")=="EQ"]
            if not rows:
                raise ValueError("no EQ rows")
            symbols = [x.get("symbol") for x in rows]
            if len(set(symbols)) != len(symbols):
                raise ValueError("duplicate EQ symbols")
            missing_ohlc += sum(not all(k in x and x[k] is not None for k in REQUIRED_OHLC) for x in rows)
            missing_benchmark += sum("benchmark_close" not in x or x["benchmark_close"] is None for x in rows)
            sessions.append(path.stem)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            invalid.append({"file":path.name,"error":str(exc)})
    return {
        "eligible_for_ohlc_backtest":bool(sessions) and not invalid and
            missing_ohlc==0 and missing_benchmark==0,
        "files":len(paths),"valid_sessions":len(sessions),
        "first_session":sessions[0] if sessions else None,
        "last_session":sessions[-1] if sessions else None,
        "rows_missing_ohlc":missing_ohlc,
        "rows_missing_benchmark":missing_benchmark,
        "invalid_files":invalid[:20],
        "errors":(["MISSING_OHLC" ] if missing_ohlc else [])+
                 (["MISSING_BENCHMARK"] if missing_benchmark else [])+
                 (["INVALID_ARCHIVE_FILES"] if invalid else []),
        "note":"Close-only delivery archive cannot support next-open stop/target backtests.",
    }

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("archive",nargs="?",default="public/data/nse-cash-delivery")
    args=p.parse_args()
    print(json.dumps(audit_archive(args.archive),indent=2))
