import unittest
from scripts.nse.check_positional_eod_readiness import inspect

class PositionalReadinessTests(unittest.TestCase):
    def test_blocked_scanner_is_not_ready(self):
        s = {"marketDate":"2026-12-16","ordersEnabled":False,"mode":"RESEARCH_ONLY",
             "activationAuthorized":False,"rows":[{"symbol":"ABC","status":"BLOCKED","matches":[]}],
             "eodScreen":[{"symbol":"ABC"}]}
        l = {"marketDate":"2026-12-16","ordersEnabled":False}
        result = inspect(s,l)
        self.assertFalse(result["ready"])
        self.assertIn("SCANNER_INPUTS_BLOCKED:1",result["errors"])
    def test_setup_without_evidence_rejected(self):
        s = {"marketDate":"2026-12-16","ordersEnabled":False,"mode":"ACTIVE",
             "activationAuthorized":True,"rows":[{"symbol":"ABC","status":"SETUP","matches":[]}],
             "eodScreen":[{"symbol":"ABC"}]}
        l = {"marketDate":"2026-12-16","ordersEnabled":False}
        self.assertIn("SETUP_WITHOUT_EVIDENCE:ABC",inspect(s,l)["errors"])
if __name__ == "__main__":
    unittest.main()
