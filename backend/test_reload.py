import gzip
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import httpx
from db import prioritize_closings
from worker import download, validate


class Reload(TestCase):
    def test_boundaries(self):
        for size in (2, 65536, 65537, 200000):
            payload = b"[" + b" " * (size - 2) + b"]"
            with (
                TemporaryDirectory() as folder,
                httpx.Client(
                    base_url="https://localhost",
                    transport=httpx.MockTransport(
                        lambda _, body=payload: httpx.Response(200, content=body)
                    ),
                ) as client,
            ):
                tmp = Path(folder) / "part"
                checksum, buf = download(client, 150, "2021-01-01", tmp)
                self.assertEqual(hashlib.sha256(payload).hexdigest(), checksum)
                if size <= 65536:
                    self.assertEqual(buf, payload)
                    self.assertFalse(tmp.exists())
                else:
                    self.assertIsNone(buf)
                    self.assertEqual(gzip.decompress(tmp.read_bytes()), payload)
                    self.assertEqual(validate(150, tmp), (0, []))

    def test_order(self):
        tasks = [(619, "a"), (150, "day"), (619, "b")]
        self.assertEqual(
            list(prioritize_closings(tasks, {"b": 0, "a": 1})),
            [(619, "b"), (150, "day"), (619, "a")],
        )
