/**
 * ONDE PAROU: por usuário, proporcional entre idiomas, e sem derrubar a tela
 * quando o navegador não deixa guardar.
 */
import {
  capituloEm, doServidor, gravarProgresso, juntarProgresso, lerProgresso, paraOServidor, pontoDeRetomada,
  situacaoDoVideo, videosEmAndamento, zerarPosicao,
} from './progressoDosVideos';

const ponto = (posicao, duracao = 100, extra = {}) => ({ posicao, duracao, idioma: 'pt-BR', ...extra });

beforeEach(() => window.localStorage.clear());

it('guarda e lê o ponto de cada usuário separado', () => {
  gravarProgresso('ana', 'bar', ponto(40));
  expect(lerProgresso('ana').bar.posicao).toBe(40);
  expect(lerProgresso('bia')).toEqual({});
});

it('abrir e fechar logo no começo não conta como parado', () => {
  gravarProgresso('ana', 'bar', ponto(3));
  expect(lerProgresso('ana')).toEqual({});
});

it('chegar ao fim marca como assistido e volta para o início', () => {
  gravarProgresso('ana', 'bar', ponto(97));
  expect(lerProgresso('ana').bar).toMatchObject({ posicao: 0, concluido: true });
});

it('no treinamento de uma hora, faltando dois minutos ainda não é o fim', () => {
  gravarProgresso('ana', 'treino', ponto(3480, 3600));
  expect(lerProgresso('ana').treino).toMatchObject({ posicao: 3480, concluido: false });
});

it('rever um pedaço não tira o assistido', () => {
  gravarProgresso('ana', 'bar', ponto(100, 100, { terminou: true }));
  gravarProgresso('ana', 'bar', ponto(30));
  expect(lerProgresso('ana').bar).toMatchObject({ posicao: 30, concluido: true });
});

it('recomeçar zera o ponto e mantém o assistido', () => {
  gravarProgresso('ana', 'bar', ponto(100, 100, { terminou: true }));
  gravarProgresso('ana', 'bar', ponto(30));
  zerarPosicao('ana', 'bar');
  expect(lerProgresso('ana').bar).toMatchObject({ posicao: 0, concluido: true });
});

it('troca de idioma volta ao ponto proporcional', () => {
  const registro = ponto(50, 100);
  expect(pontoDeRetomada(registro, 'pt-BR', 100)).toBe(50);
  expect(pontoDeRetomada(registro, 'es-ES', 120)).toBe(60);
});

it('o cartão recebe a fração da barra e o ponto', () => {
  expect(situacaoDoVideo(ponto(25), 'pt-BR', 100)).toEqual({ parouEm: 25, fracao: 0.25, assistido: false });
  expect(situacaoDoVideo(undefined, 'pt-BR', 100)).toEqual({ parouEm: 0, fracao: 0, assistido: false });
});

it('lista os inacabados do mais recente para o mais antigo', () => {
  const progresso = {
    a: { posicao: 20, em: 1 }, b: { posicao: 20, em: 2 }, c: { posicao: 20, em: 3, concluido: true }, d: { posicao: 0, em: 4 },
  };
  expect(videosEmAndamento(['a', 'b', 'c', 'd', 'e'].map((id) => ({ id })), progresso).map((v) => v.id)).toEqual(['b', 'a']);
});

it('acha o capítulo do ponto atual', () => {
  const capitulos = [{ inicio: 4 }, { inicio: 100 }];
  expect(capituloEm(capitulos, 0)).toBe(-1);
  expect(capituloEm(capitulos, 50)).toBe(0);
  expect(capituloEm(capitulos, 100)).toBe(1);
  expect(capituloEm(undefined, 10)).toBe(-1);
});

it('storage bloqueado ou corrompido não quebra', () => {
  window.localStorage.setItem('aceblind:videosSuporte:ana', '{ruim');
  expect(lerProgresso('ana')).toEqual({});
  const trava = jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('cheio'); });
  expect(gravarProgresso('ana', 'bar', ponto(40)).bar.posicao).toBe(40);
  trava.mockRestore();
});

