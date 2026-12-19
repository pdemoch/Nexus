CREATE TABLE IF NOT EXISTS loads (
 source text NOT NULL, period text NOT NULL, rows_count int NOT NULL,
 loaded_at timestamptz DEFAULT now(), PRIMARY KEY(source,period)
);
CREATE TABLE IF NOT EXISTS products (sku text PRIMARY KEY, label text NOT NULL, segment text, category text);
CREATE TABLE IF NOT EXISTS sales (
 source text NOT NULL, period text NOT NULL, sku text NOT NULL, qty numeric NOT NULL CHECK(qty>=0),
 PRIMARY KEY(source,period,sku)
);
CREATE TABLE IF NOT EXISTS cycles (
 year int PRIMARY KEY, stage text NOT NULL CHECK(stage IN ('portfolio','forecast','budget','approved')),
 revision int NOT NULL DEFAULT 0, approved_at timestamptz
);
CREATE TABLE IF NOT EXISTS plans (
 year int REFERENCES cycles, sku text NOT NULL, label text NOT NULL, segment text, category text,
 history jsonb NOT NULL, site numeric NOT NULL, forecast jsonb, budget jsonb, PRIMARY KEY(year,sku)
);
CREATE TABLE IF NOT EXISTS events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, year int, action text NOT NULL, detail jsonb, created timestamptz DEFAULT now()
);
