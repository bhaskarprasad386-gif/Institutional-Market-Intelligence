import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_storage_capacity import measure

class StorageCapacityTests(unittest.TestCase):
    def test_baseline_only_and_private_copy_lower_bound(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/"base";work=root/"private"
            for name in ("nse-fo-history","nse-cash-delivery"):
                (base/name).mkdir(parents=True)
                (base/name/"2026-12-11.json").write_bytes(b"x"*100)
                (base/name/"2026-12-10.json").write_bytes(b"x"*50)
                (base/name/"index.json").write_bytes(b"x"*1000)
            (work/"normalized/nse-fo-history").mkdir(parents=True)
            (work/"normalized/nse-fo-history/2026-12-11.json").write_bytes(b"x"*200)
            first=measure(base)
            self.assertEqual(first["baseline_logical_bytes"],300)
            self.assertEqual(first["pending_seed_bytes"],300)
            self.assertEqual(first["archives"]["nse-options-history"]["baseline"]["sessions"],0)
            self.assertIsNone(first["archives"]["nse-options-history"]["baseline"]["mean_session_bytes"])
            with patch("scripts.nse.positional_storage_capacity.shutil.disk_usage") as disk:
                disk.return_value.free=5*1024**3+199
                r=measure(base,work)
                self.assertEqual(r["pending_seed_bytes"],200)
                self.assertEqual(r["status"],"INSUFFICIENT_SEED_CAPACITY")
                disk.return_value.free=5*1024**3+200
                self.assertEqual(measure(base,work)["status"],"SEED_CAPACITY_LOWER_BOUND_MET")
    def test_reject_symlink_and_bad_reserve(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);(base/"nse-fo-history").mkdir()
            p=base/"nse-fo-history/2026-12-11.json";p.symlink_to(base/"missing")
            with self.assertRaises(ValueError):measure(base)
            with self.assertRaises(ValueError):measure(base,reserve_gib=0)
