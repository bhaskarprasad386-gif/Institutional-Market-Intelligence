"""Uncertainty metrics must not disguise tiny backtest samples as certainty."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "nse"))
from fresh_positional_backtest import wilson_lower_pct, summarize, cohort_independence, research_readiness, horizon_readiness_matrix
from positional_rsi import TRIPLE_RS_ENGINES
from replay_positional_parity import key

class PositionalRiskStatisticsTests(unittest.TestCase):
    def test_engine_overlap_is_not_independent_trade_count(self):
        d="2026-01-02"
        observed={key("RSI30_RS20","A",d,d,30):{},
                  key("RSI30_RS5_RS20","A",d,d,30):{},
                  key("RSI35_RS20","A",d,d,35):{},
                  key("RSI30_RS20","B",d,d,30):{}}
        counts=cohort_independence(observed)
        self.assertEqual(counts["engineSignalRows"],4)
        self.assertEqual(counts["uniqueStockEvents"],2)
        self.assertEqual(counts["overlappingEngineRows"],2)
        self.assertEqual(counts["uniqueSymbols"],2)

    def test_research_readiness_blocks_tiny_or_unreviewed_samples(self):
        baseline={"decidedSampleSize":8,"matureCoveragePct":100,"matureDecidedCoveragePct":100,"distinctStocks":12,"distinctConfirmationDates":12,"review":0,"matureReview":0}
        self.assertEqual(research_readiness(baseline)["status"],"INSUFFICIENT_EVIDENCE")
        self.assertIn("INSUFFICIENT_DECIDED_SAMPLE",research_readiness(baseline)["reasons"])
        ready={**baseline,"decidedSampleSize":35}
        self.assertEqual(research_readiness(ready)["status"],"RESEARCH_SAMPLE_READY")
        self.assertIs(research_readiness(ready)["activationAuthorized"],False)
        self.assertIn("UNRESOLVED_REVIEW",research_readiness({**ready,"review":1})["reasons"])
        self.assertIn("INSUFFICIENT_MATURE_COVERAGE",research_readiness({**ready,"matureDecidedCoveragePct":50})["reasons"])

    def test_matured_reviews_do_not_satisfy_readiness(self):
        metrics={"decidedSampleSize":40,"matureCoveragePct":100,
                 "matureDecidedCoveragePct":20,"review":0,"matureReview":0}
        self.assertIn("INSUFFICIENT_MATURE_COVERAGE",research_readiness(metrics)["reasons"])

    def test_repeated_trades_in_one_stock_do_not_pass_diversity_gate(self):
        metrics={"decidedSampleSize":80,"matureCoveragePct":100,
                 "matureDecidedCoveragePct":100,"distinctStocks":1,"distinctConfirmationDates":12,
                 "review":0,"matureReview":0}
        self.assertIn("INSUFFICIENT_STOCK_DIVERSITY",research_readiness(metrics)["reasons"])
        self.assertEqual(research_readiness({**metrics,"distinctStocks":10})["status"],"RESEARCH_SAMPLE_READY")

    def test_single_market_day_does_not_pass_temporal_diversity(self):
        metrics={"decidedSampleSize":80,"matureDecidedCoveragePct":100,
                 "distinctStocks":30,"distinctConfirmationDates":1,
                 "review":0,"matureReview":0}
        self.assertIn("INSUFFICIENT_TEMPORAL_DIVERSITY",research_readiness(metrics)["reasons"])
        self.assertEqual(research_readiness({**metrics,"distinctConfirmationDates":10})["status"],"RESEARCH_SAMPLE_READY")

    def test_readiness_matrix_preserves_target_horizon_distinctions(self):
        six={"researchReadiness":{"status":"RESEARCH_SAMPLE_READY","activationAuthorized":False}}
        one={"researchReadiness":{"status":"INSUFFICIENT_EVIDENCE","activationAuthorized":False}}
        matrix=horizon_readiness_matrix({"RSI30_RS20":{"horizons":{
            "sixMonths":{"10":six,"20":one},"oneYear":{"10":one}}}})
        self.assertEqual(matrix["RSI30_RS20"]["sixMonths"]["10"]["status"],"RESEARCH_SAMPLE_READY")
        self.assertEqual(matrix["RSI30_RS20"]["oneYear"]["10"]["status"],"INSUFFICIENT_EVIDENCE")

    def test_zero_or_invalid_sample_is_unknown(self):
        self.assertIsNone(wilson_lower_pct(0, 0))
        self.assertIsNone(wilson_lower_pct(2, 1))
        self.assertIsNone(wilson_lower_pct(-1, 10))
    def test_perfect_small_sample_not_certainty(self):
        self.assertLess(wilson_lower_pct(8, 8), 70)
        self.assertLess(wilson_lower_pct(8, 8), wilson_lower_pct(80, 80))
        self.assertAlmostEqual(wilson_lower_pct(0, 8), 0, places=8)
    def test_summary_separates_pending_from_decided(self):
        d="2026-01-02"
        engine=TRIPLE_RS_ENGINES[0]
        win={"deadline":"2026-07-02","status":"MATURED","targets":{"10":{"status":"HIT","calendarDays":10}}}
        pending={"deadline":"2027-01-02","status":"PENDING","targets":{"10":{"status":"PENDING"}}}
        obs={key(engine,"A",d,d,30):{"sixMonths":win,"oneYear":pending},
             key(engine,"B",d,d,30):{"sixMonths":pending,"oneYear":pending}}
        metrics=summarize(obs,"2026-12-11")[engine]["horizons"]["sixMonths"]["10"]
        self.assertEqual(metrics["decidedSampleSize"],1)
        self.assertEqual(metrics["pending"],1)
        self.assertEqual(metrics["allSignalHitPct"],50)
        self.assertLess(metrics["decidedWilson95LowerPct"],50)

if __name__=="__main__":
    unittest.main()
