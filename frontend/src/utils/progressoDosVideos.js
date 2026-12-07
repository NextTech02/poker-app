/**
 * ONDE CADA PESSOA PAROU nos vídeos de suporte.
 *
 * Fica neste navegador, separado por usuário: no clube, o mesmo computador do
 * caixa passa de mão em mão, e o progresso de um não pode aparecer para o outro.
 * É o registro imediato (o player grava a cada 3 s). A cópia que acompanha a
 * pessoa em outro aparelho fica na conta (`progressoNaConta.js`), e
 * `juntarProgresso` decide quem vale quando os dois discordam.
 *
 * Modo anônimo / storage bloqueado não pode derrubar a tela de ajuda: tudo em
 * try/catch, e sem storage os vídeos só começam do início.
 */
const PREFIXO = 'aceblind:videosSuporte:';

/** Antes disso a pessoa só abriu e fechou: não vale como "parou aqui". */
const MINIMO_PARA_RETOMAR = 5;
/** Os últimos segundos são encerramento: quem chegou ali assistiu tudo. */
const FOLGA_DO_FIM = 15;

const chave = (usuario) => `${PREFIXO}${usuario || 'anonimo'}`;

/** { [idDoVideo]: { posicao, duracao, idioma, concluido, em } } */
export const lerProgresso = (usuario) => {
  try {
    const dados = JSON.parse(window.localStorage.getItem(chave(usuario)));
    return dados && typeof dados === 'object' && !Array.isArray(dados) ? dados : {};
  } catch (_) {
    return {};
  }
};

const chegouAoFim = (posicao, duracao) => (
  duracao > 0 && duracao - posicao <= Math.min(FOLGA_DO_FIM, duracao * 0.05)
);

/**
 * Guarda o ponto e devolve o progresso atualizado. Quem já assistiu até o fim
 * continua como "assistido" mesmo se rever um pedaço depois.
 */
export const gravarProgresso = (usuario, idDoVideo, { posicao, duracao, idioma, terminou = false }) => {
  const atual = lerProgresso(usuario);
  const p = Number(posicao) || 0;
  const d = Number.isFinite(duracao) ? Number(duracao) : 0;
  const fim = terminou || chegouAoFim(p, d);
  if (!idDoVideo || (!fim && p < MINIMO_PARA_RETOMAR)) return atual;
  const novo = {
    ...atual,
    [idDoVideo]: {
      posicao: fim ? 0 : Math.floor(p),
      duracao: Math.round(d),
      idioma,
      concluido: fim || Boolean(atual[idDoVideo]?.concluido),
      em: Date.now(),
    },
  };
  try {
    window.localStorage.setItem(chave(usuario), JSON.stringify(novo));
  } catch (_) {
    /* sem storage vale só enquanto a tela está aberta */
  }
  return novo;
};

/**
 * Começar do zero, sem perder o "assistido". A hora muda junto: é ela que diz
 * ao outro aparelho que o "do início" é mais novo que o ponto que ele tinha.
 */
export const zerarPosicao = (usuario, idDoVideo) => {
  const atual = lerProgresso(usuario);
  if (!atual[idDoVideo]) return atual;
  const novo = { ...atual, [idDoVideo]: { ...atual[idDoVideo], posicao: 0, em: Date.now() } };
  try {
    window.localStorage.setItem(chave(usuario), JSON.stringify(novo));
  } catch (_) { /* idem */ }
  return novo;
};

/** Troca tudo o que está guardado deste usuário (depois de juntar com a conta). */
export const substituirProgresso = (usuario, progresso) => {
  try {
    window.localStorage.setItem(chave(usuario), JSON.stringify(progresso));
  } catch (_) { /* idem */ }
  return progresso;
};

/** Um registro como a conta devolve (`/support/video-progress`) → como a tela guarda. */
export const doServidor = (item) => ({
  posicao: Number(item?.position) || 0,
  duracao: Number(item?.duration) || 0,
  idioma: item?.language || undefined,
  concluido: Boolean(item?.completed),
  em: Number(item?.updated_at) || 0,
});

