"""Single scheduler with a durable PostgreSQL queue and a bounded HTTP worker pool."""

import gzip
import hashlib
import os
import random
import signal
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from threading import Event
from uuid import uuid4

import httpx
import ijson
import psycopg2
from catalog import REPORTS, key, now, params, request_params, window
from db import create, init, normalize_daily_snapshots, start_worker_pool, tx

ROOT = Path("/bronze")
LIMIT = min(27, max(1, int(os.getenv("WORKERS", "18"))))
STOP = Event()


def tick(c, stamp):
    c.execute(
        "UPDATE control SET heartbeat=now() RETURNING enabled,next_run,coalesce(next_run<=now(),false) due,cooldown>now() throttled"
    )
    policy = c.fetchone()
    if not policy["enabled"]:
        return False
    c.execute("SELECT * FROM runs WHERE ended IS NULL")
    active = c.fetchone()
    if active:
        c.execute(
            "SELECT 1 FROM tasks WHERE run=%s AND status IN ('waiting','running') LIMIT 1",
            (active["id"],),
        )
        if c.fetchone():
            return not policy["throttled"]
        c.execute("UPDATE runs SET ended=now() WHERE id=%s", (active["id"],))
        if active["kind"] == "history":
            c.execute("UPDATE control SET next_run=now()+interval '30 minutes'")
            return False
    if policy["due"]:
        day = stamp.date()
        c.execute(
            """SELECT 1 FROM runs WHERE last_day=%s AND kind IN ('daily','weekly') LIMIT 1""",
            (day,),
        )
        kind, first = window(stamp, bool(c.fetchone()))
        create(c, kind, first, day)
        return True
    return False


def download(client, report, period, tmp):
    # Delay compression until the payload exceeds the bounded memory buffer.
    sha = hashlib.sha256()
    buffer = bytearray()
    with client.stream(
        "GET",
        f"/v1/reports/{report}/data",
        params=(
            params(report, period)
            if report in REPORTS
            else request_params(REPORTS[report][1], period)
        ),
    ) as res:
        res.raise_for_status()
        chunks = res.iter_bytes(32768)
        for block in chunks:
            sha.update(block)
            if len(buffer) + len(block) <= 65536:
                buffer.extend(block)
                continue
            with gzip.open(tmp, "wb", compresslevel=3) as out:
                out.write(buffer)
                out.write(block)
                for chunk in chunks:
                    sha.update(chunk)
                    out.write(chunk)
            return sha.hexdigest(), None
    return sha.hexdigest(), buffer


def validate(report, tmp):
    fields = set()
    count = 0
    with gzip.open(tmp, "rb") as stream:
        prefix = stream.read(1)
        while prefix and prefix.isspace():
            prefix = stream.read(1)
        if prefix != b"[":
            raise ValueError("Formato inválido")
        stream.seek(0)
        for row in ijson.items(stream, "item"):
            if not isinstance(row, dict):
                raise ValueError("Linha inválida")  # noqa: TRY004 - invalid payload
            fields.update(row)
            count += 1
    return count, sorted(fields)


def quality(old, count, fields):
    if not old:
        return None
    if not count:
        return None
    warnings = []
    if count < old["rows_count"] * 0.5:
        warnings.append("Queda superior a 50%")
    if old["fields"] and fields != old["fields"]:
        warnings.append("Colunas alteradas")
    return " · ".join(warnings) or None


def digest(path):
    with gzip.open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def same_content(old, checksum):
    if not old:
        return False
    previous = ROOT / old["path"]
    try:
        if previous.stat().st_size != old["bytes"]:
            return False
        return (old["sha256"] or digest(previous)) == checksum
    except (FileNotFoundError, gzip.BadGzipFile, EOFError):
        return False


def finish(c, task, count, size, seconds, reused, warning):
    report = task["report"]
    c.execute(
        "UPDATE tasks SET status='done',updated=now(),rows_count=%s,bytes=%s,seconds=%s,reused=%s,warning=%s,error=null WHERE id=%s",
        (count, size, seconds, reused, warning, task["id"]),
    )
    c.execute(
        "INSERT INTO attempts(task,report,status,seconds) VALUES(%s,%s,'ok',%s)",
        (task["id"], report, seconds),
    )


def reuse_validated(task, checksum, captured, t):
    report = task["report"]
    period = key(report, task["period"], captured)
    with tx() as c:
        c.execute(
            """SELECT path,bytes,rows_count,sha256 FROM partitions
            WHERE report=%s AND period=%s AND sha256=%s AND captured<=%s FOR UPDATE""",
            (report, period, checksum, captured),
        )
        old = c.fetchone()
        if not same_content(old, checksum):
            return False
        c.execute(
            """UPDATE partitions SET task=%s,captured=%s
            WHERE report=%s AND period=%s""",
            (task["id"], captured, report, period),
        )
        finish(
            c, task, old["rows_count"], old["bytes"], time.monotonic() - t, True, None
        )
        return True


