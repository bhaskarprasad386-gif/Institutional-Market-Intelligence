import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_dedicated_sync import run,check_checkout

class DedicatedSyncTests(unittest.TestCase):
    @patch("scripts.nse.positional_dedicated_sync.subprocess.check_output")
    def test_wrong_origin_refuses(self,git):
        repo=Path(".").resolve()
        git.side_effect=[str(repo),"https://github.com/bhaskarprasad386-gif/Algo-trading.git"]
        with self.assertRaisesRegex(ValueError,"Unexpected project origin"):check_checkout(repo)
        self.assertEqual(git.call_count,2)
    @patch("scripts.nse.positional_dedicated_sync.subprocess.check_output")
    def test_clean_checkout(self,git):
        repo=Path(".").resolve()
        git.side_effect=[str(repo),"https://github.com/bhaskarprasad386-gif/Institutional-Market-Intelligence.git","","a"*40]
        self.assertEqual(check_checkout(repo),"a"*40)
    @patch("scripts.nse.positional_dedicated_sync.subprocess.check_output")
    def test_dirty_checkout_rejected(self,git):
        repo=Path(".").resolve()
        git.side_effect=[str(repo),"https://github.com/bhaskarprasad386-gif/Institutional-Market-Intelligence.git","M  file.py"]
        with self.assertRaisesRegex(ValueError,"Tracked checkout changes"):check_checkout(repo)
    @patch("scripts.nse.positional_dedicated_sync.sync")
    @patch("scripts.nse.positional_dedicated_sync.os.geteuid",return_value=0)
    def test_root_and_missing_authorization_rejected(self,uid,sync):
        with self.assertRaises(ValueError):run(Path("."),Path("/private"))
        with self.assertRaises(ValueError):run(Path("."),Path("/private"),True)
        sync.assert_not_called()
    @patch("scripts.nse.positional_dedicated_sync.sync",return_value={"status":"SYNC_COMPLETE_RESEARCH_GAPS"})
    @patch("scripts.nse.positional_dedicated_sync.check_checkout",return_value="a"*40)
    @patch("scripts.nse.positional_dedicated_sync.os.geteuid",return_value=1001)
    def test_authorized_independent_operation(self,uid,check,sync):
        repo=Path("/repo");work=Path("/private")
        r=run(repo,work,True)
        self.assertEqual(r["checkout_commit"],"a"*40)
        self.assertFalse(r["production_certified"])
        sync.assert_called_once_with(repo,work,authorized=True,min_free_gib=5,calendar=None)
