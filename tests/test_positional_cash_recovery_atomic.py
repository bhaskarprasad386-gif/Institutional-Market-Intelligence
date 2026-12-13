import copy,unittest
from scripts.nse.import_positional_archives import supplement_cash
DAY="2026-12-11"
def row(symbol,close=100,complete=False):
    r=dict(symbol=symbol,series="EQ",tradeDate=DAY,closePrice=close,deliveryQuantity=500)
    if complete:r.update(openPrice=99,highPrice=102,lowPrice=98)
    return r
class CashRecoveryAtomicTests(unittest.TestCase):
    def test_conflict_does_not_publish_other_row_updates(self):
        existing=dict(marketDate=DAY,rows=[row("A"),row("B")],rowCount=2)
        original=copy.deepcopy(existing)
        incoming=dict(marketDate=DAY,rows=[row("A",complete=True),row("B",101,True)])
        self.assertEqual(supplement_cash(existing,incoming,"a"*64),(0,1))
        self.assertEqual(existing,original)
    def test_restore_only_missing_fo_symbols(self):
        existing=dict(marketDate=DAY,rows=[row("A")],rowCount=1)
        incoming=dict(marketDate=DAY,rows=[row("A",complete=True),row("B",complete=True),row("C",complete=True),row("D")])
        self.assertEqual(supplement_cash(existing,incoming,"b"*64,{"A","B","D"}),(2,0))
        self.assertEqual([r["symbol"] for r in existing["rows"]],["A","B"])
        self.assertEqual(existing["rowCount"],2)
        self.assertEqual(existing["rows"][1]["ohlcSupplementSha256"],"b"*64)
        self.assertEqual(supplement_cash(existing,incoming,"b"*64,{"A","B","D"}),(0,0))
    def test_wrong_date_rejected(self):
        existing=dict(marketDate=DAY,rows=[row("A")])
        incoming=dict(marketDate=DAY,rows=[dict(row("A",complete=True),tradeDate="2026-12-10")])
        with self.assertRaises(ValueError):supplement_cash(existing,incoming,"b"*64)
