// Bateria de ataques e contraprovas que roda no navegador.
// Cada caso usa um programa novo (sandbox): nada aqui mexe na demonstração.
(function () {
  "use strict";
  const { Programa, Barrado, somarDias, REGRAS: R } = window.Fidelidade;
  const reais = (v) => "R$ " + v.toFixed(2).replace(".", ",");
  const D = window.DADOS;

  function novoCtx(hashes) {
    const p = new Programa(D, hashes);
    const senhaEquipe = Object.fromEntries(D.equipe.map((u) => [u.login, u.senha]));
    const cli = Object.fromEntries(D.clientes.map((c) => [c.nome, c]));
    return {
      p,
      hoje: () => p.hoje(),
      dia: (n) => somarDias(p.hoje(), n),
      equipe: (login) => p.loginEquipe(login, senhaEquipe[login]),
      cliente: (nome) => p.loginCliente(cli[nome].telefone, cli[nome].senha),
      senhaEquipe
    };
  }

  async function engolir(fn) {
    try { await fn(); } catch (e) { if (!(e instanceof Barrado)) throw e; }
  }

  const CASOS = [
    // ------------------------------------------------------------ ataques
    { tipo: "ataque", esperado: "comprovante_repetido", nome: "Reaproveitar a conta de outra pessoa",
      explica: "Diego envia o número da conta que já deu carimbo para a Ana.",
      run: async (c) => c.p.registrarVisita(await c.cliente("Diego Modelo"), "L2", "2102", 77, c.dia(-1)) },
    { tipo: "ataque", esperado: "comprovante_repetido", nome: "Mesma conta com outra formatação",
      explica: "\"Nº 00-2102\" é a mesma conta \"2102\" depois de normalizada.",
      run: async (c) => c.p.registrarVisita(await c.cliente("Diego Modelo"), "L2", "Nº 00-2102", 77, c.dia(-1)) },
    { tipo: "ataque", esperado: "limite_diario", nome: "Duas visitas no mesmo dia",
      explica: "Um carimbo por dia na rede inteira, mesmo trocando de loja.",
      run: async (c) => {
        const t = await c.cliente("Ana Exemplo");
        c.p.registrarVisita(t, "L1", "1300", 70, c.hoje());
        c.p.registrarVisita(t, "L2", "2300", 70, c.hoje());
      } },
    { tipo: "ataque", esperado: "consumo_minimo", nome: "Conta abaixo do consumo mínimo",
      explica: `${reais(R.consumoMinimo - 0.01)} não conta: o mínimo é ${reais(R.consumoMinimo)}.`,
      run: async (c) => c.p.registrarVisita(await c.cliente("Ana Exemplo"), "L1", "1301", R.consumoMinimo - 0.01, c.hoje()) },
    { tipo: "ataque", esperado: "comprovante_vencido", nome: "Conta antiga guardada na gaveta",
      explica: `Só valem contas dos últimos ${R.janelaComprovanteDias} dias.`,
      run: async (c) => c.p.registrarVisita(await c.cliente("Ana Exemplo"), "L1", "0800", 80, c.dia(-(R.janelaComprovanteDias + 1))) },
    { tipo: "ataque", esperado: "fora_da_loja", nome: "Atendente confirma visita de outra loja",
      explica: "A Loja Norte tenta aprovar uma visita da Loja Centro.",
      run: async (c) => {
        const vid = c.p.fila(await c.equipe("gestao.rede"))[0].id;
        c.p.confirmarVisita(await c.equipe("atendente.norte"), vid);
      } },
    { tipo: "ataque", esperado: "nao_autenticado", nome: "Cliente confirma a própria visita",
      explica: "Sessão de cliente não abre ação de equipe.",
      run: async (c) => {
        const vid = c.p.fila(await c.equipe("gestao.rede"))[0].id;
        c.p.confirmarVisita(await c.cliente("Diego Modelo"), vid);
      } },
    { tipo: "ataque", esperado: "saldo_insuficiente", nome: "Gerar código sem carimbos",
      explica: "Ana tem 2 carimbos; a bebida pede 5.",
      run: async (c) => c.p.gerarCodigo(await c.cliente("Ana Exemplo"), "B1") },
    { tipo: "ataque", esperado: "codigo_invalido", nome: "Usar o mesmo código em duas lojas",
      explica: "O segundo uso encontra o código já consumido.",
      run: async (c) => {
        const cod = c.p.gerarCodigo(await c.cliente("Bruno Teste"), "B1");
        c.p.resgatar(await c.equipe("atendente.centro"), cod.codigo, 80, true);
        c.p.resgatar(await c.equipe("atendente.norte"), cod.codigo, 80, true);
      } },
    { tipo: "ataque", esperado: "codigo_expirado", nome: `Usar o código depois de ${R.codigoValidadeMin} minutos`,
      explica: "Print do código mandado para um amigo não serve depois.",
      run: async (c) => {
        const cod = c.p.gerarCodigo(await c.cliente("Bruno Teste"), "B1");
        const t = await c.equipe("atendente.centro");
        c.p.avancar(R.codigoValidadeMin + 1);
        c.p.resgatar(t, cod.codigo, 80, true);
      } },
    { tipo: "ataque", esperado: "bloqueado_tentativas", nome: "Adivinhar o código de resgate",
      explica: `${R.tentativasMax} códigos errados travam o balcão; até o certo fica barrado.`,
      run: async (c) => {
        const cod = c.p.gerarCodigo(await c.cliente("Bruno Teste"), "B1");
        const t = await c.equipe("atendente.centro");
        const errado = String((parseInt(cod.codigo, 10) + 1) % 1000000).padStart(6, "0");
        for (let i = 0; i < R.tentativasMax; i++) await engolir(() => c.p.resgatar(t, errado, 80, true));
        c.p.resgatar(t, cod.codigo, 80, true);
      } },
    { tipo: "ataque", esperado: "bloqueado_tentativas", nome: "Força bruta na senha da equipe",
      explica: `Depois de ${R.tentativasMax} erros, nem a senha certa entra por ${R.janelaTentativasMin} minutos.`,
      run: async (c) => {
        for (let i = 0; i < R.tentativasMax; i++) await engolir(() => c.p.loginEquipe("gerente.centro", "chute-" + i, "maquina-x"));
        await c.p.loginEquipe("gerente.centro", c.senhaEquipe["gerente.centro"], "maquina-y");
      } },
    { tipo: "ataque", esperado: "sem_permissao", nome: "Atendente cancela um resgate",
      explica: "Cancelar é só do gerente da unidade.",
      run: async (c) => {
        const cod = c.p.gerarCodigo(await c.cliente("Bruno Teste"), "B1");
        const t = await c.equipe("atendente.centro");
        const r = c.p.resgatar(t, cod.codigo, 80, true);
        c.p.cancelarResgate(t, r.id, "cliente desistiu");
      } },
    { tipo: "ataque", esperado: "sem_permissao", nome: "Gerente lê a auditoria da rede",
      explica: "O registro de quem fez o quê é só da gestão da rede.",
      run: async (c) => c.p.auditoria(await c.equipe("gerente.centro")) },
    { tipo: "ataque", esperado: "nao_autenticado", nome: "Sessão antiga depois do reset de senha",
      explica: "Resetou a senha, todas as sessões daquela pessoa caem.",
      run: async (c) => {
        const antiga = await c.equipe("atendente.centro");
        const alvo = c.p.usuarios.find((u) => u.login === "atendente.centro");
        await c.p.resetarSenha(await c.equipe("gestao.rede"), alvo.id, "nova-senha-provisoria");
        c.p.fila(antiga);
      } },
    { tipo: "ataque", esperado: "nao_autenticado", nome: "Acesso revogado com sessão aberta",
      explica: "Quem saiu da equipe perde o acesso na hora, não no próximo login.",
      run: async (c) => {
        const sessao = await c.equipe("atendente.norte");
        const alvo = c.p.usuarios.find((u) => u.login === "atendente.norte");
        c.p.revogarUsuario(await c.equipe("gestao.rede"), alvo.id);
        c.p.fila(sessao);
      } },
    { tipo: "ataque", esperado: "dado_invalido", nome: "Avaliar a visita de outro cliente",
      explica: "A resposta é a mesma de \"não existe\": não confirma nada.",
      run: async (c) => {
        const bruno = c.p.clientes.find((x) => x.nome === "Bruno Teste");
        const v = c.p.visitas.find((x) => x.clienteId === bruno.id && x.status === "confirmada");
        c.p.registrarFeedback(await c.cliente("Ana Exemplo"), v.id, 1, "avaliação falsa");
      } },
    // ---------------------------------------------------- contraprovas
    { tipo: "legitimo", esperado: "passa", nome: "Visita normal confirmada pela loja",
      explica: "Conta nova, valor acima do mínimo, loja certa: vira carimbo.",
      run: async (c) => {
        const t = await c.cliente("Ana Exemplo");
        const v = c.p.registrarVisita(t, "L1", "1400", 92, c.hoje());
        c.p.confirmarVisita(await c.equipe("atendente.centro"), v.id);
        if (c.p.carteira(t).carimbos !== 3) throw new Error("saldo errado");
      } },
    { tipo: "legitimo", esperado: "passa", nome: "Resgate em outra unidade da rede",
      explica: "O benefício vale em qualquer loja participante.",
      run: async (c) => {
        const cod = c.p.gerarCodigo(await c.cliente("Bruno Teste"), "B1");
        const r = c.p.resgatar(await c.equipe("atendente.norte"), cod.codigo, 75, true);
        if (r.visitasUsadas.length !== 5) throw new Error("consumo errado");
      } },
    { tipo: "legitimo", esperado: "passa", nome: "Gerente cancela e os carimbos voltam",
      explica: "O histórico fica; o cliente não perde o que tinha.",
      run: async (c) => {
        const t = await c.cliente("Bruno Teste");
        const cod = c.p.gerarCodigo(t, "B1");
        const r = c.p.resgatar(await c.equipe("atendente.centro"), cod.codigo, 75, true);
        c.p.cancelarResgate(await c.equipe("gerente.centro"), r.id, "lançado na conta errada");
        if (c.p.carteira(t).carimbos !== 6) throw new Error("carimbos não voltaram");
      } },
    { tipo: "legitimo", esperado: "passa", nome: "Errar a senha 3 vezes e depois acertar",
      explica: "A trava não pune quem só digitou errado.",
      run: async (c) => {
        for (let i = 0; i < 3; i++) await engolir(() => c.p.loginEquipe("gerente.centro", "errei-a-senha"));
        await c.p.loginEquipe("gerente.centro", c.senhaEquipe["gerente.centro"]);
      } },
    { tipo: "legitimo", esperado: "passa", nome: "Código vencido: gerar outro e resgatar",
      explica: "Expirar não custa nada ao cliente, só pede um código novo.",
      run: async (c) => {
        const t = await c.cliente("Bruno Teste");
        c.p.gerarCodigo(t, "B1");
        const balcao = await c.equipe("atendente.centro");
        c.p.avancar(R.codigoValidadeMin + 1);
        const novo = c.p.gerarCodigo(t, "B1");
        c.p.resgatar(balcao, novo.codigo, 80, true);
      } },
    { tipo: "legitimo", esperado: "passa", nome: "Gestão da rede confirma em qualquer loja",
      explica: "O recorte por loja vale para a operação, não para a gestão.",
      run: async (c) => {
        const g = await c.equipe("gestao.rede");
        c.p.confirmarVisita(g, c.p.fila(g)[0].id);
      } }
  ];

  async function rodarCaso(caso, hashes) {
    const ctx = novoCtx(hashes);
    try {
      await caso.run(ctx);
      return "passa";
    } catch (e) {
      if (e instanceof Barrado) return e.motivo;
      return "erro: " + e.message;
    }
  }

  window.Bateria = { CASOS, rodarCaso };
})();
