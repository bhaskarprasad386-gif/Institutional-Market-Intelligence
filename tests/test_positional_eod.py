import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"nse"))
from build_positional_rsi import eod_screen

class EodScreenTests(unittest.TestCase):
    date = "2026-12-14"
    stocks = [{"symbol":"A"}, {"symbol":"B"}]
    a = {"symbol":"A","marketDate":date,"close":100,"rsiWeekly14":30,"rsiDaily14":0}

    def screen(self, *rows):
        return eod_screen({"marketDate":self.date,"rows":rows},self.date,self.stocks)

    def test_no_stale_prices_or_setup_leakage(self):
        result = self.screen(dict(self.a, strategies=["BUY"]),dict(self.a,symbol="B",marketDate="2026-12-11"))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["rsiDaily14"],0)
        self.assertNotIn("strategies",result[0])

    def test_missing_values_do_not_become_oversold(self):
        row = self.screen(dict(self.a,rsiWeekly14=False,rsiDaily14=float("nan"),deliveryPct=110))[0]
        for field in ("rsiWeekly14","rsiDaily14","deliveryPct"):
            self.assertIsNone(row[field])

    def test_reject_mismatch_duplicates_and_empty_data(self):
        with self.assertRaises(ValueError):
            eod_screen({"marketDate":"2026-12-11"},self.date,self.stocks)
        with self.assertRaises(ValueError):
            self.screen(self.a,self.a)
        with self.assertRaises(ValueError):
            self.screen(dict(self.a,close=0))

    def test_catch_up_prior_session_without_rewriting_latest(self):
        import datetime as dt
        import tempfile
        from unittest.mock import patch
        import fetch_cash_delivery as cash
        today = dt.date(2026,12,16)
        missing = today - dt.timedelta(days=1)
        with tempfile.TemporaryDirectory() as folder, patch.object(cash,"OUT_DIR",Path(folder)), \
                patch.object(cash,"nse_opener",return_value=object()), \
                patch.object(cash,"fetch_for_date",return_value=("file","url",[])) as fetch, \
                patch.object(cash,"save_history") as save:
            for i in range(8):
                day = today - dt.timedelta(days=i)
                if day != missing:
                    (Path(folder)/f"{day}.json").write_text("x"*101)
            cash.refresh_recent(today)
            self.assertEqual(fetch.call_count,1)
            save.assert_called_once_with(missing,"file","url",[])
