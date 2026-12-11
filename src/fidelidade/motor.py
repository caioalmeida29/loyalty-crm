"""
Motor do programa de fidelidade: todas as regras num lugar só.

Princípios que valem para todo método público:
- A identidade vem SEMPRE da sessão (token), nunca de um id mandado pelo
  chamador. Um cliente não consegue agir "em nome" de outro trocando um número.
- Perfil e loja são reconferidos no estado atual a cada ação (acesso revogado
  cai na hora, não no próximo login).
- Toda ação que muda dado roda sob uma trava única: duas lojas tentando usar o
  mesmo código ao mesmo tempo resultam em exatamente um resgate.
- Ação sensível deixa rastro na auditoria, sem senha, hash ou token.
"""

from __future__ import annotations

import re
import secrets
import threading
import unicodedata
from datetime import date, datetime, timedelta

from . import senha as senhas
from .modelo import (
    PERFIS_EQUIPE,
    Barrado,
    Beneficio,
    Cliente,
    CodigoResgate,
    EventoAuditoria,
    Loja,
    Regras,
    Resgate,
    Sessao,
    UsuarioEquipe,
    Visita,
)
from .protecao import LimitadorTentativas, Relogio

# Quem pode fazer o quê. Loja (atendente/gerente) é ainda recortada pela unidade.
PERMISSOES = {
    "tratar_visita": {"atendente", "gerente", "franqueadora"},
    "resgatar": {"atendente", "gerente"},
    "cancelar_resgate": {"gerente"},
    "ver_clientes": {"atendente", "gerente", "franqueadora"},
    "ver_painel": {"gerente", "franqueadora"},
    "ver_auditoria": {"franqueadora"},
    "gerir_usuarios": {"franqueadora"},
}

MENSAGEM_LOGIN = "Login ou senha inválidos."


def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


