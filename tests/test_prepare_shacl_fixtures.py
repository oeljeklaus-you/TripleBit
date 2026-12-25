"""Fail-closed cache validation without external fixtures or network."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from prepare_shacl_fixtures import GROUP_COUNTS, load_manifest, verify


class FixtureCacheValidation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "fixtures"
        self.root.mkdir()
        self.files = {}
        for group, count in GROUP_COUNTS.items():
            (self.root / group).mkdir()
            for i in range(count):
                name = f"{group}/synthetic-{i}.ttl"
                content = f"synthetic {group} {i}\n".encode()
                (self.root / name).write_bytes(content)
                self.files[name] = hashlib.sha256(content).hexdigest()
        self.entry = next(iter(self.files))

    def test_valid(self):
        self.assertEqual(len(load_manifest()), 27)
        verify(self.root, self.files)

    def test_tampered(self):
        (self.root / self.entry).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            verify(self.root, self.files)

    def test_missing(self):
        (self.root / self.entry).unlink()
        with self.assertRaisesRegex(ValueError, "missing fixtures"):
            verify(self.root, self.files)

    def test_extra_file(self):
        (self.root / "property" / "unexpected.ttl").touch()
        with self.assertRaisesRegex(ValueError, "unexpected fixture cache entry"):
            verify(self.root, self.files)

    def test_symlink_file(self):
        entry = self.root / self.entry
        original = Path(self.temp.name) / "original.ttl"
        entry.rename(original)
        entry.symlink_to(original)
        with self.assertRaisesRegex(ValueError, "unexpected fixture cache entry"):
            verify(self.root, self.files)

    def test_symlink_directory(self):
        directory = self.root / "node"
        original = Path(self.temp.name) / "original-node"
        directory.rename(original)
        directory.symlink_to(original, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "unexpected fixture directory"):
            verify(self.root, self.files)

    def test_extra_directory(self):
        (self.root / "extra").mkdir()
        with self.assertRaisesRegex(ValueError, "unexpected fixture cache directories"):
            verify(self.root, self.files)


if __name__ == "__main__":
    unittest.main()
