from contextlib import closing, contextmanager
from pathlib import Path

import psycopg2
from catalog import plan
from psycopg2.extras import RealDictCursor, execute_values


@contextmanager
def tx():
    with (
        closing(
            psycopg2.connect("", cursor_factory=RealDictCursor, connect_timeout=5)
        ) as db,
        db,
        db.cursor() as c,
    ):
        yield c


def init():
    with tx() as c:
        c.execute("SELECT pg_advisory_xact_lock(990012)")
        c.execute(Path("schema.sql").read_text(encoding="utf8"))


def create(c, kind, first, last):
    c.execute(
        "INSERT INTO runs(kind,first_day,last_day) VALUES(%s,%s,%s) RETURNING id",
        (kind, first, last),
    )
    run = c.fetchone()["id"]
    execute_values(
        c,
        "INSERT INTO tasks(run,report,period) VALUES %s",
        ((run, r, p) for r, p in plan(first, last)),
        page_size=1500,
    )
    c.execute(
        "UPDATE control SET next_run=CASE WHEN %s='history' THEN NULL ELSE now()+interval '30 minutes' END",
        (kind,),
    )
    return run
