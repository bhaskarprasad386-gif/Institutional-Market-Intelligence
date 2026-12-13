import unittest
from copy import deepcopy
from scripts.nse.positional_rollover_options import overlay,option_evidence

def fixtures():
    s=dict(market_date="2026-12-11",membership_key="cohort",membership_mode="DATED_MEMBERSHIP",
        sectors={"A":{"symbols":["S"]}},
        stock_ranking={"A":[dict(symbol="S",rank=1,status="RESEARCH_ELIGIBLE")]},
        sector_rollover={"sectors":{"A":{"symbols":["S"]}}},
        stock_rollover={"sectors":{"A":[dict(symbol="S",expiry="2026-12-29",status="ROLLOVER_CONFLUENCE_WATCH")]}})
    d=dict(market_date=s["market_date"],membership_key=s["membership_key"],membership_mode=s["membership_mode"],
        status="RESEARCH_ONLY",stocks={"S":dict(expiry="2026-12-29",lot_comparable=True,paired_strikes=5,
            pcr_change=.1,put_oi_change_pct=5,call_oi_change_pct=0,iv_model="BLACK76_EOD_ESTIMATE",
            atm_iv_pct=25,wing_skew_vol_points=2,iv_term_slope_vol_points=-1)})
    return s,d

def row(s,d):return overlay(s,d)["sectors"]["A"][0]

class RolloverOptionsTests(unittest.TestCase):
    def test_exact_match_and_iv_context(self):
        s,d=fixtures()
        r=row(s,d)
        self.assertEqual(r["status"],"ROLLOVER_OPTIONS_RESEARCH_WATCH")
        self.assertEqual(r["iv_status"],"MODEL_AVAILABLE")
        self.assertEqual(r["wing_skew_vol_points"],2)
        self.assertFalse(overlay(s,d)["production_certified"])
        d["stocks"]["S"]["wing_skew_vol_points"]=-10
        self.assertEqual(row(s,d)["status"],"ROLLOVER_OPTIONS_RESEARCH_WATCH")
    def test_date_cohort_mode_mismatch(self):
        for key in ("market_date","membership_key","membership_mode","status"):
            s,d=fixtures()
            d[key]="wrong"
            r=row(s,d)
            self.assertEqual(r["status"],"UNCONFIRMED_WATCH")
            self.assertIsNone(r["pcr_change"])
            self.assertFalse(overlay(s,d)["options_matched"])
    def test_expiry_mismatch_blocks_pcr_and_iv(self):
        s,d=fixtures()
        d["stocks"]["S"]["expiry"]="2027-01-28"
        r=row(s,d)
        self.assertEqual(r["options"],"EXPIRY_MISMATCH")
        self.assertIsNone(r["pcr_change"])
        self.assertIsNone(r["atm_iv_pct"])
    def test_lot_and_strike_quality(self):
        for key,value in (("lot_comparable",False),("paired_strikes",2)):
            s,d=fixtures()
            d["stocks"]["S"][key]=value
            r=row(s,d)
            self.assertEqual(r["options"],"CONTRACT_QUALITY_UNCONFIRMED")
            self.assertIsNone(r["atm_iv_pct"])
    def test_opposing_pcr_and_missing_model(self):
        s,d=fixtures()
        d["stocks"]["S"].update(pcr_change=-.1,call_oi_change_pct=5)
        self.assertEqual(row(s,d)["status"],"OPTIONS_CONFLICT")
        s,d=fixtures()
        d["stocks"]["S"]["iv_model"]=None
        self.assertEqual(row(s,d)["status"],"UNCONFIRMED_WATCH")
    def test_no_promotion_or_substitute_rollover(self):
        s,d=fixtures()
        s["stock_ranking"]["A"][0]["status"]="WATCH_ONLY"
        self.assertEqual(row(s,d)["status"],"BASE_WATCH_ONLY")
        s,d=fixtures()
        s["stock_rollover"]["sectors"]["A"][0]["status"]="WATCH_ONLY"
        self.assertEqual(row(s,d)["status"],"UNCONFIRMED_WATCH")
        s,d=fixtures()
        s["sector_rollover"]["sectors"]["A"]["symbols"]=[]
        self.assertEqual(row(s,d)["status"],"UNCONFIRMED_WATCH")
    def test_missing_option_stock(self):
        s,d=fixtures()
        d["stocks"]={}
        self.assertEqual(row(s,d)["options"],"MISSING")
        self.assertEqual(row(s,d)["status"],"UNCONFIRMED_WATCH")
