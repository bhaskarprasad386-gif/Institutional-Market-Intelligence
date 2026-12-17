import tempfile
import unittest
from pathlib import Path
from session_alignment_audit import audit_sessions

class SessionAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Path(self.tmp.name)/"stock.csv"
        self.b=Path(self.tmp.name)/"bench.csv"
        self.s.write_text("date,symbol,open,high,low,close,adjusted\n2026-12-14,ABC,100,105,95,101,true\n")
        self.b.write_text("date,close\n2026-12-14,25000\n")
    def run_audit(self):
        return audit_sessions(self.s,self.b,symbol="ABC")
    def test_aligned(self):
        x=self.run_audit()
        self.assertTrue(x["eligible"])
        self.assertEqual(x["aligned_sessions"],1)
    def test_missing_benchmark_blocks(self):
        self.b.write_text("date,close\n2026-12-15,25000\n")
        x=self.run_audit()
        self.assertFalse(x["eligible"])
        self.assertEqual(x["missing_benchmark_dates"],["2026-12-14"])
    def test_unadjusted_blocks(self):
        self.s.write_text(self.s.read_text().replace(",true",",False"))
        self.assertIn("UNADJUSTED_STOCK:2026-12-14",self.run_audit()["errors"])
    def test_duplicate_stock_blocks(self):
        self.s.write_text(self.s.read_text()+"2026-12-14,ABC,100,105,95,101,true\n")
        self.assertFalse(self.run_audit()["eligible"])
    def test_invalid_benchmark_blocks(self):
        self.b.write_text("date,close\n2026-12-14,-1\n")
        self.assertIn("BAD_BENCHMARK_CLOSE:2026-12-14",self.run_audit()["errors"])
    def test_other_symbol_does_not_satisfy(self):
        self.s.write_text(self.s.read_text().replace("ABC","XYZ"))
        self.assertIn("NO_STOCK_SESSIONS",self.run_audit()["errors"])

if __name__=="__main__":
    unittest.main()
