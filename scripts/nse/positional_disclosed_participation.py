"""Private disclosed-deal and rollover diagnostic. No institution inference.

Bulk and block scopes remain separate; no cross-report netting.
Use normalized records from reviewed complete batches only. Duplicate
conflicting disclosure groups are withheld, not silently superseded.
"""
from collections import defaultdict,Counter
from datetime import timedelta,timezone,date
from math import isfinite
import argparse,json
from pathlib import Path
try:
    from .positional_catalysts import time
    from .positional_fundamental_leaders import validate_leading
except ImportError:
    from positional_catalysts import time
    from positional_fundamental_leaders import validate_leading

IST=timezone(timedelta(hours=5,minutes=30))
METRICS={"BULK_DISCLOSED_NET_VALUE","BLOCK_DISCLOSED_NET_VALUE"}

def build(sector,records,asof):
    cutoff=time(asof)
    day=sector.get("market_date")
    if not day or not sector.get("membership_key") or cutoff.astimezone(IST).date().isoformat()!=day:
        return dict(status="UNMATCHED_EOD_CONTEXT",stocks={},production_certified=False)
    membership={};ambiguous=set()
    for name,x in sector.get("sectors",{}).items():
        for s in x.get("symbols",[]):
            if s in membership and membership[s]!=name:ambiguous.add(s)
            membership[s]=name
    for s in ambiguous:membership.pop(s,None)
    latest={};conflicts=set();rejected=0
    for r in records:
        try:
            validate_leading(r)
            if r["kind"]!="BULK_BLOCK_NET_PURCHASE" or r["metric"] not in METRICS:continue
            if r["symbol"] not in membership:continue
            trade=date.fromisoformat(r["period"])
            pub,obs=time(r["published_at"]),time(r["observed_at"])
            if not date.fromisoformat(day)-timedelta(days=30)<=trade<=date.fromisoformat(day) or not pub<=obs<=cutoff:continue
            if pub.astimezone(IST).date()<trade:raise ValueError("Publication predates trade")
            if r.get("actor_classification")!="UNCLASSIFIED_DISCLOSED_CLIENT":raise ValueError("Unexpected client classification")
            buy,sell=r.get("disclosed_buy_value"),r.get("disclosed_sell_value")
            if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>=0 for v in (buy,sell)):
                raise ValueError("Invalid disclosed values")
            if abs(buy-sell-r["net_value"])>max(.01,1e-12*max(buy,sell)):raise ValueError("Net mismatch")
            key=(r["symbol"],r["metric"],r["period"],r["actor"])
            if key in latest:
                old=latest[key]
                if any(old.get(k)!=r.get(k) for k in ("net_value","disclosed_buy_value","disclosed_sell_value","event_id")):conflicts.add(key)
            else:latest[key]=r
        except (TypeError,ValueError,KeyError,AttributeError):rejected+=1
    groups=defaultdict(list);conflict_symbols=set()
    for k,r in latest.items():
        if k in conflicts:conflict_symbols.add(k[0]);continue
        groups[(k[0],k[1])].append(r)
    rolls={r["symbol"]:r for name,rows in sector.get("stock_rollover",{}).get("sectors",{}).items()
           for r in rows if membership.get(r["symbol"])==name}
    stocks={};counts=Counter()
    for s in sorted(membership):
        layers={}
        for metric in sorted(METRICS):
            rs=groups.get((s,metric),[])
            if not rs:continue
            clients=defaultdict(float)
            for r in rs:clients[r["actor"]]+=r["net_value"]
            # Values are reported separately for each deal type, never as total
            # institutional flows. No client names in this diagnostic.
            layers[metric]=dict(disclosed_client_count=len(clients),
                net_buy_clients=sum(v>0 for v in clients.values()),net_sell_clients=sum(v<0 for v in clients.values()),
                observed_trade_dates=len({r["period"] for r in rs}),net_disclosed_value_inr=sum(clients.values()))
        roll=rolls.get(s,{})
        if s in conflict_symbols:status="DISCLOSURE_CONFLICT"
        elif not layers:status="MISSING_DISCLOSED_DEALS"
        elif any(x["net_disclosed_value_inr"]<0 for x in layers.values()):status="DISCLOSED_NET_SELL_OR_MIXED"
        elif any(x["net_disclosed_value_inr"]>0 for x in layers.values()):
            status="ROLLOVER_DISCLOSED_BUY_CONTEXT" if roll.get("status")=="ROLLOVER_CONFLUENCE_WATCH" else "DISCLOSED_BUY_CONTEXT_ONLY"
        else:status="DISCLOSED_NET_FLAT"
        counts[status]+=1
        stocks[s]=dict(sector=membership[s],status=status,rollover_status=roll.get("status","MISSING"),layers=layers)
    return dict(status="RESEARCH_ONLY" if groups else "NO_REVIEWED_DISCLOSURES",
        market_date=day,membership_key=sector["membership_key"],asof=asof,
        counts=dict(counts),rejected=rejected,conflicting_groups=len(conflicts),stocks=stocks,production_certified=False,
        limitations="30-calendar-day disclosed deal evidence; bulk/block separate. Unclassified clients, not institutional flow. No promotion of technical eligibility or new signal.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sector",type=Path,required=True)
    p.add_argument("--deals",type=Path,nargs="+",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--asof",required=True)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:p.error("Private report only")
    records=[]
    for path in a.deals:records.extend(json.loads(path.read_text())["records"])
    result=build(json.loads(a.sector.read_text()),records,a.asof)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,allow_nan=False,separators=(",",":"))
    print(json.dumps({k:v for k,v in result.items() if k!="stocks"}))
