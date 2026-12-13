"""Scheduled catalyst snapshot. RSS discovery is separate from verified facts.
No paywall bypass, no raw broker report publishing, no trading actions.
"""
import argparse
import json
import os
import re
from datetime import datetime,timezone,timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
try:
    from .positional_catalysts import summarize,time
    from .positional_earnings_extract import collect as collect_earnings
    from .positional_public_broker import collect as collect_public_broker
    from .positional_sector_confluence import combine
    from .positional_stock_confluence import overlay
    from .positional_rollover_options import overlay as rollover_options_overlay
    from .positional_fundamental_confluence import overlay as fundamental_overlay
    from .positional_master_selection import build as master_selection
    from .positional_fundamental_leaders import summarize_leading,revision_momentum,TYPES
    from .positional_earnings_momentum import build as earnings_momentum
except ImportError:
    from positional_catalysts import summarize,time
    from positional_earnings_extract import collect as collect_earnings
    from positional_public_broker import collect as collect_public_broker
    from positional_sector_confluence import combine
    from positional_stock_confluence import overlay
    from positional_rollover_options import overlay as rollover_options_overlay
    from positional_fundamental_confluence import overlay as fundamental_overlay
    from positional_master_selection import build as master_selection
    from positional_fundamental_leaders import summarize_leading,revision_momentum,TYPES
    from positional_earnings_momentum import build as earnings_momentum

FEEDS={
 "NSE_ANNOUNCEMENTS":"https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml",
 "NSE_FINANCIALS":"https://nsearchives.nseindia.com/content/RSS/Integrated_Filing_Financials.xml"
}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Feed redirect not allowed")

def fetch(url,token=None):
    if urlparse(url).scheme!="https": raise ValueError("HTTPS required")
    headers={"User-Agent":"InstitutionalMarketResearch/1.0","Accept":"application/json, application/rss+xml, application/xml, text/html"}
    if token: headers["Authorization"]="Bearer "+token
    with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=15) as response:
        data=response.read(2_000_001)
    if len(data)>2_000_000: raise ValueError("Feed too large")
    return data

def publication_time(raw):
    """Explicit timezone only. IST on NSE feeds means UTC+05:30.
    No invented publication time for missing or timezone-free dates."""
    value=" ".join((raw or "").split())
    if not value:raise ValueError("Missing publication time")
    value=re.sub(r"\s+IST$"," +0530",value,flags=re.I)
    try:
        t=parsedate_to_datetime(value)
    except (ValueError,TypeError):
        t=None
    if t is None:
        try:t=datetime.fromisoformat(value.replace("Z","+00:00"))
        except ValueError:
            for fmt in ("%d-%b-%Y %H:%M:%S %z","%d-%m-%Y %H:%M:%S %z","%d/%m/%Y %H:%M:%S %z","%Y-%m-%d %H:%M:%S %z"):
                try:
                    t=datetime.strptime(value,fmt)
                    break
                except ValueError:continue
    if t is None or t.tzinfo is None:raise ValueError("Unsupported or timezone-free publication time")
    return t

def discovery_timestamp(raw,source):
    """NSE's observed naive format is treated as local IST for display only.
    This convention is not independently verified by a feed timezone contract.
    The actual observation timestamp remains the causal availability bound."""
    try:
        return publication_time(raw),"EXPLICIT_ZONE"
    except ValueError:
        if source not in FEEDS:
            raise
        value=" ".join((raw or "").split())
        if not re.fullmatch(r"\d{2}-[A-Za-z]{3}-\d{4} \d{2}:\d{2}:\d{2}",value):
            raise
        return datetime.strptime(value,"%d-%b-%Y %H:%M:%S").replace(tzinfo=timezone(timedelta(hours=5,minutes=30))),"NSE_LOCAL_IST_ASSUMED"

def company_identity(name):
    """Exact canonical name, not fuzzy matching or a ticker substring."""
    name=name.casefold().strip()
    name=re.sub(r"\b(?:limited|ltd)\.?\s*$","",name).strip()
    return "".join(c for c in name if c.isalnum())

