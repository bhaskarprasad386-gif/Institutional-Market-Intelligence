import unittest
from unittest.mock import patch
from datetime import date,timedelta
from scripts.nse.positional_eod_quality import build as quality
from scripts.nse.positional_private_master import build

NOW="2026-12-11T14:00:00Z"
def inputs():
    s=dict(market_date="2026-12-11",membership_key="key",sectors={"TECH":{"symbols":["A"]}})
    m=dict(market_date=s["market_date"],membership_key="key",asof=NOW,status="RESEARCH_ONLY",
        sectors={"TECH":[dict(symbol="A",status="MASTER_RESEARCH_WATCH",breakout_quality_status="PASS")]})
    return s,m
class PrivateMasterTests(unittest.TestCase):
    @patch("scripts.nse.positional_private_master.ownership")
    def test_ownership_required_and_conflict(self,own):
        s,m=inputs()
        for state,expected in (("MISSING_DISCLOSURES","WATCH_ONLY"),("CONFLICT_CONTEXT","CONFLICT"),
            ("OWNERSHIP_ROLLOVER_RESEARCH_CONTEXT","FULL_PRIVATE_RESEARCH_WATCH")):
            own.return_value={"stocks":{"A":{"sector":"TECH","status":state}}}
            r=build(s,m,[],[],[],NOW)["stocks"]["A"]
            self.assertEqual(r["status"],expected)
            self.assertFalse(r["production_eligible"])
        m["sectors"]["TECH"][0]["breakout_quality_status"]="REJECTED"
        self.assertEqual(build(s,m,[],[],[],NOW)["stocks"]["A"]["status"],"WATCH_ONLY")
    @patch("scripts.nse.positional_private_master.ownership")
    def test_cohort_and_duplicates(self,own):
        s,m=inputs();m["membership_key"]="other"
        self.assertEqual(build(s,m,[],[],[],NOW)["status"],"UNMATCHED_EOD_BUNDLE")
        own.assert_not_called()
        s,m=inputs();m["sectors"]["TECH"]*=2
        own.return_value={"stocks":{"A":{"sector":"TECH","status":"OWNERSHIP_ROLLOVER_RESEARCH_CONTEXT"}}}
        self.assertEqual(build(s,m,[],[],[],NOW)["stocks"]["A"]["status"],"CONFLICT")
class EodQualityTests(unittest.TestCase):
    @patch("scripts.nse.positional_eod_quality.rollover_cost_alignment",return_value="PASS")
    @patch("scripts.nse.positional_eod_quality.participation_persistence",return_value="PASS")
    @patch("scripts.nse.positional_eod_quality.candle_acceptance",return_value="PASS")
    @patch("scripts.nse.positional_eod_quality.common_contract_features",return_value=({"oi_change5_pct":3,"oi_positive_days":4},"OK"))
    @patch("scripts.nse.positional_eod_quality.setup",return_value={"state":"PRE"})
    def test_current_gate_and_action_boundary(self,setup,oi,candle,participation,roll):
        days=[(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(26)]
        cash=[{"A":{"close":100}} for _ in days];futures=[{"A":{}} for _ in days]
        ranks={"TECH":[dict(symbol="A",status="RESEARCH_ELIGIBLE"),dict(symbol="B",status="WATCH_ONLY")]}
        r=quality(days,cash,futures,ranks,{},[])["TECH"]
        self.assertEqual(r["A"]["status"],"PASS")
        self.assertNotIn("B",r)
        candle.return_value="MISSING_OHLC"
        self.assertEqual(quality(days,cash,futures,ranks,{},[])["TECH"]["A"]["status"],"MISSING_EVIDENCE")
        self.assertEqual(quality(days,cash,futures,ranks,{},[dict(symbol="A",date=days[-1])])["TECH"]["A"]["status"],"ACTION_BOUNDARY")
