import tempfile
import unittest
import zipfile
from pathlib import Path
from annual_nse_zip import equity_rows,nifty50_rows

class AnnualArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"sample.zip"
    def make(self,kind,header,body):
        with zipfile.ZipFile(self.p,"w") as z:
            z.writestr(f"{kind}_2022/{kind}_2022_YEARLY.csv",header+"\n"+body)
    def test_equity_raw(self):
        self.make("EQUITY","SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE",
                  "ABC,EQ,03-JAN-22,100,110,90,105\n")
        x=equity_rows(self.p,2022,symbol="ABC")
        self.assertEqual(x[0]["date"],"2022-01-03")
        self.assertFalse(x[0]["adjusted"])
    def test_duplicate_equity_blocks(self):
        self.make("EQUITY","SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE",
                  "ABC,EQ,03-JAN-22,100,110,90,105\nABC,EQ,03-JAN-22,100,110,90,105\n")
        with self.assertRaises(ValueError):
            equity_rows(self.p,2022,symbol="ABC")
    def test_other_series_skipped(self):
        self.make("EQUITY","SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE",
                  "ABC,BE,03-JAN-22,100,110,90,105\n")
        self.assertEqual(equity_rows(self.p,2022,symbol="ABC"),[])
    def test_nifty_identity(self):
        self.make("INDEX","Date,Index,Open,High,Low,Close",
                  "03-JAN-22,NIFTY 50,17000,17500,16900,17400\n03-JAN-22,NIFTY BANK,35000,35500,34000,35000\n")
        self.assertEqual(len(nifty50_rows(self.p,2022)),1)
    def test_bad_ohlc(self):
        self.make("INDEX","Date,Index,Open,High,Low,Close",
                  "03-JAN-22,NIFTY 50,17000,16000,16900,17400\n")
        with self.assertRaises(ValueError):
            nifty50_rows(self.p,2022)
    def test_wrong_year(self):
        self.make("INDEX","Date,Index,Open,High,Low,Close",
                  "03-JAN-23,NIFTY 50,17000,17500,16900,17400\n")
        with self.assertRaises(ValueError):
            nifty50_rows(self.p,2022)

if __name__=="__main__":
    unittest.main()
