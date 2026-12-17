import tempfile
import unittest
from pathlib import Path
from nifty_index_import import parse_nifty50_index,write_benchmark_csv

class IndexImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/"index.csv"
    def write(self,rows):
        self.p.write_text("Index Name,Index Date,Closing Index Value\n"+rows)
    def test_date_and_close(self):
        self.write("NIFTY 50,15-Dec-2026,25000.5\n")
        self.assertEqual(parse_nifty50_index(self.p),[{"date":"2026-12-15","close":25000.5}])
    def test_other_index_rejected(self):
        self.write("NIFTY BANK,15-Dec-2026,50000\n")
        with self.assertRaises(ValueError):
            parse_nifty50_index(self.p)
    def test_duplicate_date(self):
        self.write("NIFTY 50,15-Dec-2026,25000\nNIFTY 50,15-Dec-2026,25001\n")
        with self.assertRaises(ValueError):
            parse_nifty50_index(self.p)
    def test_negative_price(self):
        self.write("NIFTY 50,15-Dec-2026,-1\n")
        with self.assertRaises(ValueError):
            parse_nifty50_index(self.p)
    def test_missing_column(self):
        self.p.write_text("Date,Price\n15-Dec-2026,25000\n")
        with self.assertRaises(ValueError):
            parse_nifty50_index(self.p)
    def test_export(self):
        self.write("NIFTY 50,15-Dec-2026,25000\n")
        out=Path(self.temp.name)/"normalized.csv"
        write_benchmark_csv(parse_nifty50_index(self.p),out)
        self.assertIn("2026-12-15",out.read_text())

if __name__=="__main__":
    unittest.main()
