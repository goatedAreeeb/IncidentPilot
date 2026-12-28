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
