"""Carrega o cenário fictício de data/ e monta um Programa pronto para uso."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .modelo import Barrado, Beneficio, Loja, Regras
from .motor import Programa
from .protecao import Relogio, RelogioFixo

AQUI = os.path.dirname(os.path.abspath(__file__))
DATA_PADRAO = os.path.normpath(os.path.join(AQUI, "..", "..", "data"))


def _ler(caminho: str) -> list[dict]:
    with open(caminho, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@dataclass
class Cenario:
    programa: Programa
    senha_equipe: dict[str, str]            # login -> senha de demonstração
    cliente_por_nome: dict[str, dict]       # nome -> {"telefone", "senha"}
    tokens_cliente: dict[str, str] = field(default_factory=dict)


def montar(data_dir: str = DATA_PADRAO, relogio: Relogio | None = None,
           regras: Regras | None = None) -> Cenario:
    lojas = [Loja(r["id"], r["nome"], r["ativa"] == "sim")
             for r in _ler(os.path.join(data_dir, "lojas.csv"))]
    beneficios = [Beneficio(r["id"], r["titulo"], int(r["carimbos"]))
                  for r in _ler(os.path.join(data_dir, "beneficios.csv"))]
    p = Programa(lojas, beneficios, regras, relogio)

    senha_equipe = {}
    for r in _ler(os.path.join(data_dir, "equipe.csv")):
        p.semear_usuario(r["login"], r["nome"], r["perfil"], r["loja"] or None, r["senha_demo"])
        senha_equipe[r["login"]] = r["senha_demo"]

    cen = Cenario(p, senha_equipe, {})
    for r in _ler(os.path.join(data_dir, "clientes.csv")):
        token = p.cadastrar_cliente(r["nome"], r["telefone"], r["senha_demo"],
                                    aceite_termos=True, opt_in_marketing=r["marketing"] == "sim")
        cen.cliente_por_nome[r["nome"]] = {"telefone": r["telefone"], "senha": r["senha_demo"]}
        cen.tokens_cliente[r["nome"]] = token
    return cen


def login_equipe(cen: Cenario, login: str) -> str:
    return cen.programa.login_equipe(login, cen.senha_equipe[login], origem="demo")


def login_cliente(cen: Cenario, nome: str) -> str:
    dados = cen.cliente_por_nome[nome]
    token = cen.programa.login_cliente(dados["telefone"], dados["senha"], origem="demo")
    cen.tokens_cliente[nome] = token
    return token


def reproduzir_comprovantes(cen: Cenario, relogio: RelogioFixo, hoje: datetime,
                            data_dir: str = DATA_PADRAO) -> list[dict]:
    """Passa cada linha de comprovantes.csv pelo motor, em ordem, voltando o
    relógio para o dia em que o cliente registrou. As datas são relativas a
    `hoje`, então o cenário nunca "envelhece". Devolve o que aconteceu em cada
    linha (aceita, barrada e por quê)."""
    p = cen.programa
    gerente_da_loja = {"L1": "gerente.centro", "L2": "gerente.norte"}
    saida = []
    for r in _ler(os.path.join(data_dir, "comprovantes.csv")):
        relogio.definir(hoje - timedelta(days=int(r["registrado_ha_dias"])))
        data_conta = relogio.agora().date() - timedelta(days=int(r["idade_da_conta"]))
        linha = {"cliente": r["cliente"], "loja": r["loja"], "comprovante": r["comprovante"],
                 "valor": float(r["valor"]), "observacao": r["observacao"]}
        try:
            v = p.registrar_visita(login_cliente(cen, r["cliente"]), r["loja"], r["comprovante"],
                                   float(r["valor"]), data_conta)
            acao = r["acao_equipe"]
            if acao in ("confirmar", "recusar"):
                token = login_equipe(cen, gerente_da_loja[r["loja"]])
                if acao == "confirmar":
                    p.confirmar_visita(token, v.id)
                else:
                    p.recusar_visita(token, v.id, r["observacao"])
                p.sair(token)
            linha["resultado"] = v.status
        except Barrado as e:
            linha["resultado"] = f"barrada ({e.motivo})"
        saida.append(linha)
    relogio.definir(hoje)
    return saida
