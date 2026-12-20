import tempfile,unittest,zipfile
from pathlib import Path
from annual_nse_duplicate_audit import audit_equity_zip
class AnnualDuplicateAuditTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.p=Path(t.name)/"test.zip"
    def write(self,lines):
        with zipfile.ZipFile(self.p,"w") as z:
            z.writestr("EQUITY_2022/EQUITY_2022_YEARLY.csv",
                "SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE\n"+lines)
    def test_conflicting_prices_block(self):
        self.write("ABC,EQ,03-JAN-22,100,110,90,105\nABC,EQ,03-JAN-22,101,110,90,105\n")
        x=audit_equity_zip(self.p,2022)
        self.assertEqual(x["conflicting_stock_sessions"],1)
        self.assertFalse(x["backtest_eligible_without_reconciliation"])
    def test_identical_duplicate_is_not_conflict(self):
        self.write("ABC,EQ,03-JAN-22,100,110,90,105\nABC,EQ,03-JAN-22,100,110,90,105\n")
        x=audit_equity_zip(self.p,2022)
        self.assertEqual(x["extra_duplicate_rows"],1)
        self.assertEqual(x["conflicting_stock_sessions"],0)
    def test_non_eq_excluded(self):
        self.write("ABC,BE,03-JAN-22,100,110,90,105\n")
        self.assertEqual(audit_equity_zip(self.p,2022)["unique_stock_sessions"],0)
if __name__=="__main__":unittest.main()
