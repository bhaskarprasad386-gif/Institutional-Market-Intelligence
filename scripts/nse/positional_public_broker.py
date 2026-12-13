"""Free public broker-news discovery using GDELT DOC, not broker research access.
Publish only link metadata and discovery tags, never article text or inferred ratings.
Data attribution: The GDELT Project, https://www.gdeltproject.org/.
"""
import json
import re
import time as clock
from datetime import datetime,timezone,timedelta
from urllib.parse import urlencode,urlparse
try:
    from .positional_catalysts import time
except ImportError:
    from positional_catalysts import time

BROKERS=("Jefferies","Morgan Stanley","Goldman Sachs","JPMorgan","JP Morgan","UBS","Citi","CLSA","Macquarie","Nomura","HSBC")
QUERY='('+' OR '.join('"'+b+'"' for b in BROKERS)+') (India OR Indian) sourcelang:english'
def query_url(query):
    return "https://api.gdeltproject.org/api/v2/doc/doc?"+urlencode(dict(query=query,mode="artlist",format="json",maxrecords=100,timespan="3d",sort="datedesc"))

URL=query_url(QUERY)
FALLBACK_URL=query_url('"Jefferies" India')

def parse(payload,aliases,now):
    cutoff=time(now)
    rows={}
    articles=payload.get("articles")
    if not isinstance(articles,list):
        raise ValueError("Missing GDELT articles")
    for a in articles:
        if not isinstance(a,dict): continue
        title=str(a.get("title","")).casefold()
        brokers=[b for b in BROKERS if re.search(r"(?<!\w)"+re.escape(b.casefold())+r"(?!\w)",title)]
        if not brokers: continue
        try:
            seen=datetime.strptime(a["seendate"],"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            u=urlparse(a["url"])
            if u.scheme!="https" or not u.hostname or u.username or u.password or not cutoff-timedelta(days=3)<=seen<=cutoff: continue
        except (ValueError,KeyError,TypeError): continue
        symbols=sorted({s for name,s in aliases.items() if re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",title)})
        # GDELT first-seen is NOT the publication timestamp. No sentiment derived.
        url=u._replace(fragment="").geturl()
        rows[url]=dict(source="GDELT",publisher=u.hostname,source_url=url,seen_at=seen.isoformat(),
                       observed_at=now,brokers=brokers,symbols=symbols,kind="PUBLIC_BROKER_MENTION")
    return sorted(rows.values(),key=lambda r:r["seen_at"],reverse=True)[:100]

def collect(fetcher,aliases,now,pause=clock.sleep):
    errors=[]
    for mode,url in (("MULTI_BROKER",URL),("JEFFERIES_FALLBACK",FALLBACK_URL)):
        if errors:
            pause(6) # Respect provider pacing; bounded single fallback.
        try:
            rows=parse(json.loads(fetcher(url)),aliases,now)
            return dict(status="FETCHED" if mode=="MULTI_BROKER" else "PARTIAL_FALLBACK",matched=len(rows),records=rows,query_mode=mode,attempt_errors=errors,attribution="The GDELT Project",attribution_url="https://www.gdeltproject.org/",limitations="News links only. Coverage is incomplete; seen time is not publication time. No verified ratings, EPS or guidance inferred.")
        except Exception as exc:
            status=getattr(exc,"code",None)
            errors.append(dict(mode=mode,error_type=type(exc).__name__,http_status=status))
            # A provider rate limit applies to the source, not the query. Do not
            # send another request in the same run; wait for next EOD schedule.
            if status==429:
                break
    return dict(status="RATE_LIMITED" if any(x["http_status"]==429 for x in errors) else "UNAVAILABLE",matched=0,records=[],attempt_errors=errors,attribution="The GDELT Project",attribution_url="https://www.gdeltproject.org/")
