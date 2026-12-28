-- Only the disposable Compose database loads this file.
\getenv reader CATALOG_PASSWORD
\getenv fixture FIXTURE_PASSWORD
\getenv worker PILOT_PASSWORD
CREATE USER catalog_reader PASSWORD :'reader';
CREATE USER lock_fixture PASSWORD :'fixture';
CREATE USER investigator PASSWORD :'worker';
CREATE TABLE public.inventory (sku integer PRIMARY KEY, available integer NOT NULL);
INSERT INTO public.inventory VALUES (1, 12);
GRANT SELECT ON public.inventory TO catalog_reader;
GRANT SELECT, UPDATE, DELETE ON public.inventory TO lock_fixture;
\i /opt/pilot/schema.sql

-- Only the disposable catalog writes samples. No raw SQL, backend IDs or target names.
CREATE TABLE pilot.wait_samples (
  trace uuid PRIMARY KEY,
  elapsed_ms integer NOT NULL CHECK (elapsed_ms BETWEEN 0 AND 60000),
  blocked smallint NOT NULL CHECK (blocked >= 0),
  sleeping smallint NOT NULL CHECK (sleeping >= 0),
  other smallint NOT NULL CHECK (other >= 0),
  CHECK (blocked + sleeping + other <= 12)
);
GRANT USAGE ON SCHEMA pilot TO catalog_reader;
GRANT INSERT ON pilot.wait_samples TO catalog_reader;

-- Expose one claimed trace at a time. The worker cannot list the table.
CREATE FUNCTION pilot.cancel_waits(request_id uuid, request_elapsed integer)
RETURNS TABLE(blocked smallint, sleeping smallint, other smallint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
  SELECT s.blocked, s.sleeping, s.other
  FROM pilot.wait_samples s JOIN pilot.claims c ON c.trace=s.trace
  WHERE s.trace=request_id AND s.elapsed_ms=request_elapsed
    AND NOT EXISTS (SELECT 1 FROM pilot.reports r WHERE r.trace=s.trace)
$$;
REVOKE ALL ON FUNCTION pilot.cancel_waits(uuid, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION pilot.cancel_waits(uuid, integer) TO investigator;
