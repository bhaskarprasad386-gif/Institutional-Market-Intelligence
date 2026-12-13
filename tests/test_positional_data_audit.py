import unittest,copy
from scripts.nse.positional_data_audit import audit,sensitivity
from scripts.nse.positional_backtest import cash_snapshot
from scripts.nse.import_positional_archives import supplement_cash

class HistoricalIntegrityTests(unittest.TestCase):
    def test_audit_matched_coverage_and_discontinuity(self):
        days=["2026-12-10","2026-12-11"]
        cash=[{"A":{"close":100}},{"A":{"close":50,"open":51,"high":52,"low":49}}]
        futures=[{"A":{}},{"A":{},"B":{}}]
        x=audit(days,cash,futures,[None,{"A":{}}])
        self.assertEqual(x["counts"]["futures_stock_days"],3)
        self.assertEqual(x["counts"]["missing_cash_stock_days"],1)
        self.assertEqual(x["counts"]["matched_ohlc_stock_days"],1)
        self.assertEqual(x["counts"]["usable_options_stock_days"],1)
        self.assertEqual(x["unreconciled_jump_count"],1)
        self.assertEqual(x["events"][0]["change_pct"],-50)
        self.assertEqual(cash[0]["A"]["close"],100)
    def test_flagged_outcomes_retained(self):
        x=sensitivity([dict(r15=2,exit_net=1,large_jump=False),dict(r15=-50,exit_net=-49,large_jump=True)])
        self.assertEqual(x["all_raw"]["n"],2)
        self.assertEqual(x["flagged"]["n"],1)
        self.assertEqual(x["unflagged"]["mean_net15"],2)
        self.assertEqual(x["status"],"UNRECONCILED")
    def test_invalid_duplicate_not_admitted(self):
        a=dict(symbol="A",tradeDate="2026-12-11",series="EQ",closePrice=0)
        self.assertEqual(cash_snapshot([a,dict(a,closePrice=100)],a["tradeDate"],{"A"}),{})
    def test_supplement_only_missing_identical_close(self):
        a=dict(symbol="A",tradeDate="2026-12-11",series="EQ",closePrice=100,deliveryQuantity=20)
        b=dict(a,symbol="B")
        c=dict(a,symbol="C",openPrice=99,highPrice=101,lowPrice=98)
        old=dict(marketDate=a["tradeDate"],rows=[a,b,c])
        src=dict(marketDate=a["tradeDate"],rows=[dict(a,openPrice=99,highPrice=101,lowPrice=98,deliveryQuantity=999),dict(b,closePrice=90,openPrice=90,highPrice=91,lowPrice=89),dict(c,highPrice=102)])
        original=copy.deepcopy(old)
        self.assertEqual(supplement_cash(old,src,"abc"),(0,2))
        self.assertEqual(old,original)
        # A reviewed conflict-free source must still recover exact matches.
        src["rows"]=[src["rows"][0],b,c]
        self.assertEqual(supplement_cash(old,src,"abc"),(1,0))
        restored=old["rows"][0]
        self.assertEqual(restored["ohlcSupplementSha256"],"abc")
        self.assertEqual(restored["deliveryQuantity"],20)
        self.assertNotIn("openPrice",old["rows"][1])
        self.assertEqual(old["rows"][2]["highPrice"],101)
    def test_supplement_rejects_duplicate_or_date_mismatch(self):
        a=dict(symbol="A",tradeDate="2026-12-11",series="EQ",closePrice=100)
        old=dict(marketDate=a["tradeDate"],rows=[a])
        with self.assertRaises(ValueError):supplement_cash(old,dict(old,marketDate="2026-12-10"),"abc")
        with self.assertRaises(ValueError):supplement_cash(old,dict(old,rows=[a,a]),"abc")
