-- Each receipt belongs to one citizen and one actual status-change event.
create table public.notification_reads (
  user_id uuid not null references public.profiles(id) on delete cascade,
  status_history_id uuid not null references public.status_history(id) on delete cascade,
  read_at timestamptz not null default now(),
  primary key (user_id, status_history_id)
);
alter table public.notification_reads enable row level security;
revoke all on public.notification_reads from public, anon, authenticated;
grant select, insert on public.notification_reads to service_role;

create function public.mark_notification_read(p_user uuid, p_history uuid)
returns text language plpgsql security invoker set search_path = public, pg_temp as $$
begin
  if not exists (
    select 1 from public.status_history h join public.complaints c on c.id = h.complaint_id
    where h.id = p_history and h.old_status is not null and c.user_id = p_user
  ) then return 'not_found'; end if;
  insert into public.notification_reads(user_id, status_history_id) values (p_user, p_history)
    on conflict (user_id, status_history_id) do nothing;
  return 'read';
end $$;
revoke all on function public.mark_notification_read(uuid, uuid) from public, anon, authenticated;
grant execute on function public.mark_notification_read(uuid, uuid) to service_role;
notify pgrst, 'reload schema';
