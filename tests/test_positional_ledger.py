import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/nse"))
from backfill_positional_ohlc import reconcile,overlay,missing_for
from positional_trade_ledger import add_months,register,track,path_metrics

def bar(d,o,c,h=None,l=None):
    return {"symbol":"X","series":"EQ","tradeDate":d,"openPrice":o,"closePrice":c,"highPrice":h if h is not None else max(o,c),"lowPrice":l if l is not None else min(o,c)}

class LedgerTest(unittest.TestCase):
    def test_sidecar_reconciles_without_rewriting(self):
        date="2026-12-11"; a={"symbol":"X","series":"EQ","tradeDate":date,"closePrice":100}
        raw={"marketDate":date,"rows":[a]}
        side={"marketDate":date,"sourceUrl":"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_11122026.csv","rows":reconcile([a],[bar(date,99,100)],date)}
        self.assertEqual(overlay(raw,side,date)[0]["openPrice"],99)
        self.assertNotIn("openPrice",a)
        self.assertEqual(reconcile([a],[bar(date,99,101)],date),{})
        self.assertEqual(missing_for(raw,{"X"}),["X"])
    def test_calendar_month_end(self):
        self.assertEqual(add_months("2024-08-31",6),"2025-02-28")
    def test_exact_next_open_and_no_forward_fill(self):
        e={"symbol":"X","confirmationDate":"2026-12-10"}
        s=["2026-12-10","2026-12-11","2026-12-14"]
        review={"verifiedFrom":"2026-01-01","verifiedThrough":"2026-12-14","actions":[]}
        self.assertEqual(track(e,[bar(s[2],100,130)],s,review,s[2])["status"],"ENTRY_PRICE_UNAVAILABLE")
        r=track(e,[bar(s[1],100,100),bar(s[2],100,130)],s,review,s[2])
        self.assertEqual(r["sixMonths"]["targets"]["30"]["calendarDays"],3)
        self.assertEqual(r["sixMonths"]["firstLaterCloseAtCost"],s[2])
    def test_split_and_intraday_not_close_hit(self):
        rows=[("2026-01-02",bar("2026-01-02",100,100)),("2026-01-05",bar("2026-01-05",50,54,60,49))]
        x=path_metrics(rows,"2026-01-02",100,[{"date":"2026-01-05","kind":"SPLIT","priceFactor":.5}],"2026-07-02","2026-01-05")
        self.assertEqual(x["targets"]["10"]["status"],"PENDING")
        self.assertAlmostEqual(x["lastReturnPct"],8)
        self.assertEqual(x["firstLaterHighAtCost"],"2026-01-05")
    def test_gap_and_demerger_never_invent_hit(self):
        rows=[("2026-01-02",bar("2026-01-02",100,100)),("2026-01-05",{}),("2026-01-06",bar("2026-01-06",100,140))]
        x=path_metrics(rows,"2026-01-02",100,[],"2026-07-02","2026-07-03")
        self.assertEqual(x["targets"]["30"]["status"],"DATA_GAP")
        y=path_metrics(rows,"2026-01-02",100,[{"date":"2026-01-05","kind":"RESET"}],"2026-07-02","2026-07-03")
        self.assertEqual(y["targets"]["30"]["status"],"CORPORATE_ACTION_REVIEW")
    def test_register_deduplicates_same_date(self):
        prev={"schemaVersion":1,"ordersEnabled":False,"entries":{}}
        d="2026-12-11"
        s={"marketDate":d,"rows":[{"symbol":"X","status":"SETUP","matches":[{"confirmationDate":d,"strategy":"RSI30_RS20","signalId":"a"},{"confirmationDate":d,"strategy":"RSI30_RS5_RS20","signalId":"b"}]}]}
        entries=register(prev,s)
        self.assertEqual(len(entries),1)
        self.assertEqual(register({**prev,"entries":entries},s),entries)
