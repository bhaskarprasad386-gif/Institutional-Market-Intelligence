"""Join existing NSE cash delivery close history to external adjusted OHLC and benchmark.

Inputs are explicit local CSVs, never guessed from cash archive:
stock CSV: date,symbol,open,high,low,close,adjusted
benchmark CSV: date,close
Only adjusted=True records are eligible. Archive closePrice is unadjusted
and is NOT compared to adjusted close across corporate actions.
"""
import csv
import json
from pathlib import Path

def _read_csv(path, required):
    with open(path,newline="",encoding="utf-8-sig") as handle:
        reader=csv.DictReader(handle)
        if not set(required).issubset(reader.fieldnames or []):
            raise ValueError("Missing columns: "+",".join(sorted(set(required)-set(reader.fieldnames or []))))
        return list(reader)

def join_archive(archive_dir, stock_csv, benchmark_csv, *, symbol,
                 adjustment_source, benchmark_source, min_sessions=75,
                 require_complete_coverage=True):
    if not symbol or not adjustment_source.strip() or not benchmark_source.strip():
        raise ValueError("Symbol and independent data provenance required")
    stocks=_read_csv(stock_csv,("date","symbol","open","high","low","close","adjusted"))
    benchmarks=_read_csv(benchmark_csv,("date","close"))
    bench={}
    for row in benchmarks:
        if row["date"] in bench:
            raise ValueError("Duplicate benchmark date")
        bench[row["date"]]=row["close"]
    stock={}
    for row in stocks:
        if row["symbol"]!=symbol:
            continue
        if row["date"] in stock:
            raise ValueError("Duplicate stock date")
        if row["adjusted"].strip().lower() not in ("true","1","yes"):
            raise ValueError("Unadjusted stock OHLC is ineligible")
        stock[row["date"]]=row
    output=[]
    rejected={"missing_stock":0,"missing_benchmark":0,"missing_archive_symbol":0}
    archive_paths=sorted(Path(archive_dir).glob("????-??-??.json"))
    if not archive_paths:
        raise ValueError("No NSE cash delivery archive found")
    for path in archive_paths:
        d=path.stem
        doc=json.loads(path.read_text(encoding="utf-8"))
        if doc.get("marketDate")!=d or not isinstance(doc.get("rows"),list):
            raise ValueError("Invalid archive file "+path.name)
        matching=[r for r in doc["rows"] if isinstance(r,dict) and r.get("symbol")==symbol and r.get("series")=="EQ"]
        if len(matching)>1:
            raise ValueError("Duplicate symbol in archive "+path.name)
        if not matching:
            rejected["missing_archive_symbol"]+=1
            continue
        if d not in stock:
            rejected["missing_stock"]+=1
            continue
        if d not in bench:
            rejected["missing_benchmark"]+=1
            continue
        row=stock[d]
        output.append({"date":d,"open":row["open"],"high":row["high"],
                       "low":row["low"],"close":row["close"],"benchmark_close":bench[d]})
    from data_quality import validate_eod
    quality=validate_eod(output,adjusted=True,adjustment_source=adjustment_source,
                         benchmark_source=benchmark_source,min_sessions=min_sessions)
    coverage_ok = not require_complete_coverage or not any(rejected.values())
    errors = list(quality.errors)
    if not coverage_ok:
        errors.append("INCOMPLETE_ARCHIVE_COVERAGE")
    return {"eligible":quality.eligible and coverage_ok,"symbol":symbol,
            "rows":output if quality.eligible and coverage_ok else [],
            "quality_errors":errors,"quality_warnings":list(quality.warnings),
            "rejected":rejected,"archive_files":len(archive_paths),
            "adjustment_source":adjustment_source,"benchmark_source":benchmark_source,
            "note":"Adjustment truth and historical universe membership require independent verification."}
