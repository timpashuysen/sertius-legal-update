-- Sertius Legal Update: database schema (PostgreSQL 15 or later).
--
-- Three groups of tables:
--   1. what the pipeline produces: publications, the verdict on each one, entries, groups of rulings;
--   2. people: organisations, their profile, subscribers and staff, consent;
--   3. the editorial process: review of entries, editions, deliveries.
-- The file can be run again on an existing database: everything is "if not exists".

create extension if not exists citext;

-- ---------------------------------------------------------------- reference
create table if not exists topic (
  code        text primary key,
  name_en     text not null,
  name_nl     text not null,
  name_fr     text not null,
  position    int  not null default 0
);

create table if not exists source (
  code        text primary key,               -- eurlex, staatsblad, gwh, rvs, rvvb, cass, codex, wallex, council
  name        text not null,
  level       text,                           -- EU, BE, VL, BRU, WAL; null when the source spans levels
  url         text,
  official    boolean not null default true
);

-- ---------------------------------------------------------------- publications
-- One row per official publication collected, relevant or not.
create table if not exists publication (
  id            text primary key,             -- as in the pipeline: "eu:32026R2530", "rvs:265582", "sb:2026012345"
  source_code   text not null references source(code),
  level         text not null check (level in ('EU','BE','VL','BRU','WAL')),
  kind          text not null,                -- law, prop, case, guide
  published_on  date not null,
  title_nl      text,
  title_fr      text,
  title_en      text,
  url           text not null,
  reference     text,                         -- CELEX number, NUMAC, ruling number
  authority     text,
  official_text text,                         -- the stored text the verdict and the entry rest on
  collected_at  timestamptz not null default now(),
  extra         jsonb not null default '{}'
);
create index if not exists publication_date_idx   on publication (published_on desc);
create index if not exists publication_source_idx on publication (source_code, published_on desc);

-- ---------------------------------------------------------------- verdicts (the compliance log)
-- Append-only. A new test version adds a row and retires the previous one, so the log shows what
-- was decided, when, by which test and by what, also for publications found not relevant.
create table if not exists assessment (
  id              bigint generated always as identity primary key,
  publication_id  text not null references publication(id) on delete cascade,
  verdict         text not null check (verdict in ('relevant','not relevant','excluded')),
  decided_by      text not null,              -- 'rule', a model id, or 'person:<id>' for a manual decision
  basis           text not null default 'title' check (basis in ('title','full text','rule','manual')),
  test_version    int  not null,              -- version of the written test
  ruling_version  int,                        -- version of the stricter test for court rulings, when applied
  topics          text[] not null default '{}',
  reason          text not null default '',
  confidence      text check (confidence in ('high','medium','low')),
  ground          text,                       -- rulings: 'A' instrument of general application, 'B' point of law
  provision       text,                       -- rulings: the instrument annulled or the provision interpreted
  second_look     text,                       -- set when the writer, on the full text, found it not relevant after all
  assessed_on     date not null,
  is_current      boolean not null default true,
  recorded_at     timestamptz not null default now()
);
create unique index if not exists assessment_current_idx on assessment (publication_id) where is_current;
create index if not exists assessment_verdict_idx on assessment (verdict) where is_current;
create index if not exists assessment_topics_idx  on assessment using gin (topics);

-- ---------------------------------------------------------------- entries
create table if not exists person (
  id            bigint generated always as identity primary key,
  email         citext not null unique,
  first_name    text not null default '',
  last_name     text not null default '',
  role          text not null default 'customer' check (role in ('superuser','admin','sertius','customer','site')),  -- see server/roles.py
  organisation_id bigint,
  created_at    timestamptz not null default now()
);

