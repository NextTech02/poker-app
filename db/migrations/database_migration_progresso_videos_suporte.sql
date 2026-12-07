-- ============================================================================
-- ONDE CADA PESSOA PAROU NOS VÍDEOS DE SUPORTE — na conta, não só no navegador
-- ----------------------------------------------------------------------------
-- O ponto já era guardado no localStorage (PR #68), e lá ele não sai do
-- computador: o caixa que pega outra máquina no turno seguinte, ou o dono que
-- começa o treinamento de uma hora em casa e termina no clube, recomeçavam do
-- zero. Esta tabela leva o ponto para a conta. O navegador continua sendo o
-- registro imediato (grava a cada 3 s) e o caminho quando o servidor falha.
--
-- POR PESSOA, NÃO POR CLUBE: quem assistiu foi a pessoa. Quem trabalha em dois
-- clubes não precisa rever o vídeo ao trocar de organização. Por isso não há
-- organization_id nem `_org_isolation`: a política é `user_id = auth.uid()`.
-- O backend roda as consultas COMO O USUÁRIO, então é esta política que impede
-- uma pessoa de ler ou escrever o progresso de outra.
--
-- QUEM GANHA QUANDO DOIS APARELHOS DISCORDAM fica no serviço
-- (support_video_progress_service.py): o ponto mais recente vale, e "assistido"
-- nunca volta a "não assistido".
--
-- ORDEM: pode ser aplicada antes ou depois do deploy. Sem a tabela, o backend
-- responde lista vazia, não grava, e o app segue só com o navegador, como hoje.
-- Reaplicável.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.support_video_progress (
  user_id           uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  -- O `id` do catálogo publicado no bucket videos-suporte (catalogo.json).
  video_id          text NOT NULL CHECK (char_length(video_id) BETWEEN 1 AND 100),
  -- Segundo em que parou. 0 = do início (assistiu até o fim ou pediu "Começar
  -- do início").
  position_seconds  integer NOT NULL DEFAULT 0 CHECK (position_seconds BETWEEN 0 AND 86400),
  -- Duração no idioma em que assistiu: a narração muda de tamanho com o
  -- idioma, e quem troca de idioma volta ao ponto PROPORCIONAL.
  duration_seconds  integer NOT NULL DEFAULT 0 CHECK (duration_seconds BETWEEN 0 AND 86400),
  language          text CHECK (language IS NULL OR char_length(language) <= 10),
  completed         boolean NOT NULL DEFAULT false,
  -- Quando a pessoa parou ali (relógio do aparelho, limitado ao do servidor).
  updated_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, video_id)
);

COMMENT ON TABLE public.support_video_progress IS
  'Onde cada pessoa parou em cada vídeo de suporte (/suporte). Uma linha por pessoa e vídeo.';

ALTER TABLE public.support_video_progress ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS support_video_progress_own_rows ON public.support_video_progress;
CREATE POLICY support_video_progress_own_rows ON public.support_video_progress
  FOR ALL TO authenticated
  USING (user_id = (select auth.uid()))
  WITH CHECK (user_id = (select auth.uid()));

-- Mesma regra de 2FA de todas as tabelas (database_migration_mfa_2fa.sql).
DROP POLICY IF EXISTS support_video_progress_exige_mfa ON public.support_video_progress;
CREATE POLICY support_video_progress_exige_mfa ON public.support_video_progress
  AS RESTRICTIVE FOR ALL TO authenticated
  USING ((select public.mfa_satisfeito()));
