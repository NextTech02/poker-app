-- ============================================================================
-- Telão: animação do NOME do torneio (título do cabeçalho)
-- ============================================================================
-- POR QUE: cliente pediu "um detalhe" no nome dos eventos nas telas. O
-- diretor escolhe, dia a dia, como os outros ajustes do telão:
--
--   broadcast_title_animation  'none'  sem animação (padrão: nada muda nas
--                                      telas de quem já usa)
--                              'shine' um brilho percorre as letras
--                              'wave'  as letras sobem em onda
--                              'glow'  o nome inteiro pulsa com um halo
--
-- Só na resposta/update do backend, nunca na criação do dia.
-- ADITIVA e IDEMPOTENTE: coluna com default constante (sem reescrever a
-- tabela). O backend tolera a coluna ausente (lê 'none' e o update descarta
-- o campo), então a ordem deploy × migração não derruba nada; sem a
-- migração, a escolha só não fica salva.
-- ============================================================================

alter table public.tournament_days
  add column if not exists broadcast_title_animation text default 'none';

alter table public.tournament_days
  drop constraint if exists tournament_days_broadcast_title_animation_chk;
alter table public.tournament_days
  add constraint tournament_days_broadcast_title_animation_chk
  check (broadcast_title_animation is null
         or broadcast_title_animation in ('none', 'shine', 'wave', 'glow'));

comment on column public.tournament_days.broadcast_title_animation is
  'Animação do nome no telão: none (padrão), shine, wave ou glow.';