create table if not exists entry (
  id              text primary key,           -- "d-eu-32026r2530"
  publication_id  text references publication(id) on delete set null,
  entry_date      date not null,
  levels          text[] not null,
  kind            text not null,
  status          text not null default '',   -- In force, Adopted, Proposal, Ruling ...
  topics          text[] not null default '{}',
  scope           text,
  adopted_on      date,
  published_on    date,
  in_force_on     date,
  written_by      text,                       -- model id, or 'person:<id>'
  written_on      date,
  -- review by the legal department
  review_status   text not null default 'pending'
                  check (review_status in ('pending','approved','edited','rejected')),
  reviewed_by     bigint references person(id),
  reviewed_at     timestamptz,
  editorial_note  text,                       -- clarification added by the legal department, shown with the entry
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create index if not exists entry_date_idx   on entry (entry_date desc);
create index if not exists entry_topics_idx on entry using gin (topics);
create index if not exists entry_review_idx on entry (review_status);

create table if not exists entry_text (
  entry_id   text not null references entry(id) on delete cascade,
  lang       text not null check (lang in ('en','nl','fr')),
  headline   text not null,
  summary    text not null,                   -- the short version
  body       text not null,                   -- the long version
  primary key (entry_id, lang)
);

create table if not exists entry_link (
  entry_id   text not null references entry(id) on delete cascade,
  position   int  not null,
  label      text not null,
  url        text not null,
  official   boolean not null default true,   -- false: editorial context (law firm, publisher)
  primary key (entry_id, position)
);

-- every change to an entry by a person, for the audit trail
create table if not exists review_event (
  id         bigint generated always as identity primary key,
  entry_id   text not null references entry(id) on delete cascade,
  person_id  bigint references person(id),
  action     text not null check (action in ('approve','edit','reject','note','reopen')),
  note       text,
  at         timestamptz not null default now()
);

-- rulings that decide the same point of law: shown once, under the lead
create table if not exists ruling_group (
  id      bigint generated always as identity primary key,
  point   text not null
);
create table if not exists ruling_group_member (
  group_id        bigint not null references ruling_group(id) on delete cascade,
  publication_id  text   not null references publication(id) on delete cascade,
  is_lead         boolean not null default false,
  primary key (group_id, publication_id)
);
create unique index if not exists ruling_group_one_per_publication on ruling_group_member (publication_id);

-- ---------------------------------------------------------------- editorial context
create table if not exists editorial_source (
  url         text primary key,
  name        text not null,
  added_by    text,
  added_on    date,
  last_checked date,
  reachable   boolean
);
create table if not exists editorial_article (
  url         text primary key,
  source_url  text not null references editorial_source(url) on delete cascade,
  title       text not null,
  published_on date,
  topics      text[] not null default '{}'
);

-- ---------------------------------------------------------------- organisations and subscribers
create table if not exists organisation (
  id          bigint generated always as identity primary key,
  name        text not null unique,
  kind        text not null default 'client' check (kind in ('client','prospect','sertius')),
  -- what applies to this organisation: the basis of its own compliance log and edition
  topics      text[] not null default '{}',   -- empty: all topics
  levels      text[] not null default '{}',   -- empty: all levels
  created_at  timestamptz not null default now()
);
do $$ begin
  alter table person add constraint person_organisation_fk foreign key (organisation_id) references organisation(id) on delete set null;
exception when duplicate_object then null; end $$;

create table if not exists subscription (
  person_id     bigint primary key references person(id) on delete cascade,
  language      text not null default 'nl' check (language in ('en','nl','fr')),
  frequency     text not null default 'weekly' check (frequency in ('daily','weekly','monthly')),
  length        text not null default 'short' check (length in ('micro','short','long')),
  topics        text[] not null default '{}', -- empty: all
  levels        text[] not null default '{}', -- empty: all
  consent_contact boolean not null default false,  -- may Sertius contact this person about its services
  consent_text  text,                         -- the wording agreed to, as shown at sign-up
  requested_at  timestamptz not null default now(),
  confirmed_at  timestamptz,                  -- double opt-in: null until the link in the confirmation mail is used
  unsubscribed_at timestamptz,
  token         uuid not null default gen_random_uuid()  -- in confirmation and unsubscribe links
);
create unique index if not exists subscription_token_idx on subscription (token);

-- ---------------------------------------------------------------- editions and deliveries
create table if not exists edition (
  id            bigint generated always as identity primary key,
  frequency     text not null check (frequency in ('daily','weekly','monthly')),
  period_start  date not null,
  period_end    date not null,
  review_deadline timestamptz,                -- after this moment unreviewed entries go out, marked as such
  status        text not null default 'open' check (status in ('open','sending','sent')),
  sent_at       timestamptz,
  unique (frequency, period_start)
);
create table if not exists edition_entry (
  edition_id  bigint not null references edition(id) on delete cascade,
  entry_id    text   not null references entry(id) on delete cascade,
  reviewed    boolean not null,               -- state at the moment of sending
  primary key (edition_id, entry_id)
);
create table if not exists delivery (
  id            bigint generated always as identity primary key,
  edition_id    bigint not null references edition(id) on delete cascade,
  person_id     bigint not null references person(id) on delete cascade,
  entries       int not null,
  provider_id   text,                         -- message id of the mailing engine
  status        text not null default 'queued' check (status in ('queued','sent','bounced','failed')),
  sent_at       timestamptz,
  unique (edition_id, person_id)
);

-- ---------------------------------------------------------------- pipeline runs and cost
create table if not exists pipeline_run (
  id          bigint generated always as identity primary key,
  ran_at      timestamptz not null,
  step        text not null,                  -- collect, assess, write, group
  items       int,
  api_calls   int,
  input_tokens  bigint,
  output_tokens bigint,
  usd         numeric(10,4),
  details     jsonb not null default '{}',
  unique (ran_at, step)
);

-- ---------------------------------------------------------------- customers, sites, activities
-- customer (organisation) > site > activity, each with a free-text description. The descriptions are
-- what the selection per site rests on: every relevant entry is assessed once against them.
alter table organisation add column if not exists description text;          -- who the customer is: ownership, sector, what it makes
alter table organisation add column if not exists sector text;
alter table organisation add column if not exists described_at timestamptz;

create table if not exists site (
  id              bigint generated always as identity primary key,
  organisation_id bigint not null references organisation(id) on delete cascade,
  name            text not null,
  address         text,
  municipality    text,
  level           text check (level in ('VL','BRU','WAL')),        -- the region whose rules apply to the site
  description     text,                                             -- what happens on the site, permits, particular situations
  status          text not null default 'active' check (status in ('active','closing','closed')),
  described_at    timestamptz not null default now(),               -- last change of the description
  created_at      timestamptz not null default now(),
  unique (organisation_id, name)
);

create table if not exists activity (
  id          bigint generated always as identity primary key,
  site_id     bigint not null references site(id) on delete cascade,
  name        text not null,
  kind        text not null default 'activity'
              check (kind in ('production','project','remediation','monitoring','laboratory','storage','office','activity')),
  status      text not null default 'running'
              check (status in ('planned','in preparation','running','phasing out','ended')),
  description text,
  starts_on   date,
  ends_on     date,
  position    int not null default 0,
  unique (site_id, name)
);

-- users are linked to a site (and through it to the customer)
alter table person add column if not exists site_id bigint references site(id) on delete set null;

-- Does an entry apply to a site? Append-only, like the verdict log: a changed description or a person's
-- correction adds a row and retires the earlier one. This is the site's own compliance log.
create table if not exists site_applicability (
  id            bigint generated always as identity primary key,
  site_id       bigint not null references site(id) on delete cascade,
  entry_id      text   not null references entry(id) on delete cascade,
  applies       boolean not null,
  activity_ids  bigint[] not null default '{}',     -- the activities it bears on, when it applies
  reason        text not null default '',
  confidence    text check (confidence in ('high','medium','low')),
  decided_by    text not null,                      -- a model id, or 'person:<id>' for a correction
  described_at  timestamptz,                        -- the site description the decision was based on
  assessed_on   date not null default current_date,
  is_current    boolean not null default true,
  recorded_at   timestamptz not null default now()
);
create unique index if not exists site_applicability_current_idx on site_applicability (site_id, entry_id) where is_current;

-- ---------------------------------------------------------------- editions: scope, review, editorial piece
alter table edition add column if not exists organisation_id bigint references organisation(id) on delete cascade;  -- null: the general edition
alter table edition add column if not exists site_id bigint references site(id) on delete cascade;
alter table edition add column if not exists review_status text not null default 'none'
  check (review_status in ('none','in review','approved'));          -- 'none': goes out without legal review
alter table edition add column if not exists reviewed_by bigint references person(id);
alter table edition add column if not exists reviewed_at timestamptz;
alter table edition drop constraint if exists edition_frequency_period_start_key;
create unique index if not exists edition_scope_idx on edition (frequency, period_start, coalesce(organisation_id, 0), coalesce(site_id, 0));

-- the editorial piece of an edition, per language
create table if not exists edition_text (
  edition_id  bigint not null references edition(id) on delete cascade,
  lang        text not null check (lang in ('en','nl','fr')),
  title       text not null,
  body        text not null,
  written_by  bigint references person(id),
  primary key (edition_id, lang)
);

-- handpicked items: added or removed by the legal department, with an optional note and a fixed place
alter table edition_entry add column if not exists handpicked boolean not null default false;
alter table edition_entry add column if not exists excluded   boolean not null default false;   -- taken out by hand
alter table edition_entry add column if not exists position   int;
alter table edition_entry add column if not exists note       text;
alter table edition_entry alter column reviewed set default false;

-- ================================================================ views
-- The compliance log: every publication with the verdict in force.
create or replace view compliance_log with (security_invoker = true) as
select p.id as publication_id, p.published_on, p.level, s.name as source, p.kind,
       coalesce(p.title_nl, p.title_fr, p.title_en) as title, p.url,
       a.verdict, a.topics, a.reason, a.confidence, a.decided_by, a.basis,
       a.test_version, a.ruling_version, a.provision, a.second_look, a.assessed_on,
       e.id as entry_id, e.review_status
from publication p
join source s on s.code = p.source_code
left join assessment a on a.publication_id = p.id and a.is_current
left join entry e on e.publication_id = p.id;

-- What the site and the newsletter may show: relevant, written, not rejected, not a later member of a group.
create or replace view published_entry with (security_invoker = true) as
select e.*, (e.review_status in ('approved','edited')) as reviewed
from entry e
join assessment a on a.publication_id = e.publication_id and a.is_current and a.verdict = 'relevant'
where e.review_status <> 'rejected'
  and not exists (select 1 from ruling_group_member m
                  where m.publication_id = e.publication_id and not m.is_lead
                    and exists (select 1 from ruling_group_member l join entry le on le.publication_id = l.publication_id
                                where l.group_id = m.group_id and l.is_lead));

-- Totals per month and topic, for a compliance statement by topic.
create or replace view compliance_summary with (security_invoker = true) as
select date_trunc('month', p.published_on)::date as month, t.code as topic,
       count(*) filter (where a.verdict = 'relevant')     as relevant,
       count(*) filter (where a.verdict = 'not relevant') as not_relevant,
       count(*) filter (where a.verdict = 'excluded')     as excluded
from publication p
join assessment a on a.publication_id = p.id and a.is_current
left join lateral unnest(case when cardinality(a.topics) = 0 then array[null::text] else a.topics end) as t(code) on true
group by 1, 2;

-- ================================================================ functions
-- The compliance log of one organisation over a period: every publication evaluated, the verdict,
-- and whether it applies to that organisation given its topics and levels.
create or replace function client_compliance_log(org bigint, date_from date, date_to date)
returns table (published_on date, level text, source text, title text, url text, verdict text,
               topics text[], reason text, applies boolean, assessed_on date, entry_id text)
language sql stable as $$
  select c.published_on, c.level, c.source, c.title, c.url, c.verdict, c.topics, c.reason,
         c.verdict = 'relevant'
           and (cardinality(o.topics) = 0 or c.topics && o.topics)
           and (cardinality(o.levels) = 0 or c.level = any (o.levels)) as applies,
         c.assessed_on, c.entry_id
  from compliance_log c, organisation o
  where o.id = org and c.published_on between date_from and date_to
  order by c.published_on desc, c.publication_id
$$;

-- The entries for one subscriber's edition: period, topics, levels; unreviewed entries only after the deadline.
create or replace function edition_for(person bigint, date_from date, date_to date, after_deadline boolean default false)
returns table (entry_id text, entry_date date, levels text[], kind text, topics text[], reviewed boolean,
               headline text, summary text, body text, editorial_note text)
language sql stable as $$
  select e.id, e.entry_date, e.levels, e.kind, e.topics, e.reviewed,
         coalesce(t.headline, en.headline), coalesce(t.summary, en.summary), coalesce(t.body, en.body), e.editorial_note
  from subscription s
  join published_entry e on e.entry_date between date_from and date_to
  left join entry_text t  on t.entry_id = e.id and t.lang = s.language
  left join entry_text en on en.entry_id = e.id and en.lang = 'en'
  where s.person_id = person and s.confirmed_at is not null and s.unsubscribed_at is null
    and (e.reviewed or after_deadline)
    and (cardinality(s.topics) = 0 or e.topics && s.topics)
    and (cardinality(s.levels) = 0 or e.levels && s.levels)
  order by e.entry_date desc, e.id
$$;

-- The compliance log of one site: every published entry of the period, whether it applies to the site,
-- to which activities, and why. Entries not yet assessed for the site show as null.
create or replace function site_compliance_log(the_site bigint, date_from date, date_to date)
returns table (entry_date date, entry_id text, headline text, levels text[], topics text[], applies boolean,
               activities text[], reason text, confidence text, decided_by text, assessed_on date)
language sql stable as $$
  select e.entry_date, e.id, t.headline, e.levels, e.topics, a.applies,
         (select array_agg(x.name order by x.position) from activity x where x.id = any (a.activity_ids)),
         a.reason, a.confidence, a.decided_by, a.assessed_on
  from published_entry e
  left join entry_text t on t.entry_id = e.id and t.lang = 'en'
  left join site_applicability a on a.entry_id = e.id and a.site_id = the_site and a.is_current
  where e.entry_date between date_from and date_to
  order by e.entry_date desc, e.id
$$;

-- The entries for a subscriber who is linked to a site: what applies to the site (within the person's own
-- topic and level filters), plus what the legal department handpicked for the edition, minus what it took out.
create or replace function site_edition_for(the_person bigint, date_from date, date_to date, the_edition bigint default null,
                                            after_deadline boolean default false)
returns table (entry_id text, entry_date date, headline text, summary text, why text, handpicked boolean, note text, reviewed boolean)
language sql stable as $$
  select e.id, e.entry_date, coalesce(t.headline, en.headline), coalesce(t.summary, en.summary),
         a.reason, coalesce(ee.handpicked, false), ee.note, e.reviewed
  from person p
  join subscription s on s.person_id = p.id and s.confirmed_at is not null and s.unsubscribed_at is null
  join published_entry e on e.entry_date between date_from and date_to
  left join site_applicability a on a.entry_id = e.id and a.site_id = p.site_id and a.is_current
  left join edition_entry ee on ee.edition_id = the_edition and ee.entry_id = e.id
  left join entry_text t  on t.entry_id = e.id and t.lang = s.language
  left join entry_text en on en.entry_id = e.id and en.lang = 'en'
  where p.id = the_person
    and not coalesce(ee.excluded, false)
    and (e.reviewed or after_deadline or coalesce(ee.handpicked, false))
    and (coalesce(ee.handpicked, false)
         or (coalesce(a.applies, false)
             and (cardinality(s.topics) = 0 or e.topics && s.topics)
             and (cardinality(s.levels) = 0 or e.levels && s.levels)))
  order by coalesce(ee.position, 1000), e.entry_date desc, e.id
$$;

-- ---------------------------------------------------------------- roles (server/roles.py)
-- superuser: deploys, manages admins. admin: users and customers. sertius: reads everything, edits
-- customer content. customer: the whole organisation. site: one site of it. The three Sertius roles
-- only count when signed in from Sertius' own Microsoft tenant.
alter table person add column if not exists legal_reviewer boolean not null default false;  -- may approve entries and editions
do $$ begin
  -- earlier databases had role external / internal / legal
  if exists (select 1 from pg_constraint where conrelid = 'person'::regclass and conname = 'person_role_check'
             and pg_get_constraintdef(oid) like '%external%') then
    alter table person drop constraint person_role_check;
    update person set legal_reviewer = true where role = 'legal';
    update person set role = case when role in ('internal','legal') then 'sertius'
                                  when site_id is not null then 'site' else 'customer' end;
    alter table person alter column role set default 'customer';
    alter table person add constraint person_role_check check (role in ('superuser','admin','sertius','customer','site'));
  end if;
end $$;
do $$ begin
  alter table person add constraint person_site_role check (role <> 'site' or site_id is not null);
exception when duplicate_object then null; end $$;

-- a site user belongs to the site's organisation, always
create or replace function person_site_organisation() returns trigger language plpgsql as $f$
begin
  if new.site_id is not null then
    new.organisation_id := (select organisation_id from site where id = new.site_id);
  end if;
  return new;
end $f$;
drop trigger if exists person_site_organisation on person;
create trigger person_site_organisation before insert or update of site_id, organisation_id on person
  for each row execute function person_site_organisation();
update person p set organisation_id = s.organisation_id from site s
  where s.id = p.site_id and p.organisation_id is distinct from s.organisation_id;

-- profiles: what the customer and each site are, for personalisation. Some customers only read the
-- general edition: personalised = false.
alter table organisation add column if not exists personalised boolean not null default true;
alter table organisation add column if not exists profile jsonb not null default '{}';
alter table site add column if not exists profile jsonb not null default '{}';

-- ---------------------------------------------------------------- sign-in (server/)
-- A person is recognised by the provider's own id (Microsoft: tenant id + object id), not by e-mail.
-- Withdrawing access: set person.sign_in_revoked_at; every open session stops at the next request.
alter table person add column if not exists sign_in_revoked_at timestamptz;

create table if not exists person_identity (
  provider      text not null check (provider in ('microsoft','google','apple')),
  subject       text not null,                    -- the provider's stable id; Microsoft: '<tid>:<oid>'
  person_id     bigint not null references person(id) on delete cascade,
  email_at_link citext,                           -- the verified address that linked it, for the record
  tenant_id     text,                             -- Microsoft only
  linked_at     timestamptz not null default now(),
  last_used_at  timestamptz,
  primary key (provider, subject)
);
create index if not exists person_identity_person_idx on person_identity (person_id);

create table if not exists auth_session (
  token_hash    bytea primary key,                -- sha-256 of the cookie; the token itself is never stored
  person_id     bigint not null references person(id) on delete cascade,
  provider      text not null,
  staff         boolean not null default false,   -- signed in from Sertius' own Microsoft tenant
  created_at    timestamptz not null default now(),
  expires_at    timestamptz not null,
  last_seen_at  timestamptz,
  ended_at      timestamptz,
  user_agent    text
);
create index if not exists auth_session_person_idx on auth_session (person_id) where ended_at is null;

-- every sign-in attempt, successful or not. Holds e-mail and IP addresses: keep a year, then delete.
create table if not exists login_event (
  id         bigint generated always as identity primary key,
  at         timestamptz not null default now(),
  provider   text not null,
  outcome    text not null,                       -- ok, not_invited, unverified, revoked, cancelled, expired, failed
  person_id  bigint references person(id) on delete set null,
  email      citext,
  detail     text,
  ip         inet
);
create index if not exists login_event_at_idx on login_event (at desc);

-- who changed which access, customer or site, and how (server/admin.py)
create table if not exists admin_event (
  id         bigint generated always as identity primary key,
  at         timestamptz not null default now(),
  person_id  bigint references person(id) on delete set null,
  action     text not null,                       -- person.create, person.update, organisation.update, ...
  target     text not null,                       -- 'person:12', 'site:3'
  detail     jsonb not null default '{}'
);
create index if not exists admin_event_at_idx on admin_event (at desc);

-- one-time emergency sign-in links, made on the host with `python -m server.emergency` (server/EMERGENCY.md)
create table if not exists emergency_link (
  token_hash  bytea primary key,
  person_id   bigint not null references person(id) on delete cascade,
  created_at  timestamptz not null default now(),
  expires_at  timestamptz not null,
  used_at     timestamptz,
  reason      text not null
);

-- Retention (server/privacy.py runs this daily): sign-in records a year, ended sessions and emergency
-- links 90 days. admin_event is kept: it is the record of who was given which access.
create or replace function privacy_cleanup() returns jsonb language plpgsql as $f$
declare a int; b int; c int;
begin
  delete from login_event where at < now() - interval '12 months';
  get diagnostics a = row_count;
  delete from auth_session where coalesce(ended_at, expires_at) < now() - interval '90 days';
  get diagnostics b = row_count;
  delete from emergency_link where expires_at < now() - interval '90 days';
  get diagnostics c = row_count;
  return jsonb_build_object('login_event', a, 'auth_session', b, 'emergency_link', c, 'at', now());
end $f$;

-- ================================================================ access
-- Nothing in this database is public. On a hosted service that puts an API in front of the database
-- (Supabase does), row level security without any policy closes every table to the public keys; the
-- pipeline and the review screen connect with the service key or as the owner, which is not affected.
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' and tablename in
    ('topic','source','publication','assessment','person','entry','entry_text','entry_link','review_event','ruling_group',
     'ruling_group_member','editorial_source','editorial_article','organisation','subscription','edition','edition_entry',
     'delivery','pipeline_run','site','activity','site_applicability','edition_text',
     'person_identity','auth_session','login_event','admin_event','emergency_link')
  loop
    execute format('alter table %I enable row level security', t);
  end loop;
end $$;
