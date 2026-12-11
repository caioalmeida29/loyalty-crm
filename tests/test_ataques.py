"""A bateria inteira, e a prova de que ela consegue falhar."""

import unittest
from unittest import mock

from fidelidade import ataques, motor


class TestBateria(unittest.TestCase):
    def test_cada_caso_tem_o_resultado_esperado(self):
        for r in ataques.rodar():
            with self.subTest(caso=r.caso.nome):
                self.assertEqual(r.obtido, r.caso.esperado)

    def test_ha_ataques_e_contraprovas(self):
        tipos = {c.tipo for c in ataques.CASOS}
        self.assertEqual(tipos, {"ataque", "legitimo"})

    def test_contraprova_bateria_pega_defesa_desligada(self):
        # Sabota a normalização: cada conta vira um número único, como se não
        # houvesse checagem de reuso. A bateria TEM que acusar.
        contador = iter(range(10_000_000))
        with mock.patch.object(motor, "normalizar_comprovante",
                               side_effect=lambda _t: f"X{next(contador)}"):
            casos = [c for c in ataques.CASOS if c.esperado == "comprovante_repetido"]
            resultados = ataques.rodar(casos)
        self.assertTrue(resultados)
        self.assertTrue(all(not r.ok for r in resultados))


if __name__ == "__main__":
    unittest.main()
