from pydantic import BaseModel, Field, field_validator
from typing import List, Optional
from datetime import datetime
from enum import Enum
from app.models.report import BuyTypeReportRow


class TournamentDayStatus(str, Enum):
    pending = "pending"
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class DayType(str, Enum):
    regular = "regular"      # Standalone day
    qualifying = "qualifying"  # Advances survivors to another day
    final = "final"          # Receives qualified players from other days


class BlindIncreaseType(str, Enum):
    double = "double"
    triple = "triple"
    one_half = "1.5x"
    two_x = "2x"
    three_x = "3x"


class AllocationType(str, Enum):
    automatic = "automatic"
    manual = "manual"


def _sem_imagem_embutida(v):
    """Imagem do telão é LINK (Storage do clube ou URL externa), nunca a imagem.

    Uma `data:` URL mora dentro da linha do dia, e o dia é lido a cada 3 s pelo
    relógio de cada tela aberta: uma logo de 400 KB (houve fundo de 2 MB)
    viajava junto em toda leitura. Só na ENTRADA (criar/editar): o modelo de
    leitura continua aceitando, para um dia antigo nunca virar erro ao abrir.
    """
    if isinstance(v, str) and v.lstrip()[:5].lower() == "data:":
        raise ValueError("Envie a imagem pelo upload: o dia guarda só o link dela.")
    return v


