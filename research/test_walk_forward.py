import unittest
from datetime import date
from strategy_comparison import Trade
from walk_forward import walk_forward

def trade(entry, exit_date, strategy="RSI30"):
    return Trade(strategy,"ABC",date.fromisoformat(entry),
                 date.fromisoformat(exit_date),100,110,"CLOSED","NSE_V1")

class WalkForwardTests(unittest.TestCase):
    def test_embargo_excludes_near_boundary(self):
        rows = [trade("2026-01-01","2026-01-20"),
                trade("2026-02-25","2026-02-28"),
                trade("2026-03-01","2026-03-15")]
        fold = walk_forward(rows,boundaries=[date(2026,3,1)],embargo_days=5)["folds"][0]
        self.assertEqual(fold["train_trades"],1)
        self.assertEqual(fold["test_trades"],1)
    def test_cross_boundary_exit_not_in_training(self):
        rows = [trade("2026-01-01","2026-03-10")]
        fold = walk_forward(rows,boundaries=[date(2026,3,1)])["folds"][0]
        self.assertEqual(fold["train_trades"],0)
    def test_bad_boundaries(self):
        with self.assertRaises(ValueError):
            walk_forward([],boundaries=[date(2026,3,1),date(2026,2,1)])
    def test_different_universes_rejected(self):
        rows = [trade("2026-01-01","2026-01-20"),
                Trade("RSI35","XYZ",date(2026,1,1),date(2026,1,20),100,110,"CLOSED","OTHER")]
        with self.assertRaises(ValueError):
            walk_forward(rows,boundaries=[date(2026,3,1)])

if __name__ == "__main__":
    unittest.main()
