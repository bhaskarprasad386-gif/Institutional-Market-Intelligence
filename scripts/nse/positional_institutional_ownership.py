"""Private, point-in-time ownership context; no inferred institutional trades.
Reviewed normalized quarterly ownership snapshots only. No automatic scraping
or public redistribution. Market participation and ownership are distinct.
"""
import argparse,json,re
from pathlib import Path
from collections import defaultdict,Counter
from datetime import date,timedelta
from math import isfinite
from urllib.parse import urlparse
try:
    from .positional_catalysts import time
    from .positional_disclosed_participation import build as disclosed
    from .positional_fundamental_leaders import validate_leading
except ImportError:
    from positional_catalysts import time
    from positional_disclosed_participation import build as disclosed
    from positional_fundamental_leaders import validate_leading

CLASSES=("FPI","DII","MUTUAL_FUND","PROMOTER")
HOSTS={"nseindia.com","www.nseindia.com","nsearchives.nseindia.com","nsearchives.nseindia.in","bseindia.com","www.bseindia.com"}
def num(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v)

def quarter(d):
    return d.month in (3,6,9,12) and (d+timedelta(days=1)).day==1

def ordinal(d):return d.year*4+(d.month-1)//3

def validate_snapshot(r,cutoff):
    if r.get("verified") is not True or r.get("rights")!="PUBLIC_FACTS" or r.get("complete_category_scope") is not True:
        raise ValueError("Reviewed category required")
    if r["holder_class"] not in CLASSES or r.get("scope")!="ISSUER_AGGREGATE_EQUITY":
        raise ValueError("Unsupported scope")
    if not all(isinstance(r.get(k),str) and r[k].strip() for k in ("symbol","isin","category_definition","source_url")):
        raise ValueError("Missing identity")
    if not re.fullmatch(r"[A-Z0-9]{12}",r["isin"]):raise ValueError("Invalid ISIN")
    u=urlparse(r["source_url"])
    if u.scheme!="https" or u.hostname not in HOSTS or u.username or u.password:raise ValueError("Invalid source")
    if not re.fullmatch(r"[a-f0-9]{64}",r.get("source_sha256","")):raise ValueError("Invalid digest")
    day=date.fromisoformat(r["period_end"])
    if not quarter(day) or not day<=time(r["published_at"]).date() or not time(r["published_at"])<=time(r["observed_at"])<=cutoff:
        raise ValueError("Unavailable period")
    a,b=r["held_shares"],r["total_shares"]
    if not all(isinstance(v,int) and not isinstance(v,bool) for v in (a,b)) or not 0<=a<=b or b<=0:
        raise ValueError("Invalid share counts")
    return day

def ownership(records,membership,asof):
    cutoff=time(asof);groups=defaultdict(dict);conflicts=set();rejected=0
    for r in records:
        try:
            if r["symbol"] not in membership:continue
            day=validate_snapshot(r,cutoff)
            key=(r["symbol"],r["holder_class"])
            value=(r["isin"],r["category_definition"],r["held_shares"],r["total_shares"])
            old=groups[key].get(day)
            if old and old[0]!=value:conflicts.add((key,day))
            elif not old or time(r["observed_at"])<time(old[1]["observed_at"]):
                groups[key][day]=(value,r)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError):rejected+=1
    out=defaultdict(dict)
    for key,by_day in sorted(groups.items()):
        days=sorted(by_day,reverse=True)
        latest=days[0]
        result=dict(period_end=latest.isoformat(),status="MISSING_COMPARABLE_QUARTER")
        if (key,latest) in conflicts:result["status"]="CONFLICT"
        elif (cutoff.date()-latest).days>185:result["status"]="OLD_QUARTER_CONTEXT"
        elif len(days)>=2 and ordinal(latest)-ordinal(days[1])==1:
            prev=days[1];a,ra=by_day[latest];b,rb=by_day[prev]
            result.update(previous_period_end=prev.isoformat(),source_urls=[ra["source_url"],rb["source_url"]])
            if (key,prev) in conflicts:result["status"]="CONFLICT"
            elif a[:2]!=b[:2]:result["status"]="IDENTITY_OR_DEFINITION_CHANGED"
            else:
                delta_pp=100*(a[2]/a[3]-b[2]/b[3])
                result.update(ownership_change_pp=delta_pp,held_share_change=a[2]-b[2])
                if a[3]!=b[3]:result["status"]="CAPITAL_BASE_CHANGED"
                elif delta_pp>=.1:result["status"]="OWNERSHIP_INCREASE_CONTEXT"
                elif delta_pp<=-.1:result["status"]="OWNERSHIP_DECREASE_CONTEXT"
                else:result["status"]="UNCHANGED_CONTEXT"
        out[key[0]][key[1]]=result
    return dict(stocks=dict(out),rejected=rejected,conflicting_quarters=len(conflicts))

