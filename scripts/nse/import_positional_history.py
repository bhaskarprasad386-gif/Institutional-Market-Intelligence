#!/usr/bin/env python3
"""Import supplied yearly NSE CSV ZIPs into a private historical research candidate.

No network requests, no synthetic prices, no automatic source certification.
Only the explicitly supplied universe is retained. Conflicts are quarantined.
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import zipfile
from collections import Counter,defaultdict
from pathlib import Path
from fetch_positional_indices import atomic
from positional_review import validate_calendar,validate_stock,iso
from positional_rsi import positive

def parse_date(value):
    for fmt in ("%d-%b-%y","%d-%b-%Y","%Y-%m-%d","%d-%m-%Y"):
        try:
            return dt.datetime.strptime(value.strip(),fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("invalid date")

def number(value,zero=False):
    v=float(value)
    if not math.isfinite(v) or v<0 or (not zero and v==0):
        raise ValueError("invalid numeric field")
    return v

def hash_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def csv_members(path,required):
    with zipfile.ZipFile(path) as z:
        members=[n for n in z.infolist() if not n.is_dir() and n.filename.lower().endswith(".csv")]
        if not members or len({n.filename for n in members})!=len(members):
            raise ValueError("empty or duplicate archive members: "+path.name)
        for member in sorted(members,key=lambda m:m.filename):
            # Stream without extraction; cap inflated member size.
            if member.file_size>1_000_000_000:
                raise ValueError("oversized CSV member")
            with z.open(member) as raw,io.TextIOWrapper(raw,encoding="utf-8-sig",newline="") as f:
                reader=csv.DictReader(f)
                if not required<=set(reader.fieldnames or []):
                    raise ValueError("unexpected CSV headers: "+member.filename)
                for row in reader:
                    yield row

def put(table,conflicts,key,value):
    if key in conflicts:
        return
    if key in table and table[key]!=value:
        table.pop(key)
        conflicts.add(key)
    else:
        table[key]=value

def cash_row(r,date):
    o,h,l,c=(number(r[k]) for k in ("OPENING PRICE","HIGH PRICE","LOW PRICE","CLOSING PRICE"))
    if not l<=min(o,c)<=max(o,c)<=h:
        raise ValueError("inconsistent OHLC")
    return {"symbol":r["SYMBOL"],"series":"EQ","tradeDate":date,"openPrice":o,
            "highPrice":h,"lowPrice":l,"closePrice":c,"isin":r.get("ISIN","").strip()}

def future_row(r,date):
    expiry=parse_date(r["EXPIRY DT"])
    if expiry<date:
        raise ValueError("expired contract")
    return {"symbol":r["SYMBOL"],"tradeDate":date,"expiryDate":expiry,"instrumentType":"FUTSTK",
            "futuresClose":number(r["CLOSING PRICE"]),"openInterest":number(r["OPEN INT"],zero=True),
            "lotSize":number(r["MARKET LOT"])}

def import_history(root,universe,asof,first=None):
    symbols={s["symbol"] for s in universe}
    if not symbols or len(symbols)!=len(universe):
        raise ValueError("explicit unique research universe required")
    names={"NIFTY 50"}|{s["sectorIndex"].upper() for s in universe if s.get("sectorIndex")}
    cash={}; idx={}; fo={}; bad_cash=set(); bad_idx=set(); bad_fo=set()
    normal={}; other={}; observed=set(); hashes={}; errors=Counter()
    def in_scope(d):
        return d<=asof and (first is None or d>=first)
    for prefix in ("EQUITY","INDEX","FNO"):
        paths=sorted(root.glob(prefix+"_*.zip"))
        if not paths:
            errors["MISSING_"+prefix+"_ARCHIVES"]+=1
        for path in paths:
            hashes[path.name]=hash_file(path)
            required={
                "EQUITY":{"SYMBOL","SERIES","TIMESTAMP","OPENING PRICE","HIGH PRICE","LOW PRICE","CLOSING PRICE","52WEEK HIGH PRICE"},
                "INDEX":{"Date","Index","Close","Open"},
                "FNO":{"INSTRUMENT","SYMBOL","MARKET TYPE","TIMESTAMP","EXPIRY DT","CLOSING PRICE","OPEN INT","MARKET LOT"}
            }[prefix]
            for row in csv_members(path,required):
                try:
                    if prefix=="EQUITY":
                        if row["SERIES"]!="EQ":
                            continue
                        date=parse_date(row["TIMESTAMP"])
                        if not in_scope(date):
                            continue
                        observed.add(date)
                        sym=row["SYMBOL"]
                        if sym not in symbols:
                            continue
                        k=(sym,date)
                        v=cash_row(row,date)
                        # The source has no market-session field. Preserve this
                        # distinction as diagnostic only; never select a conflicting
                        # bar just because 52-week-high is nonzero.
                        try:
                            regular=number(row["52WEEK HIGH PRICE"],zero=True)>0
                        except ValueError:
                            regular=False
                        (normal if regular else other).setdefault(k,0)
                        if regular:
                            normal[k]+=1
                        else:
                            other[k]+=1
                        put(cash,bad_cash,k,v)
                    elif prefix=="INDEX":
                        name=row["Index"].strip().upper()
                        if name not in names:
                            continue
                        date=parse_date(row["Date"])
                        if not in_scope(date):
                            continue
                        v={"close":number(row["Close"])}
                        if name=="NIFTY 50":
                            try:
                                v["open"]=number(row["Open"])
                            except ValueError:
                                v["open"]=None
                        put(idx,bad_idx,(name,date),v)
                    else:
                        if row["INSTRUMENT"]!="FUTSTK" or row["MARKET TYPE"]!="N" or row["SYMBOL"] not in symbols:
                            continue
                        date=parse_date(row["TIMESTAMP"])
                        if not in_scope(date):
                            continue
                        v=future_row(row,date)
                        put(fo,bad_fo,(v["symbol"],date,v["expiryDate"]),v)
                except (ValueError,TypeError,KeyError):
                    errors[prefix+"_INVALID_ROWS"]+=1
    history={s:[] for s in sorted(symbols)}
    for (s,d),v in sorted(cash.items()):
        history[s].append(v)
    indices=defaultdict(dict); opens={}
    for (name,d),v in sorted(idx.items()):
        indices[name][d]=v["close"]
        if name=="NIFTY 50" and v.get("open") is not None:
            opens[d]=v["open"]
    futures=defaultdict(list)
    # Do not silently choose a farther contract when a nearer contract was quarantined.
    blocked_pairs={(s,d) for s,d,_ in bad_fo}
    for (s,d,_),v in sorted(fo.items()):
        if (s,d) not in blocked_pairs:
            futures[d].append(v)
    coverage={"cashSessions":len(observed),"benchmarkSessions":len(indices.get("NIFTY 50",{})),
              "futuresSessions":len(futures),"cashRows":len(cash),"indexRows":len(idx),"futuresRows":len(fo),
              "cashConflicts":[list(k) for k in sorted(bad_cash)],
              "indexConflicts":[list(k) for k in sorted(bad_idx)],
              "futuresConflicts":[list(k) for k in sorted(bad_fo)],
              "duplicateCashWithMixed52WeekMarkers":[list(k) for k in sorted(normal.keys()&other.keys())],
              "invalidRows":dict(errors),"firstObserved":min(observed,default=None),"lastObserved":max(observed,default=None)}
    return {"schemaVersion":1,"status":"SOURCE_CANDIDATE_ONLY","activationAuthorized":False,"ordersEnabled":False,
            "universeMode":"FIXED_RESEARCH_UNIVERSE","stocks":universe,"asof":asof,"observedCashSessions":sorted(observed),
            "history":history,"indices":dict(indices),"benchmarkOpens":opens,"futures":dict(futures),
            "sourceHashes":hashes,"coverage":coverage}

def prepare(candidate,manifest,start):
    """An explicit reviewed manifest is mandatory; observed dates are not a calendar."""
    if candidate.get("status")!="SOURCE_CANDIDATE_ONLY" or candidate.get("activationAuthorized") is not False:
        raise ValueError("invalid candidate")
    asof=candidate["asof"]
    sessions=validate_calendar(manifest,candidate["observedCashSessions"],asof)
    if start not in sessions or start<min(candidate["observedCashSessions"]) or start>asof:
        raise ValueError("research start outside source scope")
    reviews={}
    for stock in candidate["stocks"]:
        sym=stock["symbol"]
        r=validate_stock(manifest["stocks"].get(sym),asof)
        if not r:
            raise ValueError("review missing: "+sym)
        if r["sectorIndex"]!=stock.get("sectorIndex","").upper():
            raise ValueError("sector mapping conflict: "+sym)
        reviews[sym]=r
    # Preserve gaps as gaps. The scanner rejects incomplete inputs.
    from positional_rsi import completed_week_dates
    warmup=len(completed_week_dates(sessions,(dt.date.fromisoformat(start)-dt.timedelta(days=1)).isoformat()))
    coverage={**candidate["coverage"],"calendarWarmupWeeks":warmup,
              "benchmarkMissingSessions":[d for d in sessions if min(candidate["observedCashSessions"])<=d<=asof and d not in candidate["indices"].get("NIFTY 50",{})]}
    return {**candidate,"status":"REVIEW_MANIFEST_ATTACHED_RESEARCH_ONLY","sessions":sessions,
            "calendarVerifiedThrough":manifest["calendarVerifiedThrough"],"requestedFrom":start,
            "review":reviews,"coverage":coverage}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--universe",required=True,type=Path)
    p.add_argument("--asof",required=True,type=iso)
    p.add_argument("--source-from",type=iso)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--review",type=Path)
    p.add_argument("--from",dest="start",type=iso)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:
        raise SystemExit("Historical research inputs must stay private")
    if bool(a.review)!=bool(a.start):
        raise SystemExit("--review and --from must be supplied together")
    universe=json.loads(a.universe.read_text(encoding="utf-8"))
    result=import_history(a.root,universe,a.asof,a.source_from)
    result["sourceHashes"]["universe"]=hash_file(a.universe)
    if a.review:
        result=prepare(result,json.loads(a.review.read_text(encoding="utf-8")),a.start)
        result["sourceHashes"]["review"]=hash_file(a.review)
    atomic(a.output,result)
    print(json.dumps({k:v for k,v in result["coverage"].items() if not isinstance(v,list)},indent=2))
    print(result["status"])

if __name__=="__main__":
    main()
