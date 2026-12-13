import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.nse.positional_private_backup import backup,verify
from scripts.nse.import_positional_archives import atomic_json
class BackupTests(unittest.TestCase):
    def test_copy_verify_and_detect_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"work";source.mkdir(mode=0o700)
            (source/"normalized").mkdir();(source/"normalized/data.json").write_text("original")
            (source/"source-access-block.json").write_text("blocked")
            dest=root/"backup"
            with patch("scripts.nse.positional_private_backup.shutil.disk_usage") as disk:
                disk.return_value.free=10*1024**3
                r=backup(source,dest,True)
            self.assertEqual(r["status"],"BACKUP_BYTES_VERIFIED")
            self.assertEqual(r["files"],2)
            self.assertEqual((dest/"source-access-block.json").read_text(),"blocked")
            with self.assertRaises(FileExistsError):backup(source,dest,True)
            (dest/"normalized/data.json").write_text("changed")
            self.assertEqual(verify(dest)["changed_count"],1)
            (dest/"source-access-block.json").unlink()
            (dest/"raw/extra").write_text("extra")
            r=verify(dest)
            self.assertEqual(r["status"],"BACKUP_INTEGRITY_FAILED")
            self.assertEqual((r["missing_count"],r["extra_count"]),(1,1))
    def test_authorization_and_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s=root/"source";s.mkdir(mode=0o700)
            with self.assertRaises(ValueError):backup(s,root/"backup")
            (s/"raw").symlink_to(root,target_is_directory=True)
            with self.assertRaises(ValueError):backup(s,root/"backup",True)
            self.assertFalse((root/"backup").exists())
    def test_incomplete_copy_not_verified(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(verify(Path(d))["status"],"MANIFEST_MISSING")
    def test_atomic_archive_json_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"index.json"
            atomic_json(p,{"count":1})
            atomic_json(p,{"count":2})
            self.assertEqual(p.read_text(),'{"count":2}')
            q=root/"link.json";q.symlink_to(p)
            with self.assertRaises(ValueError):atomic_json(q,{"count":0})
            self.assertEqual(p.read_text(),'{"count":2}')
