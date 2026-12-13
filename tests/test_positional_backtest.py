import unittest
from scripts.nse.positional_backtest import evaluate, quartile, futures_snapshot, candidates, VARIANTS


class PositionalBacktestTests(unittest.TestCase):
    def test_next_close_outcomes_and_cost(self):
        r=evaluate([100, 97, 105]+[104]*13, .3)
        self.assertAlmostEqual(r["r1"], -3.3)
        self.assertAlmostEqual(r["r15"], 3.7)
        self.assertAlmostEqual(r["mae"], -3)
        self.assertAlmostEqual(r["mfe"], 5)
        self.assertEqual(r["exit_reason"], "stop_close")
        self.assertEqual(r["exit_day"], 1)

    def test_missing_price_not_counted_as_win(self):
        self.assertIsNone(evaluate([100]*15+[None]))

    def test_quartile_minimum(self):
        self.assertIsNone(quartile([1,2,3,4]))
        self.assertEqual(quartile([1,2,3,4,5]),4)

    def test_futures_duplicate_rejected(self):
        row=dict(symbol="A",tradeDate="2026-01-01",expiryDate="2026-01-29",instrumentType="STF",openInterest="100",changeOpenInterest="10",volume="100",futuresClose="100",spotClose="99")
        self.assertEqual(futures_snapshot([row,row],row["tradeDate"]),{})

    def test_positioning_is_separate_from_rollover(self):
        row=dict(roll=5,cost=.5,expiry="2026-01-29",oi_pct=1,near_delta=2,deferred_delta=1,basis=1)
        cash=dict(A=dict(close=101,volume=150,delivery=150))
        past=[dict(A=dict(close=100,volume=100,delivery=100)) for _ in range(20)]
        self.assertEqual(list(candidates({"A":row},{"A":row},cash,past)),[("A",VARIANTS[1])])
        self.assertEqual(list(candidates({"A":dict(row,near_delta=-1)},{"A":row},cash,past)),[])

    def test_legacy_missing_spot_uses_same_session_cash(self):
        day="2024-06-03"
        near=dict(symbol="A",tradeDate=day,expiryDate="2024-06-27",instrumentType="FUTSTK",openInterest="100",changeOpenInterest="10",volume="100",futuresClose="101",spotClose="0")
        nxt=dict(near,expiryDate="2024-07-25",futuresClose="102")
        self.assertEqual(futures_snapshot([near,nxt],day),{})
        result=futures_snapshot([near,nxt],day,{"A":100})
        self.assertAlmostEqual(result["A"]["basis"],1)
        self.assertEqual(result["A"]["oi"],200)

    def test_offline_legacy_parser_preserves_missing_underlying_and_ohlc(self):
        from scripts.nse.import_positional_archives import parse_futures
        payload=b"INSTRUMENT,SYMBOL,EXPIRY_DT,OPEN,HIGH,LOW,CLOSE,SETTLE_PR,CONTRACTS,OPEN_INT,CHG_IN_OI,TIMESTAMP\nFUTSTK,ABC,27-JUN-2024,100,105,99,104,103,10,200,20,03-JUN-2024\n"
        row=parse_futures(payload,"2024-06-03")[0]
        self.assertIsNone(row["spotClose"])
        self.assertEqual(row["changeOpenInterest"],20)
        self.assertEqual(row["highPrice"],105)
        self.assertEqual(row["closePrice"],104)
        self.assertEqual(row["futuresClose"],103)
