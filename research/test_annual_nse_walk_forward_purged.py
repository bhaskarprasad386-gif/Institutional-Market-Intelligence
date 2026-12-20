import unittest
from annual_nse_walk_forward_purged import walk_forward
def trade(strategy,signal,entry,exit_,net):
    return {"strategy":strategy,"symbol":"ABC","signal_date":signal,
            "entry_date":entry,"exit_date":exit_,"net_pct":net}
class WalkForwardTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(walk_forward([])["eligible_folds"],0)
    def test_purge_overlapping_train_trade(self):
        ts=[trade("A","2022-01-03","2022-01-04","2024-02-01",100),
            trade("B","2022-01-03","2022-01-04","2022-02-01",5),
            trade("B","2024-01-03","2024-01-04","2024-02-01",10)]
        r=walk_forward(ts,min_train_closed=1,min_test_closed=1)
        self.assertEqual(r["folds"][0]["selected_strategy"],"B")
    def test_test_exit_beyond_fold_is_excluded(self):
        ts=[trade("B","2022-01-03","2022-01-04","2022-02-01",5),
            trade("B","2024-01-03","2024-01-04","2025-02-01",10)]
        r=walk_forward(ts,min_train_closed=1,min_test_closed=1)
        self.assertEqual(r["folds"][0]["test_closed"],0)
    def test_invalid_dates(self):
        with self.assertRaises(ValueError):
            walk_forward([trade("A","2022-01-03","2022-01-02","2022-02-01",5)])
    def test_no_selection_with_small_sample(self):
        ts=[trade("B","2022-01-03","2022-01-04","2022-02-01",5),
            trade("B","2024-01-03","2024-01-04","2024-02-01",10)]
        r=walk_forward(ts)
        self.assertIsNone(r["folds"][0]["selected_strategy"])
if __name__=="__main__":unittest.main()
