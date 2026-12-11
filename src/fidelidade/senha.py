"""
Senha com hash (PBKDF2-SHA256, biblioteca padrão).

O que fica guardado nunca é a senha: é "algoritmo$iterações$sal$derivado".
Cada senha tem um sal aleatório próprio, então duas pessoas com a mesma senha
geram registros diferentes, e uma tabela pronta de senhas não serve para nada.
"""

from __future__ import annotations

import hashlib
import hmac
import os

ALGORITMO = "pbkdf2_sha256"
ITERACOES_PADRAO = 240_000
TAMANHO_MINIMO = 8

# Lista curta só para a demonstração. Em produção, uma lista grande de senhas
# vazadas cumpre esse papel.
SENHAS_OBVIAS = {
    "12345678", "123456789", "senha123", "password", "qwerty123",
    "11111111", "abcdefgh", "senha1234", "00000000",
}


def gerar_hash(senha: str, iteracoes: int = ITERACOES_PADRAO) -> str:
    sal = os.urandom(16)
    derivado = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, iteracoes)
    return f"{ALGORITMO}${iteracoes}${sal.hex()}${derivado.hex()}"


def conferir(senha: str, armazenado: str | None) -> bool:
    """Compara em tempo constante. Registro ausente ou malformado = falso."""
    if not armazenado:
        return False
    try:
        algoritmo, iteracoes, sal_hex, derivado_hex = armazenado.split("$")
        if algoritmo != ALGORITMO:
            return False
        calculado = hashlib.pbkdf2_hmac(
            "sha256", senha.encode("utf-8"), bytes.fromhex(sal_hex), int(iteracoes)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculado.hex(), derivado_hex)


def problema_de_forca(senha: str) -> str | None:
    """Devolve o motivo da recusa, ou None se a senha serve."""
    if len(senha) < TAMANHO_MINIMO:
        return f"A senha precisa ter pelo menos {TAMANHO_MINIMO} caracteres."
    if senha.lower() in SENHAS_OBVIAS:
        return "Essa senha é comum demais."
    if senha.isdigit():
        return "Use letras também, não só números."
    return None


# Hash de referência para gastar o mesmo tempo quando o login não existe.
# Sem isso, "usuário inexistente" responderia mais rápido e entregaria quem
# tem conta (enumeração por tempo de resposta).
_HASH_FANTASMA: dict[int, str] = {}


def conferir_fantasma(senha: str, iteracoes: int) -> bool:
    if iteracoes not in _HASH_FANTASMA:
        _HASH_FANTASMA[iteracoes] = gerar_hash("nao-existe-esta-conta", iteracoes)
    conferir(senha, _HASH_FANTASMA[iteracoes])
    return False
