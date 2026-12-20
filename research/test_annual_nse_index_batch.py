import tempfile,unittest,zipfile,csv
from pathlib import Path
from annual_nse_index_batch import import_nifty_year,combine_index_years,write_benchmark
class IndexBatchTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.p=Path(t.name)/"i.zip"
    def make(self,rows):
        with zipfile.ZipFile(self.p,"w") as z:
            z.writestr("INDEX_2022/INDEX_2022_YEARLY.csv",
                "Date,Index,Open,High,Low,Close,Turnover,Traded Quantity\n"+rows)
    def test_skip_weekend_debt_index(self):
        self.make("01-JAN-22,NIFTY 3 YEAR SDL INDEX,,,,1967,,\n03-JAN-22,NIFTY 50,17000,17500,16900,17400,,\n")
        x=import_nifty_year(self.p,2022)
        self.assertEqual(x["sessions"],1);self.assertEqual(x["rows"][0]["date"],"2022-01-03")
    def test_duplicate_rejected(self):
        row="03-JAN-22,NIFTY 50,17000,17500,16900,17400,,\n"
        self.make(row+row)
        with self.assertRaises(ValueError):import_nifty_year(self.p,2022)
    def test_bad_ohlc(self):
        self.make("03-JAN-22,NIFTY 50,17000,16000,16900,17400,,\n")
        with self.assertRaises(ValueError):import_nifty_year(self.p,2022)
    def test_missing_benchmark(self):
        self.make("01-JAN-22,NIFTY 3 YEAR SDL INDEX,,,,1967,,\n")
        with self.assertRaises(ValueError):import_nifty_year(self.p,2022)
    def test_export(self):
        self.make("03-JAN-22,NIFTY 50,17000,17500,16900,17400,,\n")
        result=combine_index_years({2022:self.p})
        target=self.p.parent/"bench.csv";write_benchmark(result,target)
        with target.open() as f:rows=list(csv.DictReader(f))
        self.assertEqual(rows[0]["close"],"17400")
        self.assertFalse(result["source_verified"])
if __name__=="__main__":unittest.main()
