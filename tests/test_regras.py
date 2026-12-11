"""Regras do programa: validade, ordem de consumo, recorte de dados, auditoria, LGPD, concorrência."""

import threading
import unittest

from fidelidade import motor
from fidelidade.ataques import novo_contexto
from fidelidade.modelo import Barrado


class TestNormalizacao(unittest.TestCase):
    def test_formatos_da_mesma_conta_viram_um(self):
        for variante in ("1170", "nº 0001170", "N 1170", "no. 1170", "001-170"):
            self.assertEqual(motor.normalizar_comprovante(variante), "1170", variante)

    def test_telefone_mascarado(self):
        self.assertEqual(motor.mascarar_telefone("00900000001"), "(**) *****-0001")
        self.assertEqual(motor.mascarar_telefone(None), "removido")


class TestCarimbos(unittest.TestCase):
    def setUp(self):
        self.c = novo_contexto()
        self.p = self.c.p

    def test_carimbo_vence_depois_da_validade(self):
        self.assertEqual(self.p.carteira(self.c.cliente("Bruno Teste"))["carimbos"], 6)
        # O carimbo mais antigo é de uma conta de 40 dias atrás. Ele vale até
        # completar a validade (150 dias): um dia antes ainda conta, no dia vence.
        falta = self.p.regras.validade_carimbo_dias - 40
        self.c.relogio.avancar(days=falta - 1)
        self.assertEqual(self.p.carteira(self.c.cliente("Bruno Teste"))["carimbos"], 6)
        self.c.relogio.avancar(days=1)
        self.assertEqual(self.p.carteira(self.c.cliente("Bruno Teste"))["carimbos"], 5)

    def test_resgate_usa_os_carimbos_mais_antigos(self):
        cod = self.p.gerar_codigo(self.c.cliente("Bruno Teste"), "B1")
        r = self.p.resgatar(self.c.equipe("atendente.centro"), cod.codigo, 80.0, True)
        usadas = [self.p.visitas[v].data_conta for v in r.visitas_usadas]
        sobra = [v for v in self.p.visitas.values()
                 if v.status == "confirmada" and v.consumida_por is None
                 and self.p.clientes[v.cliente_id].nome == "Bruno Teste"]
        self.assertEqual(len(sobra), 1)
        self.assertTrue(all(d < sobra[0].data_conta for d in usadas))

    def test_saldo_e_reconferido_na_hora_do_resgate(self):
        # Às 23:57 o cliente tem exatamente 5 carimbos e gera o código.
        # À meia-noite mais um vence (o de 33 dias atrás). O código ainda está
        # no prazo, mas o resgate tem que olhar o saldo de AGORA, não o da geração.
        vespera = self.p.regras.validade_carimbo_dias - 33 - 1
        self.c.relogio.avancar(days=vespera, hours=11, minutes=57)
        t = self.c.cliente("Bruno Teste")
        self.assertEqual(self.p.carteira(t)["carimbos"], 5)
        cod = self.p.gerar_codigo(t, "B1")
        self.c.relogio.avancar(minutes=4)
        self.assertLess(4, self.p.regras.codigo_validade_min)  # o código ainda vale
        with self.assertRaises(Barrado) as e:
            self.p.resgatar(self.c.equipe("atendente.centro"), cod.codigo, 80.0, True)
        self.assertEqual(e.exception.motivo, "saldo_insuficiente")

    def test_recusa_exige_motivo(self):
        t = self.c.equipe("atendente.centro")
        vid = self.p.fila_de_visitas(t)[0].id
        with self.assertRaises(Barrado) as e:
            self.p.recusar_visita(t, vid, "")
        self.assertEqual(e.exception.motivo, "motivo_invalido")
        self.p.recusar_visita(t, vid, "conta não localizada no caixa")
        self.assertEqual(self.p.visitas[vid].status, "recusada")

    def test_conta_recusada_nao_pode_ser_reenviada(self):
        t = self.c.equipe("atendente.centro")
        v = self.p.fila_de_visitas(t)[0]
        self.p.recusar_visita(t, v.id, "conta não localizada no caixa")
        with self.assertRaises(Barrado) as e:
            self.p.registrar_visita(self.c.cliente("Diego Modelo"), v.loja_id,
                                    v.comprovante, v.valor, v.data_conta)
        self.assertEqual(e.exception.motivo, "comprovante_repetido")


