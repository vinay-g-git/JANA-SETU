-- Internal prototype assignment only: this does not transmit reports externally.
alter table public.incidents add column department_code text;
alter table public.incidents add column department_routed_at timestamptz;
alter table public.incidents add constraint incidents_department_code_check
  check (department_code is null or department_code in ('municipal_drainage', 'municipal_roads', 'municipal_sanitation', 'water_services', 'street_lighting', 'municipal_review'));

create table public.department_route_history (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id),
  old_department text,
  new_department text not null,
  actor_id uuid not null references public.profiles(id),
  created_at timestamptz not null default now()
);
create index department_route_history_incident_idx on public.department_route_history (incident_id, created_at desc);
alter table public.department_route_history enable row level security;
revoke all on public.department_route_history from public, anon, authenticated;
grant select, insert on public.department_route_history to service_role;

create function public.assign_incident_department(p_incident uuid, p_department text, p_actor uuid)
returns text language plpgsql security invoker set search_path = public, pg_temp as $$
declare previous text;
begin
  if not exists(select 1 from public.profiles where id = p_actor and role = 'admin') then return 'forbidden'; end if;
  if p_department is null or p_department not in ('municipal_drainage', 'municipal_roads', 'municipal_sanitation', 'water_services', 'street_lighting', 'municipal_review') then return 'invalid'; end if;
  select department_code into previous from public.incidents where id = p_incident for update;
  if not found then return 'not_found'; end if;
  if previous is not distinct from p_department then return 'unchanged'; end if;
  update public.incidents set department_code = p_department, department_routed_at = now() where id = p_incident;
  insert into public.department_route_history(incident_id, old_department, new_department, actor_id)
    values(p_incident, previous, p_department, p_actor);
  return 'updated';
end $$;
revoke all on function public.assign_incident_department(uuid, text, uuid) from public, anon, authenticated;
grant execute on function public.assign_incident_department(uuid, text, uuid) to service_role;
notify pgrst, 'reload schema';
