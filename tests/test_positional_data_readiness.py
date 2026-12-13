import unittest,copy
from scripts.nse.positional_data_readiness import build,SPLITS

def fixture():
    split=dict(signal_eligible_sessions=2,futures_stock_days=4,matched_cash_ohlc_stock_days=0,
        matched_option_stock_days=0,matched_sector_stock_days=0,matched_joint_options_sector_stock_days=0)
    b=dict(sessions=10,options_coverage={"usable_sessions":0},
        early_accumulation_timing_research={"sector_coverage":{"archived_membership_sessions":0,"observed_proxy_membership_sessions":0}},
        chronological_data_coverage={s:dict(split) for s in SPLITS})
    r=dict(sessions=10,matched_futures_stock_days=20,missing_ohlc_stock_days=20,missing_options_file_sessions=10)
    return b,r
class DataReadinessTests(unittest.TestCase):
    def test_zero_data_distinct_from_strategy_failure(self):
        b,r=fixture();x=build(b,r)
        self.assertEqual(x["status"],"DATA_GAPS_PRESENT")
        self.assertEqual(x["cash_ohlc_coverage_pct"],0)
        self.assertIn("HOLDOUT_JOINT_OPTIONS_SECTOR",x["blockers"])
        self.assertFalse(x["production_certified"])
    def test_file_presence_and_proxy_membership_not_actual_full_coverage(self):
        b,r=fixture();r["missing_options_file_sessions"]=0
        b["early_accumulation_timing_research"]["sector_coverage"]["observed_proxy_membership_sessions"]=10
        x=build(b,r)
        self.assertIn("USABLE_OPTIONS_SESSION_GAPS",x["blockers"])
        self.assertIn("DATED_SECTOR_MEMBERSHIP_GAPS",x["blockers"])
    def test_complete_inputs_still_not_certified(self):
        b,r=fixture();r.update(missing_ohlc_stock_days=0,missing_options_file_sessions=0)
        b["options_coverage"]["usable_sessions"]=10
        b["early_accumulation_timing_research"]["sector_coverage"]["archived_membership_sessions"]=10
        for s in b["chronological_data_coverage"].values():
            for k in list(s):
                if k.startswith("matched_"):s[k]=4
        x=build(b,r)
        self.assertEqual(x["status"],"SIGNAL_INPUT_COVERAGE_ONLY")
        self.assertFalse(x["production_certified"])
    def test_impossible_or_mismatched_counts_rejected(self):
        b,r=fixture()
        for key,value in [("sessions",11),("missing_ohlc_stock_days",21),("missing_options_file_sessions",11)]:
            with self.assertRaises(ValueError):build(b,dict(r,**{key:value}))
        b["chronological_data_coverage"]["holdout"]["matched_joint_options_sector_stock_days"]=1
        with self.assertRaises(ValueError):build(b,r)
