import unittest
from scripts.nse.build_sector_catalysts import publication_time,parse_rss
from scripts.nse.positional_stock_confluence import overlay

class DataIntegrityTests(unittest.TestCase):
    def test_explicit_zones(self):
        for raw in ("Fri, 11 Dec 2026 18:30:00 IST","11-Dec-2026 18:30:00 IST","2026-12-11T18:30:00+05:30","2026-12-11T13:00:00Z"):
            self.assertEqual(publication_time(raw).timestamp(),publication_time("2026-12-11T13:00:00Z").timestamp())
        for raw in ("","11-Dec-2026 18:30:00","2026-12-11T18:30:00"):
            with self.assertRaises(ValueError):publication_time(raw)
    def test_rss_time_diagnostics(self):
        raw=b'<rss><channel><item><title>ABC: Financial Results</title><link>https://nsearchives.nseindia.com/filing</link><pubDate>11-Dec-2026 18:30:00 IST</pubDate></item><item><title>Unknown</title><pubDate>bad</pubDate></item></channel></rss>'
        d={}
        rows=parse_rss(raw,"NSE_FINANCIALS",{"example limited":"ABC"},"2026-12-13T12:00:00Z",d)
        self.assertEqual(len(rows),1)
        self.assertEqual(d["invalid_time"],1)
        self.assertEqual(d["timestamp_samples"][0]["raw"],"bad")
    def setUp(self):
        self.s=dict(market_date="2026-12-11",membership_key="abc",membership_mode="DATED_MEMBERSHIP",sectors={"IT":{"symbols":["A","B"]}},stock_ranking={"IT":[dict(symbol="A",rank=1,status="RESEARCH_ELIGIBLE"),dict(symbol="B",rank=2,status="WATCH_ONLY")]})
        self.d=dict(market_date="2026-12-11",membership_key="abc",membership_mode="DATED_MEMBERSHIP",stocks={s:dict(pcr_change=.1,put_oi_change_pct=4,call_oi_change_pct=0,atm_iv_pct=25) for s in ("A","B")})
        self.c=dict(asof="2026-12-11T14:00:00+00:00",sectors={"IT":{"stock_directions":{"A":"POSITIVE","B":"POSITIVE"}}})
    def test_base_gate_and_alignment(self):
        x=overlay(self.s,self.d,self.c)
        self.assertFalse(x["production_certified"])
        self.assertEqual([r["status"] for r in x["sectors"]["IT"]],["ALIGNED_RESEARCH_WATCH","BASE_WATCH_ONLY"])
    def test_no_other_stock_or_news_vote(self):
        c=dict(self.c,sectors={"IT":{"stock_directions":{"B":"POSITIVE"}}},public_broker_news={"matched":50})
        x=overlay(self.s,self.d,c)["sectors"]["IT"][0]
        self.assertEqual(x["fundamental"],"MISSING")
        self.assertEqual(x["status"],"UNCONFIRMED_RESEARCH_WATCH")
    def test_conflict_and_mismatch(self):
        c=dict(self.c,sectors={"IT":{"stock_directions":{"A":"NEGATIVE"}}})
        self.assertEqual(overlay(self.s,self.d,c)["sectors"]["IT"][0]["status"],"CONFLICT")
        x=overlay(self.s,dict(self.d,membership_key="wrong"),self.c)["sectors"]["IT"][0]
        self.assertEqual(x["options"],"MISSING")
        self.assertEqual(x["status"],"UNCONFIRMED_RESEARCH_WATCH")
    def test_iv_and_date_required(self):
        d=dict(self.d,stocks={"A":dict(self.d["stocks"]["A"],atm_iv_pct=None)})
        self.assertEqual(overlay(self.s,d,self.c)["sectors"]["IT"][0]["status"],"UNCONFIRMED_RESEARCH_WATCH")
        c=dict(self.c,asof="2026-12-12T14:00:00+00:00")
        self.assertEqual(overlay(self.s,self.d,c)["sectors"]["IT"][0]["fundamental"],"MISSING")
