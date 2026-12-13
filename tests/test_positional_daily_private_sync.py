import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_daily_private_sync import sync

class DailyPrivateSyncTests(unittest.TestCase):
    def setUp(self):
        p=patch("scripts.nse.positional_daily_private_sync.measure",return_value={"status":"SEED_CAPACITY_LOWER_BOUND_MET"})
        self.capacity=p.start();self.addCleanup(p.stop)

    @patch("scripts.nse.positional_daily_private_sync.run")
    @patch("scripts.nse.positional_daily_private_sync.preflight",return_value={"status":"WORKSPACE_NOT_INITIALIZED"})
    def test_missing_workspace_and_authorization(self,p,r):
        with self.assertRaises(ValueError):sync(Path("."),Path("/missing"))
        self.assertEqual(sync(Path("."),Path("/missing"),True)["status"],"WORKSPACE_NOT_INITIALIZED")
        r.assert_not_called()
    @patch("scripts.nse.positional_daily_private_sync.atomic_json")
    @patch("scripts.nse.positional_daily_private_sync.inventory",return_value={"sessions":625,"missing_sessions":[{}],"missing_ohlc_stock_days":128054})
    @patch("scripts.nse.positional_daily_private_sync.run",return_value={"status":"OFFLINE_IMPORT_COMPLETE","source_access_blocked":True,"requests":0})
    @patch("scripts.nse.positional_daily_private_sync.preflight",return_value={"status":"PRIVATE_WORKSPACE_READY"})
    def test_offline_sync_reports_remaining_gaps(self,p,r,i,write):
        repo=Path("/repo");work=Path("/private")
        report=sync(repo,work,True)
        r.assert_called_once_with(repo/"public/data",work,offline_only=True)
        self.assertEqual(report["status"],"SYNC_COMPLETE_RESEARCH_GAPS")
        self.assertEqual(report["network_requests"],0)
        self.assertTrue(report["recovery"]["source_access_blocked"])
        self.assertFalse(report["production_certified"])
        write.assert_called_once_with(work/"reports/daily-archive-sync.json",report)
    @patch("scripts.nse.positional_daily_private_sync.atomic_json")
    @patch("scripts.nse.positional_daily_private_sync.inventory")
    @patch("scripts.nse.positional_daily_private_sync.run",return_value={"status":"IMPORT_REVIEW_REQUIRED","requests":0})
    @patch("scripts.nse.positional_daily_private_sync.preflight",return_value={"status":"PRIVATE_WORKSPACE_READY"})
    def test_conflict_stops_review(self,p,r,i,write):
        report=sync(Path("/repo"),Path("/private"),True)
        self.assertEqual(report["status"],"IMPORT_REVIEW_REQUIRED")
        i.assert_not_called()

    @patch("scripts.nse.positional_daily_private_sync.run")
    @patch("scripts.nse.positional_daily_private_sync.preflight",return_value={"status":"PRIVATE_WORKSPACE_READY"})
    def test_insufficient_seed_capacity_blocks_before_import(self,p,r):
        self.capacity.return_value={"status":"INSUFFICIENT_SEED_CAPACITY"}
        report=sync(Path("/repo"),Path("/private"),True)
        self.assertEqual(report["status"],"INSUFFICIENT_SEED_CAPACITY")
        r.assert_not_called()
