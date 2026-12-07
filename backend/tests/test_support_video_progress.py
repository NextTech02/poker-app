"""Onde cada pessoa parou nos vídeos de suporte, guardado na conta.

As regras presas aqui:

- **Vale quem parou por último.** Um aparelho que ficou sem rede e manda um
  ponto velho mais tarde não passa por cima do ponto novo de outro aparelho.
- **"Assistido" só sobe.** Rever um pedaço não desfaz; um "terminei" atrasado
  ainda conta, sem trazer junto o ponto velho.
- **Relógio adiantado não manda.** A hora do aparelho é limitada à do servidor.
- **Sem a tabela, nada quebra.** Deploy antes da migração: ler devolve lista
  vazia e gravar não grava, e a tela segue com o navegador.
- **Cada um só vê o seu.**
"""
from datetime import datetime, timezone

import pytest

from app.models.support_video_progress import ProgressoDoVideo
from app.services import support_video_progress_service as modulo
from app.services.support_video_progress_service import SupportVideoProgressService as S
from tests.conftest import USUARIO_TESTE, FakeSupabase

ANA = "ana"
BETO = "beto"
TABELA = "support_video_progress"

AGORA = 1_800_000_000_000  # ms
MINUTO = 60_000


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _linha(usuario, video, posicao, quando, assistido=False, duracao=600, idioma="pt-BR"):
    return {
        "user_id": usuario,
        "video_id": video,
        "position_seconds": posicao,
        "duration_seconds": duracao,
        "language": idioma,
        "completed": assistido,
        "updated_at": _iso(quando),
    }


def _item(video, posicao, quando, assistido=False, duracao=600, idioma="pt-BR"):
    return ProgressoDoVideo(
        video_id=video, position=posicao, duration=duracao, language=idioma,
        completed=assistido, updated_at=quando,
    )


@pytest.fixture
def banco(monkeypatch):
    fake = FakeSupabase({TABELA: []})
    monkeypatch.setattr(modulo, "supabase", fake)
    return fake


def _do_banco(fake, usuario, video):
    linhas = [r for r in fake.store[TABELA] if r["user_id"] == usuario and r["video_id"] == video]
    assert len(linhas) <= 1, "a chave é (user_id, video_id): nunca duas linhas"
    return linhas[0] if linhas else None


# ── gravar ──────────────────────────────────────────────────────────────────

def test_primeiro_ponto_e_gravado_em_segundos_inteiros(banco):
    gravados = S.gravar(ANA, [_item("caixa-abrir", 125.7, AGORA - MINUTO, duracao=599.6)], agora_ms=AGORA)

    assert gravados == 1
    linha = _do_banco(banco, ANA, "caixa-abrir")
    assert linha["position_seconds"] == 125
    assert linha["duration_seconds"] == 600
    assert linha["language"] == "pt-BR"
    assert linha["completed"] is False
    assert linha["updated_at"] == _iso(AGORA - MINUTO)


def test_ponto_mais_novo_substitui_o_antigo(banco):
    banco.store[TABELA].append(_linha(ANA, "treinamento", 300, AGORA - 10 * MINUTO))

    assert S.gravar(ANA, [_item("treinamento", 1800, AGORA - MINUTO)], agora_ms=AGORA) == 1

    assert _do_banco(banco, ANA, "treinamento")["position_seconds"] == 1800


def test_ponto_atrasado_de_outro_aparelho_nao_volta_o_video(banco):
    # Ana parou em 30:00 no clube. O notebook de casa, que ficou sem rede, manda
    # agora o 5:00 de uma hora atrás.
    banco.store[TABELA].append(_linha(ANA, "treinamento", 1800, AGORA - MINUTO))

    assert S.gravar(ANA, [_item("treinamento", 300, AGORA - 60 * MINUTO)], agora_ms=AGORA) == 0

    linha = _do_banco(banco, ANA, "treinamento")
    assert linha["position_seconds"] == 1800
    assert linha["updated_at"] == _iso(AGORA - MINUTO)


