-- Confirm selected same-category submitted reports as one incident.
create or replace function public.confirm_report_incident(p_complaints uuid[], p_actor uuid)
returns jsonb language plpgsql security invoker set search_path = public, pg_temp as $$
declare
  n integer; categories integer; first_category public.category;
  first_type public.issue_type; average_lat double precision; average_lng double precision;
  new_id uuid;
begin
  if not exists (select 1 from public.profiles where id=p_actor and role='admin') then
    return jsonb_build_object('result','forbidden');
  end if;
  if p_complaints is null or cardinality(p_complaints)=0 or cardinality(p_complaints)>50
     or cardinality(p_complaints) <> (select count(distinct x) from unnest(p_complaints) as x)
     or array_position(p_complaints, null) is not null then
    return jsonb_build_object('result','invalid_selection');
  end if;
  perform id from public.complaints where id=any(p_complaints) order by id for update;
  select count(*),count(distinct category),avg(lat),avg(lng)
    into n,categories,average_lat,average_lng from public.complaints where id=any(p_complaints);
  if n<>cardinality(p_complaints) then return jsonb_build_object('result','not_found'); end if;
  if exists (select 1 from public.complaints where id=any(p_complaints) and (incident_id is not null or status <> 'submitted' or category is null)) or categories<>1 then
    return jsonb_build_object('result','incompatible');
  end if;
  select category,coalesce(issue_type,'other'::public.issue_type) into first_category,first_type
    from public.complaints where id=any(p_complaints) order by created_at,id limit 1;
  insert into public.incidents(category,issue_type,centroid_lat,centroid_lng)
    values (first_category,first_type,average_lat,average_lng) returning id into new_id;
  update public.complaints set incident_id=new_id where id=any(p_complaints);
  return jsonb_build_object('result','created','incident_id',new_id);
end $$;
revoke all on function public.confirm_report_incident(uuid[], uuid) from public, anon, authenticated;
grant execute on function public.confirm_report_incident(uuid[], uuid) to service_role;
notify pgrst, 'reload schema';
