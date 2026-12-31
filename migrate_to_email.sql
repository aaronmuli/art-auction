-- Only if you ran the earlier schema.sql (with phone numbers). New projects just run schema.sql.
-- Existing bids keep their phone number in the renamed column.
begin;
alter table public.bids rename column phone to email;
drop function public.place_bid(bigint, text, text, bigint);
drop function public.auction_results();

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

revoke execute on function public.place_bid(bigint, text, text, bigint), public.auction_results() from public, anon, authenticated;
grant execute on function public.place_bid(bigint, text, text, bigint), public.auction_results() to service_role;
commit;