class TournamentDayBase(BaseModel):
    """Base model for tournament day with configuration"""
    tournament_id: str = Field(..., description="Parent tournament ID")
    day_name: str = Field(..., min_length=1, max_length=255, description="Display name (e.g., 'Dia 1A', 'Dia 1B', 'Dia Final')")
    day_number: int = Field(default=1, gt=0, description="Sequential number for ordering")

    # Day type for qualifying structure
    day_type: DayType = Field(default=DayType.regular, description="Type: regular, qualifying, or final")
    qualifies_to_day_id: Optional[str] = Field(None, description="For qualifying days, the day that survivors advance to")

    # Financial configuration
    buy_in: float = Field(..., ge=0)
    rebuy_amount: Optional[float] = Field(None, gt=0)
    addon_amount: Optional[float] = Field(None, gt=0)
    rake_percentage: float = Field(default=0, ge=0, le=100, description="Percentage that goes to house (0-100)")

    # Player limits
    max_players: int = Field(..., gt=0)

    # Chip configuration
    starting_chips: int = Field(default=10000, ge=0)
    rebuy_chips: int = Field(default=10000, ge=0)
    addon_chips: int = Field(default=10000, ge=0)

    # Blind structure
    blind_duration: int = Field(default=15, gt=0, description="Duration in minutes")
    initial_small_blind: int = Field(default=50, gt=0)
    initial_big_blind: int = Field(default=100, gt=0)
    blind_increase_type: BlindIncreaseType = Field(default=BlindIncreaseType.double)
    bb_ante_start_level: int = Field(default=3, gt=0, description="Level when BB ante starts")
    rebuy_level_limit: Optional[int] = Field(None, description="Max level for rebuys (NULL = unlimited)")

    # Break configuration
    break_interval: int = Field(default=60, gt=0, description="Minutes between breaks")
    break_duration: int = Field(default=10, gt=0, description="Break duration in minutes")

    # Allocation
    allocation_type: AllocationType = Field(default=AllocationType.automatic)
    allocation_mode: str = Field(default='balanced', description="Auto-allocation algorithm: balanced, sequential, or random_balanced")

    # Table lock
    tables_locked: bool = Field(default=False, description="When true, new buy-ins skip auto-allocation (players become alternates)")


    # Currency
    currency: str = Field(default='BRL', description="Currency code used in this day (BRL, USD, EUR, etc.)")

    # Date/time
    tournament_date: Optional[datetime] = None

    # Broadcast settings (per-day)
    broadcast_language: str = Field(default='pt-BR', description="Display language for broadcast screen (pt-BR, en, es)")
    # Cores: NULL = "padrão do app" (o telão decide; hoje dourado sobre marinho).
    # Sem default aqui de propósito — `create_tournament_day` grava TODOS os
    # campos do modelo, e um default fixo congelaria a paleta de cada dia na
    # cor da época em que ele foi criado (foi o que aconteceu com #d4af37).
    broadcast_bg_color: Optional[str] = Field(default=None)
    broadcast_bg_image_url: Optional[str] = Field(default=None)
    broadcast_display_name: Optional[str] = Field(default=None)
    broadcast_font_size: int = Field(default=100, ge=50, le=200)
    broadcast_prize_size: int = Field(default=100, ge=50, le=300, description="Font size % for prize ticker bar")
    broadcast_prizepool_label_color: Optional[str] = Field(default=None)
    broadcast_prizepool_value_color: Optional[str] = Field(default=None)
    broadcast_prizepool_size: int = Field(default=100, ge=50, le=300)
    # Per-element colors
    broadcast_timer_color: Optional[str] = Field(default=None)
    broadcast_title_color: Optional[str] = Field(default=None)
    broadcast_blinds_label_color: Optional[str] = Field(default=None)
    broadcast_blinds_value_color: Optional[str] = Field(default=None)
    broadcast_ante_label_color: Optional[str] = Field(default=None)
    broadcast_ante_value_color: Optional[str] = Field(default=None)
    broadcast_next_label_color: Optional[str] = Field(default=None)
    broadcast_next_value_color: Optional[str] = Field(default=None)
    broadcast_sidebar_label_color: Optional[str] = Field(default=None)
    broadcast_sidebar_value_color: Optional[str] = Field(default=None)
    broadcast_show_logo: bool = Field(default=True)
    # Logo DO CLUBE (canto direito do cabeçalho). É separada da logo do AceBlind,
    # à esquerda: o clube quer a marca dele no telão do salão sem perder a nossa.
    broadcast_club_logo_url: Optional[str] = Field(default=None, description="data: URL do upload ou URL externa da logo do clube")
    broadcast_show_club_logo: bool = Field(default=True)
    broadcast_club_logo_size: int = Field(default=100, ge=50, le=300, description="Tamanho da logo do clube em %, base 48px")
    broadcast_show_title: bool = Field(default=True)
    broadcast_show_prizepool: bool = Field(default=True)
    broadcast_show_level: bool = Field(default=True)
    broadcast_show_players: bool = Field(default=True)
    broadcast_show_interval: bool = Field(default=True)
    broadcast_show_timer: bool = Field(default=True)
    broadcast_show_blinds: bool = Field(default=True)
    broadcast_show_ante: bool = Field(default=True)
    broadcast_show_next_blind: bool = Field(default=True)
    broadcast_show_prizes: bool = Field(default=True)
    broadcast_show_chipcount: bool = Field(default=True)
    broadcast_show_average: bool = Field(default=True)
    # Ligado por padrão desde 2026-10: o layout do cliente tem o tile
    # "Reentradas" fixo (migração broadcast_show_reentries_default_on).
    broadcast_show_reentries: bool = Field(default=True, description="Show re-entries (rebuys + add-ons) on the broadcast sidebar")
    broadcast_blind_alerts_enabled: bool = Field(default=True, description="Whether audio beeps fire 60s/30s/1s before a blind change")
    broadcast_prizes_layout: str = Field(default='bottom', description="Where the prize list renders: 'bottom' (scrolling ticker) or 'sidebar' (right column)")

    # Break screen settings (separate configurable layout shown during breaks)
    broadcast_break_layout: Optional[str] = Field(default='split')
    broadcast_break_bg_color: Optional[str] = Field(default=None)
    broadcast_break_bg_image_url: Optional[str] = Field(default=None)
    broadcast_break_youtube_url: Optional[str] = Field(default=None)
    broadcast_break_show_video: bool = Field(default=True)
    broadcast_break_video_muted: bool = Field(default=True, description="Whether the break-screen video plays muted")
    broadcast_break_show_next_level: bool = Field(default=True)
    broadcast_break_show_players: bool = Field(default=True)
    broadcast_break_show_chipcount: bool = Field(default=True)
    broadcast_break_show_average: bool = Field(default=True)
    broadcast_break_overlay_opacity: int = Field(default=70, ge=0, le=100)
    broadcast_break_font_size: int = Field(default=100, ge=50, le=300, description="Font size % for break screen info panel")
    broadcast_break_timer_color: Optional[str] = Field(default=None)
    broadcast_break_label_color: Optional[str] = Field(default=None)
    broadcast_break_value_color: Optional[str] = Field(default=None)
    broadcast_break_title_color: Optional[str] = Field(default=None)