def parse_rss(raw,source,aliases,now,diagnostics=None):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper(): raise ValueError("Unsupported XML declaration")
    tree=ET.fromstring(raw)
    if tree.tag!="rss": raise ValueError("Expected RSS")
    rows=[]
    names={}
    for name,symbol in aliases.items():
        key=company_identity(name)
        if key:names.setdefault(key,set()).add(symbol)
    items=tree.findall("./channel/item")
    counts={"items":len(items),"invalid_time":0,"invalid_link":0,"unmapped_or_ambiguous":0,"timestamp_samples":[],"assumed_ist_count":0,"identity_samples":[],"link_rejection_samples":[]}
    for item in items:
        title=" ".join((item.findtext("title") or "").split())
        link=(item.findtext("link") or "").strip()
        stamp=item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
        try: published,basis=discovery_timestamp(stamp,source)
        except (TypeError,ValueError):
            counts["invalid_time"]+=1
            if len(counts["timestamp_samples"])<3:counts["timestamp_samples"].append({"raw":stamp[:100],"reason":"UNSUPPORTED_OR_MISSING"})
            continue
        if published.tzinfo is None or published>time(now):
            counts["invalid_time"]+=1
            if len(counts["timestamp_samples"])<3:counts["timestamp_samples"].append({"raw":stamp[:100],"reason":"FUTURE_PUBLICATION"})
            continue
        if basis=="NSE_LOCAL_IST_ASSUMED":counts["assumed_ist_count"]+=1
        u=urlparse(link)
        if u.scheme!="https" or not u.hostname or not (u.hostname=="nseindia.com" or u.hostname.endswith(".nseindia.com") or u.hostname=="nseindia.in" or u.hostname.endswith(".nseindia.in")):
            counts["invalid_link"]+=1
            if len(counts["link_rejection_samples"])<3:
                counts["link_rejection_samples"].append({"scheme":u.scheme,"host":u.hostname,"has_path":bool(u.path)})
            continue
        # Require unambiguous full company name (not a short ticker substring).
        found={sym for name,sym in aliases.items() if re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",title.casefold())}
        found.update(names.get(company_identity(title),set()))
        # Admit exact explicit symbol fields or a ticker prefix followed by a separator.
        known=set(aliases.values())
        explicit=(item.findtext("symbol") or "").strip().upper()
        prefix=re.match(r"^([A-Za-z0-9&_-]+)\s*[:|–—]\s+",title)
        if explicit in known:found.add(explicit)
        if prefix and prefix.group(1).upper() in known:found.add(prefix.group(1).upper())
        if len(found)!=1:
            counts["unmapped_or_ambiguous"]+=1
            if len(counts["identity_samples"])<3:
                counts["identity_samples"].append({"title":title[:120],"explicit_symbol":explicit[:40],"candidate_count":len(found),"item_fields":sorted({child.tag.rsplit("}",1)[-1] for child in item})})
            continue
        rows.append(dict(symbol=found.pop(),source=source,source_url=link,
          published_at=published.isoformat(),publication_time_basis=basis,observed_at=now,kind="DISCOVERY_ONLY"))
    if diagnostics is not None:diagnostics.update(counts)
    return rows

def build(root,now,fetcher=fetch,sector_file=None):
    p=json.loads((root/"nifty50-constituents.json").read_text())
    scope="CURRENT_NIFTY50_STOCK_SUBSET"
    expanded=root/"fo-sector-membership-latest.json"
    if expanded.exists():
        broad=json.loads(expanded.read_text())
        if broad.get("status")=="FETCHED" and broad.get("mapped_count",0)>=50:
            p=broad
            scope="CURRENT_FO_CLASSIFICATION_PREVIEW"
    membership={x["symbol"]:x["sector"] for x in p["stocks"] if x.get("symbol") and x.get("sector")}
    aliases={x["name"].casefold():x["symbol"] for x in p["stocks"] if x.get("name") and x.get("symbol")}
    statuses={}; discovery=[]
    for source,url in FEEDS.items():
        try:
            diagnostics={}
            rows=parse_rss(fetcher(url),source,aliases,now,diagnostics)
            discovery.extend(rows)
            statuses[source]={"status":"FETCHED","matched":len(rows),**diagnostics}
        except Exception as exc:
            statuses[source]={"status":"UNAVAILABLE","error_type":type(exc).__name__}
    # Free discovery runs regardless of optional private facts configuration.
    public=collect_public_broker(fetcher,aliases,now)
    statuses["FREE_PUBLIC_BROKER_NEWS"]={"status":public["status"],"matched":public["matched"],"attempt_errors":public.get("attempt_errors",[])}
    records=[]
    url=os.environ.get("CATALYST_FACTS_URL")
    token=os.environ.get("CATALYST_FACTS_TOKEN")
    if url and token:
        try:
            payload=json.loads(fetcher(url,token))
            if not isinstance(payload.get("records"),list): raise ValueError("Expected records")
            records=payload["records"]
            statuses["AUTHORIZED_FACTS"]={"status":"FETCHED","received":len(records)}
        except Exception as exc:
            statuses["AUTHORIZED_FACTS"]={"status":"UNAVAILABLE","error_type":type(exc).__name__}
    else: statuses["AUTHORIZED_FACTS"]={"status":"NOT_CONFIGURED"}
    revisions=[r for r in records if isinstance(r,dict) and r.get('kind') not in TYPES]
    leading=[r for r in records if isinstance(r,dict) and r.get('kind') in TYPES]
    result=summarize(revisions,membership,now)
    result['fundamental_leaders']=summarize_leading(leading,membership,now)
    result['revision_momentum']=revision_momentum(revisions,membership,now)
    result['public_broker_news']=public
    result['official_earnings_actuals']=collect_earnings(discovery,fetcher)
    result['earnings_momentum']=earnings_momentum(result['official_earnings_actuals']['records'],revisions,membership,now)
    statuses['OFFICIAL_EARNINGS_EXTRACTION']={k:v for k,v in result['official_earnings_actuals'].items() if k in ('status','attempted','extracted','errors')}
    result.update(sources=statuses,membership_scope=scope,discovery_count=len(discovery),
        discovery=sorted(discovery,key=lambda r:time(r["published_at"]),reverse=True)[:50])
    sector_file=sector_file or root/"sector-rotation-latest.json"
    derivative_file=root/"sector-options-latest.json"
    sector=json.loads(sector_file.read_text()) if sector_file.exists() else {}
    derivatives=json.loads(derivative_file.read_text()) if derivative_file.exists() else {}
    result["confluence"]=combine(sector,derivatives,result)
    result["stock_confluence"]=overlay(sector,derivatives,result)
    result["rollover_options_confluence"]=rollover_options_overlay(sector,derivatives)
    result["fundamental_confluence"]=fundamental_overlay(sector,result["rollover_options_confluence"],revisions,leading,now)
    result["master_selection"]=master_selection(sector,result["rollover_options_confluence"],result["fundamental_confluence"],now)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("public/data"))
    p.add_argument("--output",type=Path,default=Path("public/data/sector-catalysts-latest.json"))
    p.add_argument("--sector-file",type=Path,default=None)
    a=p.parse_args()
    result=build(a.root,datetime.now(timezone.utc).isoformat(),sector_file=a.sector_file)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,allow_nan=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(a.output)
    print(json.dumps({"sources":result["sources"],"sectors":len(result["sectors"]),"rejected":result["rejected"],"discovery_count":result["discovery_count"]}))
