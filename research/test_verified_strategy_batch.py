import unittest
from unittest.mock import patch
from verified_strategy_batch import compare_verified

class VerifiedBatchTests(unittest.TestCase):
    def args(self):
        return ("archive","stock.csv","benchmark.csv","manifest.json")
    @patch("verified_strategy_batch.run_verified")
    def test_invalid_provenance_blocks_all(self,mock):
        mock.return_value={"eligible":False,"stage":"PROVENANCE","errors":["HASH_MISMATCH"]}
        x=compare_verified(*self.args(),symbol="ABC")
        self.assertFalse(x["eligible"])
        self.assertEqual(x["configurations"],{})
        self.assertEqual(mock.call_count,1)
    @patch("verified_strategy_batch.run_verified")
    def test_six_strategies_same_inputs(self,mock):
        mock.return_value={"eligible":True,"signals":0,"open_censored":0,
                           "win_rate_pct":None,"trades":[]}
        x=compare_verified(*self.args(),symbol="ABC")
        self.assertEqual(len(x["configurations"]),6)
        self.assertEqual(mock.call_count,6)
        self.assertIsNone(x["winner"])
        for call in mock.call_args_list:
            self.assertEqual(call.kwargs["symbol"],"ABC")
            self.assertEqual(call.args,self.args())
    def test_negative_cost_rejected(self):
        with self.assertRaises(ValueError):
            compare_verified(*self.args(),symbol="ABC",cost_pct=-1)

if __name__=="__main__":
    unittest.main()