class TournamentDayCreate(TournamentDayBase):
    """Model for creating a new tournament day"""

    @field_validator("broadcast_bg_image_url", "broadcast_club_logo_url", "broadcast_break_bg_image_url")
    @classmethod
    def _imagens_sao_links(cls, v):
        return _sem_imagem_embutida(v)


class TournamentDayUpdate(BaseModel):
    """Model for updating an existing tournament day"""
    day_name: Optional[str] = Field(None, min_length=1, max_length=255)
    day_number: Optional[int] = Field(None, gt=0)
    status: Optional[TournamentDayStatus] = None
    buy_in: Optional[float] = Field(None, ge=0)
    rebuy_amount: Optional[float] = Field(None, ge=0)
    addon_amount: Optional[float] = Field(None, ge=0)
    rake_percentage: Optional[float] = Field(None, ge=0, le=100)
    max_players: Optional[int] = Field(None, gt=0)
    starting_chips: Optional[int] = Field(None, ge=0)
    rebuy_chips: Optional[int] = Field(None, ge=0)
    addon_chips: Optional[int] = Field(None, ge=0)
    blind_duration: Optional[int] = Field(None, gt=0)
    initial_small_blind: Optional[int] = Field(None, gt=0)
    initial_big_blind: Optional[int] = Field(None, gt=0)
    blind_increase_type: Optional[BlindIncreaseType] = None
    bb_ante_start_level: Optional[int] = Field(None, gt=0)
    rebuy_level_limit: Optional[int] = None
    break_interval: Optional[int] = Field(None, gt=0)
    break_duration: Optional[int] = Field(None, gt=0)
    allocation_type: Optional[AllocationType] = None
    allocation_mode: Optional[str] = Field(None, description="Auto-allocation algorithm: balanced, sequential, or random_balanced")
    tables_locked: Optional[bool] = None
    # sales_blocked/sales_blocked_reason NÃO entram aqui de propósito: o PATCH
    # do dia só exige estar logado, e é justamente do operador de caixa que se
    # está tirando a permissão de vender — aceitar o campo por esta porta
    # lateral deixaria ele mesmo se reliberar. O toggle tem rota própria
    # (POST /tournament-days/{id}/sales-block), que exige CashboxService.can_admin.
    currency: Optional[str] = None
    tournament_date: Optional[datetime] = None
    day_type: Optional[DayType] = None
    qualifies_to_day_id: Optional[str] = None

    # Broadcast settings
    broadcast_language: Optional[str] = None
    broadcast_bg_color: Optional[str] = None
    broadcast_bg_image_url: Optional[str] = None
    broadcast_display_name: Optional[str] = None
    broadcast_font_size: Optional[int] = Field(None, ge=50, le=200)
    broadcast_prize_size: Optional[int] = Field(None, ge=50, le=300)
    broadcast_prizepool_label_color: Optional[str] = None
    broadcast_prizepool_value_color: Optional[str] = None
    broadcast_prizepool_size: Optional[int] = Field(None, ge=50, le=300)
    broadcast_timer_color: Optional[str] = None
    broadcast_title_color: Optional[str] = None
    broadcast_blinds_label_color: Optional[str] = None
    broadcast_blinds_value_color: Optional[str] = None
    broadcast_ante_label_color: Optional[str] = None
    broadcast_ante_value_color: Optional[str] = None
    broadcast_next_label_color: Optional[str] = None
    broadcast_next_value_color: Optional[str] = None
    broadcast_sidebar_label_color: Optional[str] = None
    broadcast_sidebar_value_color: Optional[str] = None
    broadcast_show_logo: Optional[bool] = None
    broadcast_club_logo_url: Optional[str] = None
    broadcast_show_club_logo: Optional[bool] = None
    broadcast_club_logo_size: Optional[int] = Field(None, ge=50, le=300)
    broadcast_show_title: Optional[bool] = None
    broadcast_show_prizepool: Optional[bool] = None
    broadcast_show_level: Optional[bool] = None
    broadcast_show_players: Optional[bool] = None
    broadcast_show_interval: Optional[bool] = None
    broadcast_show_timer: Optional[bool] = None
    broadcast_show_blinds: Optional[bool] = None
    broadcast_show_ante: Optional[bool] = None
    broadcast_show_next_blind: Optional[bool] = None
    broadcast_show_prizes: Optional[bool] = None
    broadcast_show_chipcount: Optional[bool] = None
    broadcast_show_average: Optional[bool] = None
    broadcast_show_reentries: Optional[bool] = None
    broadcast_blind_alerts_enabled: Optional[bool] = None
    broadcast_prizes_layout: Optional[str] = None

    # Break screen settings
    broadcast_break_layout: Optional[str] = None
    broadcast_break_bg_color: Optional[str] = None
    broadcast_break_bg_image_url: Optional[str] = None
    broadcast_break_youtube_url: Optional[str] = None
    broadcast_break_show_video: Optional[bool] = None
    broadcast_break_video_muted: Optional[bool] = None
    broadcast_break_show_next_level: Optional[bool] = None
    broadcast_break_show_players: Optional[bool] = None
    broadcast_break_show_chipcount: Optional[bool] = None
    broadcast_break_show_average: Optional[bool] = None
    broadcast_break_overlay_opacity: Optional[int] = Field(None, ge=0, le=100)
    broadcast_break_font_size: Optional[int] = Field(None, ge=50, le=300)
    broadcast_break_timer_color: Optional[str] = None
    broadcast_break_label_color: Optional[str] = None
    broadcast_break_value_color: Optional[str] = None
    broadcast_break_title_color: Optional[str] = None
    # Escurecimento (%) sobre a imagem de fundo do telão. 0..90: acima disso a
    # imagem some e o clube acha que o upload falhou.
    broadcast_bg_overlay: Optional[int] = Field(None, ge=0, le=90)
    # Divulgação na coluna da direita do telão: imagem, vídeo direto ou YouTube.
    broadcast_promo_url: Optional[str] = None
    broadcast_show_promo: Optional[bool] = None
    broadcast_promo_fit: Optional[str] = Field(None, pattern="^(contain|cover)$")
    # Meios de entrada (valores) abaixo dos blinds; tile "Entradas" com interruptor próprio.
    broadcast_show_buy_types: Optional[bool] = None
    broadcast_show_entries: Optional[bool] = None
    # Faixa animada "Jogador eliminado" na parte de baixo do telão.
    broadcast_show_eliminations: Optional[bool] = None
    # Garantido do torneio junto do prizepool.
    broadcast_show_guaranteed: Optional[bool] = None
    # Tamanho do título em %, separado da fonte geral.
    broadcast_title_size: Optional[int] = Field(None, ge=50, le=300)
    # Animação do nome no telão: none, shine (brilho), wave (onda), glow (halo).
    broadcast_title_animation: Optional[str] = Field(None, pattern="^(none|shine|wave|glow)$")

    @field_validator(
        "broadcast_bg_image_url", "broadcast_club_logo_url",
        "broadcast_break_bg_image_url", "broadcast_promo_url",
    )
    @classmethod
    def _imagens_sao_links(cls, v):
        return _sem_imagem_embutida(v)


