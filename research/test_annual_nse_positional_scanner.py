import unittest
from datetime import date,timedelta
from rsi_signal_research import Daily
from annual_nse_positional_scanner import scan_eod
class ScannerTests(unittest.TestCase):
    def source(self):
        start=date(2022,1,3)
        rows=[Daily((start+timedelta(days=i)).isoformat(),100,110,90,100,17000)
              for i in range(80)]
        return {"reviewed":True,"adjusted":True,"benchmark_aligned":True,"rows":rows}
    def test_no_approval_no_buy(self):
        s=self.source()
        x=scan_eod({"ABC":s},{},as_of=s["rows"][-1].date)
        self.assertEqual(x["signals"],[]);self.assertFalse(x["orders_enabled"])
    def test_unreviewed_blocked(self):
        s=self.source();s["reviewed"]=False
        x=scan_eod({"ABC":s},{},as_of=s["rows"][-1].date)
        self.assertEqual(x["blocked"]["ABC"],"DATA_NOT_VERIFIED")
    def test_stale_blocked(self):
        s=self.source()
        x=scan_eod({"ABC":s},{},as_of="2024-01-01")
        self.assertEqual(x["blocked"]["ABC"],"STALE_OR_DUPLICATE_SESSIONS")
    def test_unverified_strategy_blocked(self):
        s=self.source()
        a={"RSI35_RS5_20_60":{"approved":True,"out_of_sample_verified":False,
                              "min_test_closed":100,"source_sha256":"abc"}}
        x=scan_eod({"ABC":s},a,as_of=s["rows"][-1].date)
        self.assertEqual(x["signals"],[])
if __name__=="__main__":unittest.main()
