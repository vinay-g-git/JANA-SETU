create or replace function public.review_dependency_candidate(
 p_incident_a uuid, p_incident_b uuid, p_rule_id text, p_distance double precision,
 p_hours double precision, p_report_ids uuid[], p_review public.review_state, p_actor uuid
) returns jsonb language plpgsql security invoker set search_path=public,pg_temp as $$
declare link_id uuid;
begin
 if not exists(select 1 from public.profiles where id=p_actor and role='admin') then
   return jsonb_build_object('result','forbidden');
 end if;
 if p_incident_a >= p_incident_b or p_review not in ('confirmed','rejected')
    or p_distance<0 or p_hours<0 or cardinality(p_report_ids)<>2 then
   return jsonb_build_object('result','invalid');
 end if;
 insert into public.dependency_links(incident_a,incident_b,rule_id,distance_m,time_delta_hours,evidence_report_ids,review_state)
 values(p_incident_a,p_incident_b,p_rule_id,p_distance,p_hours,p_report_ids,p_review)
 on conflict(incident_a,incident_b,rule_id) do update set
   distance_m=excluded.distance_m,time_delta_hours=excluded.time_delta_hours,
   evidence_report_ids=excluded.evidence_report_ids,review_state=excluded.review_state
 returning id into link_id;
 return jsonb_build_object('result','saved','id',link_id);
end $$;
revoke all on function public.review_dependency_candidate(uuid,uuid,text,double precision,double precision,uuid[],public.review_state,uuid) from public,anon,authenticated;
grant execute on function public.review_dependency_candidate(uuid,uuid,text,double precision,double precision,uuid[],public.review_state,uuid) to service_role;
notify pgrst,'reload schema';
