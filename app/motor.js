// Motor de regras no navegador. Espelha src/fidelidade/motor.py (a referência
// testada). Aqui tudo roda em memória, para a demonstração funcionar offline;
// num sistema real estas checagens moram no servidor, nunca só na tela.
(function () {
  "use strict";

  const REGRAS = {
    consumoMinimo: 60,
    validadeCarimboDias: 180,
    janelaComprovanteDias: 3,
    carimbosPorDia: 1,
    codigoValidadeMin: 10,
    sessaoEquipeHoras: 12,
    sessaoClienteDias: 30,
    tentativasMax: 8,
    janelaTentativasMin: 15,
    iteracoes: 60000
  };

  const PERMISSOES = {
    tratar_visita: ["atendente", "gerente", "franqueadora"],
    resgatar: ["atendente", "gerente"],
    cancelar_resgate: ["gerente"],
    ver_clientes: ["atendente", "gerente", "franqueadora"],
    ver_painel: ["gerente", "franqueadora"],
    ver_auditoria: ["franqueadora"],
    gerir_usuarios: ["franqueadora"]
  };

  const MENSAGEM_LOGIN = "Login ou senha inválidos.";

  class Barrado extends Error {
    constructor(motivo, mensagem) {
      super(mensagem);
      this.motivo = motivo;
    }
  }

  // ------------------------------------------------------------- senha
  const enc = new TextEncoder();
  const hex = (buf) => Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
  const deHex = (s) => new Uint8Array(s.match(/.{2}/g).map((h) => parseInt(h, 16)));
  const temCripto = !!(window.crypto && window.crypto.subtle);

  async function derivar(senha, sal, iteracoes) {
    const chave = await crypto.subtle.importKey("raw", enc.encode(senha), "PBKDF2", false, ["deriveBits"]);
    return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: sal, iterations: iteracoes }, chave, 256));
  }

  function igualTempoConstante(a, b) {
    if (a.length !== b.length) return false;
    let dif = 0;
    for (let i = 0; i < a.length; i++) dif |= a.charCodeAt(i) ^ b.charCodeAt(i);
    return dif === 0;
  }

  const Senha = {
    async gerarHash(senha, iteracoes = REGRAS.iteracoes) {
      const sal = crypto.getRandomValues(new Uint8Array(16));
      return `pbkdf2_sha256$${iteracoes}$${hex(sal)}$${await derivar(senha, sal, iteracoes)}`;
    },
    async conferir(senha, armazenado) {
      if (!armazenado) return false;
      const partes = armazenado.split("$");
      if (partes.length !== 4 || partes[0] !== "pbkdf2_sha256") return false;
      const calculado = await derivar(senha, deHex(partes[2]), parseInt(partes[1], 10));
      return igualTempoConstante(calculado, partes[3]);
    },
    problemaDeForca(senha) {
      if (!senha || senha.length < 8) return "A senha precisa ter pelo menos 8 caracteres.";
      if (["12345678", "senha123", "password", "11111111", "qwerty123"].includes(senha.toLowerCase())) return "Essa senha é comum demais.";
      if (/^\d+$/.test(senha)) return "Use letras também, não só números.";
      return null;
    }
  };

  // ------------------------------------------------------------- datas
  const DIA = 86400000;
  function iso(d) {
    const z = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`;
  }
  function diasEntre(isoA, isoB) {
    const a = new Date(isoA + "T12:00:00"), b = new Date(isoB + "T12:00:00");
    return Math.round((b - a) / DIA);
  }
  function somarDias(isoData, n) {
    const d = new Date(isoData + "T12:00:00");
    d.setDate(d.getDate() + n);
    return iso(d);
  }

  function normalizarComprovante(texto) {
    let s = (texto || "").normalize("NFKD").replace(/[̀-ͯ]/g, "");
    s = s.replace(/[^0-9A-Za-z]/g, "").toUpperCase().replace(/^(NO|N)(?=\d)/, "");
    s = s.replace(/^0+/, "");
    return s || "0";
  }
  const soDigitos = (t) => String(t || "").replace(/\D/g, "");
  const mascararTelefone = (t) => (t ? `(**) *****-${t.slice(-4)}` : "removido");

  function token() {
    return hex(crypto.getRandomValues(new Uint8Array(24)));
  }

  // ------------------------------------------------------------- motor
  class Programa {
    constructor(dados, hashes) {
      this.regras = Object.assign({}, REGRAS);
      this.deslocamentoMs = 0;
      this.seq = 0;
      this.lojas = {};
      dados.lojas.forEach((l) => (this.lojas[l.id] = Object.assign({}, l)));
      this.beneficios = dados.beneficios.map((b) => Object.assign({ ativo: true }, b));
      this.usuarios = dados.equipe.map((u) => ({
        id: this.novoId("U"), login: u.login, nome: u.nome, perfil: u.perfil,
        lojaId: u.loja, senhaHash: hashes[u.login], ativo: true
      }));
      this.clientes = dados.clientes.map((c) => ({
        id: this.novoId("C"), nome: c.nome, telefone: c.telefone, senhaHash: hashes[c.telefone],
        marketing: c.marketing, anonimizado: false
      }));
      const hoje = this.hoje();
      this.visitas = dados.visitas.map((v) => {
        const cli = this.clientes.find((c) => c.nome === v.cliente);
        const data = somarDias(hoje, -v.diasAtras);
        return {
          id: this.novoId("V"), clienteId: cli.id, lojaId: v.loja, comprovante: v.comprovante,
          impressao: `${v.loja}|${data}|${normalizarComprovante(v.comprovante)}`,
          valor: v.valor, data, status: v.status, motivoRecusa: v.motivo || null,
          consumidaPor: null, feedback: v.nota ? { nota: v.nota, comentario: "" } : null
        };
      });
      this.impressoes = new Set(this.visitas.map((v) => v.impressao));
      this.codigos = {};
      this.resgates = [];
      this.sessoes = {};
      this.auditoriaLog = [];
      this.erros = {};
    }

    // util
    novoId(p) { this.seq += 1; return p + String(this.seq).padStart(4, "0"); }
    agora() { return new Date(Date.now() + this.deslocamentoMs); }
    hoje() { return iso(this.agora()); }
    avancar(minutos) { this.deslocamentoMs += minutos * 60000; }
    auditar(ator, perfil, acao, alvo, detalhe) {
      this.auditoriaLog.push({ em: this.agora().toISOString(), ator, perfil, acao, alvo, detalhe: detalhe || {} });
    }

    // trava de tentativas
    bloqueado(...chaves) {
      const limite = this.agora().getTime() - this.regras.janelaTentativasMin * 60000;
      return chaves.some((k) => {
        this.erros[k] = (this.erros[k] || []).filter((t) => t > limite);
        return this.erros[k].length >= this.regras.tentativasMax;
      });
    }
    registrarErro(...chaves) {
      const t = this.agora().getTime();
      chaves.forEach((k) => (this.erros[k] = (this.erros[k] || []).concat(t)));
    }

    // sessões
    abrirSessao(tipo, donoId) {
      const t = token();
      const duracao = tipo === "equipe" ? this.regras.sessaoEquipeHoras * 3600000 : this.regras.sessaoClienteDias * DIA;
      this.sessoes[t] = { tipo, donoId, expira: this.agora().getTime() + duracao };
      return t;
    }
    derrubarSessoes(donoId, exceto) {
      Object.keys(this.sessoes).forEach((t) => {
        if (this.sessoes[t].donoId === donoId && t !== exceto) delete this.sessoes[t];
      });
    }
    sessao(t, tipo) {
      const s = this.sessoes[t || ""];
      if (!s || s.tipo !== tipo) throw new Barrado("nao_autenticado", "Entre de novo para continuar.");
      if (this.agora().getTime() >= s.expira) {
        delete this.sessoes[t];
        throw new Barrado("nao_autenticado", "Sua sessão expirou. Entre de novo.");
      }
      return s;
    }
    clienteLogado(t) {
      const s = this.sessao(t, "cliente");
      const c = this.clientes.find((x) => x.id === s.donoId);
      if (!c || c.anonimizado) throw new Barrado("nao_autenticado", "Conta indisponível.");
      return c;
    }
    equipeLogada(t, permissao) {
      const s = this.sessao(t, "equipe");
      const u = this.usuarios.find((x) => x.id === s.donoId);
      if (!u || !u.ativo) {
        this.derrubarSessoes(s.donoId);
        throw new Barrado("nao_autenticado", "Acesso revogado.");
      }
      if (permissao && !PERMISSOES[permissao].includes(u.perfil)) {
        throw new Barrado("sem_permissao", "Seu perfil não tem acesso a esta ação.");
      }
      return u;
    }
    exigirLoja(u, lojaId) {
      if (u.perfil !== "franqueadora" && u.lojaId !== lojaId) throw new Barrado("fora_da_loja", "Isto pertence a outra unidade.");
      const loja = this.lojas[lojaId];
      if (!loja || !loja.ativa) throw new Barrado("loja_inativa", "Unidade fora do programa.");
    }
    carimbosValidos(clienteId) {
      const hoje = this.hoje();
      return this.visitas
        .filter((v) => v.clienteId === clienteId && v.status === "confirmada" && !v.consumidaPor &&
          diasEntre(v.data, hoje) < this.regras.validadeCarimboDias)
        .sort((a, b) => (a.data < b.data ? -1 : a.data > b.data ? 1 : a.id < b.id ? -1 : 1));
    }

    // logins (assíncronos por causa do hash)
    async loginEquipe(login, senha, origem = "navegador") {
      login = (login || "").trim().toLowerCase();
      const chaves = [`login:${login}`, `origem:${origem}`];
      if (this.bloqueado(...chaves)) throw new Barrado("bloqueado_tentativas", "Muitas tentativas. Aguarde alguns minutos.");
      const u = this.usuarios.find((x) => x.login === login);
      const ok = u ? (await Senha.conferir(senha, u.senhaHash)) && u.ativo : (await Senha.conferir(senha, FANTASMA), false);
      if (!ok) {
        this.registrarErro(...chaves);
        throw new Barrado("credencial_invalida", MENSAGEM_LOGIN);
      }
      delete this.erros[chaves[0]];
      const t = this.abrirSessao("equipe", u.id);
      this.auditar(u.id, u.perfil, "login", u.id, { origem });
      return t;
    }
    async loginCliente(telefone, senha, origem = "navegador") {
      const tel = soDigitos(telefone);
      const chaves = [`cliente:${tel}`, `origem:${origem}`];
      if (this.bloqueado(...chaves)) throw new Barrado("bloqueado_tentativas", "Muitas tentativas. Aguarde alguns minutos.");
      const c = this.clientes.find((x) => x.telefone === tel && tel);
      const ok = c ? await Senha.conferir(senha, c.senhaHash) : (await Senha.conferir(senha, FANTASMA), false);
      if (!ok) {
        this.registrarErro(...chaves);
        throw new Barrado("credencial_invalida", MENSAGEM_LOGIN);
      }
      delete this.erros[chaves[0]];
      return this.abrirSessao("cliente", c.id);
    }
    sair(t) { delete this.sessoes[t]; }

    async resetarSenha(t, usuarioId, nova) {
      const g = this.equipeLogada(t, "gerir_usuarios");
      const alvo = this.usuarios.find((u) => u.id === usuarioId);
      if (!alvo) throw new Barrado("dado_invalido", "Usuário não encontrado.");
      const p = Senha.problemaDeForca(nova);
      if (p) throw new Barrado("senha_fraca", p);
      alvo.senhaHash = await Senha.gerarHash(nova, this.regras.iteracoes);
      this.derrubarSessoes(alvo.id);
      this.auditar(g.id, g.perfil, "resetar_senha", alvo.id);
    }
    revogarUsuario(t, usuarioId) {
      const g = this.equipeLogada(t, "gerir_usuarios");
      if (usuarioId === g.id) throw new Barrado("dado_invalido", "Você não pode revogar o próprio acesso.");
      const alvo = this.usuarios.find((u) => u.id === usuarioId);
      alvo.ativo = false;
      this.derrubarSessoes(alvo.id);
      this.auditar(g.id, g.perfil, "revogar_usuario", alvo.id);
    }

    // cliente
    registrarVisita(t, lojaId, comprovante, valor, data) {
      const c = this.clienteLogado(t);
      const loja = this.lojas[lojaId];
      if (!loja || !loja.ativa) throw new Barrado("loja_inativa", "Esta unidade não participa do programa.");
      const hoje = this.hoje();
      const idade = diasEntre(data, hoje);
      if (idade < 0) throw new Barrado("data_futura", "A data da conta está no futuro.");
      if (idade > this.regras.janelaComprovanteDias) throw new Barrado("comprovante_vencido", `Só valem contas dos últimos ${this.regras.janelaComprovanteDias} dias.`);
      if (!(valor >= this.regras.consumoMinimo)) throw new Barrado("consumo_minimo", `A visita conta a partir de R$ ${this.regras.consumoMinimo}.`);
      const numero = normalizarComprovante(comprovante);
      if (numero === "0") throw new Barrado("dado_invalido", "Informe o número da conta.");
      const impressao = `${lojaId}|${data}|${numero}`;
      if (this.impressoes.has(impressao)) throw new Barrado("comprovante_repetido", "Esta conta já foi registrada.");
      const mesmoDia = this.visitas.filter((v) => v.clienteId === c.id && v.data === data && v.status !== "recusada");
      if (mesmoDia.length >= this.regras.carimbosPorDia) throw new Barrado("limite_diario", "Você já registrou uma visita neste dia.");
      const v = {
        id: this.novoId("V"), clienteId: c.id, lojaId, comprovante: String(comprovante).trim(), impressao,
        valor: Math.round(valor * 100) / 100, data, status: "pendente", motivoRecusa: null, consumidaPor: null, feedback: null
      };
      this.visitas.push(v);
      this.impressoes.add(impressao);
      this.auditar(c.id, "cliente", "registrar_visita", v.id, { loja: lojaId });
      return v;
    }
    carteira(t) {
      const c = this.clienteLogado(t);
      const validos = this.carimbosValidos(c.id);
      return {
        cliente: c,
        carimbos: validos.length,
        beneficios: this.beneficios.filter((b) => b.ativo).map((b) => Object.assign({ disponivel: validos.length >= b.carimbos }, b)),
        visitas: this.visitas.filter((v) => v.clienteId === c.id).sort((a, b) => (a.data < b.data ? 1 : -1)),
        codigos: Object.values(this.codigos).filter((x) => x.clienteId === c.id && x.status === "ativo")
      };
    }
    gerarCodigo(t, beneficioId) {
      const c = this.clienteLogado(t);
      const b = this.beneficios.find((x) => x.id === beneficioId && x.ativo);
      if (!b) throw new Barrado("dado_invalido", "Benefício indisponível.");
      if (this.carimbosValidos(c.id).length < b.carimbos) throw new Barrado("saldo_insuficiente", `Faltam carimbos para ${b.titulo}.`);
      Object.values(this.codigos).forEach((x) => {
        if (x.clienteId === c.id && x.beneficioId === b.id && x.status === "ativo") x.status = "revogado";
      });
      let numero;
      do {
        numero = String(crypto.getRandomValues(new Uint32Array(1))[0] % 1000000).padStart(6, "0");
      } while (this.codigos[numero] && this.codigos[numero].status === "ativo");
      const agora = this.agora().getTime();
      const cod = { codigo: numero, clienteId: c.id, beneficioId: b.id, expira: agora + this.regras.codigoValidadeMin * 60000, status: "ativo" };
      this.codigos[numero] = cod;
      return cod;
    }
    registrarFeedback(t, visitaId, nota, comentario) {
      const c = this.clienteLogado(t);
      const v = this.visitas.find((x) => x.id === visitaId);
      if (!v || v.clienteId !== c.id) throw new Barrado("dado_invalido", "Visita não encontrada.");
      if (v.status !== "confirmada") throw new Barrado("dado_invalido", "Só dá para avaliar uma visita confirmada.");
      if (v.feedback) throw new Barrado("feedback_repetido", "Esta visita já foi avaliada.");
      if (!(nota >= 1 && nota <= 5)) throw new Barrado("dado_invalido", "A nota vai de 1 a 5.");
      v.feedback = { nota, comentario: (comentario || "").slice(0, 500) };
    }
    exportarMeusDados(t) {
      const c = this.clienteLogado(t);
      return {
        nome: c.nome, telefone: c.telefone, opt_in_marketing: c.marketing,
        carimbos_validos: this.carimbosValidos(c.id).length,
        visitas: this.visitas.filter((v) => v.clienteId === c.id).map((v) => ({
          loja: this.lojas[v.lojaId].nome, data: v.data, valor: v.valor, status: v.status
        }))
      };
    }
    excluirMinhaConta(t) {
      const c = this.clienteLogado(t);
      Object.assign(c, { nome: null, telefone: null, senhaHash: null, marketing: false, anonimizado: true });
      Object.values(this.codigos).forEach((x) => { if (x.clienteId === c.id) x.status = "revogado"; });
      this.derrubarSessoes(c.id);
      this.auditar(c.id, "cliente", "excluir_conta", c.id);
    }

    // equipe
    fila(t) {
      const u = this.equipeLogada(t, "tratar_visita");
      return this.visitas.filter((v) => v.status === "pendente" && (u.perfil === "franqueadora" || v.lojaId === u.lojaId));
    }
    confirmarVisita(t, id) {
      const u = this.equipeLogada(t, "tratar_visita");
      const v = this.visitas.find((x) => x.id === id);
      if (!v) throw new Barrado("dado_invalido", "Visita não encontrada.");
      this.exigirLoja(u, v.lojaId);
      if (v.status !== "pendente") throw new Barrado("visita_ja_tratada", "Esta visita já foi tratada.");
      v.status = "confirmada";
      this.auditar(u.id, u.perfil, "confirmar_visita", v.id, { loja: v.lojaId });
      return v;
    }
    recusarVisita(t, id, motivo) {
      const u = this.equipeLogada(t, "tratar_visita");
      const v = this.visitas.find((x) => x.id === id);
      if (!v) throw new Barrado("dado_invalido", "Visita não encontrada.");
      this.exigirLoja(u, v.lojaId);
      if (v.status !== "pendente") throw new Barrado("visita_ja_tratada", "Esta visita já foi tratada.");
      motivo = (motivo || "").trim();
      if (motivo.length < 5 || motivo.length > 300) throw new Barrado("motivo_invalido", "Explique o motivo (5 a 300 caracteres).");
      v.status = "recusada";
      v.motivoRecusa = motivo;
      this.auditar(u.id, u.perfil, "recusar_visita", v.id, { loja: v.lojaId });
      return v;
    }
    resgatar(t, codigo, consumo, conferido) {
      const u = this.equipeLogada(t, "resgatar");
      this.exigirLoja(u, u.lojaId);
      const chave = `codigo:${u.id}`;
      if (this.bloqueado(chave)) throw new Barrado("bloqueado_tentativas", "Muitos códigos errados. Aguarde alguns minutos.");
      const cod = this.codigos[soDigitos(codigo)];
      if (!cod || cod.status !== "ativo") {
        this.registrarErro(chave);
        throw new Barrado("codigo_invalido", "Código inválido ou já utilizado.");
      }
      if (this.agora().getTime() >= cod.expira) {
        cod.status = "revogado";
        throw new Barrado("codigo_expirado", "Código expirado. Peça ao cliente para gerar outro.");
      }
      if (!conferido) throw new Barrado("conferencia_pendente", "Confirme que conferiu a conta e o cliente.");
      if (!(consumo >= this.regras.consumoMinimo)) throw new Barrado("consumo_minimo", `O resgate exige consumo a partir de R$ ${this.regras.consumoMinimo}.`);
      const b = this.beneficios.find((x) => x.id === cod.beneficioId);
      const validos = this.carimbosValidos(cod.clienteId);
      if (validos.length < b.carimbos) throw new Barrado("saldo_insuficiente", "O cliente não tem mais carimbos suficientes.");
      const r = {
        id: this.novoId("R"), clienteId: cod.clienteId, beneficioId: b.id, lojaId: u.lojaId, atorId: u.id,
        consumo, em: this.agora().toISOString(), visitasUsadas: [], status: "confirmado", motivo: null
      };
      validos.slice(0, b.carimbos).forEach((v) => { v.consumidaPor = r.id; r.visitasUsadas.push(v.id); });
      cod.status = "usado";
      this.resgates.push(r);
      delete this.erros[chave];
      this.auditar(u.id, u.perfil, "resgatar", r.id, { loja: u.lojaId, beneficio: b.id });
      return r;
    }
    cancelarResgate(t, id, motivo) {
      const u = this.equipeLogada(t, "cancelar_resgate");
      const r = this.resgates.find((x) => x.id === id);
      if (!r) throw new Barrado("dado_invalido", "Resgate não encontrado.");
      this.exigirLoja(u, r.lojaId);
      if (r.status !== "confirmado") throw new Barrado("dado_invalido", "Este resgate já foi cancelado.");
      motivo = (motivo || "").trim();
      if (motivo.length < 5 || motivo.length > 500) throw new Barrado("motivo_invalido", "Explique o motivo (5 a 500 caracteres).");
      r.status = "cancelado";
      r.motivo = motivo;
      r.visitasUsadas.forEach((vid) => { this.visitas.find((v) => v.id === vid).consumidaPor = null; });
      this.auditar(u.id, u.perfil, "cancelar_resgate", r.id, { loja: r.lojaId });
      return r;
    }
    resgatesVisiveis(t) {
      const u = this.equipeLogada(t, "tratar_visita");
      return this.resgates.filter((r) => u.perfil === "franqueadora" || r.lojaId === u.lojaId);
    }
    listarClientes(t) {
      const u = this.equipeLogada(t, "ver_clientes");
      const ids = new Set(this.visitas.filter((v) => u.perfil === "franqueadora" || v.lojaId === u.lojaId).map((v) => v.clienteId));
      if (u.perfil === "franqueadora") this.clientes.forEach((c) => ids.add(c.id));
      return this.clientes.filter((c) => ids.has(c.id) && !c.anonimizado).map((c) => ({
        id: c.id, nome: c.nome, telefone: mascararTelefone(c.telefone),
        carimbos: this.carimbosValidos(c.id).length, marketing: c.marketing
      }));
    }
    painel(t) {
      const u = this.equipeLogada(t, "ver_painel");
      const naRede = (l) => u.perfil === "franqueadora" || l === u.lojaId;
      const vs = this.visitas.filter((v) => naRede(v.lojaId));
      const conf = vs.filter((v) => v.status === "confirmada");
      const notas = conf.filter((v) => v.feedback).map((v) => v.feedback.nota);
      const porCliente = {};
      conf.forEach((v) => (porCliente[v.clienteId] = (porCliente[v.clienteId] || 0) + 1));
      return {
        escopo: u.perfil === "franqueadora" ? "Rede inteira" : this.lojas[u.lojaId].nome,
        confirmadas: conf.length,
        pendentes: vs.filter((v) => v.status === "pendente").length,
        recusadas: vs.filter((v) => v.status === "recusada").length,
        clientes: Object.keys(porCliente).length,
        recorrentes: Object.values(porCliente).filter((n) => n >= 2).length,
        resgates: this.resgates.filter((r) => r.status === "confirmado" && naRede(r.lojaId)).length,
        nota: notas.length ? (notas.reduce((a, b) => a + b, 0) / notas.length).toFixed(1).replace(".", ",") : "sem avaliações"
      };
    }
    auditoria(t) {
      this.equipeLogada(t, "ver_auditoria");
      return this.auditoriaLog.slice();
    }
  }

  let FANTASMA = null;

  async function prepararHashes(dados, iteracoes) {
    FANTASMA = await Senha.gerarHash("nao-existe-esta-conta", iteracoes);
    const mapa = {};
    await Promise.all([
      ...dados.equipe.map(async (u) => (mapa[u.login] = await Senha.gerarHash(u.senha, iteracoes))),
      ...dados.clientes.map(async (c) => (mapa[c.telefone] = await Senha.gerarHash(c.senha, iteracoes)))
    ]);
    return mapa;
  }

  window.Fidelidade = { Programa, Barrado, Senha, REGRAS, PERMISSOES, prepararHashes, normalizarComprovante, temCripto, somarDias };
})();
