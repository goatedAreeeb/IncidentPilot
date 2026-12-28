-- Install once as the database owner. The investigator has no DDL privileges.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS pilot;
CREATE TABLE IF NOT EXISTS pilot.guides (
  corpus text NOT NULL, encoder text NOT NULL, code varchar(5) NOT NULL,
  body text NOT NULL, embedding vector NOT NULL,
  PRIMARY KEY (corpus,encoder,code)
);
CREATE TABLE IF NOT EXISTS pilot.claims (
  trace uuid PRIMARY KEY, received_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS pilot.reports (
  trace uuid PRIMARY KEY REFERENCES pilot.claims(trace), created_at timestamptz NOT NULL DEFAULT now(),
  report jsonb NOT NULL
);
REVOKE ALL ON SCHEMA pilot FROM PUBLIC;
GRANT USAGE ON SCHEMA pilot TO investigator;
GRANT SELECT, INSERT ON pilot.guides TO investigator;
GRANT INSERT ON pilot.claims, pilot.reports TO investigator;
