"""Estruturas de dados do programa de fidelidade."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

PERFIS_EQUIPE = ("atendente", "gerente", "franqueadora")


class Barrado(Exception):
    """Ação recusada por uma regra. `motivo` é um código estável (para testes e log)."""

    def __init__(self, motivo: str, mensagem: str):
        super().__init__(mensagem)
        self.motivo = motivo
        self.mensagem = mensagem


@dataclass(frozen=True)
class Regras:
    consumo_minimo: float = 60.0          # R$ pagos para a visita contar e para resgatar
    validade_carimbo_dias: int = 180      # carimbo vence se o cliente some
    janela_comprovante_dias: int = 3      # conta mais velha que isso não vale
    carimbos_por_dia: int = 1             # por cliente, na rede inteira
    codigo_validade_min: int = 10         # código de resgate expira rápido
    sessao_equipe_horas: int = 12
    sessao_cliente_dias: int = 30
    tentativas_max: int = 8               # erros antes de bloquear
    janela_tentativas_min: int = 15
    iteracoes_hash: int = 240_000


@dataclass
class Loja:
    id: str
    nome: str
    ativa: bool = True


@dataclass
class Beneficio:
    id: str
    titulo: str
    carimbos: int
    ativo: bool = True


@dataclass
class UsuarioEquipe:
    id: str
    login: str
    nome: str
    perfil: str                 # atendente | gerente | franqueadora
    loja_id: str | None         # franqueadora não tem loja
    senha_hash: str
    ativo: bool = True


@dataclass
class Cliente:
    id: str
    nome: str | None
    telefone: str | None        # só dígitos
    nascimento: date | None
    senha_hash: str | None
    aceite_termos_em: datetime | None
    opt_in_marketing: bool = False
    anonimizado: bool = False


@dataclass
class Visita:
    id: str
    cliente_id: str
    loja_id: str
    comprovante: str            # número da conta/nota como o cliente informou
    impressao: str              # loja + data + número normalizados (anti-reuso)
    valor: float
    data_conta: date
    status: str = "pendente"    # pendente | confirmada | recusada
    tratada_por: str | None = None
    motivo_recusa: str | None = None
    consumida_por: str | None = None   # id do resgate que usou este carimbo
    feedback: dict | None = None


@dataclass
class CodigoResgate:
    codigo: str
    cliente_id: str
    beneficio_id: str
    criado_em: datetime
    expira_em: datetime
    status: str = "ativo"       # ativo | usado | revogado


@dataclass
class Resgate:
    id: str
    cliente_id: str
    beneficio_id: str
    loja_id: str
    ator_id: str
    consumo: float
    em: datetime
    visitas_usadas: list[str] = field(default_factory=list)
    status: str = "confirmado"  # confirmado | cancelado
    motivo_cancelamento: str | None = None


@dataclass
class Sessao:
    token: str
    tipo: str                   # cliente | equipe
    dono_id: str
    expira_em: datetime


@dataclass
class EventoAuditoria:
    em: datetime
    ator_id: str
    perfil: str
    acao: str
    alvo: str
    detalhe: dict = field(default_factory=dict)
