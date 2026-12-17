import unittest
from rsi_signal_research import Daily, rsi_wilder, relative_strength, research_signals

class SignalResearchTests(unittest.TestCase):
    def test_rsi_no_future_data(self):
        a = rsi_wilder([100-i for i in range(20)])
        b = rsi_wilder([100-i for i in range(20)] + [10000])
        self.assertEqual(a, b[:20])
    def test_flat_rsi(self):
        self.assertEqual(rsi_wilder([100]*20)[14], 50)
    def test_rs_outperformance(self):
        rows = [Daily(f"2026-01-{i+1:02d}",100,100,100,100+i,100) for i in range(3)]
        self.assertGreater(relative_strength(rows,2,2),0)
    def test_sorted_dates(self):
        rows = [Daily("2026-02-02",100,100,100,100,100),
                Daily("2026-02-01",100,100,100,100,100)]
        with self.assertRaises(ValueError):
            research_signals(rows)
    def test_rsi_rejects_unknown_threshold(self):
        with self.assertRaises(ValueError):
            research_signals([],rsi_threshold=40)
    def test_next_session_entry(self):
        rows=[]
        for i in range(85):
            close=200-i if i < 70 else 130+i-70
            rows.append(Daily(f"2026-{1+i//28:02d}-{1+i%28:02d}",
                              close,close,close,close,100-i*0.5))
        signals=research_signals(rows,rsi_threshold=35,rs_windows=(5,),max_holding_bars=10)
        for s in signals:
            self.assertLess(s["signal_date"],s["entry_date"])

if __name__ == "__main__":
    unittest.main()