class TournamentDay(TournamentDayBase):
    """Complete tournament day model with all fields"""
    id: str
    status: TournamentDayStatus = TournamentDayStatus.pending
    registered_players: int = 0
    # ENTRADA = buy-in. Quem recompra voltou ao torneio, nao entrou nele de
    # novo: um dia com 2 inscritos e 5 recompras tem 2 entradas, nao 7.
    total_entries: int = 0
    # Recompras + add-ons do dia, em campo proprio. O clube escolhe se exibe.
    total_reentries: int = 0
    prize_pool: float = 0.0
    start_time: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    # Timer control fields
    current_level: int = 1
    elapsed_time: int = 0
    is_paused: bool = False
    timer_started_at: Optional[datetime] = None
    manual_time_adjustment: int = 0

    # Elimination counter
    eliminations_count: int = 0

    # Bloqueio de vendas do DIA (trava operacional fina: encerrou o Dia 1A e o
    # 1B da mesma etapa continua vendendo). Declarado só aqui, e não em
    # TournamentDayBase, para que a CRIAÇÃO do dia não tente gravar a coluna
    # enquanto a migração não tiver rodado. Default False = nada bloqueado.
    sales_blocked: bool = False
    sales_blocked_reason: Optional[str] = None
    sales_blocked_at: Optional[datetime] = None
    sales_blocked_by: Optional[str] = None

    # Escurecimento da imagem de fundo do telão. Mesmo motivo do
    # sales_blocked: só na resposta/update, para a criação do dia não
    # depender da coluna existir.
    broadcast_bg_overlay: int = 45

    # Divulgação na coluna da direita do telão (mesmo motivo: só resposta e
    # update, para a criação do dia não depender das colunas existirem).
    broadcast_promo_url: Optional[str] = None
    broadcast_show_promo: bool = True
    broadcast_promo_fit: str = "contain"
    # Meios de entrada abaixo dos blinds (elemento novo: nasce desligado) e
    # o tile "Entradas" (nasce ligado, como sempre foi).
    broadcast_show_buy_types: bool = False
    broadcast_show_entries: bool = True
    # Faixa animada de jogador eliminado (pedido do NSOP): nasce desligada.
    broadcast_show_eliminations: bool = False
    # Garantido do torneio junto do prizepool: nasce desligado.
    broadcast_show_guaranteed: bool = False
    # Tamanho do título em % (50–300), multiplicado pela fonte geral.
    broadcast_title_size: int = 100
    # Animação do nome (pedido de cliente, 2026-12): nasce sem animação. Só
    # resposta e update; sem a migração a linha não traz o campo e vale 'none'.
    # Optional porque um NULL gravado à mão não pode derrubar a leitura do dia.
    broadcast_title_animation: Optional[str] = "none"

    class Config:
        from_attributes = True


