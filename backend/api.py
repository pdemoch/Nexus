import connectors
import explorer
import finance_api
import pmr
import publication
from catalog import BEGIN, now
from db import create, init, sources, tx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.include_router(connectors.router, dependencies=[Depends(explorer.local)])
app.include_router(publication.router, dependencies=[Depends(explorer.local)])
app.include_router(pmr.router, dependencies=[Depends(explorer.local)])
app.include_router(finance_api.router, dependencies=[Depends(explorer.local)])
app.include_router(explorer.router, dependencies=[Depends(explorer.local)])
init()


@app.get("/api/status")
def status():
    with tx() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        c.execute("SELECT *,heartbeat>now()-interval '15 seconds' alive FROM control")
        control = c.fetchone()
        c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
        run = c.fetchone()
        c.execute(
            """SELECT report,count(*) total,count(*) FILTER(WHERE status='done') done,
          count(*) FILTER(WHERE status='running') busy,count(*) FILTER(WHERE status='failed') failed,
          count(*) filter(where reused) reused,coalesce(sum(bytes) filter(where reused),0) saved,max(error) error,max(warning) warning FROM tasks WHERE run=%s AND status!='skipped' GROUP BY report""",
            (run and run["id"],),
        )
        stats = {r["report"]: r for r in c}
        c.execute("""SELECT report,sum(rows_count) AS rows,sum(bytes) AS bytes,max(captured) latest
          FROM partitions GROUP BY report""")
        storage = {r["report"]: r for r in c}
        reports = [
            {"id": i, "name": n, "kind": k, **stats.get(i, {}), **storage.get(i, {})}
            for i, n, k in ((s["id"], s["name"], s["strategy"]) for s in sources(c))
        ]
        rid = run and run["id"]
        c.execute(
            """SELECT worker,report,period,extract(epoch from now()-started)::int elapsed
          FROM tasks WHERE run=%s AND status='running' ORDER BY worker""",
            (rid,),
        )
        workers = c.fetchall()
        c.execute(
            """WITH rates AS (
            SELECT report,avg(seconds) duration FROM tasks WHERE run IN
              (SELECT id FROM runs ORDER BY id DESC LIMIT 3)
              AND status='done' GROUP BY report
          ), remaining AS (
            SELECT t.report, duration, greatest(0,duration-CASE WHEN status='running'
            THEN extract(epoch from now()-started) ELSE 0 END) cost
            FROM tasks t LEFT JOIN rates USING(report) WHERE run=%s AND status IN ('running','waiting')
          ) SELECT CASE WHEN count(duration)=count(*) THEN greatest(sum(cost)/%s,max(cost),
          sum(cost) filter(where report=619)/6,sum(cost) filter(where report=630)/2)::int END eta
          FROM remaining""",
            (rid, control["slots"]),
        )
        return {
            "control": control,
            "run": run,
            "reports": reports,
            "workers": workers,
            "eta": c.fetchone()["eta"],
        }


@app.get("/api/storage")
def disk():
    from pathlib import Path
    from time import time

    root = Path("/bronze")
    with tx() as c:
        c.execute("SELECT path,bytes FROM partitions")
        live = {p["path"]: p["bytes"] for p in c}
        c.execute("SELECT pg_database_size(current_database()) size")
        database = c.fetchone()["size"]
    audit_size = 0
    for file in Path("/audit").glob("*.json"):
        try:
            audit_size += file.stat().st_size
        except FileNotFoundError:
            continue
    temp = orphan = 0
    for f in root.glob("*.partial"):
        try:
            temp += f.stat().st_size
        except FileNotFoundError:
            continue
    for f in root.glob("*/*/*.json.gz"):
        if str(f.relative_to(root)) not in live:
            try:
                info = f.stat()
                if time() - info.st_mtime < 60:
                    temp += info.st_size
                else:
                    orphan += info.st_size
            except FileNotFoundError:
                continue
    return {
        "bronze": sum(live.values()),
        "files": len(live),
        "database": database,
        "audit": audit_size,
        "temp": temp,
        "unlinked": orphan,
    }


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    return "".join(
        'nexus_{}{{report="{}"}} {}\n'.format(key, r["id"], r.get(key, 0))
        for r in status()["reports"]
        for key in (
            "total",
            "done",
            "busy",
            "failed",
            "rows",
            "bytes",
            "reused",
            "saved",
        )
    )


@app.post("/api/control/{action}")
def change(action: str, x_nexus: str = Header()):
    if x_nexus != "desktop" or action not in (
        "resume",
        "pause",
        "retry",
        "schedule-on",
        "schedule-off",
    ):
        raise HTTPException(400)
    with tx() as c:
        c.execute("SELECT * FROM control FOR UPDATE")
        c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
        run = c.fetchone()
        if action in ("schedule-on", "schedule-off"):
            scheduled = action == "schedule-on"
            ready = bool(run and (run["ended"] or run["kind"] != "history"))
            c.execute(
                """UPDATE control SET scheduled=%s,
                next_run=CASE WHEN %s AND NOT scheduled THEN now()+interval '30 minutes'
                              ELSE next_run END""",
                (scheduled, scheduled and ready),
            )
            return {"ok": True}
        if action=="resume" and (not run or run["ended"]):
            c.execute("SELECT id FROM runs WHERE ended IS NULL")
            active = c.fetchone()
            if active:
                raise HTTPException(409, "Aguarde a carga atual.")
            if not run:
                create(c, "history", BEGIN, now().date())
            else:
                c.execute("""SELECT 1 FROM tasks t
                    JOIN source_catalog s ON s.id=t.report
                    WHERE NOT s.builtin AND t.status IN ('waiting','failed') LIMIT 1""")
                if c.fetchone():
                    create(c, "rolling", now().date(), now().date())
                else:
                    create(c, "history", BEGIN, now().date())
        if action == "retry":
            if not run:
                raise HTTPException(409)
            c.execute(
                """UPDATE tasks SET status='waiting',attempts=0,available=now(),error=NULL
              WHERE run=%s AND status='failed'""",
                (run["id"],),
            )
            if not c.rowcount:
                raise HTTPException(409)
            c.execute("UPDATE runs SET ended=NULL WHERE id=%s", (run["id"],))
        c.execute("UPDATE control SET enabled=%s", (action != "pause",))
    return {"ok": True}


app.mount("/", StaticFiles(directory="frontend", html=True))
