-- Apply after 0001_schema.sql. Only the trusted backend may call this function.
create or replace function public.update_report_status(
  p_complaint uuid, p_status public.complaint_status, p_actor uuid, p_note text default null
) returns text
language plpgsql security invoker set search_path = public, pg_temp as $$
declare
  existing public.complaints%rowtype;
begin
  if not exists (select 1 from public.profiles where id = p_actor and role = 'admin') then
    return 'forbidden';
  end if;
  select * into existing from public.complaints where id = p_complaint for update;
  if not found then return 'not_found'; end if;
  if existing.incident_id is not null then return 'linked_incident'; end if;
  if existing.status = p_status then return 'unchanged'; end if;
  update public.complaints set status = p_status where id = p_complaint;
  insert into public.status_history (complaint_id, old_status, new_status, actor_id, note)
    values (p_complaint, existing.status, p_status, p_actor, p_note);
  return 'updated';
end $$;
revoke all on function public.update_report_status(uuid, public.complaint_status, uuid, text) from public, anon, authenticated;
grant execute on function public.update_report_status(uuid, public.complaint_status, uuid, text) to service_role;
notify pgrst, 'reload schema';
