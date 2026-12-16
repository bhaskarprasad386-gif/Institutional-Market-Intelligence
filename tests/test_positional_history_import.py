import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from import_positional_history import import_history,prepare

class HistoricalImportTests(unittest.TestCase):
    def fixture(self,root):
        def write(name,text):
            with zipfile.ZipFile(root/name,"w") as z:
                z.writestr("data.csv",text)
        write("EQUITY_2026.zip","SYMBOL,SERIES,TIMESTAMP,OPENING PRICE,HIGH PRICE,LOW PRICE,CLOSING PRICE,52WEEK HIGH PRICE,ISIN\n"
              "X,EQ,10-DEC-26,100,110,90,105,120,INX\n"
              "X,EQ,10-DEC-26,101,110,90,105,0,INX\n"
              "X,EQ,11-DEC-26,100,110,90,106,120,INX\n"
              "X,EQ,11-DEC-26,100,110,90,106,120,INX\n"
              "X,EQ,14-DEC-26,100,110,90,106,120,INX\n")
        write("INDEX_2026.zip","Date,Index,Close,Open\n10-DEC-26,NIFTY 50,100,99\n11-DEC-26,NIFTY 50,101,100\n11-DEC-26,NIFTY BANK,200,199\n")
        write("FNO_2026.zip","INSTRUMENT,SYMBOL,MARKET TYPE,TIMESTAMP,EXPIRY DT,CLOSING PRICE,OPEN INT,MARKET LOT\n"
              "FUTSTK,X,N,11-DEC-26,29-DEC-26,101,200,10\n"
              "FUTSTK,X,O,11-DEC-26,29-DEC-26,102,300,10\n")
    def test_conflict_quarantine_and_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root)
            c=import_history(root,[{"symbol":"X","sectorIndex":"NIFTY BANK"}],"2026-12-11")
            self.assertEqual(c["coverage"]["cashConflicts"],[["X","2026-12-10"]])
            self.assertEqual(len(c["history"]["X"]),1)
            self.assertEqual(c["history"]["X"][0]["closePrice"],106)
            self.assertEqual(c["benchmarkOpens"]["2026-12-11"],100)
            self.assertEqual(len(c["futures"]["2026-12-11"]),1)
            self.assertNotIn("sessions",c)
            self.assertFalse(c["activationAuthorized"])
    def test_review_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root)
            c=import_history(root,[{"symbol":"X","sectorIndex":"NIFTY BANK"}],"2026-12-11")
            m={"sessions":["2026-12-10","2026-12-11"],"calendarSource":"https://www.nseindia.com/","calendarVerifiedThrough":"2026-12-13","stocks":{}}
            with self.assertRaisesRegex(ValueError,"review missing"):
                prepare(c,m,"2026-12-10")
            m["stocks"]["X"]={"source":"https://www.nseindia.com/","sectorSource":"https://www.nseindia.com/","sectorIndex":"NIFTY BANK","verifiedFrom":"2026-12-10","verifiedThrough":"2026-12-11","actions":[]}
            b=prepare(c,m,"2026-12-10")
            self.assertEqual(b["status"],"REVIEW_MANIFEST_ATTACHED_RESEARCH_ONLY")
            self.assertEqual(len(b["history"]["X"]),1)
            self.assertFalse(b["activationAuthorized"])
