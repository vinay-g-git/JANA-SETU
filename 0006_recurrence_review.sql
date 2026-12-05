create or replace function public.review_recurrence_candidate(
 p_new uuid, p_prior uuid, p_evidence jsonb, p_review public.review_state, p_actor uuid
) returns jsonb language plpgsql security invoker set search_path=public,pg_temp as $$
declare link_id uuid;
begin
 if not exists(select 1 from public.profiles where id=p_actor and role='admin') then
   return jsonb_build_object('result','forbidden');
 end if;
 if p_new=p_prior or p_review not in ('confirmed','rejected')
    or not exists(select 1 from public.incidents where id=p_prior and status='resolved' and resolved_at is not null)
    or not exists(select 1 from public.incidents where id=p_new) then
   return jsonb_build_object('result','invalid');
 end if;
 insert into public.recurrence_links(new_incident_id,prior_incident_id,evidence,review_state)
 values(p_new,p_prior,p_evidence,p_review)
 on conflict(new_incident_id,prior_incident_id) do update
 set evidence=excluded.evidence,review_state=excluded.review_state
 returning id into link_id;
 return jsonb_build_object('result','saved','id',link_id);
end $$;
revoke all on function public.review_recurrence_candidate(uuid,uuid,jsonb,public.review_state,uuid) from public,anon,authenticated;
grant execute on function public.review_recurrence_candidate(uuid,uuid,jsonb,public.review_state,uuid) to service_role;
notify pgrst,'reload schema';
