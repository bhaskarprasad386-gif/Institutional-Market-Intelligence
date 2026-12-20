import csv,tempfile,unittest,zipfile
from pathlib import Path
from annual_nse_reconciliation import reconcile
class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.p=Path(t.name)/"equity.zip";self.ref=Path(t.name)/"reference.csv"
    def setup_rows(self,body,ref,approved="yes"):
        with zipfile.ZipFile(self.p,"w") as z:
            z.writestr("EQUITY_2022/EQUITY_2022_YEARLY.csv",
                "SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE\n"+body)
        with self.ref.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["symbol","date","open","high","low","close","source_id","approved"])
            if ref: w.writerow(["ABC","2022-01-03",*ref,"official-daily-source",approved])
    def test_verified_conflict_with_independent_match(self):
        self.setup_rows("ABC,EQ,03-JAN-22,100,110,90,105\nABC,EQ,03-JAN-22,100,110,90,104\n",
                        [100,110,90,104])
        r,rows=reconcile(self.p,2022,self.ref)
        self.assertEqual(r["status_counts"]["VERIFIED_CONFLICT_RESOLVED"],1)
        self.assertEqual(rows[0]["close"],"104")
    def test_unverified_conflict_blocks(self):
        self.setup_rows("ABC,EQ,03-JAN-22,100,110,90,105\nABC,EQ,03-JAN-22,100,110,90,104\n",None)
        r,rows=reconcile(self.p,2022,self.ref)
        self.assertEqual(r["unresolved_sessions"],1);self.assertEqual(rows,[])
    def test_mismatching_reference_blocks(self):
        self.setup_rows("ABC,EQ,03-JAN-22,100,110,90,105\n",[100,110,90,106])
        r,rows=reconcile(self.p,2022,self.ref)
        self.assertEqual(r["status_counts"]["REFERENCE_MISMATCH"],1);self.assertFalse(rows)
    def test_unapproved_reference_rejected(self):
        self.setup_rows("ABC,EQ,03-JAN-22,100,110,90,105\n",[100,110,90,105],"no")
        with self.assertRaises(ValueError):reconcile(self.p,2022,self.ref)
    def test_duplicate_reference_rejected(self):
        self.setup_rows("ABC,EQ,03-JAN-22,100,110,90,105\n",[100,110,90,105])
        with self.ref.open("a") as f:f.write("ABC,2022-01-03,100,110,90,105,other,yes\n")
        with self.assertRaises(ValueError):reconcile(self.p,2022,self.ref)
    def test_year_mismatch(self):
        self.setup_rows("ABC,EQ,03-JAN-23,100,110,90,105\n",None)
        with self.assertRaises(ValueError):reconcile(self.p,2022,self.ref)
if __name__=="__main__":unittest.main()
