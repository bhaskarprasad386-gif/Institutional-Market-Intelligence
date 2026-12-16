import unittest
from datetime import date,timedelta
from rsi_signal_research import Daily
from annual_nse_portfolio_compare import compare_portfolio,CONFIGS
class PortfolioCompareTests(unittest.TestCase):
    def rows(self,n=100):
        start=date(2022,1,3)
        return [Daily((start+timedelta(days=i)).isoformat(),100,110,90,100,17000)
                for i in range(n)]
    def good(self):
        return {"reviewed":True,"adjusted":True,"benchmark_aligned":True,"rows":self.rows()}
    def test_six_configurations(self):
        self.assertEqual(len(CONFIGS),6)
    def test_unreviewed_blocked(self):
        x=compare_portfolio({"ABC":{"rows":self.rows(),"adjusted":True,
                                      "benchmark_aligned":True}})
        self.assertEqual(x["eligible_stock_count"],0)
    def test_raw_blocked(self):
        x=compare_portfolio({"ABC":{"reviewed":True,"adjusted":False,
                                     "benchmark_aligned":True,"rows":self.rows()}})
        self.assertEqual(x["eligible_stock_count"],0)
    def test_valid_but_no_signal(self):
        x=compare_portfolio({"ABC":self.good()})
        self.assertEqual(x["eligible_stock_count"],1)
        self.assertEqual(x["comparisons"],[])
        self.assertIsNone(x["winner"])
    def test_short_history(self):
        s=self.good();s["rows"]=self.rows(30)
        x=compare_portfolio({"ABC":s})
        self.assertEqual(x["excluded"]["ABC"],"INSUFFICIENT_SESSIONS")
    def test_no_weak_sample_threshold(self):
        with self.assertRaises(ValueError):
            compare_portfolio({},min_sessions=5)
if __name__=="__main__":unittest.main()
