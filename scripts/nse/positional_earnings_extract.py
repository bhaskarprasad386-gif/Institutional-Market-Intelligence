"""Conservative extraction of actual quarterly results from official NSE iXBRL HTML.

Only one unambiguous financial results table, explicit symbol, INR, reporting
basis and quarter dates. No guidance, consensus, surprise or growth inferred
from a single filing. This is a narrow parser, not a general XBRL processor.
"""
from html.parser import HTMLParser
from datetime import datetime,date
from urllib.parse import urlparse
from collections import defaultdict
import re,math,hashlib

HOSTS={"nsearchives.nseindia.com","nsearchives.nseindia.in"}
METRICS={"revenue from operations":"revenue",
         "total profit (loss) for period":"profit",
         "basic earnings (loss) per share from continuing and discontinued operations":"eps"}

def official_link(url):
    u=urlparse(url)
    return u.scheme=="https" and u.hostname in HOSTS and not u.username and not u.password and u.path.lower().startswith("/corporate/ixbrl/") and u.path.lower().endswith("_ixbrl_web.html")

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[]
        self.stack=[]
    def handle_starttag(self,tag,attrs):
        if tag=="table":self.stack.append({"rows":[],"row":None,"cell":None})
        elif self.stack:
            t=self.stack[-1]
            if tag=="tr":t["row"]=[]
            elif tag in ("td","th") and t["row"] is not None:
                t["cell"]=[]
    def handle_data(self,data):
        if self.stack and self.stack[-1]["cell"] is not None:self.stack[-1]["cell"].append(data)
    def handle_endtag(self,tag):
        if not self.stack:return
        t=self.stack[-1]
        if tag in ("td","th") and t["cell"] is not None:
            t["row"].append(" ".join("".join(t["cell"]).split()))
            t["cell"]=None
        elif tag=="tr" and t["row"] is not None:
            t["rows"].append(t["row"])
            t["row"]=None
        elif tag=="table":
            self.tables.append(self.stack.pop()["rows"])

def normalized(s):return " ".join(s.casefold().split())
def unique(rows,label):
    values=[]
    for row in rows:
        for i,c in enumerate(row[:-1]):
            if normalized(c)==label and row[i+1].strip():values.append(row[i+1].strip())
    return values[0] if len(set(values))==1 else None

def num(s):
    s=s.strip().replace(",","").replace("−","-")
    if s.startswith("(") and s.endswith(")"):s="-"+s[1:-1]
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?",s):return None
    x=float(s)
    return x if math.isfinite(x) else None

def quarter_columns(rows):
    """Recognize explicit two-period NSE quarterly vs YTD headers.
    Values are aligned relative to the metric label, not table cell index
    (serial-number cells and colspans can change absolute indices).
    """
    matches=[]
    for row in rows:
        for i,cell in enumerate(row):
            if normalized(cell)!="particulars":continue
            tail=[normalized(c) for c in row[i+1:] if c.strip()]
            if len(tail)!=2:continue
            quarterly=[j for j,v in enumerate(tail) if re.fullmatch(r"3 months/\s*6 months? ended\s*\(dd-mm-yyyy\)",v)]
            ytd=[j for j,v in enumerate(tail) if v=="year to date figures for current period ended (dd-mm-yyyy)"]
            if len(quarterly)==len(ytd)==1 and quarterly[0]!=ytd[0]:matches.append(quarterly[0])
    return matches[0] if len(matches)==1 else None

def parse(raw,symbol,url,published_at,observed_at):
    if not official_link(url):raise ValueError("Unsupported filing link")
    h=Tables();h.feed(raw.decode("utf-8-sig"))
    allrows=[r for t in h.tables for r in t]
    if unique(allrows,"nse symbol")!=symbol or unique(allrows,"description of presentation currency")!="INR":
        raise ValueError("Identity or currency mismatch")
    scale=normalized(unique(allrows,"level of rounding used in financial results") or "")
    multiplier={"lakhs":100000,"crores":10000000,"thousands":1000,"actual":1,"rupees":1}.get(scale)
    if multiplier is None:raise ValueError("Unknown scale")
    if normalized(unique(allrows,"reporting type") or "")!="quarterly":raise ValueError("Not quarterly")
    candidates=[]
    for rows in h.tables:
        column=quarter_columns(rows)
        if column is None:continue
        fields={}
        for row in rows:
            for i,c in enumerate(row[:-1]):
                label=normalized(c)
                if label in METRICS or label in ("date of start of reporting period","date of end of reporting period","nature of report standalone or consolidated"):
                    values=row[i+1:]
                    # Do not drop empty value cells: that would shift YTD into quarter.
                    fields.setdefault(label,[]).append(values[column] if len(values)==2 else None)
        if not all(k in fields for k in ("date of start of reporting period","date of end of reporting period","nature of report standalone or consolidated",*METRICS)):continue
        if any(len(v)!=1 or v[0] is None or not v[0].strip() for v in fields.values()):continue
        try:
            start=datetime.strptime(fields["date of start of reporting period"][0],"%d-%m-%Y").date()
            end=datetime.strptime(fields["date of end of reporting period"][0],"%d-%m-%Y").date()
            if not 80<=(end-start).days<=100:continue
            basis=normalized(fields["nature of report standalone or consolidated"][0])
            if basis not in ("standalone","consolidated"):continue
            actual={v:num(fields[k][0]) for k,v in METRICS.items()}
            if any(x is None for x in actual.values()):continue
            actual["revenue"]*=multiplier;actual["profit"]*=multiplier
            if actual["revenue"]<0:continue
            candidates.append(dict(symbol=symbol,source_url=url,published_at=published_at,observed_at=observed_at,
                period_start=start.isoformat(),period_end=end.isoformat(),basis=basis,
                currency="INR",source_sha256=hashlib.sha256(raw).hexdigest(),period_column="EXPLICIT_QUARTER",revenue_inr=actual["revenue"],profit_inr=actual["profit"],eps_inr=actual["eps"],
                status="EXTRACTED_ACTUALS_REVIEW_REQUIRED"))
        except ValueError:continue
    if len(candidates)!=1:raise ValueError("Ambiguous or unsupported quarterly table")
    return candidates[0]

def collect(discovery,fetcher,limit=8):
    out=[];seen=set();errors=defaultdict(int);unsupported=defaultdict(int)
    for r in sorted(discovery,key=lambda x:datetime.fromisoformat(x["published_at"].replace("Z","+00:00")),reverse=True):
        url=r["source_url"]
        if r["source"]!="NSE_FINANCIALS":continue
        if not official_link(url):
            u=urlparse(url)
            suffix=u.path.lower().rsplit(".",1)[-1] if "." in u.path else "NO_EXTENSION"
            unsupported[suffix if suffix in ("pdf","xml","html","htm","zip") else "OTHER"]+=1
            continue
        if url in seen:continue
        if len(seen)>=limit:break
        seen.add(url)
        try:
            actual=parse(fetcher(url),r["symbol"],url,r["published_at"],r["observed_at"])
            actual["publication_time_basis"]=r.get("publication_time_basis","UNSPECIFIED")
            actual["availability_bound"]=r["observed_at"]
            out.append(actual)
        except Exception as exc:errors[type(exc).__name__]+=1
    return dict(status="EXTRACTED_REVIEW_REQUIRED" if out else "NO_SUPPORTED_FILINGS",attempted=len(seen),
                extracted=len(out),errors=dict(errors),unsupported_link_types=dict(unsupported),records=out,
                limitations="Narrow official HTML extraction; no comparison to analyst expectations, no automatic verified direction.")
