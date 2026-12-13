import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_private_preflight import preflight
from scripts.nse.positional_daily_private_sync import sync
from scripts.nse.positional_recovery_checklist import build
from scripts.nse.positional_private_backup import backup,verify
from scripts.nse.positional_recovery_plan import build as inventory

DAY="2026-12-11"
CASH="SYMBOL,SERIES,DATE1,TTL_TRD_QNTY,DELIV_QTY,DELIV_PER,CLOSE_PRICE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE\nABC,EQ,11-Dec-2026,1000,500,50,100,99,102,98\n"
FO="INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,OPEN,HIGH,LOW,CLOSE,SETTLE_PR,CONTRACTS,OPEN_INT,CHG_IN_OI,TIMESTAMP\nFUTSTK,ABC,29-Dec-2026,0,XX,100,103,99,101,101,500,1000,10,11-Dec-2026\nFUTSTK,ABC,27-Jan-2027,0,XX,101,104,100,102,102,400,800,20,11-Dec-2026\nOPTSTK,ABC,29-Dec-2026,100,CE,3,4,2,3,3,100,200,10,11-Dec-2026\nOPTSTK,ABC,29-Dec-2026,100,PE,3,4,2,3,3,100,210,10,11-Dec-2026\n"
def baseline(repo):
    root=repo/"public/data"
    for name in ("nse-fo-history","nse-cash-delivery"):
        (root/name).mkdir(parents=True)
    rows=[dict(symbol="ABC",tradeDate=DAY,instrumentType="STF",expiryDate=expiry,futuresClose=price,spotClose=100,openInterest=oi,changeOpenInterest=10,volume=500,lotSize=1)
          for expiry,price,oi in [("2026-12-29",101,1000),("2027-01-27",102,800)]]
    (root/"nse-fo-history"/(DAY+".json")).write_text(json.dumps(dict(marketDate=DAY,rows=rows)))
    (root/"nse-cash-delivery"/(DAY+".json")).write_text(json.dumps(dict(marketDate=DAY,rows=[dict(symbol="ABC",tradeDate=DAY,series="EQ",closePrice=100,tradedQuantity=1000,deliveryQuantity=500,deliveryQuantityStatus="AVAILABLE")])))
    return root
class IndependentRecoveryTests(unittest.TestCase):
    def test_real_offline_pipeline_retains_files_on_restart_and_backup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);repo=root/"repo";(repo/".git").mkdir(parents=True);(repo/"scripts/nse").mkdir(parents=True)
            base=baseline(repo);work=root/"private"
            with patch("scripts.nse.positional_private_preflight.shutil.disk_usage") as disk:
                disk.return_value.free=100*1024**3
                self.assertEqual(preflight(repo,work,True)["status"],"PRIVATE_WORKSPACE_READY")
                first=sync(repo,work,True)
                self.assertEqual(first["coverage"]["missing_ohlc_stock_days"],1)
                self.assertEqual(first["coverage"]["missing_options_file_sessions"],1)
                (work/"source-access-block.json").write_text('{"status":"SOURCE_ACCESS_BLOCKED"}')
                (work/"raw/cash").mkdir();(work/"raw/fo").mkdir()
                (work/"raw/cash"/(DAY+".csv")).write_text(CASH)
                (work/"raw/fo"/(DAY+".csv")).write_text(FO)
                second=sync(repo,work,True)
                self.assertEqual(second["status"],"SYNC_COMPLETE_RESEARCH_GAPS")
                self.assertEqual(second["coverage"]["missing_ohlc_stock_days"],0)
                self.assertEqual(second["coverage"]["missing_options_file_sessions"],0)
                self.assertTrue(second["recovery"]["source_access_blocked"])
                self.assertEqual(second["network_requests"],0)
                self.assertEqual(sync(repo,work,True)["coverage"]["missing_ohlc_stock_days"],0)
                self.assertNotIn("openPrice",json.loads((base/"nse-cash-delivery"/(DAY+".json")).read_text())["rows"][0])
                dest=root/"copy"
                self.assertEqual(backup(work,dest,True)["status"],"BACKUP_BYTES_VERIFIED")
                self.assertEqual(verify(dest)["status"],"BACKUP_BYTES_VERIFIED")
                self.assertEqual(inventory(dest/"normalized")["missing_options_file_sessions"],0)
    def test_checklist_separates_local_legacy_and_missing_days(self):
        with tempfile.TemporaryDirectory() as d:
            raw=Path(d);(raw/"cash").mkdir()
            (raw/"cash"/(DAY+".csv")).write_text(CASH)
            plan=dict(source_pages={"cash":"cash-page","fo":"fo-page"},missing_sessions=[
                dict(market_date=DAY,cash_required=True,options_file_required=True),
                dict(market_date="2024-06-03",cash_required=False,options_file_required=True)])
            result=build(plan,raw,True,["2026-12-10"])
            self.assertEqual(result["requests"],0)
            self.assertEqual(result["job_counts"],{"LOCAL_RAW_IMPORT_OR_REVIEW":1,"LEGACY_OFFLINE_REQUIRED":1,"SOURCE_ACCESS_REVIEW_REQUIRED":3})
            self.assertEqual(next(r["expected_filename"] for r in result["jobs"] if r["status"]=="LEGACY_OFFLINE_REQUIRED"),"fo03JUN2024bhav.csv.zip")
