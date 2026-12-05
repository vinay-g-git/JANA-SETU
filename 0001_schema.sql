-- JANASETU 2.0 initial schema
create extension if not exists pgcrypto;

create type user_role as enum ('citizen','admin');
create type category as enum ('roads','sanitation','water','lighting','drainage_sewage','other');
create type issue_type as enum ('waterlogging','sewage_overflow','road_damage','water_leakage','garbage','blocked_drain','streetlight_outage','other');
create type complaint_status as enum ('submitted','under_review','in_progress','resolved','rejected');
create type review_state as enum ('pending','confirmed','rejected');
create type class_source as enum ('ai','fallback');

create table profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  role user_role not null default 'citizen',
  created_at timestamptz not null default now()
);

-- New Auth users receive citizen access automatically. Admin role changes are manual.
create function create_citizen_profile() returns trigger language plpgsql security definer set search_path = public, pg_temp as $$
begin
  insert into profiles (id, role) values (new.id, 'citizen') on conflict (id) do nothing;
  return new;
end $$;
revoke execute on function create_citizen_profile() from public, anon, authenticated;
create trigger on_auth_user_created after insert on auth.users
  for each row execute procedure create_citizen_profile();

create table incidents (
  id uuid primary key default gen_random_uuid(),
  category category not null,
  issue_type issue_type not null default 'other',
  centroid_lat double precision not null check (centroid_lat between -90 and 90),
  centroid_lng double precision not null check (centroid_lng between -180 and 180),
  status complaint_status not null default 'submitted',
  created_at timestamptz not null default now(),
  resolved_at timestamptz,
  check (status <> 'resolved' or resolved_at is not null)
);

create table complaints (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^JS-[A-Z0-9]{8}$'),
  user_id uuid not null references profiles(id),
  original_text text not null check (char_length(original_text) between 10 and 2000),
  language text not null check (language in ('en','kn','hi')),
  normalized_text text,
  category category,
  issue_type issue_type,
  severity smallint check (severity between 1 and 5),
  suggested_department text,
  classification_source class_source,
  lat double precision not null check (lat between -90 and 90),
  lng double precision not null check (lng between -180 and 180),
  image_path text,
  incident_id uuid references incidents(id),
  status complaint_status not null default 'submitted',
  created_at timestamptz not null default now()
);
create index on complaints (category, created_at);
create index on complaints (lat, lng);
create index on complaints (incident_id);
create index on complaints (user_id);

create table status_history (
  id uuid primary key default gen_random_uuid(),
  complaint_id uuid not null references complaints(id) on delete cascade,
  incident_id uuid references incidents(id),
  old_status complaint_status,
  new_status complaint_status not null,
  actor_id uuid references profiles(id),
  note text,
  created_at timestamptz not null default now()
);
create index on status_history (complaint_id, created_at);

create table dependency_links (
  id uuid primary key default gen_random_uuid(),
  incident_a uuid not null references incidents(id),
  incident_b uuid not null references incidents(id),
  rule_id text not null,
  distance_m double precision not null,
  time_delta_hours double precision not null,
  evidence_report_ids uuid[] not null,
  review_state review_state not null default 'pending',
  created_at timestamptz not null default now(),
  check (incident_a < incident_b),
  unique (incident_a, incident_b, rule_id)
);

create table hypotheses (
  id uuid primary key default gen_random_uuid(),
  dependency_link_ids uuid[] not null,
  possible_cause text not null,
  alternatives text[] not null default '{}',
  departments text[] not null default '{}',
  verification_required boolean not null default true check (verification_required),
  source class_source not null,
  review_state review_state not null default 'pending',
  created_at timestamptz not null default now()
);

create table recurrence_links (
  id uuid primary key default gen_random_uuid(),
  new_incident_id uuid not null references incidents(id),
  prior_incident_id uuid not null references incidents(id),
  evidence jsonb not null,
  review_state review_state not null default 'pending',
  created_at timestamptz not null default now(),
  unique (new_incident_id, prior_incident_id)
);

-- P1 (add later): confirmations(incident_id, user_id, primary key (incident_id, user_id))

create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated;

create function private.is_admin() returns boolean language sql stable security definer set search_path = public, pg_temp as $$
  select exists (select 1 from public.profiles where id = auth.uid() and role = 'admin');
$$;
revoke all on function private.is_admin() from public, anon;
grant execute on function private.is_admin() to authenticated;

alter table profiles enable row level security;
alter table complaints enable row level security;
alter table incidents enable row level security;
alter table status_history enable row level security;
alter table dependency_links enable row level security;
alter table hypotheses enable row level security;
alter table recurrence_links enable row level security;

create policy own_profile on profiles for select to authenticated using (id = auth.uid() or private.is_admin());
create policy own_complaints on complaints for select to authenticated using (user_id = auth.uid() or private.is_admin());
create policy admin_incidents on incidents for select to authenticated using (private.is_admin());
create policy own_history on status_history for select to authenticated using (
  private.is_admin() or exists (select 1 from complaints c where c.id = complaint_id and c.user_id = auth.uid()));
create policy admin_deps on dependency_links for select to authenticated using (private.is_admin());
create policy admin_hyp on hypotheses for select to authenticated using (private.is_admin());
create policy admin_rec on recurrence_links for select to authenticated using (private.is_admin());
-- Writes go through the backend (service role) only. Public tracking is served by the backend.

create function set_incident_status(p_incident uuid, p_status complaint_status, p_actor uuid, p_note text)
returns void language plpgsql security definer set search_path = public, pg_temp as $$
begin
  update incidents set status = p_status,
    resolved_at = case when p_status = 'resolved' then now() else null end
  where id = p_incident;

  insert into status_history (complaint_id, incident_id, old_status, new_status, actor_id, note)
  select id, p_incident, status, p_status, p_actor, p_note from complaints where incident_id = p_incident;

  update complaints set status = p_status where incident_id = p_incident;
end $$;
revoke execute on function set_incident_status from public, anon, authenticated;

-- Explicit grants for Data API access; RLS still governs authenticated reads.
grant select, insert, update, delete on public.profiles, public.incidents, public.complaints, public.status_history, public.dependency_links, public.hypotheses, public.recurrence_links to service_role;
grant select on public.profiles, public.incidents, public.complaints, public.status_history, public.dependency_links, public.hypotheses, public.recurrence_links to authenticated;