def publish(task, path, count, captured, seconds, fields, checksum=None):
    checksum = checksum or digest(path)
    report = task["report"]
    period = key(report, task["period"], captured)
    size = path.stat().st_size
    rel = str(path.relative_to(ROOT))
    with tx() as c:
        c.execute(
            "SELECT path,captured,rows_count,fields,sha256,bytes FROM partitions WHERE report=%s AND period=%s FOR UPDATE",
            (report, period),
        )
        old = c.fetchone()
        warning = quality(old, count, fields)
        if old and old["captured"] > captured:
            raise ValueError("Captura obsoleta")
        reused = same_content(old, checksum)
        if reused:
            rel, size = old["path"], old["bytes"]
        c.execute(
            """INSERT INTO partitions(report,period,task,path,rows_count,bytes,captured,fields,sha256)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(report,period) DO UPDATE SET
            task=excluded.task,path=excluded.path,rows_count=excluded.rows_count,bytes=excluded.bytes,captured=excluded.captured,fields=excluded.fields,sha256=excluded.sha256""",
            (report, period, task["id"], rel, count, size, captured, fields, checksum),
        )
        finish(c, task, count, size, seconds, reused, warning)
    if old:
        try:
            (path if reused else ROOT / old["path"]).unlink(missing_ok=True)
        except OSError:
            print("Limpeza pendente", task["id"])


def failure(task, exc, elapsed):
    delay = min(300, 5 * 2 ** (task["attempts"] - 1)) + random.random() * 4
    reason = type(exc).__name__
    if isinstance(exc, httpx.HTTPStatusError):
        reason = f"HTTP {exc.response.status_code}"
        wait = exc.response.headers.get("retry-after", "")
        if wait.isdigit():
            delay = max(delay, int(wait))
    elif type(exc) is ValueError and str(exc) in (
        "Formato inválido",
        "Linha inválida",
        "Captura obsoleta",
    ):
        reason = str(exc)
    with tx() as c:
        c.execute(
            """UPDATE tasks SET status=CASE WHEN attempts>=5 THEN 'failed' ELSE 'waiting' END,
            error=%s,updated=now(),available=now()+%s*interval '1 second' WHERE id=%s""",
            (reason, delay, task["id"]),
        )
        c.execute(
            "INSERT INTO attempts(task,report,status,seconds) VALUES(%s,%s,%s,%s)",
            (task["id"], task["report"], reason, elapsed),
        )
        if reason in ("HTTP 401", "HTTP 403"):
            c.execute("UPDATE control SET enabled=false")
        if reason == "HTTP 429":
            c.execute(
                "UPDATE control SET cooldown=greatest(cooldown,now()+%s*interval '1 second'),slots=greatest(1,slots/2)",
                (delay,),
            )
        c.execute(
            "SELECT count(*) n FROM (SELECT status FROM attempts ORDER BY id DESC LIMIT 50) x WHERE status NOT IN ('ok','HTTP 429')"
        )
        if c.fetchone()["n"] >= 45:
            c.execute("UPDATE control SET enabled=false")
    print("Tentativa sem sucesso", task["id"], task["report"], reason)


def execute(client, task):
    t = time.monotonic()
    tmp = ROOT / (uuid4().hex + ".partial")
    try:
        checksum, buffer = download(client, task["report"], task["period"], tmp)
        captured = now()
        if reuse_validated(task, checksum, captured, t):
            return
        if buffer is not None:
            with gzip.open(tmp, "wb", compresslevel=3) as out:
                out.write(buffer)
        count, fields = validate(task["report"], tmp)
        directory = (
            ROOT / str(task["report"]) / key(task["report"], task["period"], captured)
        )
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (uuid4().hex + ".json.gz")
        tmp.replace(path)
        try:
            publish(task, path, count, captured, time.monotonic() - t, fields, checksum)
        except ValueError:
            path.unlink(missing_ok=True)
            raise
    except Exception as exc:  # noqa: BLE001 - isolate each remote task
        failure(task, exc, time.monotonic() - t)
    finally:
        tmp.unlink(missing_ok=True)


