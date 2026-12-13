import unittest
from scripts.nse.positional_sector_confluence import combine

class SectorConfluenceTests(unittest.TestCase):
    def setUp(self):
        self.s=dict(market_date="2026-12-11",membership_key="abc",membership_mode="DATED_MEMBERSHIP",
                    sectors={"IT":dict(symbols=["A","B","C","D","E"],phase="EMERGING",confirmation="SUPPORTED")})
        self.d=dict(market_date="2026-12-11",membership_key="abc",membership_mode="DATED_MEMBERSHIP",
                    sectors={"IT":dict(median_pcr_change=.1,call_wall_release_breadth=.5)})
        self.c=dict(asof="2026-12-11T14:00:00+00:00",sectors={"IT":dict(stock_directions={"A":"POSITIVE","B":"POSITIVE"})})
    def test_aligned_evidence_is_research_watch_not_forecast(self):
        x=combine(self.s,self.d,self.c)
        self.assertEqual(x["sectors"]["IT"]["status"],"MULTI_LAYER_RESEARCH_WATCH")
        self.assertFalse(x["production_certified"])
    def test_mismatched_derivatives_and_news_are_not_votes(self):
        c=dict(self.c,sectors={},public_broker_news={"matched":99})
        x=combine(self.s,dict(self.d,membership_key="wrong"),c)["sectors"]["IT"]
        self.assertEqual(x["options"],"INSUFFICIENT_DATA")
        self.assertEqual(x["fundamental"],"INSUFFICIENT_DATA")
        self.assertEqual(x["status"],"MARKET_WATCH_UNCONFIRMED")
    def test_fundamental_conflict_and_date(self):
        c=dict(self.c,sectors={"IT":{"stock_directions":{"A":"POSITIVE","B":"NEGATIVE"}}})
        self.assertEqual(combine(self.s,self.d,c)["sectors"]["IT"]["status"],"FUNDAMENTAL_CONFLICT")
        c["asof"]="2026-12-12T14:00:00+00:00"
        self.assertEqual(combine(self.s,self.d,c)["sectors"]["IT"]["fundamental"],"INSUFFICIENT_DATA")
