import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import api from '../config/api';
import { usePolling } from '../hooks/usePolling';
import TvStage from '../components/broadcast/TvStage';
import { buildTvSettings } from '../components/broadcast/tvModel';
import { resolveBackground } from '../components/broadcast/tvBackgrounds';
import { labelsForLanguage } from '../utils/broadcastLabels';
import { paginarAssentos } from '../utils/quadroDeMesas';
import '../components/broadcast/TvScreen.css';
import './TvMesas.css';
import './TvEquipes.css';

// Os pontos mudam a cada eliminação da Fase 1; 20 s acompanham sem pesar
// (o backend ainda serve várias TVs com a mesma leitura por 10 s).
const ATUALIZAR_MS = 20000;
// Mais equipes do que cabe numa tela: as páginas se alternam.
const TROCAR_PAGINA_MS = 12000;
// 5 cartões por coluna e até 2 colunas no palco de 1920×1080: 10 por página
// (com 6, a segunda linha de integrantes não cabia no cartão).
export const EQUIPES_POR_COLUNA = 5;
export const MAX_COLUNAS_EQUIPES = 2;

/**
 * Telão PÚBLICO de PONTUAÇÃO POR EQUIPES (pedido do NSOP): numa TV do salão,
 * pelo mesmo código do relógio, o ranking da Fase 1 com a soma de cada equipe
 * e os pontos de cada integrante. As equipes dentro do corte da final ficam
 * em destaque. É a mesma conta da tela de Equipes da direção.
 */
