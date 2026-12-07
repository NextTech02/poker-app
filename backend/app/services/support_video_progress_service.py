"""ONDE CADA PESSOA PAROU nos vídeos de suporte, guardado na conta.

O navegador grava o ponto a cada 3 s no localStorage e continua sendo o
registro imediato. Isto aqui é a cópia que acompanha a pessoa: outro computador
do clube, o celular, a casa dela. A tela manda o ponto de tempos em tempos, ao
pausar e ao fechar, e, ao abrir, junta o que veio daqui com o que ela tem.

QUANDO DOIS APARELHOS DISCORDAM (`juntar`):
- vale o ponto de quem parou por último (`updated_at`, a hora em que a pessoa
  parou ali, não a hora em que o envio chegou: um aparelho que ficou sem rede e
  manda o ponto velho mais tarde não passa por cima do novo);
- "assistido" só sobe: rever um pedaço não desfaz, e um "terminei" que chega
  atrasado ainda conta, mesmo sem trazer o ponto junto.

A hora vem do relógio do aparelho, limitada à do servidor: um aparelho com o
relógio adiantado não pode ficar com o ponto "mais recente" para sempre.

SEM A TABELA (deploy antes da migração), ler devolve lista vazia e gravar não
grava. A tela já funcionava só com o navegador e continua assim.
"""
import logging
import time
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from app.database import supabase
from app.models.support_video_progress import ProgressoDoVideo

logger = logging.getLogger(__name__)

TABELA = "support_video_progress"
COLUNAS = "video_id, position_seconds, duration_seconds, language, completed, updated_at"

_SINAIS_DE_TABELA_AUSENTE = (
    "42p01",
    "pgrst205",
    "does not exist",
    "não existe",
    "could not find the table",
)


def _falta_a_tabela(erro: Exception) -> bool:
    partes = [str(erro)]
    for atributo in ("code", "message", "details", "hint"):
        valor = getattr(erro, atributo, None)
        if valor:
            partes.append(str(valor))
    blob = " ".join(partes).lower()
    if TABELA not in blob and "42p01" not in blob:
        return False
    return any(sinal in blob for sinal in _SINAIS_DE_TABELA_AUSENTE)


def _agora_ms() -> int:
    return int(time.time() * 1000)


def _ms(valor) -> int:
    """`updated_at` do banco (texto ISO do PostgREST) em milissegundos."""
    if valor is None:
        return 0
    if isinstance(valor, (int, float)):
        return int(valor)
    texto = str(valor).replace("Z", "+00:00")
    try:
        momento = datetime.fromisoformat(texto)
    except ValueError:
        return 0
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return int(momento.timestamp() * 1000)


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _segundos(valor: Optional[float]) -> int:
    return int(valor or 0)


def _linha(user_id: str, item: ProgressoDoVideo, agora: int) -> dict:
    """O que a tela mandou, no formato da tabela, com a hora já limitada."""
    momento = item.updated_at if item.updated_at is not None else agora
    return {
        "user_id": user_id,
        "video_id": item.video_id,
        "position_seconds": _segundos(item.position),
        "duration_seconds": round(item.duration or 0),
        "language": item.language,
        "completed": bool(item.completed),
        "updated_at": min(momento, agora),
    }


def juntar(existente: Optional[dict], nova: dict) -> Optional[dict]:
    """A linha que deve ficar no banco, ou None se nada muda.

    `existente` vem do banco (updated_at em ISO); `nova` vem de `_linha`
    (updated_at em ms). A devolvida tem updated_at em ms.
    """
    if existente is None:
        return nova
    quando_existente = _ms(existente.get("updated_at"))
    assistido = bool(existente.get("completed")) or nova["completed"]
    if nova["updated_at"] >= quando_existente:
        return {**nova, "completed": assistido}
    # O banco tem um ponto mais novo. Desta mensagem atrasada só vale o
    # "assistido", e só se ele ainda não estava lá.
    if nova["completed"] and not existente.get("completed"):
        return {
            "user_id": nova["user_id"],
            "video_id": nova["video_id"],
            "position_seconds": existente.get("position_seconds") or 0,
            "duration_seconds": existente.get("duration_seconds") or 0,
            "language": existente.get("language"),
            "completed": True,
            "updated_at": quando_existente,
        }
    return None


def _o_mais_novo_de_cada(linhas: Iterable[dict]) -> Dict[str, dict]:
    """O mesmo vídeo duas vezes no lote: fica o ponto mais recente, e o
    "assistido" de qualquer um dos dois."""
    por_video: Dict[str, dict] = {}
    for linha in linhas:
        anterior = por_video.get(linha["video_id"])
        if anterior is None:
            por_video[linha["video_id"]] = linha
            continue
        novo, velho = (linha, anterior) if linha["updated_at"] >= anterior["updated_at"] else (anterior, linha)
        por_video[linha["video_id"]] = {**novo, "completed": novo["completed"] or velho["completed"]}
    return por_video


def _para_a_tela(linha: dict) -> dict:
    return {
        "video_id": linha["video_id"],
        "position": linha.get("position_seconds") or 0,
        "duration": linha.get("duration_seconds") or 0,
        "language": linha.get("language"),
        "completed": bool(linha.get("completed")),
        "updated_at": _ms(linha.get("updated_at")),
    }


class SupportVideoProgressService:
    @staticmethod
    def listar(user_id: str) -> List[dict]:
        # O filtro por user_id repete o RLS de propósito: se um dia esta consulta
        # rodar com a service_role, ela continua devolvendo só o da pessoa.
        try:
            linhas = (
                supabase.table(TABELA).select(COLUNAS).eq("user_id", user_id).execute().data
                or []
            )
        except Exception as erro:
            if _falta_a_tabela(erro):
                logger.warning("Tabela %s ainda não existe: progresso fica só no navegador.", TABELA)
                return []
            raise
        return [_para_a_tela(linha) for linha in linhas]

    @staticmethod
    def gravar(user_id: str, itens: List[ProgressoDoVideo], agora_ms: Optional[int] = None) -> int:
        if not itens:
            return 0
        agora = agora_ms if agora_ms is not None else _agora_ms()
        novas = _o_mais_novo_de_cada(_linha(user_id, item, agora) for item in itens)
        try:
            existentes = (
                supabase.table(TABELA)
                .select(COLUNAS)
                .eq("user_id", user_id)
                .in_("video_id", list(novas))
                .execute()
                .data
                or []
            )
            por_video = {linha["video_id"]: linha for linha in existentes}
            mudancas = [
                linha
                for linha in (juntar(por_video.get(vid), nova) for vid, nova in novas.items())
                if linha is not None
            ]
            if mudancas:
                supabase.table(TABELA).upsert(
                    [{**linha, "updated_at": _iso(linha["updated_at"])} for linha in mudancas],
                    on_conflict="user_id,video_id",
                ).execute()
        except Exception as erro:
            if _falta_a_tabela(erro):
                logger.warning("Tabela %s ainda não existe: progresso fica só no navegador.", TABELA)
                return 0
            raise
        return len(mudancas)
