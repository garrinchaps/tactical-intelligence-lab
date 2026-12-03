-- PROPOSTA APENAS — NAO EXECUTADA.
-- Contexto: auditoria 2026-12-03 encontrou RLS desativado em public.matches,
-- public.events e public.tactical_diagnostics_log. Banco observado com 0 linhas.
-- Revisar antes de transformar em migration.
--
-- O conteúdo só poderá ser publicado se a licença/atribuição da fonte permitir.
-- Ingestão usa service_role SOMENTE no servidor. Nunca enviar essa chave ao browser.

begin;

alter table public.matches
  add column if not exists source_key text,
  add column if not exists source_url text,
  add column if not exists source_version text,
  add column if not exists source_license text,
  add column if not exists attribution_text text,
  add column if not exists content_sha256 text,
  add column if not exists is_public boolean not null default false;

alter table public.events
  add column if not exists source_key text,
  add column if not exists source_url text,
  add column if not exists source_version text,
  add column if not exists source_license text,
  add column if not exists attribution_text text,
  add column if not exists content_sha256 text,
  add column if not exists is_public boolean not null default false;

alter table public.matches enable row level security;
alter table public.events enable row level security;
alter table public.tactical_diagnostics_log enable row level security;

-- Leitura pública somente de linhas aprovadas e com licença que permita
-- redistribuição comercial. source_license usa identificadores padronizados.
create policy "public_read_only_licensed_matches"
on public.matches
for select
to anon, authenticated
using (
  is_public is true
  and source_license in ('CC0-1.0', 'CC-BY-4.0')
  and coalesce(attribution_text, '') <> ''
);

create policy "public_read_only_licensed_events"
on public.events
for select
to anon, authenticated
using (
  is_public is true
  and source_license in ('CC0-1.0', 'CC-BY-4.0')
  and coalesce(attribution_text, '') <> ''
  and exists (
    select 1
    from public.matches m
    where m.match_id = events.match_id
      and m.is_public is true
      and m.source_license in ('CC0-1.0', 'CC-BY-4.0')
      and coalesce(m.attribution_text, '') <> ''
  )
);

-- Não criar policies de escrita para anon/authenticated.
-- tactical_diagnostics_log fica sem policies públicas por design.

commit;
