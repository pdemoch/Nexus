CREATE TABLE IF NOT EXISTS control (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 enabled boolean DEFAULT false, next_run timestamptz, heartbeat timestamptz,
 slots int DEFAULT 27, cooldown timestamptz
);
INSERT INTO control(singleton) VALUES(true) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS runs (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 kind text NOT NULL, first_day date NOT NULL,last_day date NOT NULL,
 started timestamptz NOT NULL DEFAULT now(), ended timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS single_active ON runs((1)) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS tasks (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, run bigint REFERENCES runs,
 report int NOT NULL, period text NOT NULL, status text DEFAULT 'waiting',
 attempts int DEFAULT 0, worker int, started timestamptz, updated timestamptz DEFAULT now(),
 available timestamptz DEFAULT now(), rows_count bigint, bytes bigint, seconds real, error text,
 UNIQUE(run,report,period)
);
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS priority bigint;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS base_order bigint;
CREATE INDEX IF NOT EXISTS recent_done ON tasks(run,updated DESC) WHERE status='done';
CREATE INDEX IF NOT EXISTS priority_ready ON tasks(run,priority,id) WHERE status='waiting';
CREATE INDEX IF NOT EXISTS task_status ON tasks(run,status);
CREATE TABLE IF NOT EXISTS partitions (
 report int, period text, task bigint REFERENCES tasks, path text NOT NULL UNIQUE,
 rows_count bigint NOT NULL,bytes bigint NOT NULL, captured timestamptz NOT NULL,
 PRIMARY KEY(report,period)
);
ALTER TABLE partitions ADD COLUMN IF NOT EXISTS fields text[];
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS warning text;

CREATE TABLE IF NOT EXISTS attempts (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, task bigint REFERENCES tasks, report int,
 status text, seconds real, finished timestamptz DEFAULT now()
);

ALTER TABLE partitions ADD COLUMN IF NOT EXISTS sha256 text;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS reused boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS recent_attempts ON attempts(finished);
UPDATE tasks SET status='skipped' WHERE report=619 AND status IN ('done','waiting')
AND coalesce(rows_count,0)=0 AND CASE WHEN report=619 THEN extract(day from period::date+1)<>1 ELSE false END;
