import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest


def tree_snapshot(root):
    root = Path(root)
    paths = [root] + sorted(root.rglob('*'))
    return {
        ('.' if path == root else path.relative_to(root).as_posix()):
            (path.is_dir(), path.stat().st_mode & 0o777,
             None if path.is_dir() else path.read_bytes())
        for path in paths
    }


class StorageTests(unittest.TestCase):
    def test_atomic_json_preserves_chinese_and_complete_content(self):
        try:
            storage = importlib.import_module('kuaishou_workflow.storage')
        except ImportError:
            self.fail('缺少可恢复的任务JSON原子存储')
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            target = Path(tmp) / 'nested' / 'job.json'
            payload = {'title': '中国物流', 'state': 'awaiting_review'}
            storage.write_json(target, payload)
            self.assertEqual(json.loads(target.read_text(encoding='utf-8')), payload)
            self.assertEqual([p.name for p in target.parent.iterdir()], ['job.json'])

    def test_artifacts_cannot_escape_job_directory(self):
        storage = self.storage()
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            with self.assertRaisesRegex(ValueError, '任务目录'):
                storage.artifact_path(tmp, '../outside.mp4')

    def storage(self):
        return importlib.import_module('kuaishou_workflow.storage')

    def test_concurrent_job_lock_is_fail_closed(self):
        storage = self.storage()
        self.assertTrue(hasattr(storage, 'job_lock'), '缺少任务并发锁')
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            with storage.job_lock(tmp):
                with self.assertRaisesRegex(RuntimeError, '任务锁'):
                    with storage.job_lock(tmp):
                        self.fail('并发进入')
            self.assertFalse((Path(tmp) / '.job.lock').exists())

    def test_job_lock_rejects_public_existing_root_before_creating_lock(self):
        storage = self.storage()
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'public-job'
            root.mkdir(mode=0o755)
            (root / 'keep.bin').write_bytes(b'existing bytes stay exact')
            root.chmod(0o755)
            before = tree_snapshot(root)

            with self.assertRaisesRegex(ValueError, '0700'):
                with storage.job_lock(root):
                    self.fail('公开任务目录不能持有写锁')

            self.assertEqual(tree_snapshot(root), before)

    def test_job_lock_creates_new_root_as_private(self):
        storage = self.storage()
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'new-private-job'
            with storage.job_lock(root):
                self.assertEqual(root.stat().st_mode & 0o777, 0o700)
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)

    def test_file_hash_changes_when_exact_content_changes(self):
        storage = self.storage()
        self.assertTrue(hasattr(storage, 'sha256_file'), '缺少产物内容摘要')
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            path = Path(tmp) / 'video.mp4'
            path.write_bytes(b'test-fixture-original')
            first = storage.sha256_file(path)
            path.write_bytes(b'test-fixture-replaced')
            self.assertNotEqual(first, storage.sha256_file(path))
            self.assertEqual(len(first), 64)