def test_assistido_nao_volta_atras_ao_rever_um_pedaco(banco):
    banco.store[TABELA].append(_linha(ANA, "caixa-abrir", 0, AGORA - 10 * MINUTO, assistido=True))

    S.gravar(ANA, [_item("caixa-abrir", 40, AGORA - MINUTO)], agora_ms=AGORA)

    linha = _do_banco(banco, ANA, "caixa-abrir")
    assert linha["position_seconds"] == 40, "o ponto novo vale"
    assert linha["completed"] is True, "e o vídeo continua assistido"


def test_terminei_atrasado_conta_sem_trazer_o_ponto_velho(banco):
    banco.store[TABELA].append(_linha(ANA, "caixa-abrir", 40, AGORA - MINUTO))

    assert S.gravar(ANA, [_item("caixa-abrir", 0, AGORA - 30 * MINUTO, assistido=True)], agora_ms=AGORA) == 1

    linha = _do_banco(banco, ANA, "caixa-abrir")
    assert linha["completed"] is True
    assert linha["position_seconds"] == 40
    assert linha["updated_at"] == _iso(AGORA - MINUTO)


def test_reenvio_igual_nao_reescreve_quando_ja_esta_assistido(banco):
    banco.store[TABELA].append(_linha(ANA, "caixa-abrir", 0, AGORA - MINUTO, assistido=True))

    assert S.gravar(ANA, [_item("caixa-abrir", 0, AGORA - 30 * MINUTO, assistido=True)], agora_ms=AGORA) == 0


def test_relogio_adiantado_e_limitado_ao_do_servidor(banco):
    um_ano = 365 * 24 * 60 * MINUTO
    S.gravar(ANA, [_item("caixa-abrir", 90, AGORA + um_ano)], agora_ms=AGORA)
    assert _do_banco(banco, ANA, "caixa-abrir")["updated_at"] == _iso(AGORA)

    # Um minuto depois, outro aparelho com o relógio certo ainda consegue gravar.
    S.gravar(ANA, [_item("caixa-abrir", 200, AGORA + MINUTO)], agora_ms=AGORA + MINUTO)
    assert _do_banco(banco, ANA, "caixa-abrir")["position_seconds"] == 200


def test_sem_hora_do_aparelho_vale_a_do_servidor(banco):
    S.gravar(ANA, [ProgressoDoVideo(video_id="caixa-abrir", position=50)], agora_ms=AGORA)
    linha = _do_banco(banco, ANA, "caixa-abrir")
    assert linha["updated_at"] == _iso(AGORA)
    assert linha["duration_seconds"] == 0


def test_mesmo_video_duas_vezes_no_lote_fica_o_mais_novo(banco):
    S.gravar(ANA, [
        _item("caixa-abrir", 0, AGORA - 5 * MINUTO, assistido=True),
        _item("caixa-abrir", 30, AGORA - MINUTO),
        _item("caixa-abrir", 10, AGORA - 9 * MINUTO),
    ], agora_ms=AGORA)

    linha = _do_banco(banco, ANA, "caixa-abrir")
    assert linha["position_seconds"] == 30
    assert linha["completed"] is True


def test_lote_vazio_nao_vai_ao_banco(monkeypatch):
    class Explode:
        def table(self, *_):
            raise AssertionError("não devia consultar")

    monkeypatch.setattr(modulo, "supabase", Explode())
    assert S.gravar(ANA, []) == 0


def test_progresso_de_um_nao_mexe_no_do_outro(banco):
    banco.store[TABELA].append(_linha(BETO, "caixa-abrir", 500, AGORA - MINUTO))

    S.gravar(ANA, [_item("caixa-abrir", 20, AGORA - 30 * MINUTO)], agora_ms=AGORA)

    assert _do_banco(banco, BETO, "caixa-abrir")["position_seconds"] == 500
    assert _do_banco(banco, ANA, "caixa-abrir")["position_seconds"] == 20


# ── listar ──────────────────────────────────────────────────────────────────

def test_listar_devolve_so_o_da_pessoa_no_formato_da_tela(banco):
    banco.store[TABELA].extend([
        _linha(ANA, "caixa-abrir", 125, AGORA - MINUTO, idioma="es-ES"),
        _linha(ANA, "treinamento", 0, AGORA - 2 * MINUTO, assistido=True),
        _linha(BETO, "caixa-abrir", 999, AGORA),
    ])

    itens = sorted(S.listar(ANA), key=lambda i: i["video_id"])

    assert itens == [
        {"video_id": "caixa-abrir", "position": 125, "duration": 600, "language": "es-ES",
         "completed": False, "updated_at": AGORA - MINUTO},
        {"video_id": "treinamento", "position": 0, "duration": 600, "language": "pt-BR",
         "completed": True, "updated_at": AGORA - 2 * MINUTO},
    ]


