import unittest
from datetime import date,timedelta
from annual_nse_six_month import six_month_deadline,run_six_month_targets
from rsi_signal_research import Daily
class SixMonthTests(unittest.TestCase):
    def test_month_end(self):
        self.assertEqual(six_month_deadline("2023-08-31"),"2024-02-29")
    def test_year_rollover(self):
        self.assertEqual(six_month_deadline("2022-10-31"),"2023-04-30")
    def test_empty_history(self):
        x=run_six_month_targets([])
        self.assertEqual(x["targets"]["10"]["signals"],0)
    def test_bad_configuration(self):
        with self.assertRaises(ValueError):
            run_six_month_targets([],rsi_threshold=40)
    def test_duplicate_date(self):
        r=Daily("2022-01-03",100,110,90,105,17000)
        with self.assertRaises(ValueError):run_six_month_targets([r,r])
    def test_no_future_data_not_wins(self):
        start=date(2022,1,3)
        rows=[Daily((start+timedelta(days=i)).isoformat(),100,110,90,100,17000)
              for i in range(80)]
        x=run_six_month_targets(rows)
        self.assertEqual(x["targets"]["20"]["target_hits"],0)
if __name__=="__main__":unittest.main()
