from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import logging
import time
import httpx
from app.config import get_settings
from app.auth.permissions import forbid_permission
from app.auth.modules import require_module
from app.database.supabase_client import (
    iniciar_aquecimento, set_request_jwt, reset_request_jwt, start_query_counter,
)
from app.database.memo import abrir as abrir_memo, fechar as fechar_memo

logger = logging.getLogger("uvicorn.error")
from app.routers import tournaments, tournament_days, transactions, reports, dashboard, players, tournament_players, stages, tables, allocations, rankings, cash_register, blinds, prize_allocations, blind_templates, sponsors, player_credits, satellite_tickets, staff, cashboxes, chip_consignments, sync, public_tv, public_consent, organizations, loyalty, expenses, leads, activity_logs, knockouts, teams
from app.routers import cash_game, mfa, bar, auth_public, house_credit, table_clock, ranking_pontos, support_videos

# Defense-in-depth: block sangi-only users from financial/admin routers at the
# API level (the frontend already hides these screens). Non-sangi roles and
# super-admins are unaffected (forbid_permission only blocks users whose sole
# permission is 'sangi').
_no_sangi = [Depends(forbid_permission("sangi"))]
# Cash game: além de manter o sangeur fora do financeiro, exige que o clube
# tenha CONTRATADO o módulo. Permissão diz quem opera; módulo diz se a
# funcionalidade existe para este cliente. Fail-closed => 403.
# O SANGEUR NÃO É BARRADO AQUI, e isso é uma correção: ele é papel DO CASH.
# Barrá-lo do próprio módulo (o que esta linha fazia com `forbid_permission`)
# deixava a sangeur sem as telas de mesa que ela precisa para vender.
#
# O que o protege continua sendo a permissão de cada rota: o cargo padrão
# "Sangeur" tem só `sangi`, então ele não abre dia, não apura rake e não mexe
# em configuração — `require_permission` recusa antes de chegar no serviço.
_cash_game = [Depends(require_module("cash"))]
# Bar: mesma guarda de entitlement. Sangeur não opera o bar (só `sangi`),
# e require_permission já recusa antes de chegar no serviço.
_bar = [Depends(require_module("bar"))]

settings = get_settings()

app = FastAPI(
    title="Torneios Poker API",
    description="API para gerenciamento de torneios de poker",
    version="2.0.0"
)


@app.on_event("startup")
def _aquecer_pool_de_conexoes():
    """Mantém conexões com o Supabase abertas entre uma venda e outra (ver
    `iniciar_aquecimento`). Só em produção: os testes sobem o app com
    TestClient e não podem fazer chamadas de rede."""
    if settings.environment == "production":
        iniciar_aquecimento()


class CatchAllExceptionMiddleware(BaseHTTPMiddleware):
    """Last-resort handler for exceptions that aren't caught by a router or a
    registered @app.exception_handler.

    Without this, an unhandled exception is caught by Starlette's
    ServerErrorMiddleware, which sits OUTSIDE the CORS middleware — so the 500
    response carries no `Access-Control-Allow-Origin` header and the browser
    reports it as a generic "Network Error" instead of the real failure.

    By catching here (inside CORS, which must remain the outermost middleware),
    the JSON 500 response travels back out through CORSMiddleware and gets the
    proper CORS headers, so the frontend sees the actual error message.
    """

    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:  # noqa: BLE001 - intentional catch-all
            logger.exception(
                "Unhandled exception on %s %s", request.method, request.url.path
            )
            return JSONResponse(
                status_code=500,
                content={
                    "detail": f"Internal server error: {type(exc).__name__}: {exc}"
                },
            )


