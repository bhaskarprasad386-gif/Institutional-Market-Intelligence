import unittest
from scripts.nse.positional_master_validation import build,SPLITS

def sample(n=35,dates=32,net=2,unresolved=0):
    return dict(n=n,signal_dates=dates,net3=.5,net10=1,net15=net,mae3=-1,
        early_favorable_pct=55,adverse3_pct=20,unresolved_outcomes=unresolved)
def report(row=None):
    row=sample() if row is None else row
    return dict(cash_ohlc_symbol_days=0,early_accumulation_timing_research=dict(
        sector_coverage=dict(membership_sessions=0,option_sessions=0),
        splits={s:dict(variants={"BASE":dict(row)},guarded_variants={},
            sector_variants={"SECTOR_PCR":dict(row)},migration_variants={}) for s in SPLITS}))
class MasterValidationTests(unittest.TestCase):
    def test_good_screen_never_certifies(self):
        r=build(report())
        self.assertEqual(r["models"]["BASE"]["status"],"EVIDENCE_SCREEN_ONLY")
        self.assertEqual(r["screen_pass_count"],1)
        self.assertFalse(r["production_certified"])
        self.assertIn("MATCHED_CASH_OHLC",r["data_gaps"])
    def test_missing_sector_and_options(self):
        r=build(report())["models"]["SECTOR_PCR"]
        self.assertIn("MISSING_SECTOR_HISTORY",r["reasons"])
        self.assertIn("MISSING_OPTIONS_HISTORY",r["reasons"])
    def test_small_samples_and_clustered_dates(self):
        r=build(report(sample(40,3)))["models"]["BASE"]
        self.assertIn("HOLDOUT_INSUFFICIENT_SAMPLE",r["reasons"])
        r=build(report(sample(2,2)))["models"]["BASE"]
        self.assertEqual(r["status"],"NOT_VALIDATED")
    def test_negative_holdout_is_not_rescued_by_development(self):
        r=report()
        r["early_accumulation_timing_research"]["splits"]["holdout"]["variants"]["BASE"]["net15"]=-1
        a=build(r)["models"]["BASE"]
        self.assertIn("HOLDOUT_NONPOSITIVE_NET15",a["reasons"])
    def test_unresolved_or_nonfinite_results(self):
        a=build(report(sample(unresolved=1)))["models"]["BASE"]
        self.assertIn("VALIDATION_UNRESOLVED_OUTCOMES",a["reasons"])
        a=build(report(sample(net=float("nan"))))["models"]["BASE"]
        self.assertIn("HOLDOUT_MISSING_OUTCOMES",a["reasons"])
    def test_missing_split_model_is_not_zero_return(self):
        r=report()
        del r["early_accumulation_timing_research"]["splits"]["holdout"]["variants"]["BASE"]
        a=build(r)["models"]["BASE"]
        self.assertIn("HOLDOUT_INSUFFICIENT_SAMPLE",a["reasons"])
        self.assertIsNone(a["splits"]["holdout"]["net15"])

    def test_recent_coverage_cannot_validate_earlier_splits(self):
        r=report()
        r["early_accumulation_timing_research"]["sector_coverage"].update(membership_sessions=5,option_sessions=5)
        r["chronological_data_coverage"]={s:dict(sector_signal_sessions=5 if s=="holdout" else 0,
            joint_options_sector_signal_sessions=5 if s=="holdout" else 0) for s in SPLITS}
        a=build(r)["models"]["SECTOR_PCR"]
        self.assertIn("DEVELOPMENT_NO_MATCHED_SECTOR_SIGNAL_DATES",a["reasons"])
        self.assertIn("VALIDATION_NO_JOINT_OPTIONS_SECTOR_SIGNAL_DATES",a["reasons"])
        self.assertNotIn("HOLDOUT_NO_JOINT_OPTIONS_SECTOR_SIGNAL_DATES",a["reasons"])
    def test_independent_sector_and_option_coverage_is_not_joint_coverage(self):
        r=report()
        r["early_accumulation_timing_research"]["sector_coverage"].update(membership_sessions=100,option_sessions=100)
        r["chronological_data_coverage"]={s:dict(sector_signal_sessions=50,option_signal_sessions=50,
            joint_options_sector_signal_sessions=0) for s in SPLITS}
        a=build(r)["models"]["SECTOR_PCR"]
        self.assertIn("HOLDOUT_NO_JOINT_OPTIONS_SECTOR_SIGNAL_DATES",a["reasons"])
        self.assertEqual(a["status"],"NOT_VALIDATED")
    def test_boolean_counts_rejected(self):
        a=build(report(sample(n=True,dates=True)))["models"]["BASE"]
        self.assertIn("HOLDOUT_INVALID_COUNTS",a["reasons"])
