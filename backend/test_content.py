import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import worker


class Content(TestCase):
    def test_payload(self):
        with TemporaryDirectory() as temp, patch.object(worker, "ROOT", Path(temp)):
            a, b = Path(temp) / "a", Path(temp) / "b"
            a.write_bytes(gzip.compress(b"[]", mtime=1))
            b.write_bytes(gzip.compress(b"[]", mtime=2))
            old = {"path": "a", "bytes": a.stat().st_size, "sha256": None}
            self.assertNotEqual(a.read_bytes(), b.read_bytes())
            self.assertTrue(worker.same_content(old, worker.digest(b)))
            old["sha256"] = worker.digest(a)
            b.write_bytes(gzip.compress(b"[ ]"))
            self.assertFalse(worker.same_content(old, worker.digest(b)))
            a.unlink()
            self.assertFalse(worker.same_content(old, old["sha256"]))
