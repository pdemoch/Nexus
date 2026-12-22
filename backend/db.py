import hashlib
import time
from contextlib import closing, contextmanager
from pathlib import Path
from threading import BoundedSemaphore

import psycopg2
from catalog import BEGIN, REPORTS, plan
from psycopg2.extras import RealDictCursor, execute_values
from psycopg2.pool import ThreadedConnectionPool

_connections = None
_permits = BoundedSemaphore(3)


def start_worker_pool():
    global _connections
    _connections = ThreadedConnectionPool(
        3, 3, "", cursor_factory=RealDictCursor, connect_timeout=5
    )


@contextmanager
def tx():
    if _connections is not None:
        with _permits:
            connection = _connections.getconn()
            try:
                with connection, connection.cursor() as cursor:
                    yield cursor
            finally:
                _connections.putconn(connection, close=bool(connection.closed))
        return
    with (
        closing(
            psycopg2.connect("", cursor_factory=RealDictCursor, connect_timeout=5)
        ) as db,
        db,
        db.cursor() as c,
    ):
        yield c


def init():
    ddl = Path("schema.sql").read_text(encoding="utf8")
    version = hashlib.sha256(ddl.encode()).hexdigest()
    for attempt in range(10):
        try:
            with tx() as c:
                c.execute("SELECT pg_advisory_xact_lock(990012)")
                c.execute(
                    "CREATE TABLE IF NOT EXISTS nexus_schema(version text PRIMARY KEY)"
                )
                c.execute("SELECT 1 FROM nexus_schema WHERE version=%s", (version,))
                if c.fetchone():
                    return
                c.execute("SET LOCAL lock_timeout='200ms'")
                c.execute(ddl)
                execute_values(
                    c,
                    """INSERT INTO source_catalog(id,name,provider,strategy,first_day,builtin)
                    VALUES %s ON CONFLICT DO NOTHING""",
                    [(r, n, "gobi", k, BEGIN, True) for r, (n, k) in REPORTS.items()],
                )
                c.execute("INSERT INTO nexus_schema(version) VALUES (%s)", (version,))
            return
        except (psycopg2.errors.LockNotAvailable, psycopg2.errors.DeadlockDetected):
            if attempt == 9:
                raise
            time.sleep(0.5)


def prioritize_closings(tasks, order):
    pending = iter(
        sorted((p for r, p in tasks if r == 619), key=lambda p: order.get(p, -1))
    )
    return ((r, next(pending) if r == 619 else p) for r, p in tasks)


def sources(c):
    c.execute(
        "SELECT * FROM source_catalog WHERE provider='gobi' ORDER BY builtin DESC,created_at,id"
    )
    return c.fetchall()


def create(c, kind, first, last, only=None):
    c.execute(
        "INSERT INTO runs(kind,first_day,last_day) VALUES(%s,%s,%s) RETURNING id",
        (kind, first, last),
    )
    run = c.fetchone()["id"]
    if only is not None:
        c.execute("SELECT 1 FROM runs WHERE ended IS NULL")
        if c.fetchone():
            raise ValueError("Outra carga está em andamento.")
    records = [s for s in sources(c) if only is None or only == s["id"]]
    reports = {s["id"]: (s["name"], s["strategy"]) for s in records}
    starts = {s["id"]: s["first_day"].isoformat() for s in records}
    tasks = (
        (r, p)
        for r, p in plan(first, last, reports)
        if p == "snapshot" or p >= starts[r]
    )
    if kind in ("history", "weekly"):
        c.execute("""SELECT t.period FROM partitions p JOIN tasks t ON p.task=t.id
            WHERE t.report=619 AND t.status='done' ORDER BY t.seconds DESC""")
        order = {r["period"]: i for i, r in enumerate(c)}
        if order:
            tasks = prioritize_closings(list(tasks), order)
    execute_values(
        c,
        "INSERT INTO tasks(run,report,period) VALUES %s",
        ((run, r, p) for r, p in tasks),
        page_size=1500,
    )
    if only is not None:
        return run
    c.execute(
        "UPDATE control SET next_run=CASE WHEN %s='history' THEN NULL ELSE now()+interval '30 minutes' END",
        (kind,),
    )
    return run


def normalize_daily_snapshots(c):
    """Replace impossible historical-date tasks for current-state snapshots."""
    c.execute(
        """WITH active AS (
             SELECT id FROM runs WHERE ended IS NULL
           ), stale AS (
             UPDATE tasks t SET status='skipped',error='Snapshot sem parÃ¢metro histÃ³rico',updated=now()
             FROM active r,source_catalog s
             WHERE t.run=r.id AND s.id=t.report AND s.strategy='daily'
               AND t.status='waiting' AND t.period<>'snapshot'
             RETURNING t.run
           ), needed AS (
             SELECT DISTINCT stale.run,s.id report
             FROM stale JOIN source_catalog s ON s.strategy='daily'
           )
           INSERT INTO tasks(run,report,period)
           SELECT run,report,'snapshot' FROM needed
           ON CONFLICT(run,report,period) DO NOTHING"""
    )
