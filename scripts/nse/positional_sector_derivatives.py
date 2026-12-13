"""Equal-stock sector options diagnostics; not sector index options or dealer exposure."""
from statistics import median,mean
import math

def aggregate(sectors,features):
    result={}
    for name,sector in sectors.items():
        symbols=sector["symbols"]
        rows=[features[s] for s in symbols if s in features]
        n=len(symbols)
        models=[r["volatility_model"] for r in rows if r.get("volatility_model")]
        def value(seq,key):
            a=[r[key] for r in seq if isinstance(r.get(key),(int,float)) and math.isfinite(r[key])]
            return median(a) if len(a)>=3 and len(a)>=.6*n else None
        pcr_ok=len(rows)>=3 and len(rows)>=.6*n
        result[name]=dict(members=n,pcr_covered=len(rows),iv_covered=len(models),
          median_oi_pcr=value(rows,"oi_pcr"),
          median_pcr_change=value(rows,"pcr_change"),
          median_volume_pcr=value(rows,"volume_pcr"),
          positive_pcr_change_breadth=mean(r["pcr_change"]>0 for r in rows) if pcr_ok else None,
          call_wall_release_breadth=mean(r["call_wall_shift_pct"]>0 and (r.get("call_prior_wall_oi_change_pct") or 0)<-5 for r in rows) if pcr_ok else None,
          median_atm_iv_pct=value(models,"atm_iv_pct"),
          median_skew_vol_points=value(models,"wing_skew_vol_points"),
          median_term_slope_vol_points=value(rows,"iv_term_slope_vol_points"),
          status="PCR_COVERED" if pcr_ok else "INSUFFICIENT_COVERAGE")
    return result
