import unittest
from scripts.nse.positional_system_acceptance import build
class AcceptanceTests(unittest.TestCase):
    def test_missing_data_and_research_screen_are_distinct(self):
        b=dict(sessions=625,cash_ohlc_symbol_days=0,options_coverage={"usable_sessions":0},
            early_accumulation_timing_research={"sector_coverage":{"membership_sessions":0}},
            master_confluence_validation={"model_count":18,"screen_pass_count":0})
        r=dict(cash_recovery_sessions=625,missing_options_file_sessions=625,missing_ohlc_stock_days=128054)
        e=dict(market_date="2026-12-11",status="DEGRADED_RESEARCH",stock_universe=218,warnings=["NO_USABLE_STOCK_OPTIONS"])
        c=dict(master_selection={"market_date":"2026-12-11","status":"RESEARCH_ONLY","counts":{"WATCH_ONLY":2}})
        result=build(b,r,e,c)
        self.assertFalse(result["production_certified"])
        self.assertEqual(result["checks"]["historical_cash_ohlc"],"MISSING")
        self.assertEqual(result["checks"]["private_ownership_execution"],"NOT_VERIFIED")
        self.assertEqual(result["master_counts"],{"WATCH_ONLY":2})
        c["master_selection"]["market_date"]="2026-12-10"
        self.assertIsNone(build(b,r,e,c)["master_counts"])
