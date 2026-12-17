import tempfile
import unittest
from pathlib import Path
from nse_cm_import import parse_cm_bhavcopy,write_raw_csv

class NSECMImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"bhav.csv"
    def fixture(self,lines):
        self.p.write_text("TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric\n"+lines)
    def test_import_never_claims_adjustment(self):
        self.fixture("2026-12-15,ABC,EQ,100,110,90,105\n")
        rows=parse_cm_bhavcopy(self.p)
        self.assertEqual(len(rows),1)
        self.assertIs(rows[0]["adjusted"],False)
    def test_non_equity_skipped(self):
        self.fixture("2026-12-15,ABC,BE,100,110,90,105\n")
        self.assertEqual(parse_cm_bhavcopy(self.p),[])
    def test_bad_ohlc_rejected(self):
        self.fixture("2026-12-15,ABC,EQ,100,90,80,95\n")
        with self.assertRaises(ValueError):
            parse_cm_bhavcopy(self.p)
    def test_duplicate_rejected(self):
        self.fixture("2026-12-15,ABC,EQ,100,110,90,105\n2026-12-15,ABC,EQ,100,110,90,105\n")
        with self.assertRaises(ValueError):
            parse_cm_bhavcopy(self.p)
    def test_missing_schema_rejected(self):
        self.p.write_text("date,symbol\n2026-12-15,ABC\n")
        with self.assertRaises(ValueError):
            parse_cm_bhavcopy(self.p)
    def test_export_preserves_unadjusted(self):
        self.fixture("2026-12-15,ABC,EQ,100,110,90,105\n")
        out=Path(self.tmp.name)/"out.csv"
        write_raw_csv(parse_cm_bhavcopy(self.p),out)
        self.assertIn("False",out.read_text())

if __name__=="__main__":
    unittest.main()
