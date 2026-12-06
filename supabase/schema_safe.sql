-- SAFE VERSION: does NOT touch your existing `products` table at all.
-- It only creates 3 brand-new tables + 1 function. Nothing is altered or deleted.
-- Run this in Supabase -> SQL Editor.

create table if not exists circ_wallets (
  user_id text primary key,
  balance integer not null default 0
);

create table if not exists circ_pickups (
  id uuid primary key default gen_random_uuid(),
  tracking_id text unique,
  user_id text, pickup_date text, slot text, name text, phone text, address text,
  item text, category text, status text default 'scheduled',
  created_at timestamptz default now()
);

create table if not exists circ_certificates (
  cert_no text primary key,
  user_id text,
  payload jsonb,
  created_at timestamptz default now()
);

create or replace function circ_credit_tokens(p_user text, p_amount int) returns int
language plpgsql as $$
declare new_balance int;
begin
  insert into circ_wallets(user_id, balance) values (p_user, p_amount)
  on conflict (user_id) do update set balance = circ_wallets.balance + p_amount
  returning balance into new_balance;
  return new_balance;
end $$;

-- New tables are locked from the public key; only the backend (service key) can use them.
alter table circ_wallets enable row level security;
alter table circ_pickups enable row level security;
alter table circ_certificates enable row level security;
