create or replace function public.update_incident_status(
  p_incident uuid, p_status public.complaint_status, p_actor uuid, p_note text default null
) returns text language plpgsql security invoker set search_path = public, pg_temp as $$
declare old_incident public.incidents%rowtype;
begin
  if not exists(select 1 from public.profiles where id=p_actor and role='admin') then return 'forbidden'; end if;
  select * into old_incident from public.incidents where id=p_incident for update;
  if not found then return 'not_found'; end if;
  perform id from public.complaints where incident_id=p_incident order by id for update;
  insert into public.status_history(complaint_id,incident_id,old_status,new_status,actor_id,note)
    select id,p_incident,status,p_status,p_actor,p_note from public.complaints
    where incident_id=p_incident and status<>p_status;
  update public.complaints set status=p_status where incident_id=p_incident and status<>p_status;
  update public.incidents set status=p_status, resolved_at=case when p_status='resolved' then coalesce(resolved_at,now()) else null end where id=p_incident;
  return 'updated';
end $$;
revoke all on function public.update_incident_status(uuid,public.complaint_status,uuid,text) from public,anon,authenticated;
grant execute on function public.update_incident_status(uuid,public.complaint_status,uuid,text) to service_role;
notify pgrst,'reload schema';
