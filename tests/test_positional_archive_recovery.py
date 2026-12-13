import tempfile,unittest,json
from pathlib import Path
from urllib.error import HTTPError
from scripts.nse.positional_archive_recovery import recover,seed,source_spec

DAY="2026-12-11"
CASH=b"SYMBOL,SERIES,DATE1,TTL_TRD_QNTY,DELIV_QTY,DELIV_PER,CLOSE_PRICE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE\nABC,EQ,11-Dec-2026,1000,500,50,100,99,102,98\n"
def plan(*days,fo=False):
    return {"missing_sessions":[dict(market_date=d,cash_required=True,options_file_required=fo) for d in days]}
class ArchiveRecoveryTests(unittest.TestCase):
    def test_authorization_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(ValueError):recover(plan(DAY),root)
            with self.assertRaises(ValueError):recover(plan(DAY),root,True,11)
            self.assertFalse((root/"cash").exists())
    def test_validated_download_resume_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);calls=[]
            def fetch(url,limit):
                calls.append(url);return CASH
            r=recover(plan(DAY),root,True,1,fetch,lambda _:None)
            self.assertEqual(r["results"][0]["status"],"DOWNLOADED_VALIDATED")
            p=root/"cash"/(DAY+".csv")
            self.assertEqual(p.read_bytes(),CASH)
            r=recover(plan(DAY),root,True,1,fetch,lambda _:None)
            self.assertEqual(r["results"][0]["status"],"VALID_EXISTING")
            self.assertEqual(len(calls),1)
            self.assertEqual(r["requests"],0)
    def test_invalid_payload_not_persisted(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            r=recover(plan(DAY),root,True,1,lambda *_:b"<html>Error</html>",lambda _:None)
            self.assertEqual(r["results"][0]["status"],"FAILED_VALIDATION_OR_FETCH")
            self.assertEqual(list((root/"cash").iterdir()),[])
    def test_access_restriction_stops_batch(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def fetch(url,limit):
                calls.append(url)
                raise HTTPError(url,429,"Rate limited",{},None)
            r=recover(plan(DAY,"2026-12-10"),Path(d),True,10,fetch,lambda _:None)
            self.assertEqual(r["status"],"SOURCE_ACCESS_BLOCKED")
            self.assertEqual(len(calls),1)
    def test_request_budget_and_source_identity(self):
        with tempfile.TemporaryDirectory() as d:
            r=recover(plan(DAY,"2026-12-10"),Path(d),True,1,lambda *_:CASH,lambda _:None)
            self.assertEqual(r["requests"],1)
            self.assertEqual(r["total_planned"],2)
        self.assertTrue(source_spec(DAY,"fo")[0].endswith("20261211_F_0000.csv.zip"))
        self.assertTrue(source_spec(DAY,"cash")[0].endswith("11122026.csv"))
        with self.assertRaises(ValueError):source_spec("../bad","cash")
    def test_seed_preserves_existing_private_archive(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base";target=Path(d)/"target"
            for name in ("nse-fo-history","nse-cash-delivery"):
                folder=base/name;folder.mkdir(parents=True)
                (folder/"index.json").write_text("original")
                (folder/(DAY+".json")).write_text(json.dumps(dict(marketDate=DAY,rows=[{"symbol":"ABC","series":"EQ","tradeDate":DAY,"closePrice":100}])))
            seed(base,target)
            p=target/"nse-cash-delivery"/(DAY+".json")
            private=json.loads(p.read_text());private["rows"][0].update(openPrice=99,highPrice=102,lowPrice=98)
            p.write_text(json.dumps(private))
            seed(base,target)
            self.assertEqual(json.loads(p.read_text()),private)
            self.assertEqual(json.loads((base/"nse-cash-delivery"/(DAY+".json")).read_text())["marketDate"],DAY)

    def test_daily_sync_rebuilds_index_and_preserves_private_dates(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base";target=Path(d)/"target"
            for name in ("nse-fo-history","nse-cash-delivery"):
                folder=base/name;folder.mkdir(parents=True)
                (folder/(DAY+".json")).write_text(json.dumps(dict(marketDate=DAY,rows=[{"symbol":"ABC","series":"EQ","tradeDate":DAY,"closePrice":100}])))
            seed(base,target)
            for name in ("nse-fo-history","nse-cash-delivery"):
                for folder,day in ((base/name,"2026-12-14"),(target/name,"2026-12-10")):
                    (folder/(day+".json")).write_text(json.dumps(dict(marketDate=day,rows=[{"symbol":"ABC","series":"EQ","tradeDate":DAY,"closePrice":100}])))
            seed(base,target)
            for name in ("nse-fo-history","nse-cash-delivery"):
                index=json.loads((target/name/"index.json").read_text())
                self.assertEqual(index["count"],3)
                self.assertEqual([x["marketDate"] for x in index["dates"]],["2026-12-14",DAY,"2026-12-10"])

    def test_new_baseline_ohlc_supplements_only_missing_fields(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base";target=Path(d)/"private"
            for name in ("nse-fo-history","nse-cash-delivery"):
                folder=base/name;folder.mkdir(parents=True)
                (folder/(DAY+".json")).write_text(json.dumps(dict(marketDate=DAY,rows=[dict(symbol="ABC",series="EQ",tradeDate=DAY,closePrice=100,deliveryQuantity=500)])))
            seed(base,target)
            src=base/"nse-cash-delivery"/(DAY+".json")
            x=json.loads(src.read_text());x["rows"][0].update(openPrice=99,highPrice=102,lowPrice=98,deliveryQuantity=999)
            src.write_text(json.dumps(x))
            seed(base,target)
            row=json.loads((target/"nse-cash-delivery"/(DAY+".json")).read_text())["rows"][0]
            self.assertEqual(row["openPrice"],99)
            self.assertEqual(row["deliveryQuantity"],500)
            self.assertEqual(row["ohlcStatus"],"AVAILABLE")
            x["rows"][0]["closePrice"]=101;src.write_text(json.dumps(x))
            with self.assertRaises(ValueError):seed(base,target)
    def test_legacy_fo_does_not_request_udiff_endpoint(self):
        with tempfile.TemporaryDirectory() as d:
            r=recover({"missing_sessions":[dict(market_date="2024-06-03",cash_required=False,options_file_required=True)]},Path(d),True,1,lambda *_:self.fail("Unexpected network call"),lambda _:None)
            self.assertEqual(r["requests"],0)
            self.assertEqual(r["legacy_offline_required"],1)
            self.assertEqual(r["results"][0]["status"],"LEGACY_OFFLINE_REQUIRED")
