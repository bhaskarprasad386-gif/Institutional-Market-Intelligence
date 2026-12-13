import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_private_preflight import preflight

class PrivatePreflightTests(unittest.TestCase):
    def test_explicit_initialization_and_no_network(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);repo=root/"repo";(repo/"scripts/nse").mkdir(parents=True);(repo/".git").mkdir()
            work=root/"private"
            self.assertEqual(preflight(repo,work)["status"],"WORKSPACE_NOT_INITIALIZED")
            self.assertFalse(work.exists())
            with patch("scripts.nse.positional_private_preflight.shutil.disk_usage") as disk:
                disk.return_value.free=10*1024**3
                report=preflight(repo,work,True)
                self.assertEqual(report["status"],"PRIVATE_WORKSPACE_READY")
                self.assertEqual(report["network_requests"],0)
                self.assertFalse(report["normalized_archive_present"])
                self.assertFalse(report["production_certified"])
                self.assertEqual(preflight(repo,work)["status"],"PRIVATE_WORKSPACE_READY")
                (work/"source-access-block.json").touch()
                self.assertTrue(preflight(repo,work)["source_access_blocked"])
    def test_repository_and_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);repo=root/"repo";(repo/"scripts/nse").mkdir(parents=True);(repo/".git").mkdir()
            with self.assertRaises(ValueError):preflight(repo,repo/"private",True)
            work=root/"real";work.mkdir(mode=0o700);link=root/"link";link.symlink_to(work,target_is_directory=True)
            with self.assertRaises(ValueError):preflight(repo,link,True)
    def test_insecure_directory_and_disk_reserve(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);repo=root/"repo";(repo/"scripts/nse").mkdir(parents=True);(repo/".git").mkdir()
            work=root/"private";work.mkdir(mode=0o755);work.chmod(0o755)
            with self.assertRaises(ValueError):preflight(repo,work)
            work.chmod(0o700)
            with patch("scripts.nse.positional_private_preflight.shutil.disk_usage") as disk:
                disk.return_value.free=1024
                self.assertEqual(preflight(repo,work,True)["status"],"INSUFFICIENT_FREE_SPACE")
