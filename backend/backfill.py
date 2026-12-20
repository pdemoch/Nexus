"""Initialize fingerprints in small batches, skipping files concurrently replaced."""

from db import tx
from psycopg2.extras import execute_values
from worker import ROOT, digest


def backfill():
    with tx() as c:
        c.execute("SELECT path FROM partitions WHERE sha256 IS NULL ORDER BY path")
        paths = [r["path"] for r in c]
    for offset in range(0, len(paths), 300):
        batch = []
        for path in paths[offset : offset + 300]:
            try:
                batch.append((path, digest(ROOT / path)))
            except FileNotFoundError:
                continue
        if batch:
            with tx() as c:
                execute_values(
                    c,
                    """UPDATE partitions p SET sha256=v.hash
                    FROM (VALUES %s) v(path,hash)
                    WHERE p.path=v.path AND p.sha256 IS NULL""",
                    batch,
                )
    with tx() as c:
        c.execute("SELECT count(*) missing FROM partitions WHERE sha256 IS NULL")
        print(c.fetchone())


if __name__ == "__main__":
    backfill()
