from catalog import BEGIN, REPORTS, now
from db import create, init, tx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI()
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
          max(error) error FROM tasks WHERE run=%s GROUP BY report""",
            (run and run["id"],),
        )
        stats = {r["report"]: r for r in c}
        c.execute("""SELECT report,sum(rows_count) AS rows,sum(bytes) AS bytes,max(captured) latest
          FROM partitions GROUP BY report""")
        storage = {r["report"]: r for r in c}
        reports = [
            {"id": i, "name": n, "kind": k, **stats.get(i, {}), **storage.get(i, {})}
            for i, (n, k) in REPORTS.items()
        ]
        return {"control": control, "run": run, "reports": reports}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    return "".join(
        'nexus_{}{{report="{}"}} {}\n'.format(key, r["id"], r.get(key, 0))
        for r in status()["reports"]
        for key in ("total", "done", "busy", "failed", "rows", "bytes")
    )


@app.post("/api/control/{action}")
def change(action: str, x_nexus: str = Header()):
    if x_nexus != "desktop" or action not in ("resume", "pause", "retry"):
        raise HTTPException(400)
    with tx() as c:
        c.execute("SELECT * FROM control FOR UPDATE")
        c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
        run = c.fetchone()
        if action == "resume" and not run:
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
