import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "nse"))
from positional_filter_audit import audit, classify, historical_watch

DATE = "2026-12-11"
KEY = ("RSI30_WATCH", "A", "2025-01-01", "2025-01-02", 30)


def trade(rs, low=-10, ret=11, deadline="2026-01-03"):
    return {"rs": rs, "oneYear": {"deadline": deadline, "status": "MATURED",
            "lastReturnPct": ret, "targets": {
                "10": {"status": "HIT" if ret >= 10 else "NOT_HIT",
                       "returnPct": ret, "worstIntradayLossPct": low}}}}


def result(rows, limit=10):
    return audit(rows, DATE, limit)["strategies"]["RSI30_WATCH"]["oneYear"]["10"]


class FilterTests(unittest.TestCase):
    def test_reject_nonfinite_or_missing_inputs(self):
        for v in [True, "2", float("nan"), float("inf"), None]:
            self.assertEqual(classify({"20": v}, ("20",)), "unknown")
        self.assertEqual(classify({"20": 0}, ("20",)), "excluded")

    def test_kept_excluded_unknown_reconcile_and_show_tradeoffs(self):
        rows = {KEY: trade({"20": 2, "5": 1}),
                (KEY[0], "B", *KEY[2:]): trade({"20": 2, "5": 0}, -5),
                (KEY[0], "C", *KEY[2:]): trade({"20": -2, "5": 1}, -25, -17),
                (KEY[0], "D", *KEY[2:]): trade({}, None)}
        d = result(rows)
        f = d["rules"]["RS5_RS20"]
        self.assertEqual(f["kept"]["hitsAfterLargeLoss"], 1)
        self.assertEqual(f["excluded"]["hitsWithoutLargeLoss"], 1)
        self.assertEqual(f["excluded"]["negativeExits"], 1)
        self.assertIsNone(f["unknown"]["largeLossPathPct"])
        self.assertEqual(f["byConfirmationYear"]["2025"]["kept"], f["kept"])
        self.assertEqual(d["baseline"]["intradayPathsObserved"], 3)
        self.assertEqual(d["events"][0]["selection"]["RS5_RS20"], "kept")
        for rule in d["rules"].values():
            for field in ("entries", "negativeExits", "hits", "largeLossPaths"):
                self.assertEqual(sum(rule[k][field] for k in ("kept", "excluded", "unknown")),
                                 d["baseline"][field])

    def test_threshold_changes_labels_only(self):
        rows = {KEY: trade({"20": 1})}
        a, b = result(rows), result(rows, 15)
        self.assertEqual(a["events"][0]["selection"], b["events"][0]["selection"])
        self.assertTrue(a["events"][0]["largeLoss"])
        self.assertFalse(b["events"][0]["largeLoss"])
        for invalid in (0, -1, 101, True, float("nan")):
            with self.assertRaises(ValueError):
                result(rows, invalid)

    def test_separate_maturity_target_and_family(self):
        early = trade({"20": 1}, deadline="2027-01-01")
        early["sixMonths"] = trade({"20": 1})["oneYear"]
        family = audit({("RSI35_WATCH", *KEY[1:]): early}, DATE)["strategies"]
        self.assertEqual(family["RSI35_WATCH"]["oneYear"]["10"]["immature"], 1)
        self.assertEqual(family["RSI35_WATCH"]["sixMonths"]["10"]["baseline"]["hits"], 1)
        self.assertEqual(family["RSI35_WATCH"]["sixMonths"]["20"]["review"], 1)
        self.assertEqual(family["RSI30_WATCH"]["sixMonths"]["10"]["totalEvents"], 0)

    def test_duplicate_signal_collapse_and_conflicts(self):
        other = (KEY[0], "A", "2024-12-30", *KEY[3:])
        rows = {KEY: trade({"20": 1}), other: trade({"20": 1})}
        self.assertEqual(result(rows)["baseline"]["entries"], 1)
        for conflict in (trade({"20": -1}), trade({"20": 1}, -15)):
            rows[other] = conflict
            self.assertEqual(result(rows)["conflict"], 1)
            self.assertEqual(result(rows)["baseline"]["entries"], 0)

    def test_legacy_confirmation_alignment_and_invalid_sources(self):
        base = dict(strategy_id="2", symbol="A", signal_date=KEY[2], confirmation_date=KEY[3],
                    threshold="30", entry_date="2025-01-03", deadline="2026-01-03",
                    last_observation="2025-01-10", mature="True", sector_data_date="2025-01-03",
                    sector_rs5=1, sector_rs20=1, sector_rs60=1, status="WIN", target_date="2025-01-10",
                    return_pct=31, drawdown_pct=-10)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.csv"
            def read(targets, **changes):
                with path.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=[*base, "target_pct"])
                    writer.writeheader()
                    for n in targets:
                        writer.writerow({**base, **changes, "target_pct": n})
                return result(historical_watch(path, DATE))
            targets = [10, 20, 30]
            self.assertEqual(read(targets)["rules"]["RS20"]["unknown"]["entries"], 1)
            self.assertEqual(read(targets, sector_data_date=KEY[3])["rules"]["RS20"]["kept"]["hits"], 1)
            for invalid in ([10, 20], [10, 20, 30, 30]):
                with self.assertRaises(ValueError):
                    read(invalid)
            with self.assertRaises(ValueError):
                read(targets, mature="False")
