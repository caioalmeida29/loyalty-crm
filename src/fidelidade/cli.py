"""
Linha de comando da demonstração.

Uso:
    python -m fidelidade             (dia a dia: visitas, carimbos, resgate)
    python -m fidelidade ataques     (bateria: ataques barrados e usos legítimos)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

from . import ataques
from .loader import DATA_PADRAO, login_cliente, login_equipe, montar, reproduzir_comprovantes
from .modelo import Barrado, Regras
from .protecao import RelogioFixo


def _brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def demo(data_dir: str) -> int:
    hoje = datetime.now().replace(second=0, microsecond=0)
    relogio = RelogioFixo(hoje - timedelta(days=60))
    cen = montar(data_dir, relogio, Regras(iteracoes_hash=20_000))
    linhas = reproduzir_comprovantes(cen, relogio, hoje, data_dir)
    p = cen.programa

    print("CLUBE CAFÉ EXEMPLO  |  demonstração com dados fictícios")
    print("=" * 72)
    print("\nComprovantes enviados pelos clientes")
    for l in linhas:
        marca = "x" if l["resultado"].startswith("barrada") else "+"
        loja = p.lojas[l["loja"]].nome
        print(f"  [{marca}] {l['cliente']:<15} {loja:<12} conta {l['comprovante']:<12}"
              f" {_brl(l['valor']):>10}  -> {l['resultado']}")
        if marca == "x":
            print(f"      ({l['observacao']})")

    print("\nCarteiras")
    for nome in cen.cliente_por_nome:
        cart = p.carteira(login_cliente(cen, nome))
        disponiveis = [b["titulo"] for b in cart["beneficios"] if b["disponivel"]]
        print(f"  {nome:<15} {cart['carimbos']:>2} carimbo(s)"
              + (f"  | pode resgatar: {', '.join(disponiveis)}" if disponiveis else ""))

    print("\nResgate")
    cod = p.gerar_codigo(login_cliente(cen, "Bruno Teste"), "B1")
    print(f"  Bruno Teste gera o código {cod.codigo} (vale {p.regras.codigo_validade_min} min)")
    r = p.resgatar(login_equipe(cen, "atendente.norte"), cod.codigo, 84.0, conferido=True)
    print(f"  Atendente Norte digita o código: resgate {r.id} confirmado,"
          f" {len(r.visitas_usadas)} carimbos usados")
    try:
        p.resgatar(login_equipe(cen, "atendente.centro"), cod.codigo, 84.0, conferido=True)
    except Barrado as e:
        print(f"  Atendente Centro tenta o mesmo código: barrado ({e.mensagem})")

    p.registrar_feedback(login_cliente(cen, "Ana Exemplo"),
                         next(v["id"] for v in p.carteira(cen.tokens_cliente["Ana Exemplo"])["visitas"]
                              if v["status"] == "confirmada"), 5, "Atendimento rápido.")
    p.registrar_feedback(login_cliente(cen, "Bruno Teste"),
                         next(v["id"] for v in p.carteira(cen.tokens_cliente["Bruno Teste"])["visitas"]
                              if v["status"] == "confirmada"), 4)

    gestao = login_equipe(cen, "gestao.rede")
    painel = p.painel(gestao)
    print("\nPainel da rede")
    for chave, valor in painel.items():
        print(f"  {chave.replace('_', ' '):<22} {'sem avaliações' if valor is None else valor}")
    print(f"\nEventos na auditoria: {len(p.auditoria(gestao))} (visível só para a gestão da rede)")
    return 0


def bateria() -> int:
    resultados = ataques.rodar()
    print("BATERIA DE ATAQUES E CONTRAPROVAS")
    print("=" * 72)
    for titulo, tipo in (("Ataques (têm que ser barrados)", "ataque"),
                         ("Usos legítimos (têm que passar)", "legitimo")):
        print(f"\n{titulo}")
        for r in resultados:
            if r.caso.tipo != tipo:
                continue
            selo = "OK  " if r.ok else "FALHOU"
            print(f"  [{selo}] {r.caso.nome:<48} {r.obtido}")
    falhas = [r for r in resultados if not r.ok]
    print(f"\n{len(resultados) - len(falhas)}/{len(resultados)} conforme o esperado.")
    return 1 if falhas else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Programa de fidelidade: motor de regras.")
    p.add_argument("modo", nargs="?", default="demo", choices=["demo", "ataques"])
    p.add_argument("--data", default=DATA_PADRAO, help="Pasta com os CSVs fictícios.")
    args = p.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    return bateria() if args.modo == "ataques" else demo(args.data)