def claim(slots):
    with tx() as c:
        c.execute(
            """SELECT t.id FROM tasks t JOIN runs r ON r.id=t.run CROSS JOIN control p
        WHERE r.ended IS NULL AND t.status='waiting' AND t.available<=now() AND p.enabled
        AND (p.cooldown IS NULL OR p.cooldown<now()) ORDER BY t.priority,t.id LIMIT %s FOR UPDATE OF t SKIP LOCKED""",
            (len(slots),),
        )
        tasks = []
        for row, slot in zip(c.fetchall(), slots, strict=False):
            c.execute(
                """UPDATE tasks SET status='running',attempts=attempts+1,worker=%s,started=now(),updated=now()
                WHERE id=%s RETURNING *""",
                (slot, row["id"]),
            )
            task = c.fetchone()
            if task["report"] not in REPORTS:
                c.execute(
                    "select name,strategy from source_catalog where id=%s",
                    (task["report"],),
                )
                source = c.fetchone()
                if source:
                    REPORTS[task["report"]] = (source["name"], source["strategy"])
                else:
                    raise RuntimeError("Fonte removida durante a extração.")
            tasks.append(task)
        return tasks


def tune(c):
    c.execute(
        """WITH recent AS (
        SELECT a.status,a.seconds,a.finished FROM attempts a
        WHERE finished>now()-interval '3 minutes' AND report IN (150,589,590,592,595,596,617,629)
    ), sample AS (
        SELECT count(*) filter(where finished>now()-interval '1 minute') n,
        count(*) filter(where finished>now()-interval '1 minute' and status!='ok') errors,
        percentile_cont(.5) within group(order by seconds) filter(where finished>now()-interval '1 minute') cur,
        percentile_cont(.5) within group(order by seconds) filter(where finished<=now()-interval '1 minute') prev
        FROM recent)
        UPDATE control SET slots=CASE
        WHEN cooldown>now()-interval '60 seconds' THEN slots
        WHEN n>=15 AND (errors>=n*.05 OR cur>prev*1.5) THEN greatest(1,slots-3)
        WHEN errors=0 AND (cur IS NULL OR prev IS NULL OR cur<=prev*1.15) THEN least(%s,slots+2)
        ELSE slots END FROM sample""",
        (LIMIT,),
    )


def serve():
    init()
    start_worker_pool()
    guard = psycopg2.connect("")
    guard.autocommit = True
    lock = guard.cursor()
    lock.execute("SELECT pg_try_advisory_lock(990013)")
    if not lock.fetchone()[0]:
        raise RuntimeError("Já existe um coordenador.")
    with tx() as c:
        c.execute(
            "UPDATE tasks SET status='waiting',available=now() WHERE status='running'"
        )
        normalize_daily_snapshots(c)
        c.execute("SELECT path FROM partitions")
        live = {ROOT / row["path"] for row in c}
    for pattern in ("*.partial", "*/*/*.json.gz"):
        for file in ROOT.glob(pattern):
            if file not in live:
                file.unlink(missing_ok=True)
    base = os.environ["GOBI_API_URL"].rstrip("/")
    if not base.startswith("https://"):
        raise RuntimeError("Confira a URL da Gobi.")
    active = {}
    checkpoint = 0
    tuning = 0
    with (
        httpx.Client(
            base_url=base,
            headers={"Authorization": os.environ["GOBI_TOKEN"]},
            limits=httpx.Limits(
                max_connections=LIMIT,
                max_keepalive_connections=LIMIT,
                keepalive_expiry=30,
            ),
            timeout=httpx.Timeout(900, connect=15),
        ) as client,
        ThreadPoolExecutor(LIMIT) as pool,
    ):
        while not STOP.is_set():
            for i, f in list(active.items()):
                if f.done():
                    f.result()
                    del active[i]
            stamp = time.monotonic()
            if stamp >= checkpoint:
                lock.execute("SELECT 1")
                with tx() as c:
                    running = tick(c, now())
                    if running and stamp >= tuning:
                        tune(c)
                        tuning = stamp + 60
                    c.execute("select slots from control")
                    capacity = min(LIMIT, c.fetchone()["slots"])
                checkpoint = stamp + 2
            if running and len(active) < capacity:
                free = [i for i in range(1, LIMIT + 1) if i not in active][
                    : capacity - len(active)
                ]
                try:
                    claimed = claim(free)
                except (
                    psycopg2.errors.DeadlockDetected,
                    psycopg2.errors.SerializationFailure,
                ):
                    STOP.wait(0.25)
                    continue
                for task in claimed:
                    active[task["worker"]] = pool.submit(execute, client, task)
            if running and active:
                wait(list(active.values()), timeout=0.4, return_when=FIRST_COMPLETED)
            else:
                STOP.wait(0.25 if running else 1)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    serve()