it('recomeçar também atualiza a hora, para valer sobre o ponto de outro aparelho', () => {
  gravarProgresso('ana', 'bar', ponto(30));
  const antes = lerProgresso('ana').bar.em;
  const agora = jest.spyOn(Date, 'now').mockReturnValue(antes + 5000);
  zerarPosicao('ana', 'bar');
  expect(lerProgresso('ana').bar.em).toBe(antes + 5000);
  agora.mockRestore();
});

describe('juntar com a conta', () => {
  const daConta = (video_id, position, updated_at, extra = {}) => ({
    video_id, position, duration: 100, language: 'pt-BR', completed: false, updated_at, ...extra,
  });
  const aqui = (posicao, em, extra = {}) => ({ posicao, duracao: 100, idioma: 'pt-BR', concluido: false, em, ...extra });

  it('vale o ponto da conta quando outro aparelho parou depois', () => {
    const { progresso, paraEnviar } = juntarProgresso({ bar: aqui(20, 1000) }, [daConta('bar', 70, 2000)]);
    expect(progresso.bar).toMatchObject({ posicao: 70, em: 2000 });
    expect(paraEnviar).toEqual([]);
  });

  it('vale o deste navegador quando ele parou depois, e ele vai para a conta', () => {
    const { progresso, paraEnviar } = juntarProgresso({ bar: aqui(80, 3000) }, [daConta('bar', 70, 2000)]);
    expect(progresso.bar).toMatchObject({ posicao: 80, em: 3000 });
    expect(paraEnviar).toEqual(['bar']);
  });

  it('o que só a conta tem entra; o que só o navegador tem vai para a conta', () => {
    const { progresso, paraEnviar } = juntarProgresso({ caixa: aqui(40, 1000) }, [daConta('bar', 70, 2000)]);
    expect(Object.keys(progresso).sort()).toEqual(['bar', 'caixa']);
    expect(paraEnviar).toEqual(['caixa']);
  });

  it('assistido de qualquer lado fica, e a conta fica sabendo', () => {
    const local = { bar: aqui(0, 1000, { concluido: true }), caixa: aqui(15, 1000) };
    const remoto = [daConta('bar', 30, 2000), daConta('caixa', 0, 500, { completed: true })];
    const { progresso, paraEnviar } = juntarProgresso(local, remoto);
    expect(progresso.bar).toMatchObject({ posicao: 30, concluido: true });
    expect(progresso.caixa).toMatchObject({ posicao: 15, concluido: true });
    expect(paraEnviar.sort()).toEqual(['bar', 'caixa']);
  });

  it('igual dos dois lados não manda nada', () => {
    const { paraEnviar } = juntarProgresso({ bar: aqui(70, 2000) }, [daConta('bar', 70, 2000)]);
    expect(paraEnviar).toEqual([]);
  });

  it('resposta estranha da conta não apaga o que o navegador tem', () => {
    expect(juntarProgresso({ bar: aqui(40, 1) }, null).progresso.bar.posicao).toBe(40);
    expect(juntarProgresso({ bar: aqui(40, 1) }, [{}, null]).progresso.bar.posicao).toBe(40);
  });

  it('o formato da conta vai e volta sem perder nada', () => {
    const registro = aqui(125, 1700000000000, { concluido: true, idioma: 'es-ES', duracao: 599.6 });
    expect(paraOServidor('bar', registro)).toEqual({
      video_id: 'bar', position: 125, duration: 600, language: 'es-ES', completed: true, updated_at: 1700000000000,
    });
    expect(doServidor(paraOServidor('bar', registro))).toEqual({ ...registro, duracao: 600 });
  });

  it('ponto quebrado não vai como número inválido', () => {
    expect(paraOServidor('bar', { posicao: NaN, duracao: Infinity, em: 5 })).toMatchObject({ position: 0, duration: 0 });
  });
});
