"""Read-only pipeline summary for the desktop. Never starts an extraction."""

import json
from datetime import datetime, timezone
from pathlib import Path

from db import tx
from fastapi import APIRouter
from finance_gold import DEST, inputs

router = APIRouter(prefix="/api/engineering")


def history():
    with tx() as c:
        c.execute("""
            with recent as (select * from runs order by id desc limit 6)
            select r.id,r.kind,r.started,r.ended,r.first_day,r.last_day,
                count(*) as tasks, count(*) filter(where t.status='done') as done,
                count(*) filter(where t.status='failed') as failed,
                count(*) filter(where t.status='done' and reused) as reused,
                sum(t.rows_count) filter(where t.status='done') as volume,
                sum(t.bytes) filter(where t.status='done') as size,
                extract(epoch from coalesce(r.ended,now())-r.started)::int as seconds
            from recent r join tasks t on t.run=r.id where t.status!='skipped'
            group by r.id,r.kind,r.started,r.ended,r.first_day,r.last_day order by r.id desc
        """)
        return c.fetchall()


@router.get("/publication")
def publication():
    result = {"history": history(), "gold": None}
    try:
        path = Path("/silver/reports.json")
        state = json.loads(path.read_text())
        state["150"] = json.loads(Path("/silver/150/status.json").read_text())
        result["silver"] = {
            "sources": len(state),
            "errors": sum(len(x["errors"]) for x in state.values()),
        }
    except (OSError, ValueError, KeyError):
        result["silver"] = None
    try:
        version = DEST.stat().st_mtime_ns
        result["gold"] = {
            "published": datetime.fromtimestamp(version / 1e9, timezone.utc),
            "pending": any(p.stat().st_mtime_ns > version for p in inputs()),
        }
    except OSError:
        pass
    return result
