"""Single official filing probe, no historical backfill or redistribution.

The actual HTML parser is exercised against one reviewed public source.
The board approval date is not assumed to be publication time. Only status,
identity and agreement with manually checked numeric fields are reported.
"""
import json
from datetime import datetime,timezone
try:
    from .build_sector_catalysts import fetch
    from .positional_earnings_extract import parse
except ImportError:
    from build_sector_catalysts import fetch
    from positional_earnings_extract import parse

URL="https://nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_INDAS_204391_26102026184816_iXBRL_WEB.html"
EXPECTED={"symbol":"TATACONSUM","basis":"consolidated","period_start":"2026-07-01",
          "period_end":"2026-09-30","revenue_inr":56611300000,
          "profit_inr":4701400000,"eps_inr":4.75}

def probe(fetcher=fetch):
    try:
        raw=fetcher(URL)
    except Exception as exc:
        return dict(status="SOURCE_UNAVAILABLE",error_type=type(exc).__name__)
    try:
        observed=datetime.now(timezone.utc).isoformat()
        # Probe only: do not publish a record or assign a historical publication time.
        result=parse(raw,EXPECTED["symbol"],URL,observed,observed)
        checks={k:result.get(k)==v for k,v in EXPECTED.items()}
        return dict(status="SOURCE_PARSE_MATCHED" if all(checks.values()) else "SOURCE_PARSE_MISMATCH",
            checks=checks,source_url=URL,source_sha256=result["source_sha256"],observed_at=observed,
            production_certified=False)
    except Exception as exc:
        return dict(status="SOURCE_PARSE_UNSUPPORTED",error_type=type(exc).__name__,source_url=URL)

if __name__=="__main__":
    print(json.dumps(probe()))