def signed_transactions(records,membership,asof):
    cutoff=time(asof);facts={};conflicts=set();rejected=0
    for r in records:
        try:
            validate_leading(r)
            kind=r["kind"]
            if kind not in ("PROMOTER_NET_PURCHASE","INSTITUTIONAL_DISCLOSED_NET_PURCHASE") or r["symbol"] not in membership:continue
            if r.get("complete_disclosure_scope") is not True:raise ValueError("Incomplete transaction scope")
            classification=r.get("actor_classification")
            if classification not in (("PROMOTER",) if kind=="PROMOTER_NET_PURCHASE" else ("FPI","DII","MUTUAL_FUND")):
                raise ValueError("Unverified actor class")
            u=urlparse(r["source_url"])
            if u.hostname not in HOSTS or not re.fullmatch(r"[a-f0-9]{64}",r.get("source_sha256","")):
                raise ValueError("Source not reviewed")
            day=date.fromisoformat(r["period"])
            pub,obs=time(r["published_at"]),time(r["observed_at"])
            if not cutoff.date()-timedelta(days=30)<=day<=pub.date() or not pub<=obs<=cutoff:continue
            buy,sell=r.get("disclosed_buy_value"),r.get("disclosed_sell_value")
            if not all(num(v) and v>=0 for v in (buy,sell)) or abs(buy-sell-r["net_value"])>max(.01,1e-12*max(buy,sell)):
                raise ValueError("Unreconciled net")
            # Daily actor identity avoids summing repeated disclosures.
            k=(r["symbol"],kind,r["actor"],day)
            signature=(classification,buy,sell,r["net_value"])
            if k in facts and facts[k]!=signature:conflicts.add(k)
            else:facts[k]=signature
        except (ValueError,KeyError,TypeError,AttributeError):rejected+=1
    groups=defaultdict(list);ambiguous=defaultdict(set)
    for k,v in facts.items():
        if k in conflicts:ambiguous[k[0]].add(k[1]);continue
        groups[(k[0],v[0])].append(v[-1])
    out=defaultdict(dict)
    for (symbol,cls),values in groups.items():
        kind="PROMOTER_NET_PURCHASE" if cls=="PROMOTER" else "INSTITUTIONAL_DISCLOSED_NET_PURCHASE"
        if kind in ambiguous[symbol]:status="CONFLICT"
        elif any(v>0 for v in values) and any(v<0 for v in values):status="MIXED"
        elif any(v>0 for v in values):status="DISCLOSED_BUY_CONTEXT"
        elif any(v<0 for v in values):status="DISCLOSED_SELL_CONTEXT"
        else:status="FLAT"
        out[symbol][cls]=dict(status=status,observations=len(values))
    for symbol,kinds in ambiguous.items():
        for kind in kinds:
            for cls in (("PROMOTER",) if kind=="PROMOTER_NET_PURCHASE" else ("FPI","DII","MUTUAL_FUND")):
                out[symbol][cls]=dict(status="CONFLICT")
    return dict(stocks=dict(out),rejected=rejected,conflicting_groups=len(conflicts))

def build(sector,holdings,transactions,deals,asof):
    d=disclosed(sector,deals,asof)
    if d["status"]=="UNMATCHED_EOD_CONTEXT":
        return dict(status=d["status"],stocks={},production_certified=False)
    membership={s:r["sector"] for s,r in d["stocks"].items()}
    h=ownership(holdings,membership,asof)
    t=signed_transactions(transactions,membership,asof)
    ranks={r["symbol"]:r for name,rows in sector.get("stock_ranking",{}).items()
        for r in rows if membership.get(r["symbol"])==name}
    out={};counts=Counter()
    for s,name in sorted(membership.items()):
        own=h["stocks"].get(s,{});txn=t["stocks"].get(s,{})
        deal=d["stocks"][s];base=ranks.get(s,{})
        positive=any(own.get(k,{}).get("status")=="OWNERSHIP_INCREASE_CONTEXT" for k in CLASSES[:3])
        conflict=any(x["status"] in ("OWNERSHIP_DECREASE_CONTEXT","CONFLICT") for x in own.values()) or any(x["status"] in ("DISCLOSED_SELL_CONTEXT","MIXED","CONFLICT") for x in txn.values()) or deal["status"] in ("DISCLOSURE_CONFLICT","DISCLOSED_NET_SELL_OR_MIXED")
        aligned=base.get("status")=="RESEARCH_ELIGIBLE" and deal["rollover_status"]=="ROLLOVER_CONFLUENCE_WATCH"
        status=("CONFLICT_CONTEXT" if conflict else "OWNERSHIP_ROLLOVER_RESEARCH_CONTEXT" if positive and aligned else
                "OWNERSHIP_CONTEXT_ONLY" if positive else "UNCONFIRMED_CONTEXT" if own or txn or deal["layers"] else "MISSING_DISCLOSURES")
        counts[status]+=1
        out[s]=dict(sector=name,status=status,ownership=own,transactions=txn,disclosed_deals=deal["layers"],
            base_status=base.get("status","MISSING"),rollover_status=deal["rollover_status"])
    return dict(status="PRIVATE_RESEARCH_ONLY",market_date=d["market_date"],asof=asof,counts=dict(counts),
        stocks=out,ownership_rejected=h["rejected"],ownership_conflicts=h["conflicting_quarters"],
        transaction_rejected=t["rejected"],transaction_conflicts=t["conflicting_groups"],
        deal_rejected=d["rejected"],deal_conflicts=d["conflicting_groups"],production_certified=False,
        limitations="Quarterly holdings are delayed ownership context, not daily trades. DII/MF overlap never summed; capital-base changes withheld from directional confirmation. Disclosed transactions are partial scope. No trading eligibility promotion.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sector",type=Path,required=True)
    for k in ("holdings","transactions","deals"):p.add_argument("--"+k,type=Path,nargs="*",default=[])
    p.add_argument("--asof",required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if "public" in a.output.resolve().parts:p.error("Private report only")
    def read(paths):
        return [r for path in paths for r in json.loads(path.read_text())["records"]]
    result=build(json.loads(a.sector.read_text()),read(a.holdings),read(a.transactions),read(a.deals),a.asof)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,allow_nan=False,separators=(",",":"))
    print(json.dumps({k:v for k,v in result.items() if k!="stocks"}))
if __name__=="__main__":main()