const TvEquipes = () => {
  const { t } = useTranslation();
  const { code } = useParams();
  const [placar, setPlacar] = useState(null);
  const [erro, setErro] = useState(null); // 'invalido' | 'nao_equipes' | 'rede'
  const [dia, setDia] = useState(null);
  const [pagina, setPagina] = useState(0);

  // Uma consulta por vez: com a rede lenta, a próxima não sai antes de a
  // anterior voltar.
  const emVooRef = useRef(false);
  const carregar = useCallback(async () => {
    if (emVooRef.current) return;
    emVooRef.current = true;
    try {
      // Sem token: a TV não faz login, e o código é a credencial.
      const r = await api.get(`/public/tv/${encodeURIComponent(code || '')}/teams`, {
        _public: true, _silentError: true,
      });
      setPlacar(r.data);
      setErro(null);
    } catch (e) {
      const status = e?.response?.status;
      // 404 = código errado; 409 = o torneio do código não é por equipes.
      // Queda de rede mantém o último placar na tela.
      if (status === 404) setErro('invalido');
      else if (status === 409) setErro('nao_equipes');
      else setErro('rede');
    } finally {
      emVooRef.current = false;
    }
  }, [code]);

  useEffect(() => {
    carregar();
  }, [carregar]);
  usePolling(carregar, ATUALIZAR_MS);

  // Fundo e cor de destaque das Configurações do telão do dia (decorativo).
  const dayId = placar?.day_id;
  useEffect(() => {
    if (!dayId) return undefined;
    let vivo = true;
    api.get(`/tournament-days/${dayId}`, { _public: true, _silentError: true })
      .then((r) => { if (vivo) setDia(r?.data || null); })
      .catch(() => {});
    return () => { vivo = false; };
  }, [dayId]);

  const L = labelsForLanguage(placar?.language);
  const { colunas, paginas } = useMemo(
    () => paginarAssentos(placar?.teams || [], EQUIPES_POR_COLUNA, MAX_COLUNAS_EQUIPES),
    [placar],
  );
  const totalPaginas = paginas.length;

  useEffect(() => {
    setPagina(0);
    if (totalPaginas <= 1) return undefined;
    const id = setInterval(() => setPagina((p) => (p + 1) % totalPaginas), TROCAR_PAGINA_MS);
    return () => clearInterval(id);
  }, [totalPaginas]);

  if (!placar || (erro && erro !== 'rede')) {
    return (
      <div className="tvm-aviso">
        {(erro === 'invalido' || erro === 'nao_equipes') && (
          <>
            <p>
              {erro === 'invalido'
                ? t('tv.invalid', 'Código inválido. Confira e tente de novo.')
                : t('tv.notTeamTournament', 'Este torneio não é por equipes. Escolha outra tela.')}
            </p>
            <Link to="/tv">{t('tv.backToCode', 'Digitar outro código')}</Link>
          </>
        )}
        {erro === 'rede' && <p>{t('tv.unreachable', 'Não foi possível conectar ao sistema. Verifique a internet e tente de novo.')}</p>}
        {!erro && <p>{t('tv.loading', 'Abrindo…')}</p>}
      </div>
    );
  }

  const settings = buildTvSettings(dia);
  const background = resolveBackground(settings.bgValue, settings.bgColor, settings.bgOverlay);
  const atual = paginas[Math.min(pagina, Math.max(0, totalPaginas - 1))] || [];
  const equipes = placar.teams || [];
  // Antes da primeira eliminação todas estão em 0 e "1º": a posição e o
  // empate ainda não dizem nada.
  const semPontos = !placar.official && equipes.every((e) => !Number(e.points));
  const pts = (n) => Number(n || 0).toLocaleString(L.numberLocale || 'en-US', { maximumFractionDigits: 2 });

  return (
    <TvStage fit="viewport" background={background}>
      <div
        className={`tvm tve tve--${colunas}col`}
        style={{ '--tvm-accent': settings.colors?.sidebarValue || '#d4af37' }}
      >
        <header className="tvm-head">
          <div className="tvm-head-text">
            {placar.organization_name && <div className="tvm-org">{placar.organization_name}</div>}
            <h1 className="tvm-title">{placar.tournament_name}</h1>
            <div className="tvm-sub">
              {placar.stage_name && <span>{placar.stage_name}</span>}
              <span className="tvm-sub-label">{L.teamsTitle}</span>
            </div>
          </div>
          <div className="tvm-meta">
            <span className="tvm-count">
              <strong>{equipes.length}</strong> {L.teamsCount}
            </span>
            {placar.official ? (
              <span className="tve-official">{L.teamsOfficial}</span>
            ) : (
              placar.tables_in_play > 0 && <span>{L.teamsInPlay(placar.tables_in_play)}</span>
            )}
            {placar.finalists > 0 && !semPontos && (
              <span className="tve-legend">
                <span className="tve-legend-mark" aria-hidden="true" />
                {L.teamsFinalists(placar.finalists)}
              </span>
            )}
            {totalPaginas > 1 && (
              <span className="tvm-page">{L.seatingPage} {Math.min(pagina, totalPaginas - 1) + 1}/{totalPaginas}</span>
            )}
          </div>
        </header>

        {totalPaginas === 0 ? (
          <div className="tvm-vazio">{L.teamsEmpty}</div>
        ) : (
          <div className="tve-grid" style={{ gridTemplateColumns: `repeat(${colunas}, minmax(0, 1fr))` }}>
            {atual.map((coluna, i) => (
              <div className="tve-col" key={`${pagina}-${i}`}>
                {coluna.map((e) => (
                  <section
                    className={`tve-card ${e.qualified ? 'tve-card--final' : ''}`}
                    key={`${e.rank}-${e.name}`}
                    aria-label={e.name}
                  >
                    <span className="tve-rank">{semPontos || e.rank == null ? '–' : e.rank}</span>
                    <h2 className="tve-name">
                      {e.name}
                      {e.tied && !semPontos && <span className="tve-tie">{L.teamsTie}</span>}
                    </h2>
                    <span className="tve-points">
                      {pts(e.points)}
                      <span className="tve-points-unit">{L.teamsPoints}</span>
                    </span>
                    <div className="tve-members">
                      {(e.members || []).map((m, j) => {
                        const temPontos = m.points != null;
                        return (
                          <span
                            className={`tve-member ${!temPontos && m.playing ? 'tve-member--playing' : ''}`}
                            key={`${m.name}-${j}`}
                          >
                            {/* O selo ocupa a coluna mesmo vazio: nomes alinhados. */}
                            <span className={m.is_captain ? 'tve-captain' : ''} aria-hidden={!m.is_captain}>
                              {m.is_captain ? L.teamsCaptain : ''}
                            </span>
                            <span className="tve-member-name">{m.name}</span>
                            <span className="tve-member-pts">
                              {temPontos ? pts(m.points) : (m.playing ? L.teamsPlaying : '—')}
                            </span>
                          </span>
                        );
                      })}
                    </div>
                  </section>
                ))}
              </div>
            ))}
          </div>
        )}

        {erro === 'rede' && <div className="tvm-offline">{L.seatingOffline}</div>}
      </div>
    </TvStage>
  );
};

export default TvEquipes;
