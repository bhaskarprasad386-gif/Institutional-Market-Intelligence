import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_eod_readiness import build,persist,reuse_or_preview
from scripts.nse.build_sector_catalysts import parse_rss

DAY="2026-12-11"
NOW="2026-12-13T12:00:00+00:00"

class EODReadinessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.write("nse-fo-latest.json",dict(marketDate=DAY,rows=[dict(symbol="A",tradeDate=DAY,instrumentType="STF")]))
        self.write("nse-cash-delivery/"+DAY+".json",dict(marketDate=DAY,rows=[dict(symbol="A",tradeDate=DAY,series="EQ")]))
        self.write("sector-rotation-latest.json",dict(market_date=DAY,membership_key="key",sectors={"IT":{}}))
        self.write("sector-options-latest.json",dict(market_date=DAY,membership_key="key",stocks={}))
        self.write("sector-catalysts-latest.json",dict(stock_confluence=dict(market_date=DAY,membership_key="key"),sources={},sectors={}))
        self.write("fo-sector-membership-latest.json",dict(market_date=DAY,status="FETCHED",mapped_count=1))
    def write(self,path,value):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(value))
    def test_missing_optional_data_degrades_not_certifies(self):
        x=build(self.root,NOW)
        self.assertEqual(x["status"],"DEGRADED_RESEARCH")
        self.assertIn("NO_USABLE_STOCK_OPTIONS",x["warnings"])
        self.assertIn("MARKET_DATE_NOT_TODAY",x["warnings"])
        self.assertFalse(x["production_certified"])
        self.assertEqual(len(x["hashes"]),6)
    def test_mismatch_blocks(self):
        self.write("sector-options-latest.json",dict(market_date=DAY,membership_key="wrong",stocks={}))
        x=build(self.root,NOW)
        self.assertEqual(x["status"],"BLOCKED")
        self.assertIn("OPTIONS_COHORT_MISMATCH",x["errors"])
    def test_missing_cash_blocks(self):
        (self.root/("nse-cash-delivery/"+DAY+".json")).unlink()
        self.assertIn("MISSING_MATCHED_CASH",build(self.root,NOW)["errors"])
    def test_reuse_and_changed_snapshot_fallback(self):
        x=build(self.root,NOW)
        persist(self.root,x)
        self.assertEqual(reuse_or_preview(self.root,NOW),x)
        self.write("sector-catalysts-latest.json",{})
        with patch("scripts.nse.build_positional_sector.build",return_value={"market_date":DAY,"sectors":{}}) as local:
            y=reuse_or_preview(self.root,NOW)
            local.assert_called_once_with(self.root)
        self.assertEqual(y["status"],"LOCAL_PREVIEW_ONLY")
        self.assertFalse((self.root/"sector-options-latest.json").exists())
        self.assertFalse((self.root/"sector-catalysts-latest.json").exists())
    def test_exact_company_normalization(self):
        raw=b'<rss><channel><item><title>Angel One Limited</title><link>https://nsearchives.nseindia.com/filing</link><pubDate>12-Dec-2026 16:15:32</pubDate></item></channel></rss>'
        self.assertEqual(parse_rss(raw,"NSE_FINANCIALS",{"angel one ltd.":"ANGELONE"},NOW)[0]["symbol"],"ANGELONE")
        self.assertEqual(parse_rss(raw,"NSE_FINANCIALS",{"angel one ltd.":"A","angel one limited":"B"},NOW),[])
        self.assertEqual(parse_rss(raw,"NSE_FINANCIALS",{"angel":"A","angel one ltd.":"B"},NOW),[])