class TournamentDayDeleteImpact(BaseModel):
    """O que a exclusão do DIA destrói, com número em cima.

    O dia é pai de inscrição e de venda igual ao torneio: as FKs para
    `tournament_days` são ON DELETE CASCADE, então apagar um dia leva junto os
    `tournament_players` daquele dia — e, com eles, as `transactions` daquelas
    inscrições. O caixa da etapa continua com o dinheiro somado, porque nada
    estorna: mesmo buraco da exclusão de torneio, uma camada abaixo.
    """
    day_id: str
    day_name: str
    tournament_id: str
    players: int = 0
    paying_players: int = 0
    entries: int = 0
    entries_amount: float = 0
    prizes: int = 0
    prizes_amount: float = 0
    cancelled_entries: int = 0
    blocked: bool = False


class TournamentDaySummary(BaseModel):
    """Tournament day with aggregated statistics"""
    id: str
    tournament_id: str
    day_name: str
    day_number: int
    status: TournamentDayStatus
    buy_in: float
    registered_players: int
    max_players: int
    prize_pool: float
    tournament_date: Optional[datetime]
    total_entries: int = 0
    total_buy_ins: int = 0
    total_rebuys: int = 0
    total_addons: int = 0
    created_at: datetime
    day_type: DayType = DayType.regular
    qualifies_to_day_id: Optional[str] = None

    # Timer control fields
    current_level: int = 1
    elapsed_time: int = 0
    is_paused: bool = False
    timer_started_at: Optional[datetime] = None
    manual_time_adjustment: int = 0

    class Config:
        from_attributes = True