class TestRecorteDeDados(unittest.TestCase):
    def setUp(self):
        self.c = novo_contexto()
        self.p = self.c.p

    def test_equipe_nunca_ve_nascimento_hash_ou_telefone_inteiro(self):
        for login in ("atendente.centro", "gerente.norte", "gestao.rede"):
            for linha in self.p.listar_clientes(self.c.equipe(login)):
                self.assertEqual(set(linha), {"id", "nome", "telefone", "carimbos", "opt_in_marketing"})
                self.assertTrue(linha["telefone"].startswith("(**)"))

    def test_loja_so_ve_quem_passou_por_ela(self):
        norte = {x["nome"] for x in self.p.listar_clientes(self.c.equipe("atendente.norte"))}
        rede = {x["nome"] for x in self.p.listar_clientes(self.c.equipe("gestao.rede"))}
        self.assertNotIn("Diego Modelo", norte)        # Diego só foi ao Centro
        self.assertIn("Diego Modelo", rede)
        self.assertIn("Bruno Teste", norte)

    def test_fila_da_loja_e_recortada(self):
        self.assertEqual(len(self.p.fila_de_visitas(self.c.equipe("atendente.norte"))), 0)
        self.assertEqual(len(self.p.fila_de_visitas(self.c.equipe("atendente.centro"))), 1)

    def test_painel_do_gerente_e_da_propria_loja(self):
        self.assertEqual(self.p.painel(self.c.equipe("gerente.norte"))["escopo"], "Loja Norte")
        with self.assertRaises(Barrado) as e:
            self.p.painel(self.c.equipe("atendente.norte"))
        self.assertEqual(e.exception.motivo, "sem_permissao")

    def test_login_nao_diz_se_a_conta_existe(self):
        mensagens = set()
        for login in ("gerente.centro", "ninguem.com.esse.login"):
            with self.assertRaises(Barrado) as e:
                self.p.login_equipe(login, "senha-errada-aqui")
            mensagens.add(e.exception.mensagem)
        self.assertEqual(len(mensagens), 1)


class TestAuditoria(unittest.TestCase):
    def test_rastro_existe_e_nunca_guarda_segredo(self):
        c = novo_contexto()
        p = c.p
        gestao = c.equipe("gestao.rede")
        alvo = next(u for u in p.usuarios.values() if u.login == "atendente.centro")
        p.resetar_senha(gestao, alvo.id, "senha-temporaria-xyz")
        cod = p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
        p.resgatar(c.equipe("atendente.norte"), cod.codigo, 80.0, True)

        eventos = p.auditoria(gestao)
        acoes = {e.acao for e in eventos}
        self.assertTrue({"login", "registrar_visita", "confirmar_visita",
                         "resetar_senha", "resgatar"} <= acoes)
        texto = repr(eventos)
        segredos = ["senha-temporaria-xyz", alvo.senha_hash, cod.codigo, *p.sessoes.keys(),
                    *c.cen.senha_equipe.values()]
        for segredo in segredos:
            self.assertNotIn(segredo, texto)


class TestLGPD(unittest.TestCase):
    def test_exclusao_anonimiza_mas_preserva_numeros_da_rede(self):
        c = novo_contexto()
        p = c.p
        gestao = c.equipe("gestao.rede")
        antes = p.painel(gestao)["visitas_confirmadas"]
        t = c.cliente("Ana Exemplo")
        p.excluir_minha_conta(t)
        ana = next(x for x in p.clientes.values() if x.anonimizado)
        self.assertIsNone(ana.nome)
        self.assertIsNone(ana.telefone)
        self.assertIsNone(ana.senha_hash)
        self.assertEqual(p.painel(gestao)["visitas_confirmadas"], antes)
        with self.assertRaises(Barrado):
            p.carteira(t)  # sessão derrubada

    def test_marketing_e_opt_in_separado(self):
        c = novo_contexto()
        p = c.p
        token = p.cadastrar_cliente("Elisa Amostra", "(00) 90000-0005", "uma-senha-boa", True)
        self.assertFalse(p.exportar_meus_dados(token)["opt_in_marketing"])
        p.alterar_marketing(token, True)
        self.assertTrue(p.exportar_meus_dados(token)["opt_in_marketing"])


class TestConcorrencia(unittest.TestCase):
    def test_duas_lojas_ao_mesmo_tempo_um_resgate_so(self):
        c = novo_contexto()
        p = c.p
        cod = p.gerar_codigo(c.cliente("Bruno Teste"), "B1")
        tokens = [c.equipe("atendente.centro"), c.equipe("atendente.norte")] * 4
        largada = threading.Barrier(len(tokens))
        sucessos, barrados = [], []

        def tentar(token):
            largada.wait()
            try:
                sucessos.append(p.resgatar(token, cod.codigo, 80.0, True))
            except Barrado as e:
                barrados.append(e.motivo)

        threads = [threading.Thread(target=tentar, args=(t,)) for t in tokens]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(len(sucessos), 1)
        self.assertEqual(len(barrados), len(tokens) - 1)
        self.assertEqual(len(p.resgates), 1)


if __name__ == "__main__":
    unittest.main()
