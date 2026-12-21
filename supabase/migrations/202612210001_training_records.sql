-- 面试陪练官：用户训练记录表与仅本人可见的行级安全策略。
-- 在 Supabase SQL Editor 中整段执行一次。

create table if not exists public.training_records (
    session_id text primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    scene text not null default '',
    created_at timestamptz not null,
    updated_at timestamptz not null default now(),
    record jsonb not null,
    constraint training_records_record_object check (jsonb_typeof(record) = 'object'),
    constraint training_records_session_matches check (record->>'session_id' = session_id)
);

create index if not exists training_records_user_created_idx
    on public.training_records (user_id, created_at desc);

alter table public.training_records enable row level security;
alter table public.training_records force row level security;

revoke all on table public.training_records from anon;
revoke all on table public.training_records from public;
grant select, insert, update, delete on table public.training_records to authenticated;

drop policy if exists "training_records_select_own" on public.training_records;
create policy "training_records_select_own"
on public.training_records
for select
to authenticated
using ((select auth.uid()) = user_id);

drop policy if exists "training_records_insert_own" on public.training_records;
create policy "training_records_insert_own"
on public.training_records
for insert
to authenticated
with check ((select auth.uid()) = user_id);

drop policy if exists "training_records_update_own" on public.training_records;
create policy "training_records_update_own"
on public.training_records
for update
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "training_records_delete_own" on public.training_records;
create policy "training_records_delete_own"
on public.training_records
for delete
to authenticated
using ((select auth.uid()) = user_id);

comment on table public.training_records is
'面试陪练官训练记录。每条记录含完整 record JSON，RLS 仅允许本人读写。';