def test_hora_do_postgrest_com_z_e_microssegundos(banco):
    linha = _linha(ANA, "caixa-abrir", 10, 0)
    linha["updated_at"] = "2027-01-15T08:00:00.123456Z"
    banco.store[TABELA].append(linha)

    esperado = int(datetime(2027, 1, 15, 8, 0, 0, 123456, tzinfo=timezone.utc).timestamp() * 1000)
    assert S.listar(ANA)[0]["updated_at"] == esperado


# ── deploy antes da migração ────────────────────────────────────────────────

class _SemATabela:
    """O PostgREST sem a tabela no cache de esquema."""

    class Erro(Exception):
        code = "PGRST205"
        message = "Could not find the table 'public.support_video_progress' in the schema cache"

    def table(self, *_):
        raise self.Erro(self.Erro.message)


class _BancoFora:
    def table(self, *_):
        raise RuntimeError("connection reset by peer")


def test_sem_a_tabela_listar_devolve_vazio(monkeypatch):
    monkeypatch.setattr(modulo, "supabase", _SemATabela())
    assert S.listar(ANA) == []


def test_sem_a_tabela_gravar_nao_grava_e_nao_quebra(monkeypatch):
    monkeypatch.setattr(modulo, "supabase", _SemATabela())
    assert S.gravar(ANA, [_item("caixa-abrir", 90, AGORA)], agora_ms=AGORA) == 0


def test_outro_erro_do_banco_nao_e_engolido(monkeypatch):
    monkeypatch.setattr(modulo, "supabase", _BancoFora())
    with pytest.raises(RuntimeError):
        S.listar(ANA)
    with pytest.raises(RuntimeError):
        S.gravar(ANA, [_item("caixa-abrir", 90, AGORA)], agora_ms=AGORA)


# ── rotas ───────────────────────────────────────────────────────────────────

def test_rota_le_e_grava_o_progresso_de_quem_esta_logado(client, banco):
    eu = USUARIO_TESTE["sub"]
    banco.store[TABELA].append(_linha(BETO, "caixa-abrir", 999, AGORA))

    resposta = client.put("/support/video-progress", json={"items": [
        {"video_id": "caixa-abrir", "position": 42, "duration": 600, "language": "pt-BR",
         "completed": False, "updated_at": 1_000},
    ]})
    assert resposta.status_code == 200
    assert resposta.json() == {"saved": 1}
    assert _do_banco(banco, eu, "caixa-abrir")["position_seconds"] == 42

    resposta = client.get("/support/video-progress")
    assert resposta.status_code == 200
    assert [(i["video_id"], i["position"]) for i in resposta.json()] == [("caixa-abrir", 42)]


def test_rota_aceita_duracao_nula_do_navegador(client, banco):
    # `NaN` vira `null` no JSON.stringify: um vídeo sem duração conhecida não
    # pode derrubar o lote inteiro.
    resposta = client.put("/support/video-progress", json={"items": [
        {"video_id": "caixa-abrir", "position": 42, "duration": None, "updated_at": 1_000},
    ]})
    assert resposta.status_code == 200


@pytest.mark.parametrize("item", [
    {"video_id": "", "position": 1},
    {"video_id": "x" * 101, "position": 1},
    {"video_id": "caixa-abrir", "position": -1},
    {"video_id": "caixa-abrir", "position": 86401},
    {"video_id": "caixa-abrir", "position": 1, "language": "x" * 11},
])
def test_rota_recusa_lixo(client, banco, item):
    assert client.put("/support/video-progress", json={"items": [item]}).status_code == 422


def test_rota_recusa_lote_grande_demais(client, banco):
    itens = [{"video_id": f"v{i}", "position": 10} for i in range(201)]
    assert client.put("/support/video-progress", json={"items": itens}).status_code == 422
