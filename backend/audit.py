"""Read-only Bronze checks. Persist only operational counts and partition metadata."""

import heapq
import json
import time
from pathlib import Path
from statistics import median

from catalog import key, plan
from db import tx

ROOT = Path("/bronze")
OUT = Path("/audit")


def snapshot():
    with tx() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
        run = c.fetchone()
        if not run:
            return None
        rid = run["id"]
        c.execute(
            """SELECT t.*,coalesce(a.ok,0) successes,coalesce(a.errors,0) errors
        FROM tasks t LEFT JOIN (
          SELECT task,count(*) filter(where status='ok') ok,count(*) filter(where status!='ok') errors
          FROM attempts WHERE task IN (SELECT id FROM tasks WHERE run=%s) GROUP BY task
        ) a ON t.id=a.task WHERE t.run=%s AND t.status!='skipped'""",
            (rid, rid),
        )
        tasks = c.fetchall()
        c.execute(
            """SELECT p.*,t.status FROM partitions p JOIN tasks t ON p.task=t.id"""
        )
        parts = c.fetchall()
    return run, tasks, parts


def compare(previous, current, touched):
    before, after = set(previous), set(current)
    return {
        "novas": len(after - before),
        "substituidas": sum(
            previous[k] != current[k] for k in before & after & touched
        ),
        "perdidas": len(before - after),
        "novas_inesperadas": len(after - before - touched),
        "alteradas_fora_da_janela": sum(
            previous[k] != current[k] for k in (before & after) - touched
        ),
        "sem_substituicao": sum(
            previous[k] == current[k] for k in before & after & touched
        ),
    }


def replay(tasks, capacity):
    # Keep measured request durations fixed. This is a projection, not a live benchmark.
    slots = [0.0] * capacity
    for task in sorted(tasks, key=lambda t: t["started"]):
        heapq.heapreplace(slots, slots[0] + task["seconds"])
    return round(max(slots), 1)


