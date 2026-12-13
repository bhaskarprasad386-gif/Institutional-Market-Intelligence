import unittest
from scripts.nse.positional_recovered_validation import summarize
def fixture():
    return dict(sessions=625,cash_ohlc_symbol_days=100,options_coverage={"usable_sessions":3},
        volatility_coverage={"model_symbol_days":40},
        early_accumulation_timing_research={"sector_coverage":{"membership_sessions":0}},
        master_confluence_validation={"screen_pass_count":0},
        splits={"development":{"ohlc_execution":{
            "A":{"completed":2,"status_counts":{"COMPLETE":2},"ambiguous_bars":1},
            "B":{"completed":0,"status_counts":{"MISSING_OHLC":3},"ambiguous_bars":0}},
            "structure_geometry":{"A":{"completed":1}}},
            "holdout":{"ohlc_execution":{},"structure_geometry":{}}})
class RecoveredValidationTests(unittest.TestCase):
    def test_coverage_not_profitability(self):
        r=summarize(fixture())
        self.assertEqual(r["master_screen_pass_count"],0)
        self.assertFalse(r["production_certified"])
        self.assertEqual(r["historical_sector_coverage"]["membership_sessions"],0)
    def test_split_counts_preserve_missing_and_ambiguity(self):
        r=summarize(fixture())["execution_coverage"]
        d=r["development"]
        self.assertEqual(d["ohlc_completed_variant_observations"],2)
        self.assertEqual(d["geometry_completed_variant_observations"],1)
        self.assertEqual(d["ohlc_status_counts"]["MISSING_OHLC"],3)
        self.assertEqual(d["ambiguous_bars"],1)
        self.assertEqual(d["models_with_ohlc_outcomes"],1)
        self.assertEqual(r["holdout"]["ohlc_completed_variant_observations"],0)
