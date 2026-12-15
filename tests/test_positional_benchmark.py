import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from positional_benchmark import annotate_horizon
from fresh_positional_backtest import summarize
from positional_rsi import LEGACY_ENGINES
from replay_positional_parity import key

class BenchmarkTests(unittest.TestCase):
    def test_target_date_independent_benchmark(self):
        dates=["2026-01-02","2026-01-05","2026-01-06"]
        h={"deadline":"2026-07-02","lastObservation":dates[-1],"lastReturnPct":-5,
           "status":"MATURED","intradayCoverageComplete":True,"firstLaterHighAtCost":dates[1],
           "targets":{"10":{"status":"HIT","date":dates[1],"returnPct":10,"calendarDays":3},
                      "20":{"status":"NOT_HIT"},"30":{"status":"NOT_HIT"}}}
        result=annotate_horizon(h,dates[0],{dates[0]:100},dict(zip(dates,[101,105,110])),dates)
        self.assertAlmostEqual(result["targets"]["10"]["excessReturnPct"],5)
        self.assertAlmostEqual(result["targets"]["20"]["excessReturnPct"],-15)
        e=LEGACY_ENGINES[0]
        s=summarize({key(e,"X","2026-01-01","2026-01-01",30):{"sixMonths":result}},"2026-12-11")[e]["horizons"]["sixMonths"]
        self.assertEqual(s["20"]["failedTargetLossAtDeadline"],1)
        self.assertEqual(s["20"]["failedTargetLaterCostTouch"],1)
        self.assertEqual(s["10"]["decidedOutperformedBenchmark"],1)
    def test_missing_benchmark_not_zero(self):
        h={"lastObservation":"2026-01-05","lastReturnPct":2,"targets":{"10":{"status":"PENDING"}}}
        x=annotate_horizon(h,"2026-01-02",{"2026-01-02":100},{"2026-01-05":110},["2026-01-02","2026-01-05"])
        self.assertIsNone(x["targets"]["10"]["benchmarkReturnPct"])
