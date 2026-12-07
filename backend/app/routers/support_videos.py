"""Vídeos de suporte: onde cada pessoa parou. A regra mora no serviço.

Sem permissão e sem módulo, como a própria tela de Suporte: quem tem o menor
acesso do sistema é justamente quem mais precisa de ajuda. Cada pessoa só lê e
grava o próprio progresso (RLS `user_id = auth.uid()` e o filtro do serviço).
"""
from typing import List

from fastapi import APIRouter, Depends

from app.auth.jwt import get_current_user
from app.models.support_video_progress import (
    ProgressoDoVideo,
    ProgressoParaGravar,
    ResultadoDaGravacao,
)
from app.services.support_video_progress_service import SupportVideoProgressService

router = APIRouter(prefix="/support/video-progress", tags=["support"])


@router.get("", response_model=List[ProgressoDoVideo])
def listar_progresso(user=Depends(get_current_user)):
    return SupportVideoProgressService.listar(user.get("sub"))


@router.put("", response_model=ResultadoDaGravacao)
def gravar_progresso(dados: ProgressoParaGravar, user=Depends(get_current_user)):
    return ResultadoDaGravacao(saved=SupportVideoProgressService.gravar(user.get("sub"), dados.items))
