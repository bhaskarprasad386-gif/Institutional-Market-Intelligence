import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from fetch_positional_indices import parse, source_url, atomic, plan, load_indices
from positional_review import validate_calendar,validate_stock
from import_positional_actions import parse_candidates
from fetch_cash_delivery import parse_cash_delivery_csv
import datetime as dt

def index_csv(day="11-12-2026"):
    return ("Index Name,Index Date,Closing Index Value\n"+"\n".join(f"{n},{day},100" for n in ["NIFTY 50"]+[f"INDEX {i}" for i in range(9)])).encode()

class InputTests(unittest.TestCase):
    def test_index_date_duplicate_and_truncation(self):
        self.assertEqual(parse(index_csv(),"2026-12-11")["NIFTY 50"],100)
        for raw in (index_csv("10-12-2026"),index_csv()+b"\nNIFTY 50,11-12-2026,100",b"Index Name,Index Date,Closing Index Value\nNIFTY 50,11-12-2026,100"):
            with self.assertRaises(ValueError):
                parse(raw,"2026-12-11")
    def test_resumable_archive(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); date="2026-12-11"
            atomic(root/(date+".json"),{"marketDate":date,"sourceUrl":source_url(date),"retrievedAt":"test","sha256":"test","indices":parse(index_csv(),date)})
            self.assertEqual(plan(["2026-12-10",date],2,100,root),["2026-12-10"])
            self.assertEqual(load_indices(["2026-12-10",date],date,root)["NIFTY 50"],{date:100})
    def test_review_calendar(self):
        m={"calendarSource":"https://www.nseindia.com/","calendarVerifiedThrough":"2026-12-13","sessions":["2026-12-10","2026-12-11"]}
        self.assertEqual(validate_calendar(m,m["sessions"],"2026-12-11"),m["sessions"])
        with self.assertRaises(ValueError):
            validate_calendar(m,["2026-12-09","2026-12-11"],"2026-12-11")
    def test_action_review_does_not_certify(self):
        r=parse_candidates(b"SYMBOL,PURPOSE,EX-DATE\nX,Bonus 1:1,11-Dec-2026\n",{"X"},"https://www.nseindia.com/companies-listing/corporate-filings-actions","2026-12-01","2026-12-11")
        self.assertFalse(r["coverageVerified"])
        self.assertEqual(r["events"][0]["status"],"REVIEW_REQUIRED")
        self.assertIsNone(validate_stock(r,"2026-12-11"))
    def test_cash_ohlc(self):
        raw=b"SYMBOL,SERIES,DATE1,TTL_TRD_QNTY,CLOSE_PRICE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE\nX,EQ,11-Dec-2026,100,100,99,101,98\n"
        row=parse_cash_delivery_csv(raw,dt.date(2026,12,11))[0]
        self.assertEqual((row["openPrice"],row["highPrice"],row["lowPrice"]),(99,101,98))
