import io
import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_public_broker import parse,collect
from scripts.nse.positional_sector_derivatives import aggregate
from scripts.nse.build_sector_derivatives import build
from scripts.nse.fetch_fo_bhavcopy import fetch_for_date
from scripts.nse.import_positional_archives import parse_options

NOW="2026-12-13T12:00:00+00:00"

class PublicBrokerAndSectorDerivativesTests(unittest.TestCase):
    def test_discovery_link_only_and_no_direction(self):
        a=dict(title="Jefferies sees prospects for Example Limited",url="https://example.org/news#part",seendate="20261213T090000Z")
        rows=parse({"articles":[a,a,dict(a,url="http://example.org/bad"),dict(a,seendate="20261214T090000Z")]},{"example limited":"A"},NOW)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["symbols"],["A"])
        self.assertEqual(rows[0]["brokers"],["Jefferies"])
        self.assertNotIn("title",rows[0])
        self.assertNotIn("published_at",rows[0])
        self.assertNotIn("direction",rows[0])
        self.assertEqual(rows[0]["source_url"],"https://example.org/news")
    def test_source_failure_and_empty_results(self):
        self.assertEqual(collect(lambda url:b"rate limited",{},NOW,pause=lambda _:None)["status"],"UNAVAILABLE")
        self.assertEqual(collect(lambda url:b'{"articles":[]}',{},NOW)["status"],"FETCHED")
    def test_fallback_is_explicitly_partial(self):
        answers=iter([b"rate limited",b'{"articles":[]}'])
        result=collect(lambda _:next(answers),{},NOW,pause=lambda _:None)
        self.assertEqual(result["status"],"PARTIAL_FALLBACK")
        self.assertEqual(result["attempt_errors"][0]["error_type"],"JSONDecodeError")
    def test_rate_limit_never_triggers_second_query(self):
        from urllib.error import HTTPError
        calls=[]
        def fetch(url):
            calls.append(url)
            raise HTTPError(url,429,"rate limited",{},None)
        result=collect(fetch,{},NOW,pause=lambda _:self.fail("Unexpected retry"))
        self.assertEqual(result["status"],"RATE_LIMITED")
        self.assertEqual(len(calls),1)
    def test_sector_medians_and_missing_iv(self):
        sec={"IT":{"symbols":["A","B","C","D","E"]}}
        row=dict(oi_pcr=1.2,pcr_change=.1,volume_pcr=1.1,call_wall_shift_pct=1,
                 call_prior_wall_oi_change_pct=-8,volatility_model={"atm_iv_pct":20,"wing_skew_vol_points":2})
        a=aggregate(sec,{"A":row,"B":dict(row,oi_pcr=.8),"C":dict(row,oi_pcr=5)})["IT"]
        self.assertEqual(a["median_oi_pcr"],1.2)
        self.assertEqual(a["pcr_covered"],3)
        self.assertEqual(a["call_wall_release_breadth"],1)
        self.assertEqual(a["median_atm_iv_pct"],20)
        self.assertIsNone(a["median_term_slope_vol_points"])
        self.assertIsNone(aggregate(sec,{"A":row,"B":row})["IT"]["median_oi_pcr"])
    def test_date_mismatch_fails_closed(self):
        s={"market_date":"2026-12-11","membership_mode":"DATED_MEMBERSHIP","sectors":{}}
        a=build(Path("/unused"),{"marketDate":"2026-12-10","status":"FETCHED"},s)
        self.assertEqual(a["status"],"UNAVAILABLE")
        self.assertEqual(a["sectors"],{})
    def test_capture_uses_same_archive_and_stock_only(self):
        header="FinInstrmTp,TckrSymb,BizDt,XpryDt,SttlmPric,UndrlygPric,OpnIntrst,ChngInOpnIntrst,TtlTradgVol,StrkPric,OptnTp,ClsPric,NewBrdLotQty\n"
        # Exercise actual UDiFF OptnTp field, not a synthetic alias.
        data=header+"STF,A,2026-12-11,2026-12-29,101,100,1000,10,100,,,101,10\n"+"STO,A,2026-12-11,2026-12-29,3,100,100,10,20,100,CE,3,10\n"+"IDO,NIFTY,2026-12-11,2026-12-29,3,100,100,10,20,100,CE,3,10\n"
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:z.writestr("sample.csv",data)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"capture.json"
            with patch("scripts.nse.fetch_fo_bhavcopy.urllib.request.urlopen",return_value=io.BytesIO(buf.getvalue())) as fetch:
                _,futures=fetch_for_date(date(2026,12,11),out)
                self.assertEqual(fetch.call_count,1)
            rows=json.loads(out.read_text())
            self.assertEqual(len(futures),1)
            self.assertEqual(rows["status"],"FETCHED")
            self.assertEqual([r["symbol"] for r in rows["rows"]],["A"])
