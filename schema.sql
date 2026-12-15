-- Harbor & Pine destek botu: veritabanı şeması
-- Supabase > SQL Editor > New query içine yapıştırıp Run ile çalıştır.
-- Tablolarda RLS açık ve hiç politika yok: tarayıcıdan (anon/publishable anahtarla) kimse okuyamaz.
-- Sadece sunucudaki gizli anahtar (secret / service_role) erişebilir.

-- 1) Ürün kataloğu
create table if not exists public.products (
  sku            text primary key,
  name           text not null,
  category       text not null,
  price_usd      numeric(10,2) not null,
  material       text,
  colors         text[] not null default '{}',
  sizes          text[] not null default '{}',
  stock_by_size  jsonb not null default '{}'::jsonb,
  fit_notes      text,
  care           text,
  image_url      text,
  returnable     boolean not null default true,
  updated_at     timestamptz not null default now()
);
-- Mevcut veritabanına görsel sütunu eklemek için:
alter table public.products add column if not exists image_url text;

-- 2) Siparişler (sipariş takibi için; demo verisi hayalidir)
create table if not exists public.orders (
  order_number        text primary key,
  customer_email      text not null,
  order_date          date not null,
  status              text not null check (status in
                        ('processing','shipped','out_for_delivery','delivered',
                         'return_in_progress','refunded','cancelled')),
  shipping_method     text not null,
  carrier             text,
  tracking_number     text,
  estimated_delivery  date,
  items               jsonb not null,
  subtotal_usd        numeric(10,2) not null,
  shipping_usd        numeric(10,2) not null,
  total_usd           numeric(10,2) not null,
  note                text
);
create index if not exists orders_email_idx on public.orders (lower(customer_email));

-- 3) Bilgi tabanı parçaları (politikalar, beden rehberi, SSS)
create table if not exists public.kb_chunks (
  id        bigint generated always as identity primary key,
  source    text not null,               -- ör. policies.md
  heading   text not null,               -- bölüm başlığı
  content   text not null,
  fts       tsvector generated always as
              (to_tsvector('english', heading || ' ' || content)) stored
);
create index if not exists kb_chunks_fts_idx on public.kb_chunks using gin (fts);

-- 4) Sohbet kayıtları (botun cevaplarını sonra incelemek için)
create table if not exists public.chat_logs (
  id          bigint generated always as identity primary key,
  session_id  text not null,
  role        text not null check (role in ('user','assistant')),
  message     text not null,
  created_at  timestamptz not null default now()
);

-- Bilgi tabanında arama fonksiyonu (ücretsiz tam metin arama, ek servis gerekmez)
create or replace function public.search_kb(query text, match_count int default 5)
returns table (source text, heading text, content text, rank real)
language sql stable
set search_path = public
as $$
  select k.source, k.heading, k.content,
         ts_rank(k.fts, websearch_to_tsquery('english', query)) as rank
  from public.kb_chunks k
  where k.fts @@ websearch_to_tsquery('english', query)
  order by rank desc
  limit match_count;
$$;

-- Güvenlik: RLS her tabloda açık, politika yok
alter table public.products  enable row level security;
alter table public.orders    enable row level security;
alter table public.kb_chunks enable row level security;
alter table public.chat_logs enable row level security;

-- Arama fonksiyonunu tarayıcı rollerine kapat; sadece sunucu kullanabilsin
revoke execute on function public.search_kb(text, int) from public, anon, authenticated;
grant execute on function public.search_kb(text, int) to service_role;

-- Sunucu anahtarına tablo erişimi ver (Data API'de otomatik erişim kapalı olduğu için gerekli)
grant select, insert, update, delete on public.products, public.orders, public.kb_chunks, public.chat_logs to service_role;
grant usage, select on all sequences in schema public to service_role;
