"""Senha com hash: o que fica guardado nunca permite recuperar a senha."""

import unittest

from fidelidade import senha


class TestSenha(unittest.TestCase):
    def test_hash_nao_contem_a_senha_e_confere(self):
        h = senha.gerar_hash("cafe-com-leite-42", iteracoes=2_000)
        self.assertNotIn("cafe-com-leite-42", h)
        self.assertTrue(h.startswith("pbkdf2_sha256$2000$"))
        self.assertTrue(senha.conferir("cafe-com-leite-42", h))
        self.assertFalse(senha.conferir("cafe-com-leite-43", h))

    def test_mesma_senha_gera_registros_diferentes(self):
        # Sal por senha: duas pessoas com a mesma senha não ficam com o mesmo registro.
        a = senha.gerar_hash("mesma-senha-boa", iteracoes=2_000)
        b = senha.gerar_hash("mesma-senha-boa", iteracoes=2_000)
        self.assertNotEqual(a, b)

    def test_registro_ausente_ou_malformado_nao_abre(self):
        for ruim in (None, "", "texto-puro", "md5$1$aa$bb", "pbkdf2_sha256$x$zz$yy"):
            self.assertFalse(senha.conferir("qualquer", ruim), ruim)

    def test_regras_de_forca(self):
        self.assertIsNotNone(senha.problema_de_forca("curta"))
        self.assertIsNotNone(senha.problema_de_forca("12345678"))
        self.assertIsNotNone(senha.problema_de_forca("98765432101"))  # só números
        self.assertIsNone(senha.problema_de_forca("uma-senha-boa"))


if __name__ == "__main__":
    unittest.main()
