import unittest,tempfile,zipfile
from pathlib import Path
from unittest.mock import patch
from scripts.nse.import_positional_archives import archive_day,read_csv,ingest
from scripts.nse.positional_recovery_plan import plan,option_inventory

class RecoveryTests(unittest.TestCase):
    def test_original_filenames(self):
        for name,kind,day in [
            ("BhavCopy_NSE_FO_0_0_0_20261211_F_0000.csv.zip","fo","2026-12-11"),
            ("fo03JUN2024bhav.csv.zip","fo","2024-06-03"),
            ("sec_bhavdata_full_11122026.csv","cash","2026-12-11"),
            ("2026-12-11.csv","cash","2026-12-11")]:
            self.assertEqual(archive_day(Path(name),kind),day)
        with self.assertRaises(ValueError):archive_day(Path("foo.csv"),"fo")
    def test_zip_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"x.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("a.csv","a"*100)
            with patch("scripts.nse.import_positional_archives.MAX_CSV_BYTES",50):
                with self.assertRaises(ValueError):read_csv(p)
    def test_duplicate_day_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);s=p/"source"/"cash";s.mkdir(parents=True)
            for name in ("2026-12-11.csv","sec_bhavdata_full_11122026.csv"):(s/name).write_text("invalid")
            report=ingest(p/"source",p/"private")
            self.assertEqual(report["nse-cash-delivery"]["imported"],0)
            self.assertEqual(len(report["nse-cash-delivery"]["rejected"]),1)
            with self.assertRaises(ValueError):ingest(p/"source",p/"public")
    def test_coverage_exact_dates(self):
        days=["2026-12-10","2026-12-11"]
        f=[{"A":{}},{"A":{},"B":{}}]
        cash=[{"A":{"close":100}},{"A":{"close":100,"open":99,"high":101,"low":98}}]
        x=plan(days,cash,f,{"2026-12-11"})
        self.assertEqual(x["cash_recovery_sessions"],2)
        self.assertEqual(x["missing_options_file_sessions"],1)
        self.assertEqual(x["missing_ohlc_stock_days"],2)
        self.assertEqual(x["missing_sessions"][0]["cash_filename"],"sec_bhavdata_full_10122026.csv")
    def test_option_file_date_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"nse-options-history";p.mkdir()
            (p/"2026-12-11.json").write_text('{"marketDate":"2026-12-10","rows":[]}')
            self.assertEqual(option_inventory(p.parent,["2026-12-11"]),(set(),["2026-12-11"]))
