/**
 * ONDE PAROU, NA CONTA: busca, junta com o navegador e manda o que faltava.
 * Falha da conta nunca aparece para a pessoa: a tela segue com o navegador.
 */
import api from '../config/api';
import { lerProgresso } from './progressoDosVideos';
import { enviarParaAConta, ROTA_DO_PROGRESSO, sincronizarProgresso } from './progressoNaConta';

jest.mock('../config/api', () => ({ __esModule: true, default: { get: jest.fn(), put: jest.fn() } }));

const CHAVE = 'aceblind:videosSuporte:ana';
const guardarAqui = (progresso) => window.localStorage.setItem(CHAVE, JSON.stringify(progresso));

beforeEach(() => {
  window.localStorage.clear();
  api.get.mockReset();
  api.put.mockReset();
  api.put.mockResolvedValue({ data: { saved: 1 } });
});

it('traz o ponto de outro aparelho, guarda aqui e devolve junto', async () => {
  guardarAqui({ bar: { posicao: 20, duracao: 100, idioma: 'pt-BR', concluido: false, em: 1000 } });
  api.get.mockResolvedValue({ data: [
    { video_id: 'bar', position: 70, duration: 100, language: 'pt-BR', completed: false, updated_at: 2000 },
  ] });

  const junto = await sincronizarProgresso('ana');

  expect(api.get).toHaveBeenCalledWith(ROTA_DO_PROGRESSO, { _silentError: true });
  expect(junto.bar.posicao).toBe(70);
  expect(lerProgresso('ana').bar.posicao).toBe(70);
  expect(api.put).not.toHaveBeenCalled();
});

it('manda à conta só o que este navegador sabe e ela não', async () => {
  guardarAqui({
    bar: { posicao: 80, duracao: 100, idioma: 'pt-BR', concluido: false, em: 3000 },
    caixa: { posicao: 10, duracao: 100, idioma: 'pt-BR', concluido: false, em: 500 },
  });
  api.get.mockResolvedValue({ data: [
    { video_id: 'bar', position: 70, duration: 100, language: 'pt-BR', completed: false, updated_at: 2000 },
    { video_id: 'caixa', position: 50, duration: 100, language: 'pt-BR', completed: false, updated_at: 2000 },
  ] });

  await sincronizarProgresso('ana');

  expect(api.put).toHaveBeenCalledTimes(1);
  expect(api.put).toHaveBeenCalledWith(ROTA_DO_PROGRESSO, { items: [
    { video_id: 'bar', position: 80, duration: 100, language: 'pt-BR', completed: false, updated_at: 3000 },
  ] }, { _silentError: true });
});

it('o ponto gravado pelo player enquanto a conta respondia não se perde', async () => {
  let responder;
  api.get.mockReturnValue(new Promise((r) => { responder = r; }));
  const sincronizando = sincronizarProgresso('ana');
  guardarAqui({ bar: { posicao: 45, duracao: 100, idioma: 'pt-BR', concluido: false, em: 5000 } });
  responder({ data: [] });

  const junto = await sincronizando;

  expect(junto.bar.posicao).toBe(45);
  expect(lerProgresso('ana').bar.posicao).toBe(45);
});

it('conta fora do ar: devolve null e não mexe no navegador', async () => {
  guardarAqui({ bar: { posicao: 20, em: 1000 } });
  api.get.mockRejectedValue(new Error('Network Error'));

  expect(await sincronizarProgresso('ana')).toBeNull();
  expect(lerProgresso('ana').bar.posicao).toBe(20);
  expect(api.put).not.toHaveBeenCalled();
});

it('sem usuário não consulta nada', async () => {
  expect(await sincronizarProgresso(undefined)).toBeNull();
  expect(api.get).not.toHaveBeenCalled();
});

it('lote grande vai em partes, e falha no envio não chega a quem chamou', async () => {
  api.put.mockRejectedValue(new Error('500'));
  const itens = Array.from({ length: 250 }, (_, i) => ({ video_id: `v${i}`, position: 10 }));

  await expect(enviarParaAConta(itens)).resolves.toBeUndefined();

  expect(api.put).toHaveBeenCalledTimes(2);
  expect(api.put.mock.calls[0][1].items).toHaveLength(200);
  expect(api.put.mock.calls[1][1].items).toHaveLength(50);
});
