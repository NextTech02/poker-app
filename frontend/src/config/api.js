import axios from 'axios';
import i18n from 'i18next';
import { getSelectedStageId } from '../utils/stageUtils';
import { emitToastError } from '../utils/toastEmitter';
import { textoDoDetalhe } from '../utils/textoDoErro';
import { agendarGetCache, lerGetCache } from '../offline/db';
import { markOffline, markOnline } from '../offline/connectivity';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Add auth token and selected stage to requests
api.interceptors.request.use((config) => {
  // `_public: true` = requisição da TV do salão (tela do código e telão): vai
  // SEM token e sem etapa, seja quem for que esteja logado neste navegador.
  // Com o token de um operador de OUTRA organização, o backend rodava a rota
  // pública sob o RLS dele e o código da TV "não existia".
  if (!config._public) {
    const token = localStorage.getItem('supabase_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    const stageId = getSelectedStageId();
    if (stageId) {
      config.headers['X-Stage-ID'] = stageId;
    }
  }

  // Idioma da interface: o backend redige nele os e-mails que a ação dispara
  // (convite, reenvio, redefinição de senha). Mesmo padrão do X-Stage-ID.
  // `resolvedLanguage` é o que a tela de fato mostra: com o navegador em "es"
  // puro, `language` diz "es" mas a interface renderiza pt-BR.
  const idioma = i18n.resolvedLanguage || i18n.language;
  if (idioma) {
    config.headers['X-Language'] = idioma;
  }

  return config;
});

// ── Cache de leitura (read-through) para funcionar OFFLINE ───────────────────
// Toda resposta GET bem-sucedida é guardada no IndexedDB. Quando a rede falha
// (offline), servimos a última resposta cacheada daquele endpoint — assim as
// telas mostram os últimos dados vistos (torneios, jogadores, mesas...) em vez
// de quebrar. Online, sempre bate no servidor: nada de dado velho com rede.
//
// A chave é escopada por USUÁRIO + ORGANIZAÇÃO (claims do JWT), senão o cache de
// um cliente vazaria para outro no mesmo dispositivo.
//
// A gravação é COALESCIDA por endpoint (`agendarGetCache`): a mesma lista não é
// regravada a cada recarga, e a versão ainda não gravada é servida da memória.

// Endpoints voláteis/ruidosos: não vale cachear (mudam a cada segundo ou têm
// lógica offline própria).
// `/support/video-progress`: o navegador já guarda o próprio ponto; servir uma
// cópia velha da conta quando a rede cai só atrapalharia a junção.
const NO_CACHE = ['/timer/', '/health', '/sync/', '/broadcast-code', '/activity-logs', '/support/video-progress'];

const isNetworkError = (error) =>
  !error?.response &&
  (error?.code === 'ERR_NETWORK' || error?.message === 'Network Error' ||
   error?.code === 'ECONNABORTED' || !navigator.onLine);

const scopeFromToken = () => {
  try {
    const t = localStorage.getItem('supabase_token');
    const c = JSON.parse(atob(t.split('.')[1]));
    return `${c.sub || 'anon'}:${c.organization_id || 'noorg'}`;
  } catch (_) {
    return 'anon:noorg';
  }
};

const cacheKey = (config) => {
  const method = (config.method || 'get').toLowerCase();
  const url = config.url || '';
  const params = config.params ? JSON.stringify(config.params) : '';
  const stage = config.headers?.['X-Stage-ID'] || getSelectedStageId() || '';
  return `${scopeFromToken()}|${method}|${url}|${params}|${stage}`;
};

const isCacheableGet = (config) => {
  if ((config.method || 'get').toLowerCase() !== 'get') return false;
  const url = config.url || '';
  return !NO_CACHE.some((p) => url.includes(p));
};

// Global response error interceptor (B2.1)
api.interceptors.response.use(
  (response) => {
    // Guarda a resposta para leitura offline (fire-and-forget).
    try {
      if (isCacheableGet(response.config)) {
        markOnline();
        agendarGetCache(cacheKey(response.config), response.data);
      }
    } catch (_) { /* cache nunca atrapalha a resposta */ }
    return response;
  },
  async (error) => {
    // OFFLINE: se for uma leitura e tivermos cache, devolve o cache em vez de
    // falhar — é o que faz as telas carregarem sem internet.
    if (isNetworkError(error) && error.config && isCacheableGet(error.config)) {
      markOffline();
      const cached = await lerGetCache(cacheKey(error.config));
      if (cached !== null && cached !== undefined) {
        return { data: cached, status: 200, statusText: 'OK (cache offline)',
                 headers: {}, config: error.config, _fromCache: true };
      }
    }

    // O `detail` pode vir em texto, em lista (validação 422) ou em objeto com
    // código; a tela recebe sempre a frase pronta em `userMessage`.
    const detail = error?.response?.data?.detail;
    const msg =
      textoDoDetalhe(detail) ||
      error?.message ||
      'Erro desconhecido';

    // Skip logging for requests marked as silent (e.g. permissions check)
    const silent = error?.config?._silentError;
    if (!silent) {
      console.error('[API Error]', {
        status: error?.response?.status,
        url: error?.config?.url,
        message: msg,
      });
    }

    // Auto-toast for 5xx server errors (unless silent)
    if (!silent && error?.response?.status >= 500) {
      emitToastError(i18n.t('errors.serverError', 'Erro interno do servidor. Tente novamente em instantes.'));
    }

    return Promise.reject({ ...error, userMessage: msg });
  }
);

export default api;