def normalizar_comprovante(texto: str) -> str:
    """'nº 00.123-a' e 'N 123A' viram a mesma coisa: '123A'."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    limpo = re.sub(r"[^0-9A-Za-z]", "", sem_acento).upper()
    limpo = re.sub(r"^(NO|N)(?=\d)", "", limpo)
    return limpo.lstrip("0") or "0"


def mascarar_telefone(telefone: str | None) -> str:
    if not telefone:
        return "removido"
    return f"(**) *****-{telefone[-4:]}"


class Programa:
    def __init__(
        self,
        lojas: list[Loja],
        beneficios: list[Beneficio],
        regras: Regras | None = None,
        relogio: Relogio | None = None,
    ):
        self.regras = regras or Regras()
        self.relogio = relogio or Relogio()
        self.lojas = {l.id: l for l in lojas}
        self.beneficios = {b.id: b for b in beneficios}
        self.usuarios: dict[str, UsuarioEquipe] = {}
        self.clientes: dict[str, Cliente] = {}
        self.visitas: dict[str, Visita] = {}
        self.codigos: dict[str, CodigoResgate] = {}
        self.resgates: dict[str, Resgate] = {}
        self.sessoes: dict[str, Sessao] = {}
        self._auditoria: list[EventoAuditoria] = []
        self._impressoes: set[str] = set()
        self._trava = threading.Lock()
        self._seq = 0
        self.tentativas = LimitadorTentativas(
            self.relogio, self.regras.tentativas_max, self.regras.janela_tentativas_min
        )

    # ------------------------------------------------------------------ util
    def _novo_id(self, prefixo: str) -> str:
        self._seq += 1
        return f"{prefixo}{self._seq:04d}"

    def _auditar(self, ator_id: str, perfil: str, acao: str, alvo: str, **detalhe) -> None:
        self._auditoria.append(
            EventoAuditoria(self.relogio.agora(), ator_id, perfil, acao, alvo, detalhe)
        )

    def _abrir_sessao(self, tipo: str, dono_id: str) -> str:
        token = secrets.token_urlsafe(32)
        duracao = (
            timedelta(hours=self.regras.sessao_equipe_horas)
            if tipo == "equipe"
            else timedelta(days=self.regras.sessao_cliente_dias)
        )
        self.sessoes[token] = Sessao(token, tipo, dono_id, self.relogio.agora() + duracao)
        return token

    def _derrubar_sessoes(self, dono_id: str, exceto: str | None = None) -> int:
        alvo = [t for t, s in self.sessoes.items() if s.dono_id == dono_id and t != exceto]
        for t in alvo:
            del self.sessoes[t]
        return len(alvo)

    def _sessao(self, token: str | None, tipo: str) -> Sessao:
        s = self.sessoes.get(token or "")
        if s is None or s.tipo != tipo:
            raise Barrado("nao_autenticado", "Entre de novo para continuar.")
        if self.relogio.agora() >= s.expira_em:
            del self.sessoes[s.token]
            raise Barrado("nao_autenticado", "Sua sessão expirou. Entre de novo.")
        return s

    def _cliente_logado(self, token: str | None) -> Cliente:
        s = self._sessao(token, "cliente")
        cliente = self.clientes.get(s.dono_id)
        if cliente is None or cliente.anonimizado:
            raise Barrado("nao_autenticado", "Conta indisponível.")
        return cliente

    def _equipe_logada(self, token: str | None, permissao: str | None = None) -> UsuarioEquipe:
        s = self._sessao(token, "equipe")
        u = self.usuarios.get(s.dono_id)
        if u is None or not u.ativo:
            self._derrubar_sessoes(s.dono_id)
            raise Barrado("nao_autenticado", "Acesso revogado.")
        if permissao and u.perfil not in PERMISSOES[permissao]:
            raise Barrado("sem_permissao", "Seu perfil não tem acesso a esta ação.")
        return u

    def _exigir_loja(self, u: UsuarioEquipe, loja_id: str) -> None:
        """Atendente e gerente só agem na própria unidade, e ela precisa estar ativa."""
        if u.perfil != "franqueadora" and u.loja_id != loja_id:
            raise Barrado("fora_da_loja", "Isto pertence a outra unidade.")
        loja = self.lojas.get(loja_id)
        if loja is None or not loja.ativa:
            raise Barrado("loja_inativa", "Unidade fora do programa.")

    # ------------------------------------------------------------- carimbos
    def _carimbos_validos(self, cliente_id: str) -> list[Visita]:
        hoje = self.relogio.agora().date()
        validade = timedelta(days=self.regras.validade_carimbo_dias)
        validos = [
            v for v in self.visitas.values()
            if v.cliente_id == cliente_id
            and v.status == "confirmada"
            and v.consumida_por is None
            and v.data_conta + validade > hoje
        ]
        return sorted(validos, key=lambda v: (v.data_conta, v.id))  # mais antigo primeiro

    # ============================================================ EQUIPE
    def criar_usuario(self, token: str | None, login: str, nome: str, perfil: str,
                      loja_id: str | None, senha_inicial: str) -> UsuarioEquipe:
        with self._trava:
            gestor = self._equipe_logada(token, "gerir_usuarios")
            return self._criar_usuario(gestor, login, nome, perfil, loja_id, senha_inicial)

    def semear_usuario(self, login: str, nome: str, perfil: str, loja_id: str | None,
                       senha_inicial: str) -> UsuarioEquipe:
        """Carga inicial (antes de existir qualquer gestor logado)."""
        with self._trava:
            return self._criar_usuario(None, login, nome, perfil, loja_id, senha_inicial)

    def _criar_usuario(self, gestor, login, nome, perfil, loja_id, senha_inicial):
        login = (login or "").strip().lower()
        if perfil not in PERFIS_EQUIPE:
            raise Barrado("dado_invalido", "Perfil desconhecido.")
        if perfil == "franqueadora":
            loja_id = None
        elif loja_id not in self.lojas:
            raise Barrado("dado_invalido", "Unidade desconhecida.")
        if any(u.login == login for u in self.usuarios.values()):
            raise Barrado("dado_invalido", "Login já em uso.")
        problema = senhas.problema_de_forca(senha_inicial)
        if problema:
            raise Barrado("senha_fraca", problema)
        u = UsuarioEquipe(
            self._novo_id("U"), login, nome, perfil, loja_id,
            senhas.gerar_hash(senha_inicial, self.regras.iteracoes_hash),
        )
        self.usuarios[u.id] = u
        if gestor:
            self._auditar(gestor.id, gestor.perfil, "criar_usuario", u.id, perfil=perfil)
        return u

    def login_equipe(self, login: str, senha: str, origem: str = "desconhecida") -> str:
        login = (login or "").strip().lower()
        chaves = (f"login:{login}", f"origem:{origem}")
        with self._trava:
            if self.tentativas.bloqueado(*chaves):
                raise Barrado("bloqueado_tentativas",
                              "Muitas tentativas. Aguarde alguns minutos.")
            u = next((x for x in self.usuarios.values() if x.login == login), None)
            if u is None:
                ok = senhas.conferir_fantasma(senha, self.regras.iteracoes_hash)
            else:
                ok = senhas.conferir(senha, u.senha_hash) and u.ativo
            if not ok:
                self.tentativas.registrar_erro(*chaves)
                raise Barrado("credencial_invalida", MENSAGEM_LOGIN)
            self.tentativas.zerar(chaves[0])
            token = self._abrir_sessao("equipe", u.id)
            self._auditar(u.id, u.perfil, "login", u.id, origem=origem)
            return token

    def sair(self, token: str) -> None:
        with self._trava:
            self.sessoes.pop(token, None)

    def trocar_minha_senha(self, token: str, senha_atual: str, nova: str) -> None:
        with self._trava:
            u = self._equipe_logada(token)
            if not senhas.conferir(senha_atual, u.senha_hash):
                raise Barrado("credencial_invalida", "Senha atual não confere.")
            problema = senhas.problema_de_forca(nova)
            if problema:
                raise Barrado("senha_fraca", problema)
            u.senha_hash = senhas.gerar_hash(nova, self.regras.iteracoes_hash)
            derrubadas = self._derrubar_sessoes(u.id, exceto=token)
            self._auditar(u.id, u.perfil, "trocar_senha", u.id, sessoes_derrubadas=derrubadas)

    def resetar_senha(self, token: str, usuario_id: str, nova: str) -> None:
        with self._trava:
            gestor = self._equipe_logada(token, "gerir_usuarios")
            alvo = self.usuarios.get(usuario_id)
            if alvo is None:
                raise Barrado("dado_invalido", "Usuário não encontrado.")
            problema = senhas.problema_de_forca(nova)
            if problema:
                raise Barrado("senha_fraca", problema)
            alvo.senha_hash = senhas.gerar_hash(nova, self.regras.iteracoes_hash)
            derrubadas = self._derrubar_sessoes(alvo.id)
            self._auditar(gestor.id, gestor.perfil, "resetar_senha", alvo.id,
                          sessoes_derrubadas=derrubadas)

    def revogar_usuario(self, token: str, usuario_id: str) -> None:
        with self._trava:
            gestor = self._equipe_logada(token, "gerir_usuarios")
            if usuario_id == gestor.id:
                raise Barrado("dado_invalido", "Você não pode revogar o próprio acesso.")
            alvo = self.usuarios.get(usuario_id)
            if alvo is None:
                raise Barrado("dado_invalido", "Usuário não encontrado.")
            alvo.ativo = False
            self._derrubar_sessoes(alvo.id)
            self._auditar(gestor.id, gestor.perfil, "revogar_usuario", alvo.id)

    # ============================================================ CLIENTE
    def cadastrar_cliente(self, nome: str, telefone: str, senha: str,
                          aceite_termos: bool, opt_in_marketing: bool = False,
                          nascimento: date | None = None,
                          origem: str = "desconhecida") -> str:
        """Cria a conta e já devolve a sessão. Marketing é opt-in separado (LGPD)."""
        with self._trava:
            chave = f"cadastro:{origem}"
            if self.tentativas.bloqueado(chave):
                raise Barrado("bloqueado_tentativas", "Muitas tentativas. Aguarde alguns minutos.")
            if not aceite_termos:
                raise Barrado("consentimento", "É preciso aceitar os termos e a política de privacidade.")
            tel = so_digitos(telefone)
            if not (10 <= len(tel) <= 13):
                raise Barrado("dado_invalido", "Telefone inválido.")
            nome = (nome or "").strip()
            if not (2 <= len(nome) <= 80):
                raise Barrado("dado_invalido", "Informe seu nome.")
            problema = senhas.problema_de_forca(senha)
            if problema:
                raise Barrado("senha_fraca", problema)
            if any(c.telefone == tel for c in self.clientes.values()):
                # Conta como tentativa: quem varre números em massa trava rápido.
                self.tentativas.registrar_erro(chave)
                raise Barrado("cadastro_existente", "Este número já tem cadastro. Entre com sua senha.")
            c = Cliente(
                self._novo_id("C"), nome, tel, nascimento,
                senhas.gerar_hash(senha, self.regras.iteracoes_hash),
                self.relogio.agora(), opt_in_marketing,
            )
            self.clientes[c.id] = c
            return self._abrir_sessao("cliente", c.id)

    def login_cliente(self, telefone: str, senha: str, origem: str = "desconhecida") -> str:
        tel = so_digitos(telefone)
        chaves = (f"cliente:{tel}", f"origem:{origem}")
        with self._trava:
            if self.tentativas.bloqueado(*chaves):
                raise Barrado("bloqueado_tentativas", "Muitas tentativas. Aguarde alguns minutos.")
            c = next((x for x in self.clientes.values() if x.telefone == tel and tel), None)
            if c is None:
                ok = senhas.conferir_fantasma(senha, self.regras.iteracoes_hash)
            else:
                ok = senhas.conferir(senha, c.senha_hash)
            if not ok:
                self.tentativas.registrar_erro(*chaves)
                raise Barrado("credencial_invalida", MENSAGEM_LOGIN)
            self.tentativas.zerar(chaves[0])
            return self._abrir_sessao("cliente", c.id)

    def registrar_visita(self, token: str, loja_id: str, comprovante: str,
                         valor: float, data_conta: date) -> Visita:
        """O cliente informa a conta. A visita nasce pendente: só vira carimbo
        quando alguém da equipe daquela loja confirma."""
        with self._trava:
            c = self._cliente_logado(token)
            loja = self.lojas.get(loja_id)
            if loja is None or not loja.ativa:
                raise Barrado("loja_inativa", "Esta unidade não participa do programa.")
            hoje = self.relogio.agora().date()
            if data_conta > hoje:
                raise Barrado("data_futura", "A data da conta está no futuro.")
            if (hoje - data_conta).days > self.regras.janela_comprovante_dias:
                raise Barrado("comprovante_vencido",
                              f"Só valem contas dos últimos {self.regras.janela_comprovante_dias} dias.")
            if valor < self.regras.consumo_minimo:
                raise Barrado("consumo_minimo",
                              f"A visita conta a partir de R$ {self.regras.consumo_minimo:.0f}.")
            numero = normalizar_comprovante(comprovante)
            if numero == "0":
                raise Barrado("dado_invalido", "Informe o número da conta.")
            impressao = f"{loja_id}|{data_conta.isoformat()}|{numero}"
            if impressao in self._impressoes:
                raise Barrado("comprovante_repetido", "Esta conta já foi registrada.")
            mesmo_dia = [
                v for v in self.visitas.values()
                if v.cliente_id == c.id and v.data_conta == data_conta and v.status != "recusada"
            ]
            if len(mesmo_dia) >= self.regras.carimbos_por_dia:
                raise Barrado("limite_diario", "Você já registrou uma visita neste dia.")
            v = Visita(self._novo_id("V"), c.id, loja_id, comprovante.strip(),
                       impressao, round(float(valor), 2), data_conta)
            self.visitas[v.id] = v
            self._impressoes.add(impressao)  # reservada mesmo se for recusada depois
            self._auditar(c.id, "cliente", "registrar_visita", v.id, loja=loja_id)
            return v

    def carteira(self, token: str) -> dict:
        c = self._cliente_logado(token)
        validos = self._carimbos_validos(c.id)
        hoje = self.relogio.agora().date()
        prazo = timedelta(days=self.regras.validade_carimbo_dias)
        vencendo = [v for v in validos if (v.data_conta + prazo - hoje).days <= 30]
        return {
            "nome": c.nome,
            "carimbos": len(validos),
            "vencendo_em_30_dias": len(vencendo),
            "beneficios": [
                {"id": b.id, "titulo": b.titulo, "carimbos": b.carimbos,
                 "disponivel": len(validos) >= b.carimbos}
                for b in self.beneficios.values() if b.ativo
            ],
            "visitas": [
                {"id": v.id, "loja": self.lojas[v.loja_id].nome, "data": v.data_conta.isoformat(),
                 "valor": v.valor, "status": v.status}
                for v in sorted(self.visitas.values(), key=lambda x: x.data_conta, reverse=True)
                if v.cliente_id == c.id
            ],
        }

    def gerar_codigo(self, token: str, beneficio_id: str) -> CodigoResgate:
        with self._trava:
            c = self._cliente_logado(token)
            b = self.beneficios.get(beneficio_id)
            if b is None or not b.ativo:
                raise Barrado("dado_invalido", "Benefício indisponível.")
            if len(self._carimbos_validos(c.id)) < b.carimbos:
                raise Barrado("saldo_insuficiente", f"Faltam carimbos para {b.titulo}.")
            for cod in self.codigos.values():  # um código ativo por cliente+benefício
                if cod.cliente_id == c.id and cod.beneficio_id == b.id and cod.status == "ativo":
                    cod.status = "revogado"
            while True:
                numero = f"{secrets.randbelow(1_000_000):06d}"
                existente = self.codigos.get(numero)
                if existente is None or existente.status != "ativo":
                    break
            agora = self.relogio.agora()
            cod = CodigoResgate(numero, c.id, b.id, agora,
                                agora + timedelta(minutes=self.regras.codigo_validade_min))
            self.codigos[numero] = cod
            return cod

    def registrar_feedback(self, token: str, visita_id: str, nota: int, comentario: str = "") -> None:
        with self._trava:
            c = self._cliente_logado(token)
            v = self.visitas.get(visita_id)
            if v is None or v.cliente_id != c.id:
                raise Barrado("dado_invalido", "Visita não encontrada.")  # mesma resposta: não confirma que existe
            if v.status != "confirmada":
                raise Barrado("dado_invalido", "Só dá para avaliar uma visita confirmada.")
            if v.feedback is not None:
                raise Barrado("feedback_repetido", "Esta visita já foi avaliada.")
            if not isinstance(nota, int) or not 1 <= nota <= 5:
                raise Barrado("dado_invalido", "A nota vai de 1 a 5.")
            v.feedback = {"nota": nota, "comentario": (comentario or "").strip()[:500]}

    # LGPD ---------------------------------------------------------------
    def exportar_meus_dados(self, token: str) -> dict:
        c = self._cliente_logado(token)
        dados = self.carteira(token)
        dados.update({
            "telefone": c.telefone,
            "nascimento": c.nascimento.isoformat() if c.nascimento else None,
            "aceite_termos_em": c.aceite_termos_em.isoformat() if c.aceite_termos_em else None,
            "opt_in_marketing": c.opt_in_marketing,
        })
        return dados

    def alterar_marketing(self, token: str, aceita: bool) -> None:
        with self._trava:
            c = self._cliente_logado(token)
            c.opt_in_marketing = bool(aceita)
            self._auditar(c.id, "cliente", "marketing", c.id, aceita=bool(aceita))

    def excluir_minha_conta(self, token: str) -> None:
        """Apaga o que identifica a pessoa. Visitas ficam, anônimas, para os números da rede."""
        with self._trava:
            c = self._cliente_logado(token)
            c.nome = None
            c.telefone = None
            c.nascimento = None
            c.senha_hash = None
            c.opt_in_marketing = False
            c.anonimizado = True
            for cod in self.codigos.values():
                if cod.cliente_id == c.id and cod.status == "ativo":
                    cod.status = "revogado"
            self._derrubar_sessoes(c.id)
            self._auditar(c.id, "cliente", "excluir_conta", c.id)

    # ===================================================== OPERAÇÃO DA LOJA
    def fila_de_visitas(self, token: str) -> list[Visita]:
        u = self._equipe_logada(token, "tratar_visita")
        return [
            v for v in self.visitas.values()
            if v.status == "pendente" and (u.perfil == "franqueadora" or v.loja_id == u.loja_id)
        ]

    def confirmar_visita(self, token: str, visita_id: str) -> Visita:
        with self._trava:
            u = self._equipe_logada(token, "tratar_visita")
            v = self.visitas.get(visita_id)
            if v is None:
                raise Barrado("dado_invalido", "Visita não encontrada.")
            self._exigir_loja(u, v.loja_id)
            if v.status != "pendente":
                raise Barrado("visita_ja_tratada", "Esta visita já foi tratada.")
            v.status = "confirmada"
            v.tratada_por = u.id
            self._auditar(u.id, u.perfil, "confirmar_visita", v.id, loja=v.loja_id)
            return v

    def recusar_visita(self, token: str, visita_id: str, motivo: str) -> Visita:
        with self._trava:
            u = self._equipe_logada(token, "tratar_visita")
            v = self.visitas.get(visita_id)
            if v is None:
                raise Barrado("dado_invalido", "Visita não encontrada.")
            self._exigir_loja(u, v.loja_id)
            if v.status != "pendente":
                raise Barrado("visita_ja_tratada", "Esta visita já foi tratada.")
            motivo = (motivo or "").strip()
            if not 5 <= len(motivo) <= 300:
                raise Barrado("motivo_invalido", "Explique o motivo (5 a 300 caracteres).")
            v.status = "recusada"
            v.tratada_por = u.id
            v.motivo_recusa = motivo
            self._auditar(u.id, u.perfil, "recusar_visita", v.id, loja=v.loja_id)
            return v

    def resgatar(self, token: str, codigo: str, consumo: float, conferido: bool) -> Resgate:
        """A equipe digita o código que o cliente mostra. Tudo é reconferido aqui,
        no momento do resgate, dentro da trava."""
        with self._trava:
            u = self._equipe_logada(token, "resgatar")
            self._exigir_loja(u, u.loja_id)
            chave = f"codigo:{u.id}"
            if self.tentativas.bloqueado(chave):
                raise Barrado("bloqueado_tentativas", "Muitos códigos errados. Aguarde alguns minutos.")
            numero = so_digitos(codigo)
            cod = self.codigos.get(numero)
            if cod is None or cod.status != "ativo":
                self.tentativas.registrar_erro(chave)  # adivinhar código de 6 dígitos trava rápido
                raise Barrado("codigo_invalido", "Código inválido ou já utilizado.")
            if self.relogio.agora() >= cod.expira_em:
                cod.status = "revogado"
                raise Barrado("codigo_expirado", "Código expirado. Peça ao cliente para gerar outro.")
            if not conferido:
                raise Barrado("conferencia_pendente", "Confirme que conferiu a conta e o cliente.")
            if consumo < self.regras.consumo_minimo:
                raise Barrado("consumo_minimo",
                              f"O resgate exige consumo a partir de R$ {self.regras.consumo_minimo:.0f}.")
            cliente = self.clientes.get(cod.cliente_id)
            b = self.beneficios.get(cod.beneficio_id)
            if cliente is None or cliente.anonimizado or b is None or not b.ativo:
                cod.status = "revogado"
                raise Barrado("codigo_invalido", "Código inválido ou já utilizado.")
            validos = self._carimbos_validos(cliente.id)
            if len(validos) < b.carimbos:  # carimbo pode ter vencido desde a geração
                raise Barrado("saldo_insuficiente", "O cliente não tem mais carimbos suficientes.")
            r = Resgate(self._novo_id("R"), cliente.id, b.id, u.loja_id, u.id,
                        round(float(consumo), 2), self.relogio.agora())
            for v in validos[: b.carimbos]:
                v.consumida_por = r.id
                r.visitas_usadas.append(v.id)
            cod.status = "usado"
            self.resgates[r.id] = r
            self.tentativas.zerar(chave)
            self._auditar(u.id, u.perfil, "resgatar", r.id, loja=u.loja_id, beneficio=b.id)
            return r

    def cancelar_resgate(self, token: str, resgate_id: str, motivo: str) -> Resgate:
        with self._trava:
            u = self._equipe_logada(token, "cancelar_resgate")
            r = self.resgates.get(resgate_id)
            if r is None:
                raise Barrado("dado_invalido", "Resgate não encontrado.")
            self._exigir_loja(u, r.loja_id)
            if r.status != "confirmado":
                raise Barrado("dado_invalido", "Este resgate já foi cancelado.")
            motivo = (motivo or "").strip()
            if not 5 <= len(motivo) <= 500:
                raise Barrado("motivo_invalido", "Explique o motivo (5 a 500 caracteres).")
            r.status = "cancelado"
            r.motivo_cancelamento = motivo
            for vid in r.visitas_usadas:  # carimbos voltam; o histórico fica
                self.visitas[vid].consumida_por = None
            self._auditar(u.id, u.perfil, "cancelar_resgate", r.id, loja=r.loja_id)
            return r

    # ======================================================== LEITURAS
    def listar_clientes(self, token: str) -> list[dict]:
        """Visão recortada: loja vê só quem visitou a loja; ninguém da equipe vê
        nascimento, hash ou telefone inteiro."""
        u = self._equipe_logada(token, "ver_clientes")
        ids = {
            v.cliente_id for v in self.visitas.values()
            if u.perfil == "franqueadora" or v.loja_id == u.loja_id
        }
        if u.perfil == "franqueadora":
            ids |= set(self.clientes)
        saida = []
        for cid in sorted(ids):
            c = self.clientes[cid]
            if c.anonimizado:
                continue
            saida.append({
                "id": c.id,
                "nome": c.nome,
                "telefone": mascarar_telefone(c.telefone),
                "carimbos": len(self._carimbos_validos(c.id)),
                "opt_in_marketing": c.opt_in_marketing,
            })
        return saida

    def painel(self, token: str) -> dict:
        u = self._equipe_logada(token, "ver_painel")
        def na_rede(loja_id):
            return u.perfil == "franqueadora" or loja_id == u.loja_id
        visitas = [v for v in self.visitas.values() if na_rede(v.loja_id)]
        confirmadas = [v for v in visitas if v.status == "confirmada"]
        notas = [v.feedback["nota"] for v in confirmadas if v.feedback]
        por_cliente: dict[str, int] = {}
        for v in confirmadas:
            por_cliente[v.cliente_id] = por_cliente.get(v.cliente_id, 0) + 1
        return {
            "escopo": "rede" if u.perfil == "franqueadora" else self.lojas[u.loja_id].nome,
            "visitas_confirmadas": len(confirmadas),
            "visitas_pendentes": sum(v.status == "pendente" for v in visitas),
            "visitas_recusadas": sum(v.status == "recusada" for v in visitas),
            "clientes_ativos": len(por_cliente),
            "clientes_recorrentes": sum(n >= 2 for n in por_cliente.values()),
            "resgates": sum(r.status == "confirmado" and na_rede(r.loja_id)
                            for r in self.resgates.values()),
            "nota_media": round(sum(notas) / len(notas), 1) if notas else None,
        }

    def auditoria(self, token: str) -> list[EventoAuditoria]:
        self._equipe_logada(token, "ver_auditoria")
        return list(self._auditoria)
