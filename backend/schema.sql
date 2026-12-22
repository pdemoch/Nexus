CREATE TABLE IF NOT EXISTS control (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 enabled boolean DEFAULT false, next_run timestamptz, heartbeat timestamptz,
 slots int DEFAULT 27, cooldown timestamptz
);
ALTER TABLE control ADD COLUMN IF NOT EXISTS scheduled boolean NOT NULL DEFAULT true;
-- No scheduled deadline while disabled, including when the initial run finishes.
CREATE OR REPLACE FUNCTION clear_disabled_deadline() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT NEW.scheduled THEN NEW.next_run := NULL; END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER disabled_deadline
BEFORE INSERT OR UPDATE OF next_run, scheduled ON control
FOR EACH ROW EXECUTE FUNCTION clear_disabled_deadline();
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

CREATE TABLE IF NOT EXISTS source_catalog (
 id int PRIMARY KEY, name text NOT NULL, provider text NOT NULL,
 strategy text NOT NULL, first_day date NOT NULL, builtin boolean NOT NULL DEFAULT false,
 created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS source_links (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_id int REFERENCES source_catalog, target_id int REFERENCES source_catalog,
 source_keys text[] NOT NULL, target_keys text[] NOT NULL,
 matched bigint NOT NULL, total bigint NOT NULL, repeated bigint NOT NULL,
 checked timestamptz DEFAULT now(), UNIQUE(source_id,target_id,source_keys,target_keys)
);