class QualifyingDayStats(BaseModel):
    """Statistics for a single qualifying day"""
    day_id: str
    day_name: str
    day_number: int
    status: TournamentDayStatus

    # Player counts
    total_players: int = 0
    eliminated_players: int = 0
    qualified_players: int = 0

    # Entry counts
    total_buy_ins: int = 0
    total_rebuys: int = 0
    total_addons: int = 0
    total_entries: int = 0  # so buy-ins (recompra vai em total_rebuys)

    # Financial totals
    buy_in_amount: float = 0.0
    rebuy_amount: float = 0.0
    addon_amount: float = 0.0
    # Taxa (ex.: Bono Dealer): entra no total recebido, mas não é add-on.
    total_fees: int = 0
    fee_amount: float = 0.0
    total_collected: float = 0.0
    prize_pool: float = 0.0
    # Vendas por MEIO de entrada ("Buy-in", "Doble", "Bono Dealer"…), com
    # quantidade e valor de cada um — a categoria sozinha não diz qual foi.
    by_buy_type: List[BuyTypeReportRow] = []


class FinalDayAggregatedStats(BaseModel):
    """Aggregated statistics for a final day from all qualifying days"""
    final_day_id: str
    final_day_name: str

    # Players in final day
    total_qualified_players: int = 0
    direct_buy_in_players: int = 0
    total_players: int = 0

    # Aggregated from all qualifying days
    qualifying_days: list[QualifyingDayStats] = []

    # Total aggregated stats from all qualifying days
    total_qualifying_buy_ins: int = 0
    total_qualifying_rebuys: int = 0
    total_qualifying_addons: int = 0
    total_qualifying_entries: int = 0

    # Financial totals from all qualifying days
    total_qualifying_buy_in_amount: float = 0.0
    total_qualifying_rebuy_amount: float = 0.0
    total_qualifying_addon_amount: float = 0.0
    total_qualifying_fee_amount: float = 0.0
    total_qualifying_collected: float = 0.0
    # Todos os classificatórios somados, por meio de entrada.
    qualifying_by_buy_type: List[BuyTypeReportRow] = []
    total_qualifying_prize_pool: float = 0.0

    # Final day specific stats (direct buy-ins in final)
    final_day_buy_ins: int = 0
    final_day_rebuys: int = 0
    final_day_addons: int = 0
    final_day_collected: float = 0.0

    # Combined totals (qualifying + final day)
    combined_prize_pool: float = 0.0
    combined_total_collected: float = 0.0


# ================================================
# Timer Control Models
# ================================================

class TimerAdjustment(BaseModel):
    """Model for adjusting timer (add or subtract seconds)"""
    seconds: int = Field(..., description="Seconds to add (positive) or subtract (negative)")


class TimerStatus(BaseModel):
    """Current timer status for a tournament day"""
    day_id: str
    current_level: int = 1
    elapsed_time: int = 0  # Total elapsed time in seconds
    is_paused: bool = False
    timer_started_at: Optional[datetime] = None
    manual_time_adjustment: int = 0

    # Computed fields
    active_players: int = 0
    total_entries: int = 0

    class Config:
        from_attributes = True


class EliminationCountAdjust(BaseModel):
    """Adjust the eliminations counter (positive = add eliminations, negative = undo)"""
    count: int = Field(default=1, description="Number of eliminations to add (positive) or undo (negative)")
