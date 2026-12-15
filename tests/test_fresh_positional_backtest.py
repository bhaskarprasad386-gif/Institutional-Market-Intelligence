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
