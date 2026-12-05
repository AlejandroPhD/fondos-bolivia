-- Diseño de etapa 1; este archivo no crea ni carga una base en esta entrega.
-- SQLite será la base maestra local; CSV y JSON se generan desde una transacción de lectura.
PRAGMA foreign_keys = ON;
CREATE TABLE funds (
  fund_id TEXT PRIMARY KEY,
  source_name TEXT NOT NULL,
  fund_type TEXT NOT NULL CHECK(fund_type IN ('open_end','closed_end')),
  history_status TEXT NOT NULL CHECK(history_status IN ('available','not_published_in_source_selector')),
  reporting_status TEXT NOT NULL,
  legal_status_verified INTEGER NOT NULL DEFAULT 0 CHECK(legal_status_verified IN (0,1))
);
CREATE TABLE fund_names (
  fund_id TEXT NOT NULL REFERENCES funds(fund_id), label TEXT NOT NULL,
  observed_on TEXT NOT NULL, source_reference TEXT NOT NULL,
  valid_from TEXT, valid_to TEXT,
  PRIMARY KEY(fund_id,label,observed_on,source_reference)
);
CREATE TABLE series (
  series_id TEXT PRIMARY KEY, fund_id TEXT NOT NULL REFERENCES funds(fund_id),
  source_label TEXT NOT NULL,
  UNIQUE(fund_id,source_label)
);
CREATE TABLE currency_segments (
  segment_id TEXT PRIMARY KEY, series_id TEXT NOT NULL REFERENCES series(series_id),
  currency TEXT NOT NULL CHECK(currency IN ('BOB','USD','UFV')),
  first_observation_date TEXT NOT NULL, last_observation_date TEXT NOT NULL,
  event_interpretation TEXT NOT NULL, retired INTEGER NOT NULL DEFAULT 0 CHECK(retired IN (0,1)),
  CHECK(first_observation_date <= last_observation_date), UNIQUE(series_id,segment_id)
);
CREATE TABLE raw_sources (
  source_file_id TEXT PRIMARY KEY CHECK(length(source_file_id)=64),
  fund_id TEXT NOT NULL REFERENCES funds(fund_id), original_filename TEXT NOT NULL,
  source_url TEXT NOT NULL, retrieved_on TEXT NOT NULL, retrieved_at TEXT,
  archive_reference TEXT, bytes INTEGER NOT NULL CHECK(bytes>0)
);
CREATE TABLE observations (
  series_id TEXT NOT NULL REFERENCES series(series_id), observation_date TEXT NOT NULL,
  currency TEXT NOT NULL CHECK(currency IN ('BOB','USD','UFV')), segment_id TEXT NOT NULL,
  quota_value REAL, units_outstanding REAL, participant_count INTEGER,
  reported_rate_1d_pct REAL, reported_rate_30d_pct REAL, reported_rate_90d_pct REAL,
  reported_rate_180d_pct REAL, reported_rate_360d_pct REAL,
  reported_effective_annual_rate_pct REAL,
  liquidity_total REAL, portfolio_net REAL, portfolio_gross REAL,
  source_file_id TEXT NOT NULL REFERENCES raw_sources(source_file_id),
  source_sheet TEXT NOT NULL, source_row INTEGER NOT NULL CHECK(source_row>=1),
  source_series_label TEXT NOT NULL, source_currency_code TEXT NOT NULL,
  PRIMARY KEY(series_id,observation_date),
  FOREIGN KEY(series_id,segment_id) REFERENCES currency_segments(series_id,segment_id)
);
CREATE INDEX idx_observations_date ON observations(observation_date,series_id);
CREATE INDEX idx_series_fund ON series(fund_id,series_id);
CREATE TABLE observation_quality (
  series_id TEXT NOT NULL, observation_date TEXT NOT NULL,
  field TEXT NOT NULL, flag TEXT NOT NULL, severity TEXT NOT NULL CHECK(severity='warning'),
  source_file_id TEXT NOT NULL REFERENCES raw_sources(source_file_id),
  PRIMARY KEY(series_id,observation_date,field,flag),
  FOREIGN KEY(series_id,observation_date) REFERENCES observations(series_id,observation_date)
);
CREATE TABLE ingestion_runs (
  run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
  actor TEXT NOT NULL, code_revision TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('running','succeeded','no_change','failed')),
  requested_from TEXT, requested_to TEXT, message TEXT
);
CREATE TABLE source_checks (
  run_id TEXT NOT NULL REFERENCES ingestion_runs(run_id),
  source_file_id TEXT NOT NULL REFERENCES raw_sources(source_file_id),
  rows_compared INTEGER NOT NULL CHECK(rows_compared>=0),
  new_rows INTEGER NOT NULL CHECK(new_rows>=0), revised_rows INTEGER NOT NULL CHECK(revised_rows>=0),
  disappeared_rows INTEGER NOT NULL CHECK(disappeared_rows>=0),
  PRIMARY KEY(run_id,source_file_id)
);
CREATE TABLE observation_revisions (
  revision_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES ingestion_runs(run_id),
  series_id TEXT NOT NULL, observation_date TEXT NOT NULL,
  old_values_json TEXT, new_values_json TEXT NOT NULL,
  old_source_file_id TEXT REFERENCES raw_sources(source_file_id),
  new_source_file_id TEXT NOT NULL REFERENCES raw_sources(source_file_id),
  reason TEXT NOT NULL CHECK(reason IN ('source_revision','parser_fix','metadata_fix')),
  detected_at TEXT NOT NULL
);
CREATE TABLE dataset_releases (
  dataset_version TEXT PRIMARY KEY, schema_version TEXT NOT NULL,
  published_at TEXT NOT NULL, manifest_sha256 TEXT NOT NULL,
  code_revision TEXT NOT NULL, archive_reference TEXT,
  observations_count INTEGER NOT NULL, checks_state TEXT NOT NULL
);
-- Regla de aplicación: al actualizar, observaciones, revisiones y alertas cambian dentro
-- de una transacción. Generación pública desde snapshot consistente de solo lectura.
-- quality_flags se serializa desde observation_quality; fund_id se une desde series.
-- Identidad, divisa/tramo, finitud y fechas reales se comprueban además en el validador.
