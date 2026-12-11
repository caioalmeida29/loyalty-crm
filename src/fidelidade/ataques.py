"""
Bateria de ataques e contraprovas.

Cada caso roda num cenário novo e diz o que TEM que acontecer:
- "ataque":    tem que ser barrado, e pelo motivo certo;
- "legitimo":  tem que passar (prova que a defesa não trava o uso normal).

Uma checagem que nunca falha não prova nada. Por isso cada defesa tem, ao lado,
um uso legítimo parecido que precisa continuar funcionando.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from .loader import Cenario, login_cliente, login_equipe, montar, reproduzir_comprovantes
from .modelo import Barrado, Regras
from .protecao import RelogioFixo

HOJE = datetime(2026, 6, 15, 12, 0)
REGRAS_RAPIDAS = Regras(iteracoes_hash=2_000)  # hash mais leve só para a bateria rodar rápido


@dataclass
class Contexto:
    cen: Cenario
    relogio: RelogioFixo

    @property
    def p(self):
        return self.cen.programa

    def equipe(self, login: str) -> str:
        return login_equipe(self.cen, login)

    def cliente(self, nome: str) -> str:
        return login_cliente(self.cen, nome)

    @property
    def hoje(self):
        return self.relogio.agora().date()


def novo_contexto() -> Contexto:
    relogio = RelogioFixo(HOJE - timedelta(days=60))
    cen = montar(relogio=relogio, regras=REGRAS_RAPIDAS)
    reproduzir_comprovantes(cen, relogio, HOJE)
    return Contexto(cen, relogio)


@dataclass
class Caso:
    nome: str
    tipo: str              # ataque | legitimo
    esperado: str          # motivo do Barrado, ou "passa"
    executar: Callable[[Contexto], object]


# --------------------------------------------------------------- ataques
def _nota_reaproveitada(c):
    c.p.registrar_visita(c.cliente("Diego Modelo"), "L2", "2102", 77.0, c.hoje - timedelta(days=1))

def _nota_mascarada(c):
    c.p.registrar_visita(c.cliente("Diego Modelo"), "L2", "N° 00-2102", 77.0, c.hoje - timedelta(days=1))

def _duas_no_dia(c):
    t = c.cliente("Ana Exemplo")
    c.p.registrar_visita(t, "L1", "1300", 70.0, c.hoje)
    c.p.registrar_visita(t, "L2", "2300", 70.0, c.hoje)

def _abaixo_do_minimo(c):
    c.p.registrar_visita(c.cliente("Ana Exemplo"), "L1", "1301", REGRAS_RAPIDAS.consumo_minimo - 0.01, c.hoje)

def _data_futura(c):
    c.p.registrar_visita(c.cliente("Ana Exemplo"), "L1", "1302", 80.0, c.hoje + timedelta(days=1))

def _nota_velha(c):
    c.p.registrar_visita(c.cliente("Ana Exemplo"), "L1", "0800", 80.0, c.hoje - timedelta(days=REGRAS_RAPIDAS.janela_comprovante_dias + 1))

def _outra_loja_confirma(c):
    vid = c.p.fila_de_visitas(c.equipe("gestao.rede"))[0].id  # pendente na Loja Centro
    c.p.confirmar_visita(c.equipe("atendente.norte"), vid)

def _cliente_se_confirma(c):
    vid = c.p.fila_de_visitas(c.equipe("gestao.rede"))[0].id
    c.p.confirmar_visita(c.cliente("Diego Modelo"), vid)

def _confirmar_duas_vezes(c):
    t = c.equipe("atendente.centro")
    vid = c.p.fila_de_visitas(t)[0].id
    c.p.confirmar_visita(t, vid)
    c.p.confirmar_visita(t, vid)

def _codigo_sem_saldo(c):
    c.p.gerar_codigo(c.cliente("Ana Exemplo"), "B1")

def _codigo_duas_vezes(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    c.p.resgatar(c.equipe("atendente.centro"), cod.codigo, 80.0, True)
    c.p.resgatar(c.equipe("atendente.norte"), cod.codigo, 80.0, True)

def _codigo_expirado(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    c.relogio.avancar(minutes=REGRAS_RAPIDAS.codigo_validade_min + 1)
    c.p.resgatar(c.equipe("atendente.centro"), cod.codigo, 80.0, True)

def _codigo_antigo(c):
    t = c.cliente("Bruno Teste")
    antigo = c.p.gerar_codigo(t, "B1")
    c.p.gerar_codigo(t, "B1")
    c.p.resgatar(c.equipe("atendente.centro"), antigo.codigo, 80.0, True)

def _resgate_sem_conferir(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    c.p.resgatar(c.equipe("atendente.centro"), cod.codigo, 80.0, False)

def _adivinhar_codigo(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    t = c.equipe("atendente.centro")
    errado = f"{(int(cod.codigo) + 1) % 1_000_000:06d}"
    for _ in range(c.p.regras.tentativas_max):
        try:
            c.p.resgatar(t, errado, 80.0, True)
        except Barrado:
            pass
    c.p.resgatar(t, cod.codigo, 80.0, True)  # até o certo fica barrado durante o bloqueio

def _forca_bruta_login(c):
    for i in range(c.p.regras.tentativas_max):
        try:
            c.p.login_equipe("gerente.centro", f"chute-{i}", origem="maquina-x")
        except Barrado:
            pass
    c.p.login_equipe("gerente.centro", c.cen.senha_equipe["gerente.centro"], origem="maquina-y")

def _atendente_cancela(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    t = c.equipe("atendente.centro")
    r = c.p.resgatar(t, cod.codigo, 80.0, True)
    c.p.cancelar_resgate(t, r.id, "cliente desistiu")

def _gerente_le_auditoria(c):
    c.p.auditoria(c.equipe("gerente.centro"))

def _sessao_apos_reset(c):
    antiga = c.equipe("atendente.centro")
    gestao = c.equipe("gestao.rede")
    alvo = next(u for u in c.p.usuarios.values() if u.login == "atendente.centro")
    c.p.resetar_senha(gestao, alvo.id, "nova-senha-provisoria")
    c.p.fila_de_visitas(antiga)

def _acesso_revogado(c):
    sessao = c.equipe("atendente.norte")
    gestao = c.equipe("gestao.rede")
    alvo = next(u for u in c.p.usuarios.values() if u.login == "atendente.norte")
    c.p.revogar_usuario(gestao, alvo.id)
    c.p.fila_de_visitas(sessao)

def _token_inventado(c):
    c.p.carteira("token-que-alguem-inventou")

def _sessao_vencida(c):
    t = c.equipe("atendente.centro")
    c.relogio.avancar(hours=12, minutes=1)
    c.p.fila_de_visitas(t)

def _feedback_alheio(c):
    vid = next(v.id for v in c.p.visitas.values()
               if v.status == "confirmada" and c.p.clientes[v.cliente_id].nome == "Bruno Teste")
    c.p.registrar_feedback(c.cliente("Ana Exemplo"), vid, 1, "avaliação falsa")

def _senha_fraca(c):
    c.p.cadastrar_cliente("Elisa Amostra", "(00) 90000-0005", "12345678", aceite_termos=True)

def _sem_consentimento(c):
    c.p.cadastrar_cliente("Elisa Amostra", "(00) 90000-0005", "uma-senha-boa", aceite_termos=False)

def _varredura_de_cadastro(c):
    for _ in range(c.p.regras.tentativas_max):
        try:
            c.p.cadastrar_cliente("Robô", "(00) 90000-0001", "uma-senha-boa", True, origem="robo")
        except Barrado:
            pass
    c.p.cadastrar_cliente("Robô", "(00) 90000-0099", "uma-senha-boa", True, origem="robo")

def _criar_usuario_sem_ser_gestao(c):
    c.p.criar_usuario(c.equipe("gerente.centro"), "novo.caixa", "Novo Caixa",
                      "franqueadora", None, "uma-senha-boa")


# ------------------------------------------------------- usos legítimos
def _fluxo_normal(c):
    v = c.p.registrar_visita(c.cliente("Ana Exemplo"), "L1", "1400", 92.0, c.hoje)
    c.p.confirmar_visita(c.equipe("atendente.centro"), v.id)
    assert c.p.carteira(c.cliente("Ana Exemplo"))["carimbos"] == 3

def _gestao_confirma_qualquer_loja(c):
    vid = c.p.fila_de_visitas(c.equipe("gestao.rede"))[0].id
    c.p.confirmar_visita(c.equipe("gestao.rede"), vid)

def _resgate_em_outra_loja(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    r = c.p.resgatar(c.equipe("atendente.norte"), cod.codigo, 75.0, True)
    assert len(r.visitas_usadas) == 5
    assert c.p.carteira(c.cliente("Bruno Teste"))["carimbos"] == 1

def _cancelamento_devolve(c):
    cod = c.p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
    r = c.p.resgatar(c.equipe("atendente.centro"), cod.codigo, 75.0, True)
    c.p.cancelar_resgate(c.equipe("gerente.centro"), r.id, "lançado na conta errada")
    assert c.p.carteira(c.cliente("Bruno Teste"))["carimbos"] == 6

def _erra_e_acerta(c):
    for _ in range(3):
        try:
            c.p.login_equipe("gerente.centro", "errei-a-senha")
        except Barrado:
            pass
    c.p.login_equipe("gerente.centro", c.cen.senha_equipe["gerente.centro"])

def _troca_senha_segue_logado(c):
    t = c.equipe("gerente.norte")
    c.p.trocar_minha_senha(t, c.cen.senha_equipe["gerente.norte"], "minha-senha-nova-1")
    c.p.fila_de_visitas(t)

def _novo_codigo_apos_esperar(c):
    t = c.cliente("Bruno Teste")
    c.p.gerar_codigo(t, "B1")
    c.relogio.avancar(minutes=REGRAS_RAPIDAS.codigo_validade_min + 1)
    novo = c.p.gerar_codigo(t, "B1")
    c.p.resgatar(c.equipe("atendente.centro"), novo.codigo, 80.0, True)

def _lgpd_export_e_exclusao(c):
    t = c.cliente("Carla Fictícia")
    assert c.p.exportar_meus_dados(t)["telefone"] == "00900000003"
    c.p.excluir_minha_conta(t)
    nomes = [x["nome"] for x in c.p.listar_clientes(c.equipe("gestao.rede"))]
    assert "Carla Fictícia" not in nomes


CASOS: list[Caso] = [
    Caso("Reaproveitar a conta de outra pessoa", "ataque", "comprovante_repetido", _nota_reaproveitada),
    Caso("Mesma conta digitada com outra formatação", "ataque", "comprovante_repetido", _nota_mascarada),
    Caso("Duas visitas no mesmo dia", "ataque", "limite_diario", _duas_no_dia),
    Caso("Conta abaixo do consumo mínimo", "ataque", "consumo_minimo", _abaixo_do_minimo),
    Caso("Conta com data no futuro", "ataque", "data_futura", _data_futura),
    Caso("Conta antiga guardada na gaveta", "ataque", "comprovante_vencido", _nota_velha),
    Caso("Atendente confirma visita de outra loja", "ataque", "fora_da_loja", _outra_loja_confirma),
    Caso("Cliente tenta confirmar a própria visita", "ataque", "nao_autenticado", _cliente_se_confirma),
    Caso("Confirmar a mesma visita duas vezes", "ataque", "visita_ja_tratada", _confirmar_duas_vezes),
    Caso("Gerar código sem carimbos suficientes", "ataque", "saldo_insuficiente", _codigo_sem_saldo),
    Caso("Usar o mesmo código em duas lojas", "ataque", "codigo_invalido", _codigo_duas_vezes),
    Caso(f"Usar código depois de {REGRAS_RAPIDAS.codigo_validade_min} minutos", "ataque", "codigo_expirado", _codigo_expirado),
    Caso("Usar código antigo depois de gerar outro", "ataque", "codigo_invalido", _codigo_antigo),
    Caso("Resgatar sem conferir a conta", "ataque", "conferencia_pendente", _resgate_sem_conferir),
    Caso("Adivinhar código de resgate", "ataque", "bloqueado_tentativas", _adivinhar_codigo),
    Caso("Força bruta na senha da equipe", "ataque", "bloqueado_tentativas", _forca_bruta_login),
    Caso("Atendente cancela resgate", "ataque", "sem_permissao", _atendente_cancela),
    Caso("Gerente lê a auditoria da rede", "ataque", "sem_permissao", _gerente_le_auditoria),
    Caso("Gerente cria acesso de gestão", "ataque", "sem_permissao", _criar_usuario_sem_ser_gestao),
    Caso("Sessão antiga depois do reset de senha", "ataque", "nao_autenticado", _sessao_apos_reset),
    Caso("Acesso revogado com sessão aberta", "ataque", "nao_autenticado", _acesso_revogado),
    Caso("Token inventado", "ataque", "nao_autenticado", _token_inventado),
    Caso("Sessão da equipe depois de 12 horas", "ataque", "nao_autenticado", _sessao_vencida),
    Caso("Avaliar a visita de outro cliente", "ataque", "dado_invalido", _feedback_alheio),
    Caso("Cadastro com senha óbvia", "ataque", "senha_fraca", _senha_fraca),
    Caso("Cadastro sem aceitar os termos", "ataque", "consentimento", _sem_consentimento),
    Caso("Varrer números para descobrir quem é cliente", "ataque", "bloqueado_tentativas", _varredura_de_cadastro),
    Caso("Visita normal confirmada pela loja", "legitimo", "passa", _fluxo_normal),
    Caso("Gestão da rede confirma em qualquer loja", "legitimo", "passa", _gestao_confirma_qualquer_loja),
    Caso("Resgate em outra unidade da rede", "legitimo", "passa", _resgate_em_outra_loja),
    Caso("Gerente cancela e os carimbos voltam", "legitimo", "passa", _cancelamento_devolve),
    Caso("Errar a senha 3 vezes e depois acertar", "legitimo", "passa", _erra_e_acerta),
    Caso("Quem troca a senha segue logado no aparelho", "legitimo", "passa", _troca_senha_segue_logado),
    Caso("Código vencido: gerar outro e resgatar", "legitimo", "passa", _novo_codigo_apos_esperar),
    Caso("Cliente exporta e exclui os próprios dados", "legitimo", "passa", _lgpd_export_e_exclusao),
]


@dataclass
class Resultado:
    caso: Caso
    obtido: str
    ok: bool


def rodar(casos: list[Caso] | None = None) -> list[Resultado]:
    saida = []
    for caso in casos or CASOS:
        ctx = novo_contexto()
        try:
            caso.executar(ctx)
            obtido = "passa"
        except Barrado as e:
            obtido = e.motivo
        except AssertionError:
            obtido = "passou, mas o resultado veio errado"
        saida.append(Resultado(caso, obtido, obtido == caso.esperado))
    return saida