/** Mesmo teto do servidor: um número fora dele faria o lote inteiro ser recusado. */
const MAXIMO_DE_SEGUNDOS = 86400;
const segundosValidos = (valor, arredondar) => {
  const n = Number(valor);
  return Number.isFinite(n) ? Math.min(MAXIMO_DE_SEGUNDOS, Math.max(0, arredondar(n))) : 0;
};

/** Um registro da tela → como a conta recebe. */
export const paraOServidor = (idDoVideo, registro) => ({
  video_id: idDoVideo,
  position: segundosValidos(registro?.posicao, Math.floor),
  duration: segundosValidos(registro?.duracao, Math.round),
  language: registro?.idioma || null,
  completed: Boolean(registro?.concluido),
  updated_at: Number(registro?.em) || Date.now(),
});

/**
 * Junta o que está neste navegador com o que está na conta. Mesma regra do
 * servidor: vale o ponto de quem parou por último, e o "assistido" de qualquer
 * um dos lados fica.
 *
 * Devolve também `paraEnviar`: os vídeos em que este navegador sabe algo que a
 * conta ainda não sabe (o ponto do último minuto antes de fechar a aba, ou tudo
 * o que foi visto antes de existir a conta).
 */
export const juntarProgresso = (local, remoto) => {
  const daConta = {};
  (Array.isArray(remoto) ? remoto : []).forEach((item) => {
    if (item?.video_id) daConta[item.video_id] = doServidor(item);
  });
  const progresso = { ...(local || {}) };
  Object.entries(daConta).forEach(([id, conta]) => {
    const aqui = progresso[id];
    const assistido = conta.concluido || Boolean(aqui?.concluido);
    progresso[id] = !aqui || conta.em > (Number(aqui.em) || 0)
      ? { ...conta, concluido: assistido }
      : { ...aqui, concluido: assistido };
  });
  const paraEnviar = Object.keys(progresso).filter((id) => {
    const conta = daConta[id];
    const junto = progresso[id];
    if (!conta) return true;
    return (Number(junto.em) || 0) > conta.em || (junto.concluido && !conta.concluido);
  });
  return { progresso, paraEnviar };
};

/**
 * Em que segundo retomar. A narração muda de tamanho com o idioma, então quem
 * troca o idioma do app volta para o mesmo ponto proporcional, e não para o
 * mesmo segundo, que cairia em outro assunto.
 */
export const pontoDeRetomada = (registro, idioma, duracao) => {
  const posicao = Number(registro?.posicao) || 0;
  if (posicao < MINIMO_PARA_RETOMAR) return 0;
  const total = Number(duracao) || 0;
  const ponto = registro.idioma !== idioma && registro.duracao > 0 && total > 0
    ? Math.floor((posicao / registro.duracao) * total)
    : posicao;
  return total > 0 && chegouAoFim(ponto, total) ? 0 : ponto;
};

/** Para o cartão: quanto da barra encher e em que ponto parou. */
export const situacaoDoVideo = (registro, idioma, duracao) => {
  const parouEm = pontoDeRetomada(registro, idioma, duracao);
  const total = Number(duracao) || 0;
  return {
    parouEm,
    fracao: parouEm > 0 && total > 0 ? Math.min(1, parouEm / total) : 0,
    assistido: Boolean(registro?.concluido),
  };
};

/** Os que ficaram pela metade, o mais recente primeiro. */
export const videosEmAndamento = (videos, progresso) => videos
  .filter((v) => {
    const r = progresso[v.id];
    return r && !r.concluido && r.posicao >= MINIMO_PARA_RETOMAR;
  })
  .sort((a, b) => (progresso[b.id].em || 0) - (progresso[a.id].em || 0));

/** O capítulo que contém o segundo `tempo`; -1 antes do primeiro. */
export const capituloEm = (capitulos, tempo) => {
  let atual = -1;
  (capitulos || []).forEach((c, i) => { if (tempo >= c.inicio - 0.5) atual = i; });
  return atual;
};
