import tempfile,unittest,zipfile
from pathlib import Path
from annual_nse_activity_audit import audit_dominance
class ActivityAuditTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.p=Path(t.name)/"x.zip"
    def make(self,body):
        with zipfile.ZipFile(self.p,"w") as z:
            z.writestr("EQUITY_2022/EQUITY_2022_YEARLY.csv",
                "SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE,TOT TRADED QTY,TOTAL TRADES\n"+body)
    def test_dominant_is_not_certified(self):
        self.make("ABC,EQ,03-JAN-22,100,110,90,105,100000,1000\nABC,EQ,03-JAN-22,100,105,90,103,10,1\n")
        x=audit_dominance(self.p,2022)
        self.assertEqual(x["dominant_activity_candidates"],1)
        self.assertFalse(x["backtest_eligible"])
        self.assertEqual(x["certified_resolved_conflicts"],0)
    def test_ambiguous(self):
        self.make("ABC,EQ,03-JAN-22,100,110,90,105,100,10\nABC,EQ,03-JAN-22,100,105,90,103,90,9\n")
        self.assertEqual(audit_dominance(self.p,2022)["ambiguous_conflicts"],1)
    def test_identical(self):
        self.make("ABC,EQ,03-JAN-22,100,110,90,105,100,10\nABC,EQ,03-JAN-22,100,110,90,105,90,9\n")
        self.assertEqual(audit_dominance(self.p,2022)["identical_duplicate_sessions"],1)
    def test_bad_ratio(self):
        self.make("")
        with self.assertRaises(ValueError):
            audit_dominance(self.p,2022,min_volume_ratio=1)
if __name__=="__main__":unittest.main()