def audit(run, tasks, parts, previous):
    expected = set(plan(run["first_day"], run["last_day"]))
    actual = {(t["report"], t["period"]) for t in tasks}
    done = [t for t in tasks if t["status"] == "done"]
    by_id = {p["task"]: p for p in parts}
    current = {f"{p['report']}/{p['period']}": p["path"] for p in parts}
    touched = set()
    invalid = 0
    for t in done:
        p = by_id.get(t["id"])
        if not p:
            invalid += 1
            continue
        period = key(t["report"], t["period"], p["captured"])
        touched.add(f"{t['report']}/{period}")
        if (p["report"], p["period"], p["rows_count"], p["bytes"]) != (
            t["report"],
            period,
            t["rows_count"],
            t["bytes"],
        ):
            invalid += 1
    elapsed = (run["ended"] - run["started"]).total_seconds() if run["ended"] else None
    result = {
        "ciclo": run["id"],
        "tipo": run["kind"],
        "fim": str(run["ended"]),
        "previstas": len(expected),
        "concluidas": len(done),
        "faltantes": len(expected - actual),
        "extras": len(actual - expected),
        "tarefas_duplicadas": len(tasks) - len(actual),
        "particoes_duplicadas": len(parts) - len(current),
        "sucessos_repetidos": sum(max(0, t["successes"] - 1) for t in tasks),
        "sem_sucesso_registrado": sum(not t["successes"] for t in done),
        "tentativas_extras": sum(max(0, t["attempts"] - 1) for t in tasks),
        "erros_http_ou_leitura": sum(t["errors"] for t in tasks),
        "falhas": sum(t["status"] == "failed" for t in tasks),
        "alertas": sum(bool(t["warning"]) for t in tasks),
        "divergencias": invalid,
        "particoes": len(parts),
        "linhas": sum(p["rows_count"] for p in parts),
        "bytes": sum(p["bytes"] for p in parts),
        "historicas_excluidas": sum(p["status"] == "skipped" for p in parts),
        "segundos": round(elapsed, 1) if elapsed else None,
    }
    if elapsed and done:
        result.update(
            simulacao_segundos={str(n): replay(done, n) for n in (12, 18, 21, 24, 27)},
            ocupacao_media=round(sum(t["seconds"] for t in done) / elapsed, 1),
            maior_tarefa_segundos=round(max(t["seconds"] for t in done), 1),
            relatorio_mais_lento=max(done, key=lambda t: t["seconds"])["report"],
            folga_segundos=round(1800 - elapsed, 1)
            if run["kind"] == "rolling"
            else None,
        )
        paths = {
            str(f.relative_to(ROOT)): f.stat().st_size
            for f in ROOT.glob("*/*/*.json.gz")
        }
        result.update(
            arquivos_orfaos=len(paths.keys() - set(current.values())),
            arquivos_ausentes_ou_tamanho_incorreto=sum(
                paths.get(p["path"]) != p["bytes"] for p in parts
            ),
        )
        if previous is not None:
            diff = compare(previous, current, touched)
            identical = {
                f"{p['report']}/{p['period']}"
                for t in done
                if t["reused"] and (p := by_id.get(t["id"]))
            }
            diff["reutilizadas"] = len(identical)
            diff["sem_substituicao"] -= sum(
                previous.get(k) == current[k] for k in identical
            )
            diff["reuso_inconsistente"] = sum(
                previous.get(k) != current[k] for k in identical
            )
            result.update(diff)
    return result, current


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def summarize(records):
    runs = [x for x in records if x["tipo"] == "rolling"]
    if len(runs) < 3 or any("simulacao_segundos" not in x for x in runs[-3:]):
        return
    last = runs[-3:]
    durations = [x["segundos"] for x in last]
    summary = {
        "ciclos": [x["ciclo"] for x in last],
        "mediana_segundos": median(durations),
        "menor_folga_segundos": min(x["folga_segundos"] for x in last),
        "dentro_de_30_minutos": max(durations) <= 1800,
        "comparacao_completa": all("substituidas" in x for x in last),
        "anomalias": sum(
            x.get(k, 0)
            for x in last
            for k in (
                "tarefas_duplicadas",
                "particoes_duplicadas",
                "sucessos_repetidos",
                "divergencias",
                "perdidas",
                "novas_inesperadas",
                "alteradas_fora_da_janela",
                "sem_substituicao",
                "reuso_inconsistente",
                "arquivos_orfaos",
                "arquivos_ausentes_ou_tamanho_incorreto",
                "falhas",
                "faltantes",
                "extras",
                "sem_sucesso_registrado",
                "alertas",
            )
        ),
    }
    summary["simulacao_pior_tempo_segundos"] = {
        n: max(x["simulacao_segundos"][str(n)] for x in last)
        for n in (12, 18, 21, 24, 27)
    }
    save(OUT / "resumo.json", summary)


def observe():
    state = OUT / "estado.json"

    with tx() as c:
        c.execute("SELECT id,ended FROM runs ORDER BY id DESC LIMIT 1")
        row = c.fetchone()
    if not row or not row["ended"]:
        return
    prior = json.loads(state.read_text()) if state.exists() else {}
    if str(row["ended"]) == prior.get("fim"):
        return
    run, tasks, parts = snapshot()
    if not run["ended"]:
        return
    previous = prior.get("mapa") if prior.get("id") == run["id"] - 1 else None
    report, mapping = audit(run, tasks, parts, previous)
    if previous is not None and prior.get("records"):
        baseline = prior["records"][-1]
        for metric in ("linhas", "bytes", "particoes"):
            if metric in baseline:
                report["delta_" + metric] = report[metric] - baseline[metric]
    with tx() as c:
        c.execute("SELECT id,ended FROM runs ORDER BY id DESC LIMIT 1")
        if c.fetchone() != row:
            return
    records = [r for r in prior.get("records", []) if r["ciclo"] != run["id"]][-3:] + [
        report
    ]
    save(OUT / f"ciclo-{run['id']}.json", report)
    summarize(records)
    save(
        state,
        {
            "id": run["id"],
            "fim": str(run["ended"]),
            "mapa": mapping,
            "records": records,
        },
    )
    print(report, flush=True)


if __name__ == "__main__":
    while True:
        observe()
        time.sleep(5)
