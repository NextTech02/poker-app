/**
 * Telão de PONTUAÇÃO POR EQUIPES (pedido do NSOP).
 *
 * Numa TV do salão, pelo código do dia, o ranking da Fase 1: cada equipe com
 * a soma e os integrantes com os pontos. Sem login. O que importa: a ordem do
 * ranking, o destaque de quem está dentro do corte da final, o capitão, quem
 * ainda joga, os rótulos no idioma do CLUBE e não apagar o placar quando a
 * rede cai.
 */
import { act, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import TvEquipes from './TvEquipes';
import api from '../config/api';

jest.mock('../config/api', () => ({ __esModule: true, default: { get: jest.fn() } }));
jest.mock('react-i18next', () => {
  const traducao = { t: (chave) => chave, i18n: { language: 'pt-BR' } };
  return { useTranslation: () => traducao };
});

const membro = (name, points, extra = {}) => ({
  name, points, is_captain: false, table_number: 1, playing: points == null, ...extra,
});

const PLACAR = {
  day_id: 'd-f1',
  tournament_name: 'Torneo por equipos',
  stage_name: 'Fase 1 — Puntos por mesa',
  organization_name: 'NSOP',
  language: 'es-ES',
  official: false,
  finalists: 2,
  tables_in_play: 3,
  teams: [
    { rank: 1, name: 'Los Tiburones', points: 47.5, tied: false, qualified: true, members: [
      membro('Andres Huaman', 25, { is_captain: true }), membro('Bo', 15), membro('Boris Alves', 7.5), membro('Carlos', null),
    ] },
    { rank: 2, name: 'Ases del Norte', points: 30, tied: true, qualified: true, members: [
      membro('Egiber Morocho', 30, { is_captain: true }), membro('Felix', null), membro('Jose', null), membro('Juan', null),
    ] },
    { rank: 2, name: 'Chiclayo Team', points: 30, tied: true, qualified: true, members: [] },
    { rank: 4, name: 'Los Últimos', points: 5, tied: false, qualified: false, members: [
      membro('Luis Monragon', 5, { is_captain: true }), membro('Shandel', null, { playing: false }),
    ] },
  ],
};

const responder = (placar) => {
  api.get.mockImplementation((url) => {
    if (url === '/public/tv/EQP123/teams') {
      return placar instanceof Error ? Promise.reject(placar) : Promise.resolve({ data: placar });
    }
    if (url === '/tournament-days/d-f1') return Promise.resolve({ data: { id: 'd-f1' } });
    return Promise.resolve({ data: {} });
  });
};

const montar = () => render(
  <MemoryRouter initialEntries={['/tv/EQP123/equipes']}>
    <Routes>
      <Route path="/tv/:code/equipes" element={<TvEquipes />} />
    </Routes>
  </MemoryRouter>,
);

const cartoes = () => Array.from(document.querySelectorAll('.tve-card'));
const cartao = (nome) => cartoes().find((c) => c.getAttribute('aria-label') === nome);

afterEach(() => jest.useRealTimers());

it('ranking na ordem, com a soma de cada equipe, sem login', async () => {
  responder(PLACAR);
  montar();
  await screen.findByText('Torneo por equipos');
  expect(cartoes().map((c) => c.getAttribute('aria-label')))
    .toEqual(['Los Tiburones', 'Ases del Norte', 'Chiclayo Team', 'Los Últimos']);
  const primeiro = cartao('Los Tiburones');
  expect(primeiro.querySelector('.tve-rank')).toHaveTextContent('1');
  expect(primeiro.querySelector('.tve-points')).toHaveTextContent('47.5');
  // Rota pública: a TV não manda token.
  expect(api.get).toHaveBeenCalledWith('/public/tv/EQP123/teams', expect.objectContaining({ _public: true }));
});

it('dentro do corte da final em destaque; empate marcado', async () => {
  responder(PLACAR);
  montar();
  await screen.findByText('Torneo por equipos');
  expect(cartao('Los Tiburones')).toHaveClass('tve-card--final');
  expect(cartao('Los Últimos')).not.toHaveClass('tve-card--final');
  expect(cartao('Ases del Norte').querySelector('.tve-tie')).toHaveTextContent('EMPATE');
  expect(cartao('Los Tiburones').querySelector('.tve-tie')).toBeNull();
  expect(screen.getByText('Los 2 primeros pasan a la final')).toBeInTheDocument();
});

it('integrantes: capitão marcado, pontos de quem já tem, "en juego" para quem ainda joga', async () => {
  responder(PLACAR);
  montar();
  await screen.findByText('Torneo por equipos');
  const linhas = Array.from(cartao('Los Tiburones').querySelectorAll('.tve-member'));
  expect(linhas.map((l) => [
    l.querySelector('.tve-member-name').textContent,
    l.querySelector('.tve-member-pts').textContent,
    !!l.querySelector('.tve-captain'),
  ])).toEqual([
    ['Andres Huaman', '25', true],
    ['Bo', '15', false],
    ['Boris Alves', '7.5', false],
    ['Carlos', 'en juego', false],
  ]);
  // Sem pontos e fora de jogo (ex.: não se inscreveu): traço, não "en juego".
  const shandel = Array.from(cartao('Los Últimos').querySelectorAll('.tve-member'))[1];
  expect(shandel.querySelector('.tve-member-pts')).toHaveTextContent('—');
});

it('rótulos no idioma do clube e situação da Fase 1 no cabeçalho', async () => {
  responder(PLACAR);
  montar();
  await screen.findByText('PUNTUACIÓN POR EQUIPOS');
  expect(screen.getByText('Fase 1 — Puntos por mesa')).toBeInTheDocument();
  expect(screen.getByText('3 mesas en juego')).toBeInTheDocument();
  expect(screen.getByText('NSOP')).toBeInTheDocument();
});

it('oficializado: mostra o selo no lugar das mesas em jogo', async () => {
  responder({ ...PLACAR, official: true, tables_in_play: 0 });
  montar();
  await screen.findByText('RESULTADO OFICIAL');
  expect(screen.queryByText(/mesas en juego/)).toBeNull();
});

it('antes da primeira eliminação: sem posição, sem empate e sem destaque de final', async () => {
  responder({
    ...PLACAR,
    teams: PLACAR.teams.map((e) => ({ ...e, rank: 1, points: 0, tied: true, qualified: false })),
  });
  montar();
  await screen.findByText('Torneo por equipos');
  expect(cartoes().map((c) => c.querySelector('.tve-rank').textContent)).toEqual(['–', '–', '–', '–']);
  expect(document.querySelector('.tve-tie')).toBeNull();
  expect(screen.queryByText(/pasan a la final/)).toBeNull();
});

it('muitas equipes: 2 colunas de 5 e páginas que se alternam', async () => {
  jest.useFakeTimers();
  const teams = Array.from({ length: 15 }, (_, i) => ({
    rank: i + 1, name: `Equipo ${i + 1}`, points: 100 - i, tied: false, qualified: i < 2, members: [],
  }));
  responder({ ...PLACAR, teams });
  montar();
  await screen.findByText('Torneo por equipos');
  expect(document.querySelector('.tve')).toHaveClass('tve--2col');
  expect(cartoes()).toHaveLength(10);
  expect(screen.getByText('Página 1/2')).toBeInTheDocument();
  await act(async () => { jest.advanceTimersByTime(12000); });
  expect(cartoes().map((c) => c.getAttribute('aria-label'))).toEqual(['Equipo 11', 'Equipo 12', 'Equipo 13', 'Equipo 14', 'Equipo 15']);
});

it('código inválido: diz isso e oferece digitar outro', async () => {
  responder(Object.assign(new Error('404'), { response: { status: 404 } }));
  montar();
  await screen.findByText('tv.invalid');
  expect(screen.getByText('tv.backToCode')).toHaveAttribute('href', '/tv');
});

it('torneio que não é por equipes: avisa e oferece outra tela', async () => {
  responder(Object.assign(new Error('409'), { response: { status: 409 } }));
  montar();
  await screen.findByText('tv.notTeamTournament');
  expect(screen.getByText('tv.backToCode')).toHaveAttribute('href', '/tv');
});

it('queda de rede depois de carregar mantém o último placar', async () => {
  jest.useFakeTimers();
  responder(PLACAR);
  montar();
  await screen.findByText('Torneo por equipos');
  responder(new Error('Network Error'));
  await act(async () => { jest.advanceTimersByTime(20000); });
  expect(cartoes()).toHaveLength(4);
  expect(screen.getByText('Sin conexión — mostrando la última lista')).toBeInTheDocument();
});