# IMPORTANT: middleware ordering. Starlette applies middleware outermost-first
# in the order they are added LAST-added-is-outermost. CORS must stay the
# OUTERMOST middleware so that responses produced by the catch-all below still
# pass back through it and receive CORS headers. Therefore the catch-all is
# added BEFORE CORS here.
class SupabaseUserContextMiddleware(BaseHTTPMiddleware):
    """Coloca o JWT da request no contexto para as queries rodarem COMO O USUÁRIO.

    É isso que faz o RLS (Fase 3) valer também para o backend: sem este passo,
    tudo rodaria com a service_role, que ignora RLS, e o isolamento entre
    organizações dependeria de acertar o filtro em cada query.

    Não valida o token — quem valida é o `verify_token` das rotas protegidas.
    Um token inválido aqui simplesmente não enxerga nada (o Postgres rejeita).
    Rotas públicas (`/public/*`) seguem na service_role MESMO que venha um
    Authorization: o axios do app anexa o token do usuário logado em toda
    requisição, e um operador logado em OUTRA organização fazia o código da
    TV "não existir" (a busca rodava sob o RLS dele, que esconde o dia do
    clube dono do código). A TV do salão não faz login: o código é a credencial.
    """

    async def dispatch(self, request: Request, call_next):
        token = None
        if not request.url.path.startswith("/public/"):
            auth = request.headers.get("authorization") or ""
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip() or None

        ctx = set_request_jwt(token)
        # Memória das leituras repetidas DESTA requisição (app/database/memo.py).
        memo = abrir_memo()
        try:
            return await call_next(request)
        finally:
            fechar_memo(memo)
            reset_request_jwt(ctx)  # nunca vaza o token para a próxima request


# A linha do PERF_LOG. É lida por backend/scripts/resumo_perf_log.py — mudar o
# formato aqui sem mudar lá deixa o resumo da noite vazio (o teste pega).
FORMATO_DA_LINHA_PERF = "[perf] %s %-6s %-42s %6.0fms  %2d consultas%s"


class PerfLogMiddleware(BaseHTTPMiddleware):
    """Registra tempo e número de idas ao banco por requisição.

    O número de consultas é o que importa: daqui até o Supabase o RTT é de ~50ms,
    então uma requisição com sete consultas sequenciais custa um terço de segundo
    de pura espera, por mais rápido que o Postgres responda cada uma.

    Ligar com PERF_LOG=1. Fica de fora por padrão porque é ferramenta de
    diagnóstico: em produção seria uma linha por requisição que ninguém lê.
    """

    async def dispatch(self, request: Request, call_next):
        contador = start_query_counter()
        inicio = time.perf_counter()
        try:
            resposta = await call_next(request)
        finally:
            ms = (time.perf_counter() - inicio) * 1000
            n = len(contador)
            if ms >= 400 or n >= 6:
                marca = "  <-- LENTO"
            else:
                marca = ""
            # Com HORA: sem ela o log diz quanto cada requisição custou, mas
            # não com que frequência ela acontece — e numa tela que se atualiza
            # sozinha a frequência é metade da resposta.
            logger.info(
                FORMATO_DA_LINHA_PERF,
                time.strftime("%H:%M:%S"), request.method, request.url.path, ms, n, marca,
            )
        return resposta


app.add_middleware(SupabaseUserContextMiddleware)
if get_settings().perf_log:
    # Adicionado DEPOIS do de contexto => fica por fora dele, então mede a
    # requisição inteira, inclusive o tempo do próprio contexto.
    app.add_middleware(PerfLogMiddleware)
app.add_middleware(CatchAllExceptionMiddleware)

