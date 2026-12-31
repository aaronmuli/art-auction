-- Run once in the Supabase SQL Editor.
create table public.artworks (
  id bigint generated always as identity primary key,
  title text not null, artist text not null, description text not null default '',
  image text not null, start_price bigint not null check (start_price > 0),
  increment bigint not null check (increment > 0), ends_at bigint not null
);
create table public.bids (
  id bigint generated always as identity primary key,
  artwork_id bigint not null references public.artworks(id) on delete cascade,
  name text not null, email text not null, amount bigint not null,
  created_at timestamptz not null default now()
);
create index on public.bids (artwork_id, amount desc);

-- No policies: the public keys can read nothing. Only the server (secret key) has access.
alter table public.artworks enable row level security;
alter table public.bids enable row level security;

create function public.list_artworks()
returns table (id bigint, title text, artist text, description text, image text,
  start_price bigint, increment bigint, ends_at bigint, top bigint, bid_count bigint, min_next bigint)
language sql stable set search_path = '' as $$
  select a.id, a.title, a.artist, a.description, a.image, a.start_price, a.increment, a.ends_at,
         max(b.amount), count(b.id), coalesce(max(b.amount) + a.increment, a.start_price)
  from public.artworks a left join public.bids b on b.artwork_id = a.id
  group by a.id order by a.ends_at
$$;

create function public.place_bid(p_artwork_id bigint, p_name text, p_email text, p_amount bigint)
returns void language plpgsql set search_path = '' as $$
declare
  art public.artworks;
  minimum bigint;
  moment bigint;
begin
  -- Lock the artwork so two bids on it are handled one after the other.
  select * into art from public.artworks where id = p_artwork_id for update;
  if not found then raise exception 'Artwork not found'; end if;
  moment := floor(extract(epoch from clock_timestamp()));
  if moment >= art.ends_at then raise exception 'Bidding has closed'; end if;
  select coalesce(max(amount) + art.increment, art.start_price) into minimum
    from public.bids where artwork_id = p_artwork_id;
  if p_amount < minimum then raise exception 'Your bid must be at least K%', minimum; end if;
  insert into public.bids (artwork_id, name, email, amount) values (p_artwork_id, p_name, p_email, p_amount);
  -- A bid in the last 2 minutes resets the clock to 2 minutes.
  update public.artworks set ends_at = greatest(ends_at, moment + 120) where id = p_artwork_id;
end $$;

create function public.auction_results()
returns table (title text, ends_at bigint, name text, email text, amount bigint)
language sql stable set search_path = '' as $$
  select a.title, a.ends_at, b.name, b.email, b.amount
  from public.artworks a
  left join lateral (select * from public.bids where artwork_id = a.id order by amount desc limit 1) b on true
  order by a.ends_at
$$;

revoke execute on function public.list_artworks(), public.auction_results(),
  public.place_bid(bigint, text, text, bigint) from public, anon, authenticated;
grant execute on function public.list_artworks(), public.auction_results(),
  public.place_bid(bigint, text, text, bigint) to service_role;
grant select, insert, update, delete on public.artworks, public.bids to service_role;

-- Public bucket: anyone can view images, only the server can upload.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('artworks', 'artworks', true, 4194304, array['image/jpeg','image/png','image/webp']);
