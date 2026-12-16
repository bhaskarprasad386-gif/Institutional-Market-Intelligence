import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from fresh_positional_backtest import summarize
from replay_positional_parity import ENGINES,key

class FreshReportTests(unittest.TestCase):
    def test_separate_maturity_and_denominators(self):
        e=ENGINES[0]
        def trade(d,status,deadline):
            h={"status":"MATURED" if deadline<="2026-12-11" else "PENDING",
               "deadline":deadline,"targets":{str(n):{"status":status,"calendarDays":20} for n in (10,20,30)}}
            return {"entryPrice":100,"sixMonths":h,"oneYear":h}
        entries={
            key(e,"X","2026-01-02","2026-01-02",30):trade("2026-01-02","HIT","2026-07-05"),
            key(e,"X","2026-02-02","2026-02-02",30):trade("2026-02-02","NOT_HIT","2026-08-05"),
            key(e,"Y","2026-10-02","2026-10-02",30):trade("2026-10-02","HIT","2027-04-05"),
            key(e,"Z","2026-10-09","2026-10-09",30):{"entryPrice":None},
            key(e,"Q","2026-11-06","2026-11-06",30):trade("2026-11-06","PENDING","2027-05-09")}
        x=summarize(entries,"2026-12-11")[e]
        self.assertEqual(x["signals"],5)
        self.assertEqual(x["distinctStocks"],4)
        t=x["horizons"]["sixMonths"]["30"]
        self.assertEqual((t["win"],t["fail"],t["pending"],t["review"]),(2,1,1,1))
        self.assertAlmostEqual(t["decidedAccuracyPct"],200/3)
        self.assertEqual(t["matureAccuracyPct"],50)
        self.assertEqual(t["allSignalHitPct"],40)
    def test_no_signals_no_accuracy(self):
        t=summarize({},"2026-12-11")[ENGINES[0]]["horizons"]["oneYear"]["10"]
        self.assertIsNone(t["decidedAccuracyPct"])
        self.assertIsNone(t["matureAccuracyPct"])

class MatureEvidenceTests(unittest.TestCase):
    def sample(self, count, stocks=10, dates=10):
        rows = {}
        for i in range(count):
            day = f"2025-01-{i % dates + 1:02d}"
            symbol = f"S{(i + i // dates) % stocks}"
            h = {"deadline": "2025-07-31", "status": "MATURED",
                 "targets": {str(n): {"status": "NOT_HIT"} for n in (10, 20, 30)}}
            rows[key(ENGINES[0], symbol, day, day, 30)] = {"sixMonths": h}
        self.assertEqual(len(rows), count)
        return rows

    def metrics(self, rows):
        return summarize(rows, "2026-01-01")[ENGINES[0]]["horizons"]["sixMonths"]

    def test_early_hits_do_not_complete_sample(self):
        rows = self.sample(30)
        self.assertEqual(self.metrics(rows)["10"]["researchReadiness"]["status"], "RESEARCH_SAMPLE_READY")
        h = next(iter(rows.values()))["sixMonths"]
        h.update(status="PENDING", deadline="2026-03-01")
        h["targets"]["10"] = {"status": "HIT", "calendarDays": 1}
        t = self.metrics(rows)["10"]
        self.assertEqual(t["decidedSampleSize"], 30)
        self.assertEqual(t["matureSampleSize"], 29)
        self.assertIn("INSUFFICIENT_DECIDED_SAMPLE", t["researchReadiness"]["reasons"])

    def test_pending_rows_cannot_supply_missing_stock_or_date(self):
        rows = self.sample(30, stocks=9, dates=9)
        d = "2025-12-01"
        rows[key(ENGINES[0], "NEW", d, d, 30)] = {"sixMonths": {
            "status": "PENDING", "deadline": "2026-06-02", "targets": {"10": {"status": "PENDING"}}}}
        t = self.metrics(rows)["10"]
        self.assertEqual(t["researchReadiness"]["reasons"],
                         ["INSUFFICIENT_STOCK_DIVERSITY", "INSUFFICIENT_TEMPORAL_DIVERSITY"])
        self.assertEqual((t["distinctStocks"], t["distinctConfirmationDates"]), (9, 9))

    def test_same_confirmation_different_signals_share_one_entry(self):
        from fresh_positional_backtest import cohort_independence
        rows = self.sample(29)
        k = next(iter(rows))
        rows[key(k[0], k[1], "2024-12-30", k[3], 30)] = rows[k]
        counts = cohort_independence(rows)
        self.assertEqual(counts["uniqueStockEvents"], 29)
        self.assertEqual(counts["uniqueSignalEvents"], 30)
        t = self.metrics(rows)["10"]
        self.assertEqual(t["researchReadiness"]["matureDecidedEvents"], 29)
        self.assertIn("INSUFFICIENT_DECIDED_SAMPLE", t["researchReadiness"]["reasons"])

    def test_repeated_outcomes_cannot_inflate_event_coverage(self):
        rows = self.sample(30)
        k = next(iter(rows))
        for i in range(8):
            d = f"2025-12-{i+1:02d}"
            rows[key(k[0], "NEW", d, d, 30)] = {"sixMonths": {
                "status": "PENDING", "deadline": "2026-06-02", "targets": {"10": {"status": "PENDING"}}}}
        for day in range(1, 5):
            rows[key(k[0], k[1], f"2024-12-{day:02d}", k[3], 30)] = rows[k]
        t = self.metrics(rows)["10"]
        self.assertGreater(t["matureDecidedCoveragePct"], 80)
        self.assertAlmostEqual(t["matureEventCoveragePct"], 100 * 30 / 38)
        self.assertEqual(t["researchReadiness"]["reasons"], ["INSUFFICIENT_MATURE_COVERAGE"])
