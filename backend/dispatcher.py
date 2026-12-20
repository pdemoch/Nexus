"""Rank ready tasks without interrupting downloads or holding HTTP credentials."""

import time
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date
from math import sqrt
from statistics import median

from db import init, tx
from psycopg2.extras import execute_values


def group(report, period):
    if report == 619:
        d = date.fromisoformat(period)
        if d.day == monthrange(d.year, d.month)[1]:
            return "closing"
    return report


def rank(ready, active, samples, limit):
    """First serve unrepresented reports, then balance by observed duration."""
    counts = Counter(active)
    weights = {
        k: min(3, max(1, sqrt(median(samples.get(k) or [5]) / 5))) for k in ready
    }
    result = []
    while ready and len(result) < limit:

        def score(k):
            cost = counts[k] / weights[k]
            if k == "closing" and counts[k]:
                # Closings consumed about 21% of worker time in the first full load.
                target = max(1, min(6, round(limit * 6 / 27)))
                cost = 100 + cost if counts[k] >= target else counts[k] / 100
            if k == 630 and counts[k] >= 2:
                cost += 100
            return cost, ready[k][0][0]

        key = min(ready, key=score)
        result.append(ready[key].pop(0)[1])
        counts[key] += 1
        if not ready[key]:
            del ready[key]
    return result


def rebalance(c):
    c.execute("""SELECT id,slots FROM runs CROSS JOIN control WHERE ended IS NULL
        AND enabled AND (cooldown IS NULL OR cooldown<=now())""")
    run = c.fetchone()
    if not run:
        return False
    rid = run["id"]
    c.execute(
        """SELECT report,period FROM tasks WHERE run=%s AND status='running'""", (rid,)
    )
    active = [group(**r) for r in c]

    c.execute(
        """SELECT report,period,seconds FROM tasks WHERE run=%s AND status='done'
                 ORDER BY updated DESC LIMIT 600""",
        (rid,),
    )
    samples = defaultdict(list)
    for row in c:
        k = group(row["report"], row["period"])
        if len(samples[k]) < 30:
            samples[k].append(row["seconds"])
    c.execute(
        """WITH candidates AS (
           SELECT id,report,period,priority,coalesce(base_order,priority,id) seq,
           row_number() over (partition by report,
             CASE WHEN report=619 THEN extract(day from period::date + 1)=1 ELSE false END
             order by coalesce(base_order,priority,id),id) pos
           FROM tasks WHERE run=%s AND status='waiting' AND available<=now()
        )
        SELECT id,report,period,priority,seq FROM candidates
        WHERE pos<=%s OR priority<0 ORDER BY seq,id""",
        (rid, run["slots"]),
    )
    ready = defaultdict(list)
    old = {}
    for row in c:
        k = group(row["report"], row["period"])
        if len(ready[k]) < run["slots"]:
            ready[k].append((row["seq"], row["id"]))
        if row["priority"] is not None and row["priority"] < 0:
            old[row["id"]] = row["priority"]
    order = rank(ready, active, samples, run["slots"])
    new = {task: i - 1000 for i, task in enumerate(order)}
    changes = [
        (i, new.get(i))
        for i in sorted(old.keys() | new.keys())
        if old.get(i) != new.get(i)
    ]
    if changes:
        execute_values(
            c,
            """UPDATE tasks t SET base_order=coalesce(t.base_order,t.priority,t.id),
            priority=coalesce(v.pos::bigint,t.base_order,t.id)
            FROM (VALUES %s) v(id,pos) WHERE t.id=v.id AND t.status='waiting'""",
            changes,
        )
    return True


if __name__ == "__main__":
    init()
    while True:
        with tx() as cursor:
            busy = rebalance(cursor)
        time.sleep(0.75 if busy else 3)
