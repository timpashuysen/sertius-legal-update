-- Sertius Legal Update: what the pipeline keeps between runs (PostgreSQL 15 or later).
--
-- Runs after db/schema.sql (db/load.py does both). Together with the tables there, these hold everything
-- the pipeline used to keep only in data/*.json, so that the files can be rebuilt from the database
-- (db/restore.py) and the database can be the record once it is hosted. Safe to run again.
--
-- Never touches the people tables of db/schema.sql (person, person_identity, auth_session, login_event,
-- admin_event, subscription ...): those hold real people once the database is hosted.

-- Which environment this database belongs to: dev, staging or production. Set on the first load from
-- SX_ENV; a later load with another SX_ENV is refused, so staging can never write into production.
create table if not exists db_environment (
  only_row    boolean primary key default true check (only_row),
  name        text not null check (name in ('dev','staging','production','ci')),
  set_at      timestamptz not null default now()
);

-- Everything the collector holds in its working list (data/inbox.json), in scope or not, exactly as
-- collected, with the stored official text. Publications in scope are also in `publication`.
create table if not exists collected_item (
  id          text primary key,
  position    int  not null,                    -- place in the collector's list
  record      jsonb not null,                   -- the collector's record, unchanged
  text        text,                             -- stored official text, for items not in `publication`
  sig         text not null,                    -- checksum of record and text, to skip unchanged items
  first_seen  timestamptz not null default now(),
  changed_at  timestamptz not null default now()
);

-- Fields of the original records that the columns do not reproduce exactly, so nothing is lost.
alter table assessment add column if not exists extra jsonb not null default '{}';
-- (not on `entry` itself: the view published_entry selects e.*, and a new column there would break it)
create table if not exists entry_file (
  entry_id    text primary key references entry(id) on delete cascade,
  position    int,                              -- place in data/digest.json; null: no longer listed
  extra       jsonb not null default '{}'
);

-- Collector bookmarks and small pipeline documents, one row per file: positions in each source,
-- step summaries, configuration of editorial sources. The large lists inside two of them are rows of
-- `court_index` below.
create table if not exists pipeline_state (
  name        text primary key,                 -- the file it mirrors: 'state.json', 'rvs-index.json' ...
  body        jsonb not null,
  updated_at  timestamptz not null default now()
);

-- Per ruling: what the Council of State (rvs) and the permit tribunal (rvvb) index already know.
create table if not exists court_index (
  court       text not null check (court in ('rvs','rvvb')),
  key         text not null,                    -- ruling number (rvs) or file name (rvvb)
  record      jsonb not null,
  sig         text not null,
  updated_at  timestamptz not null default now(),
  primary key (court, key)
);

-- One row per collection run: the status report as it was (data/status.json keeps only the last).
create table if not exists run_status (
  ran_at      timestamptz primary key,
  body        jsonb not null
);

-- Releases of the code, copied from ops/releases.json (written by the promote and rollback workflows).
create table if not exists release (
  id          text primary key,                 -- 'release-3'
  number      int,
  kind        text,                             -- promote, rollback
  stage       text,                             -- dev, staging, production; null on older records
  sha         text,
  at          timestamptz,
  by          text,
  note        text,
  record      jsonb not null
);

-- Backups and restore tests (db/backup.py). The manifest next to the dumps is the record; this copy is
-- for the operations page.
create table if not exists backup_run (
  id          bigint generated always as identity primary key,
  kind        text not null check (kind in ('backup','restore_test')),
  at          timestamptz not null default now(),
  ok          boolean not null,
  bytes       bigint,
  detail      jsonb not null default '{}'
);
create index if not exists backup_run_at_idx on backup_run (kind, at desc);

do $$
declare t text;
begin
  foreach t in array array['db_environment','collected_item','entry_file','pipeline_state','court_index','run_status','release','backup_run'] loop
    execute format('alter table %I enable row level security', t);
  end loop;
end $$;
