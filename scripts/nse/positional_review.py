"""Review inputs for positional scanner; collection cannot certify corporate actions."""
import datetime as dt
from urllib.parse import urlparse

def official(url):
    if not isinstance(url,str):
        return False
    p=urlparse(url)
    return p.scheme=="https" and (p.hostname or "") in {
        "www.nseindia.com","nseindia.com","nsearchives.nseindia.com","archives.nseindia.com","www.niftyindices.com","niftyindices.com","data.nseindia.com"}

def iso(s):
    if dt.date.fromisoformat(s).isoformat()!=s:
        raise ValueError("noncanonical date")
    return s

def validate_calendar(manifest, observed, asof):
    sessions=manifest["sessions"]
    if not sessions or sessions!=sorted(set(sessions)) or not official(manifest.get("calendarSource")):
        raise ValueError("Invalid reviewed NSE calendar")
    for s in sessions:
        iso(s)
    end=(dt.date.fromisoformat(asof)+dt.timedelta(days=6-dt.date.fromisoformat(asof).weekday())).isoformat()
    if iso(manifest["calendarVerifiedThrough"])<end:
        raise ValueError("Calendar does not cover full current week")
    if not observed or asof!=max(observed) or set(observed)-set(sessions):
        raise ValueError("Cash archive dates not reconciled with reviewed calendar")
    expected={s for s in sessions if min(observed)<=s<=asof}
    if expected-set(observed):
        raise ValueError("CASH_ARCHIVE_SESSION_GAPS")
    return sessions

def validate_stock(review,asof):
    if not review or not official(review.get("source")) or not review.get("sectorIndex") or not official(review.get("sectorSource")):
        return None
    try:
        if iso(review["verifiedFrom"])>iso(asof) or iso(review["verifiedThrough"])<asof:
            return None
        seen=set()
        for e in review["actions"]:
            d=iso(e["date"])
            if not official(e.get("source")) or e["kind"] not in ("SPLIT","BONUS","RESET") or d in seen:
                return None
            seen.add(d)
            if e["kind"]!="RESET":
                import math
                f=float(e["priceFactor"])
                if isinstance(e["priceFactor"],bool) or not math.isfinite(f) or f<=0:
                    return None
        return {**review,"sectorIndex":review["sectorIndex"].strip().upper()}
    except (TypeError,KeyError,ValueError):
        return None
