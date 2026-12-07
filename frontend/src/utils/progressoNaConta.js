/**
 * ONDE PAROU, NA CONTA: a cópia que acompanha a pessoa em outro aparelho.
 *
 * O caixa que pega outra máquina no turno seguinte, ou o dono que começa o
 * treinamento de uma hora em casa e termina no clube, continuam do ponto em
 * que pararam. O navegador segue sendo o registro imediato
 * (`progressoDosVideos.js`); aqui só se busca e se envia.
 *
 * Tudo é melhor-esforço. Sem rede, com o servidor fora ou sem a tabela (deploy
 * antes da migração), a tela segue com o navegador como sempre seguiu: sem
 * aviso e sem toast (`_silentError`). O que não chegou à conta vai na próxima
 * vez que a tela abrir, porque `juntarProgresso` aponta o que só o navegador sabe.
 */
import api from '../config/api';
import {
  juntarProgresso,
  lerProgresso,
  paraOServidor,
  substituirProgresso,
} from './progressoDosVideos';

export const ROTA_DO_PROGRESSO = '/support/video-progress';
/** Mesmo limite do servidor (MAXIMO_POR_ENVIO). */
const MAXIMO_POR_ENVIO = 200;

export const enviarParaAConta = (itens) => {
  const lista = (itens || []).filter(Boolean);
  if (lista.length === 0) return Promise.resolve();
  const lotes = [];
  for (let i = 0; i < lista.length; i += MAXIMO_POR_ENVIO) {
    lotes.push(lista.slice(i, i + MAXIMO_POR_ENVIO));
  }
  return Promise.all(
    lotes.map((items) => api.put(ROTA_DO_PROGRESSO, { items }, { _silentError: true })),
  ).then(() => undefined, () => undefined);
};

export const enviarRegistro = (idDoVideo, registro) => (
  registro ? enviarParaAConta([paraOServidor(idDoVideo, registro)]) : Promise.resolve()
);

/**
 * Busca a conta, junta com este navegador, guarda o resultado aqui e manda à
 * conta o que só este navegador sabia. Devolve o progresso junto, ou null se a
 * conta não respondeu (aí vale o que a tela já mostra).
 */
export const sincronizarProgresso = async (usuario) => {
  if (!usuario) return null;
  let remoto;
  try {
    remoto = (await api.get(ROTA_DO_PROGRESSO, { _silentError: true }))?.data;
  } catch (_) {
    return null;
  }
  if (!Array.isArray(remoto)) return null;
  // O navegador é lido DEPOIS da resposta: o player pode ter gravado enquanto
  // ela vinha, e esse ponto não pode se perder.
  const { progresso, paraEnviar } = juntarProgresso(lerProgresso(usuario), remoto);
  substituirProgresso(usuario, progresso);
  enviarParaAConta(paraEnviar.map((id) => paraOServidor(id, progresso[id])));
  return progresso;
};
