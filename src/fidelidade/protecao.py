"""Relógio injetável e trava de tentativas (anti força bruta)."""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta


class Relogio:
    """Relógio real. Os testes usam RelogioFixo para controlar o tempo."""

    def agora(self) -> datetime:
        return datetime.now().replace(microsecond=0)


class RelogioFixo(Relogio):
    def __init__(self, inicio: datetime):
        self._agora = inicio

    def agora(self) -> datetime:
        return self._agora

    def definir(self, momento: datetime) -> None:
        self._agora = momento

    def avancar(self, **delta) -> None:
        self._agora += timedelta(**delta)


class LimitadorTentativas:
    """
    Conta erros por chave (ex.: "login:gerente.centro", "ip:10.0.0.7") numa janela
    deslizante. Ao atingir o máximo, a chave fica bloqueada até a janela passar,
    e o bloqueio vale até para a senha certa: senão o atacante só precisa
    continuar tentando até acertar.
    """

    def __init__(self, relogio: Relogio, maximo: int, janela_min: int):
        self.relogio = relogio
        self.maximo = maximo
        self.janela = timedelta(minutes=janela_min)
        self._erros: dict[str, deque] = defaultdict(deque)

    def _limpar_antigos(self, chave: str) -> None:
        limite = self.relogio.agora() - self.janela
        fila = self._erros[chave]
        while fila and fila[0] <= limite:
            fila.popleft()

    def bloqueado(self, *chaves: str) -> bool:
        for chave in chaves:
            self._limpar_antigos(chave)
            if len(self._erros[chave]) >= self.maximo:
                return True
        return False

    def registrar_erro(self, *chaves: str) -> None:
        for chave in chaves:
            self._erros[chave].append(self.relogio.agora())

    def zerar(self, chave: str) -> None:
        self._erros.pop(chave, None)