# Configure CORS (added last → outermost)
app.add_middleware(
    CORSMiddleware,
    # A landing é uma origem à parte (aceblind.net) do app (app.aceblind.net);
    # sem ela na lista, o POST do formulário público morre no preflight.
    allow_origins=[
        o for o in [
            settings.frontend_url,
            settings.landing_url,
            "http://localhost:3000",
            "http://localhost:3001",
        ] if o
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(stages.router)
app.include_router(tournaments.router)
app.include_router(tournament_days.router)
app.include_router(blinds.router)
app.include_router(blind_templates.router)
app.include_router(tables.router)
app.include_router(allocations.router)
app.include_router(table_clock.router, dependencies=_no_sangi)
app.include_router(rankings.router)
app.include_router(ranking_pontos.router, dependencies=_no_sangi)
app.include_router(players.router)
app.include_router(tournament_players.router)
app.include_router(transactions.router, dependencies=_no_sangi)
app.include_router(reports.router, dependencies=_no_sangi)
app.include_router(dashboard.router, dependencies=_no_sangi)
app.include_router(cash_register.router, dependencies=_no_sangi)
app.include_router(prize_allocations.router, dependencies=_no_sangi)
app.include_router(knockouts.router, dependencies=_no_sangi)
app.include_router(teams.router, dependencies=_no_sangi)
app.include_router(sponsors.router, dependencies=_no_sangi)
app.include_router(player_credits.router, dependencies=_no_sangi)
app.include_router(satellite_tickets.router, dependencies=_no_sangi)
app.include_router(staff.router)
app.include_router(activity_logs.router)
app.include_router(cashboxes.router, dependencies=_no_sangi)
# A consignação é do módulo de cash. Sem `forbid_permission("sangi")`: esta é
# justamente a tela da sangeur.
app.include_router(chip_consignments.router, dependencies=[Depends(require_module("cash"))])

# 2FA é de CONTA: não é permissão de cargo nem módulo contratado. Sem guarda
# nenhuma de propósito — barrar alguém aqui seria impedi-lo de proteger a
# própria conta, ou de recuperá-la depois de perder o aparelho.
app.include_router(mfa.router)
# Vídeos de suporte: cada pessoa guarda onde parou. Sem permissão nem módulo,
# como a tela de Suporte — e cada um só vê o próprio progresso (RLS).
app.include_router(support_videos.router)
app.include_router(sync.router)
app.include_router(public_tv.router)
# Resposta do jogador ao pedido de contatos (LGPD): pública, pelo token do e-mail.
app.include_router(public_consent.router)
app.include_router(leads.router)
# Esqueci-senha: público como o de leads; captcha e limite de envio próprios.
app.include_router(auth_public.router)
app.include_router(organizations.router)
app.include_router(loyalty.router)
app.include_router(expenses.router, dependencies=_no_sangi)
app.include_router(expenses.revenues_router, dependencies=_no_sangi)
app.include_router(cash_game.router, dependencies=_cash_game)
app.include_router(bar.router, dependencies=_bar)
# Fiado da casa: UMA conta do jogador para o clube inteiro (nasce no cash,
# recebe também no bar) — sem require_module único; cada rota exige a sua
# permissão (fiado.manage para gestão, operação de caixa para receber).
app.include_router(house_credit.router, dependencies=_no_sangi)


@app.exception_handler(httpx.LocalProtocolError)
@app.exception_handler(httpx.RemoteProtocolError)
@app.exception_handler(httpx.ConnectError)
@app.exception_handler(httpx.TimeoutException)
@app.exception_handler(httpx.PoolTimeout)
@app.exception_handler(httpx.WriteError)
@app.exception_handler(httpx.ReadError)
@app.exception_handler(httpx.NetworkError)
async def supabase_connection_error_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=503,
        content={"detail": "Database connection error. Please retry in a moment."},
    )


# Limites de plano (SaaS): as triggers do banco levantam
# "PLANO_LIMITE_*: <mensagem>" quando uma org tenta passar do limite do plano.
# Aqui traduzimos isso num 409 amigável — cobre criar usuário/torneio/mesa/
# cliente num único ponto, sem tocar em cada service. Handlers registrados
# rodam ANTES do CatchAll (são mais internos), então o 500 genérico não engole.
from typing import Optional as _Optional
try:
    from postgrest.exceptions import APIError as _PostgrestAPIError
except Exception:  # pragma: no cover - fallback entre versões do postgrest
    try:
        from postgrest import APIError as _PostgrestAPIError
    except Exception:
        _PostgrestAPIError = None


def _plan_limit_detail(exc) -> _Optional[str]:
    # Preferimos o campo `message` (limpo). str(exc) é o repr do dict do erro e
    # inclui o próprio `message` de novo — por isso fica por último e cortamos
    # qualquer "{...}" que venha grudado.
    for cand in (getattr(exc, "message", None), getattr(exc, "details", None), str(exc)):
        c = str(cand or "")
        if "PLANO_LIMITE_" not in c:
            continue
        frag = c[c.find("PLANO_LIMITE_"):].split("\n")[0]
        # remove o repr do dict, se veio junto (fallback via str(exc))
        for stop in ("  {", " {'", ' {"', "{'", '{"'):
            i = frag.find(stop)
            if i != -1:
                frag = frag[:i]
        # "PLANO_LIMITE_X: mensagem amigável" -> "mensagem amigável"
        friendly = frag.split(":", 1)[1] if ":" in frag else frag
        return friendly.strip().strip("'\"").strip()
    return None


if _PostgrestAPIError is not None:
    @app.exception_handler(_PostgrestAPIError)
    async def plan_limit_exception_handler(request: Request, exc):
        detail = _plan_limit_detail(exc)
        if detail:
            return JSONResponse(status_code=409, content={"detail": detail})
        # Não é limite de plano: mantém o 500 padrão (com CORS via middleware).
        logger.exception("Postgrest error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {type(exc).__name__}: {exc}"},
        )


@app.get("/")
def root():
    return {
        "message": "Torneios Poker API",
        "version": "2.0.0",
        "docs": "/docs"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
