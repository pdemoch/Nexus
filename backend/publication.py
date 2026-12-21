"""Read-only pipeline summary for the desktop. Never starts an extraction."""

import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import duckdb
from catalog import now
from db import tx
from fastapi import APIRouter
from finance_gold import DEST, inputs

router = APIRouter(prefix="/api/engineering")


@lru_cache(maxsize=2)
def financial_snapshot(version, end):
    with duckdb.connect(config={"threads": 1, "memory_limit": "200MB"}) as db:
        db.read_parquet(str(DEST)).create_view("ledger")
        result = db.execute(
            """
            with period as (
                select *, situacao='Incluído' as eligible,
                    nullif(trim(banco),'') is not null and
                    recpag=if(rota='PMR','R','P') as bank_ok
                from ledger where dia >= ?::date - interval '6 months' and dia < ?::date
                and rota in ('PMR','PMP')
            )
            select rota, countif(eligible) as movements,
                sum(valor) filter(where eligible) as amount,
                sum(valor*dias) filter(where eligible) /
                    nullif(sum(valor) filter(where eligible),0) as days,
                countif(eligible and bank_ok is not true) as invalid,
                countif(tratamento='Revisar direção financeira') as conflicts,
                countif(tipo='CP' and not eligible) as offsets,
                countif(tratamento='Sem banco informado') as missing,
                countif(rota='PMP' and especie='FT' and tipo in ('VL','BL')
                    and bank_ok and situacao='Revisar nota de entrada') as invoices,
                sum(valor) filter(where rota='PMP' and especie='FT' and tipo in ('VL','BL')
                    and bank_ok and situacao='Revisar nota de entrada') as exposure
            from period group by 1 order by 1 desc
        """,
            [end, end],
        )
        names = [c[0] for c in result.description]
        indicators = {r[0]: dict(zip(names, r, strict=True)) for r in result.fetchall()}
        return {
            "metrics": indicators,
            "rows": db.sql("select count(*) from ledger").fetchone()[0],
            "published": datetime.fromtimestamp(version / 1e9, timezone.utc),
        }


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
    end = now().date().replace(day=1)
    start = end.replace(
        year=end.year - int(end.month <= 6), month=(end.month + 5) % 12 + 1
    )
    result = {"history": history(), "start": start, "endExclusive": end, "gold": None}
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
        gold = financial_snapshot(version, end)
        if version == DEST.stat().st_mtime_ns:
            result["gold"] = {
                **gold,
                "pending": any(p.stat().st_mtime_ns > version for p in inputs()),
            }
    except (OSError, duckdb.Error):
        pass
    return result
