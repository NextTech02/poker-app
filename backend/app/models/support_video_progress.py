"""Onde cada pessoa parou nos vídeos de suporte (tela /suporte)."""
from typing import List, Optional

from pydantic import BaseModel, Field

# Um dia. O treinamento mais longo tem pouco mais de uma hora; isto só barra lixo.
MAXIMO_DE_SEGUNDOS = 86400
# O catálogo tem perto de 70 vídeos. Folga para crescer sem aceitar lote sem fim.
MAXIMO_POR_ENVIO = 200


class ProgressoDoVideo(BaseModel):
    """Um vídeo, como a tela guarda e o servidor devolve.

    `updated_at` é o momento em que a pessoa parou ali, em milissegundos desde
    1970 (o `Date.now()` do aparelho). É ele que decide qual aparelho tem o
    ponto mais recente. `video_id` é opaco de propósito: um formato novo de id no
    catálogo não pode fazer o lote inteiro ser recusado.
    """

    video_id: str = Field(..., min_length=1, max_length=100)
    position: Optional[float] = Field(0, ge=0, le=MAXIMO_DE_SEGUNDOS)
    duration: Optional[float] = Field(0, ge=0, le=MAXIMO_DE_SEGUNDOS)
    language: Optional[str] = Field(None, max_length=10)
    completed: bool = False
    updated_at: Optional[int] = Field(None, ge=0)


class ProgressoParaGravar(BaseModel):
    items: List[ProgressoDoVideo] = Field(..., max_length=MAXIMO_POR_ENVIO)


class ResultadoDaGravacao(BaseModel):
    # Quantos vídeos mudaram no servidor. 0 também quando a tabela ainda não
    # existe (deploy antes da migração): a tela segue com o navegador.
    saved: int
