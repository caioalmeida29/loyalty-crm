(function () {
  "use strict";
  const { Programa, Barrado, REGRAS, prepararHashes, somarDias, temCripto } = window.Fidelidade;
  const D = window.DADOS;
  const $ = (s, r = document) => r.querySelector(s);

  let P = null;           // o programa da demonstração (estado em memória)
  let HASHES = null;
  let tokenCliente = null;
  let tokenEquipe = null;
  let codigoAtivo = null;
  let timer = null;

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const brl = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");
  const dataBR = (iso) => iso.split("-").reverse().slice(0, 2).join("/");
  const nomeLoja = (id) => (P.lojas[id] ? P.lojas[id].nome : id);
  const nomeCliente = (id) => { const c = P.clientes.find((x) => x.id === id); return c && c.nome ? c.nome : "Conta excluída"; };
  const PERFIL = { atendente: "Atendente", gerente: "Gerente", franqueadora: "Gestão da rede" };
  const MOTIVOS = {
    comprovante_repetido: "conta repetida", limite_diario: "limite diário", consumo_minimo: "consumo mínimo",
    comprovante_vencido: "conta vencida", fora_da_loja: "fora da loja", nao_autenticado: "sem sessão válida",
    saldo_insuficiente: "saldo insuficiente", codigo_invalido: "código inválido", codigo_expirado: "código expirado",
    bloqueado_tentativas: "tentativas bloqueadas", sem_permissao: "sem permissão", dado_invalido: "recusado"
  };
  const dataHora = (isoTs) => { const d = new Date(isoTs); const z = (n) => String(n).padStart(2, "0");
    return `${z(d.getDate())}/${z(d.getMonth() + 1)} ${z(d.getHours())}:${z(d.getMinutes())}`; };
  const limparAvisos = (raiz) => raiz.querySelectorAll(".aviso").forEach((a) => (a.hidden = true));
  const STATUS = { pendente: ["Em análise", "chip-atencao"], confirmada: ["Confirmada", "chip-ok"], recusada: ["Recusada", "chip-critico"] };

  function aviso(el, tipo, texto) {
    el.className = "aviso aviso-" + tipo;
    el.textContent = texto;
    el.hidden = false;
  }
  function tentar(el, fn, okTexto) {
    try {
      const r = fn();
      if (okTexto) aviso(el, "ok", typeof okTexto === "function" ? okTexto(r) : okTexto);
      return r;
    } catch (e) {
      if (e instanceof Barrado) { aviso(el, "barrado", "Barrado: " + e.message); return null; }
      throw e;
    }
  }

  // ======================================================= abas
  function abrirAba(nome) {
    document.querySelectorAll(".aba").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.aba === nome)));
    document.querySelectorAll(".tela").forEach((t) => (t.hidden = t.id !== "tela-" + nome));
    if (nome === "cliente") renderCliente();
    if (nome === "equipe") renderEquipe();
  }

  // ======================================================= CLIENTE
  function renderEscolhaCliente() {
    $("#escolha-cliente").innerHTML = D.clientes.map((c) =>
      `<button class="pessoa" data-tel="${c.telefone}"><span class="avatar">${esc(c.nome[0])}</span>${esc(c.nome)}</button>`).join("");
  }

  async function entrarCliente(tel) {
    const c = D.clientes.find((x) => x.telefone === tel);
    $("#escolha-cliente").classList.add("carregando");
    try {
      tokenCliente = await P.loginCliente(tel, c.senha);
    } catch (e) {
      if (e instanceof Barrado) { alert(e.message); return; }
      throw e;
    } finally {
      $("#escolha-cliente").classList.remove("carregando");
    }
    codigoAtivo = null;
    limparAvisos($("#tela-cliente"));
    $("#saida-dados").hidden = true;
    renderCliente();
  }

  function renderCliente() {
    const logado = tokenCliente && P.sessoes[tokenCliente];
    $("#cliente-fora").hidden = !!logado;
    $("#cliente-dentro").hidden = !logado;
    if (!logado) return;
    let cart;
    try { cart = P.carteira(tokenCliente); } catch (e) { tokenCliente = null; return renderCliente(); }

    $("#cliente-nome").textContent = cart.cliente.nome;
    $("#cliente-saldo").textContent = cart.carimbos;
    const meta = cart.beneficios.find((b) => b.carimbos > cart.carimbos) || cart.beneficios[cart.beneficios.length - 1];
    const slots = Math.max(10, meta.carimbos);
    $("#cartela").innerHTML = Array.from({ length: slots }, (_, i) => {
      const marco = cart.beneficios.find((b) => b.carimbos === i + 1);
      return `<span class="selo ${i < cart.carimbos ? "cheio" : ""} ${marco ? "marco" : ""}" title="${marco ? esc(marco.titulo) : ""}">${i < cart.carimbos ? "✓" : marco ? "★" : ""}</span>`;
    }).join("");
    const falta = meta.carimbos - cart.carimbos;
    $("#cliente-proximo").textContent = falta > 0
      ? `Faltam ${falta} carimbo${falta > 1 ? "s" : ""} para: ${meta.titulo}.`
      : "Você já pode resgatar todos os benefícios.";

    $("#lista-beneficios").innerHTML = cart.beneficios.map((b) => `
      <li class="beneficio ${b.disponivel ? "ok" : ""}">
        <div><strong>${esc(b.titulo)}</strong><span>${b.carimbos} carimbos</span></div>
        <button class="btn ${b.disponivel ? "btn-primario" : ""}" data-gerar="${b.id}" ${b.disponivel ? "" : "disabled"}>Gerar código</button>
      </li>`).join("");

    renderCodigo();

    $("#lista-visitas").innerHTML = cart.visitas.length ? cart.visitas.map((v) => {
      const [rot, cls] = STATUS[v.status];
      const usado = v.consumidaPor ? ' <span class="chip chip-neutro">usado no resgate</span>' : "";
      let extra = "";
      if (v.status === "recusada") extra = `<div class="obs">${esc(v.motivoRecusa)}</div>`;
      if (v.status === "confirmada" && !v.feedback) {
        extra = `<div class="avaliar">Como foi? ${[1, 2, 3, 4, 5].map((n) => `<button class="estrela" data-avaliar="${v.id}" data-nota="${n}" aria-label="Nota ${n}">${n}</button>`).join("")}</div>`;
      }
      if (v.feedback) extra = `<div class="obs">Sua avaliação: ${"★".repeat(v.feedback.nota)}${"☆".repeat(5 - v.feedback.nota)}</div>`;
      return `<li class="visita"><div class="linha"><span><strong>${esc(nomeLoja(v.lojaId))}</strong> · ${dataBR(v.data)} · ${brl(v.valor)}</span>
        <span><span class="chip ${cls}">${rot}</span>${usado}</span></div>${extra}</li>`;
    }).join("") : '<li class="vazio">Nenhuma visita ainda.</li>';
  }

  function renderCodigo() {
    const box = $("#caixa-codigo");
    clearInterval(timer);
    if (!codigoAtivo || codigoAtivo.status !== "ativo") { box.hidden = true; return; }
    box.hidden = false;
    const b = P.beneficios.find((x) => x.id === codigoAtivo.beneficioId);
    $("#codigo-titulo").textContent = b.titulo;
    $("#codigo-numero").textContent = codigoAtivo.codigo.replace(/(\d{3})(\d{3})/, "$1 $2");
    const tick = () => {
      const resta = Math.max(0, codigoAtivo.expira - P.agora().getTime());
      const m = Math.floor(resta / 60000), s = Math.floor((resta % 60000) / 1000);
      $("#codigo-tempo").textContent = resta > 0 ? `Vale por ${m}:${String(s).padStart(2, "0")}. Mostre ao atendente.` : "Expirou. Gere outro código.";
      if (codigoAtivo.status !== "ativo") { renderCliente(); }
    };
    tick();
    timer = setInterval(tick, 1000);
  }

  function preencherFormVisita() {
    $("#visita-loja").innerHTML = D.lojas.map((l) => `<option value="${l.id}">${esc(l.nome)}${l.ativa ? "" : " (fora do programa)"}</option>`).join("");
    const hoje = P.hoje();
    $("#visita-data").innerHTML = [0, 1, 2, 5].map((n) => {
      const d = somarDias(hoje, -n);
      const rot = n === 0 ? "Hoje" : n === 1 ? "Ontem" : `Há ${n} dias`;
      return `<option value="${d}">${rot} (${dataBR(d)})</option>`;
    }).join("");
  }

  function ligarCliente() {
    $("#escolha-cliente").addEventListener("click", (e) => {
      const b = e.target.closest("[data-tel]");
      if (b) entrarCliente(b.dataset.tel);
    });
    $("#btn-sair-cliente").addEventListener("click", () => { P.sair(tokenCliente); tokenCliente = null; codigoAtivo = null; limparAvisos($("#tela-cliente")); $("#saida-dados").hidden = true; renderCliente(); });
    $("#form-visita").addEventListener("submit", (e) => {
      e.preventDefault();
      const r = tentar($("#aviso-visita"), () => P.registrarVisita(tokenCliente, $("#visita-loja").value,
        $("#visita-numero").value, parseFloat(String($("#visita-valor").value).replace(",", ".")), $("#visita-data").value),
        "Recebido. A visita fica em análise até a equipe da loja confirmar.");
      if (r) { $("#visita-numero").value = ""; renderCliente(); }
    });
    $("#lista-beneficios").addEventListener("click", (e) => {
      const b = e.target.closest("[data-gerar]");
      if (!b) return;
      const cod = tentar($("#aviso-carteira"), () => P.gerarCodigo(tokenCliente, b.dataset.gerar));
      if (cod) { codigoAtivo = cod; $("#aviso-carteira").hidden = true; renderCliente(); }
    });
    $("#lista-visitas").addEventListener("click", (e) => {
      const b = e.target.closest("[data-avaliar]");
      if (!b) return;
      tentar($("#aviso-carteira"), () => P.registrarFeedback(tokenCliente, b.dataset.avaliar, parseInt(b.dataset.nota, 10), ""));
      renderCliente();
    });
    $("#btn-exportar").addEventListener("click", () => {
      $("#saida-dados").textContent = JSON.stringify(P.exportarMeusDados(tokenCliente), null, 2);
      $("#saida-dados").hidden = false;
    });
    $("#btn-excluir").addEventListener("click", () => {
      if (!confirm("Excluir sua conta? Nome, telefone e senha são apagados. As visitas ficam só como número anônimo da rede.")) return;
      P.excluirMinhaConta(tokenCliente);
      tokenCliente = null;
      renderCliente();
    });
  }

  // ======================================================= EQUIPE
  function preencherLoginEquipe() {
    $("#equipe-login").innerHTML = D.equipe.map((u) =>
      `<option value="${u.login}">${esc(u.nome)} · ${PERFIL[u.perfil]}</option>`).join("");
    sincronizarSenhaDemo();
  }
  function sincronizarSenhaDemo() {
    const u = D.equipe.find((x) => x.login === $("#equipe-login").value);
    $("#equipe-senha").value = u.senha;
    $("#dica-senha").textContent = `Senha de demonstração: ${u.senha}`;
  }

  function renderEquipe() {
    const logado = tokenEquipe && P.sessoes[tokenEquipe];
    $("#equipe-fora").hidden = !!logado;
    $("#equipe-dentro").hidden = !logado;
    if (!logado) return;
    let u;
    try { u = P.equipeLogada(tokenEquipe); } catch (e) { tokenEquipe = null; return renderEquipe(); }
    $("#equipe-quem").innerHTML = `<strong>${esc(u.nome)}</strong> <span class="chip chip-neutro">${PERFIL[u.perfil]}</span> <span class="sub">${u.lojaId ? esc(nomeLoja(u.lojaId)) : "todas as unidades"}</span>`;

    // fila
    const fila = P.fila(tokenEquipe);
    $("#fila").innerHTML = fila.length ? fila.map((v) => `
      <li class="item-fila">
        <div><strong>${esc(nomeCliente(v.clienteId))}</strong><span class="sub"> · ${esc(nomeLoja(v.lojaId))} · conta ${esc(v.comprovante)} · ${dataBR(v.data)} · ${brl(v.valor)}</span></div>
        <div class="acoes">
          <button class="btn btn-primario" data-confirmar="${v.id}">Confirmar</button>
          <button class="btn" data-recusar="${v.id}">Recusar</button>
        </div>
      </li>`).join("") : '<li class="vazio">Nenhuma visita esperando confirmação.</li>';

    // resgate
    const podeResgatar = ["atendente", "gerente"].includes(u.perfil);
    $("#form-resgate").hidden = !podeResgatar;
    $("#resgate-bloqueado").hidden = podeResgatar;

    // resgates
    const rs = P.resgatesVisiveis(tokenEquipe).slice().reverse();
    $("#lista-resgates").innerHTML = rs.length ? rs.map((r) => {
      const b = P.beneficios.find((x) => x.id === r.beneficioId);
      const cancelar = u.perfil === "gerente" && r.status === "confirmado"
        ? `<button class="btn btn-discreto" data-cancelar="${r.id}">Cancelar</button>` : "";
      const chip = r.status === "confirmado" ? '<span class="chip chip-ok">Entregue</span>' : '<span class="chip chip-critico">Cancelado</span>';
      return `<li class="item-fila"><div><strong>${esc(b.titulo)}</strong><span class="sub"> · ${esc(nomeCliente(r.clienteId))} · ${esc(nomeLoja(r.lojaId))}</span>
        ${r.motivo ? `<div class="obs">${esc(r.motivo)}</div>` : ""}</div><div class="acoes">${chip}${cancelar}</div></li>`;
    }).join("") : '<li class="vazio">Nenhum resgate nesta sessão da demonstração.</li>';

    // clientes
    const cls = P.listarClientes(tokenEquipe);
    $("#tabela-clientes").innerHTML = cls.length ? cls.map((c) =>
      `<tr><td>${esc(c.nome)}</td><td class="mono">${esc(c.telefone)}</td><td class="num">${c.carimbos}</td><td>${c.marketing ? "sim" : "não"}</td></tr>`).join("")
      : '<tr><td colspan="4" class="vazio">Nenhum cliente passou por esta unidade.</td></tr>';

    // painel
    try {
      const k = P.painel(tokenEquipe);
      $("#painel").innerHTML = `
        <div class="escopo">${esc(k.escopo)}</div>
        <div class="kpis">
          ${kpi("Visitas confirmadas", k.confirmadas)}${kpi("Em análise", k.pendentes)}
          ${kpi("Clientes ativos", k.clientes)}${kpi("Recorrentes (2+)", k.recorrentes)}
          ${kpi("Resgates", k.resgates)}${kpi("Nota média", k.nota)}
        </div>`;
    } catch (e) {
      if (!(e instanceof Barrado)) throw e;
      $("#painel").innerHTML = `<p class="trancado">Indicadores ficam com gerente e gestão da rede. ${esc(e.message)}</p>`;
    }

    // auditoria
    try {
      const log = P.auditoria(tokenEquipe).slice(-12).reverse();
      $("#auditoria").innerHTML = `<table class="tabela"><thead><tr><th>Quando</th><th>Quem</th><th>Ação</th><th>Alvo</th></tr></thead><tbody>${
        log.map((ev) => `<tr><td class="mono">${dataHora(ev.em)}</td><td>${esc(quem(ev))}</td><td>${esc(ev.acao.replace(/_/g, " "))}</td><td class="mono">${esc(ev.alvo)}</td></tr>`).join("")
      }</tbody></table><p class="nota-rodape">Sem senha, hash, token ou código de resgate no registro.</p>`;
    } catch (e) {
      if (!(e instanceof Barrado)) throw e;
      $("#auditoria").innerHTML = `<p class="trancado">Só a gestão da rede vê o registro de auditoria.</p>`;
    }
  }
  function quem(ev) {
    if (ev.perfil === "cliente") return "cliente " + ev.ator;
    const u = P.usuarios.find((x) => x.id === ev.ator);
    return u ? u.nome : ev.ator;
  }
  const kpi = (rot, val) => `<div class="kpi"><div class="kpi-valor">${esc(val)}</div><div class="kpi-rotulo">${esc(rot)}</div></div>`;

  function ligarEquipe() {
    $("#equipe-login").addEventListener("change", sincronizarSenhaDemo);
    $("#form-login-equipe").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = $("#btn-entrar-equipe");
      btn.disabled = true;
      try {
        tokenEquipe = await P.loginEquipe($("#equipe-login").value, $("#equipe-senha").value);
        limparAvisos($("#tela-equipe"));
        renderEquipe();
      } catch (err) {
        if (!(err instanceof Barrado)) throw err;
        aviso($("#aviso-login"), "barrado", err.message);
      } finally {
        btn.disabled = false;
      }
    });
    $("#btn-sair-equipe").addEventListener("click", () => { P.sair(tokenEquipe); tokenEquipe = null; limparAvisos($("#tela-equipe")); renderEquipe(); });
    $("#fila").addEventListener("click", (e) => {
      const c = e.target.closest("[data-confirmar]");
      const r = e.target.closest("[data-recusar]");
      if (c) tentar($("#aviso-fila"), () => P.confirmarVisita(tokenEquipe, c.dataset.confirmar), "Visita confirmada: o carimbo já está na carteira do cliente.");
      if (r) {
        const motivo = prompt("Motivo da recusa (o cliente vê esta mensagem):", "Conta não localizada no caixa.");
        if (motivo === null) return;
        tentar($("#aviso-fila"), () => P.recusarVisita(tokenEquipe, r.dataset.recusar, motivo), "Visita recusada com motivo registrado.");
      }
      renderEquipe();
    });
    $("#form-resgate").addEventListener("submit", (e) => {
      e.preventDefault();
      const r = tentar($("#aviso-resgate"), () => P.resgatar(tokenEquipe, $("#resgate-codigo").value,
        parseFloat(String($("#resgate-consumo").value).replace(",", ".")), $("#resgate-conferido").checked),
        (res) => `Resgate confirmado para ${nomeCliente(res.clienteId)}. Pode entregar o benefício.`);
      if (r) { $("#resgate-codigo").value = ""; $("#resgate-conferido").checked = false; }
      renderEquipe();
    });
    $("#lista-resgates").addEventListener("click", (e) => {
      const b = e.target.closest("[data-cancelar]");
      if (!b) return;
      const motivo = prompt("Motivo do cancelamento:", "Lançado na conta errada.");
      if (motivo === null) return;
      tentar($("#aviso-resgate"), () => P.cancelarResgate(tokenEquipe, b.dataset.cancelar, motivo), "Resgate cancelado. Os carimbos voltaram para o cliente.");
      renderEquipe();
    });
  }

  // ======================================================= BLINDAGEM
  function renderBateria() {
    const linha = (c, i) => `<li class="caso" id="caso-${i}">
      <div><strong>${esc(c.nome)}</strong><span class="sub">${esc(c.explica)}</span></div>
      <span class="chip chip-neutro" data-res>não rodado</span></li>`;
    $("#casos-ataque").innerHTML = Bateria.CASOS.map((c, i) => (c.tipo === "ataque" ? linha(c, i) : "")).join("");
    $("#casos-legitimo").innerHTML = Bateria.CASOS.map((c, i) => (c.tipo === "legitimo" ? linha(c, i) : "")).join("");
  }
  async function rodarBateria() {
    const btn = $("#btn-bateria");
    btn.disabled = true;
    let ok = 0;
    for (let i = 0; i < Bateria.CASOS.length; i++) {
      const c = Bateria.CASOS[i];
      const chip = $(`#caso-${i} [data-res]`);
      chip.className = "chip chip-neutro";
      chip.textContent = "rodando...";
      const obtido = await Bateria.rodarCaso(c, HASHES);
      const certo = obtido === c.esperado;
      if (certo) ok++;
      chip.className = "chip " + (certo ? "chip-ok" : "chip-critico");
      chip.textContent = c.tipo === "ataque"
        ? (certo ? "barrado · " + (MOTIVOS[obtido] || obtido) : "FALHOU · " + obtido)
        : (certo ? "passou" : "FALHOU · " + obtido);
    }
    $("#placar").textContent = `${ok} de ${Bateria.CASOS.length} conforme o esperado.`;
    $("#placar").className = "placar " + (ok === Bateria.CASOS.length ? "placar-ok" : "placar-falha");
    btn.disabled = false;
  }

  // ======================================================= início
  async function iniciar() {
    if (!temCripto) {
      $("#carregando").textContent = "Este navegador não oferece criptografia (Web Crypto). Abra a página por https ou num navegador atual.";
      return;
    }
    HASHES = await prepararHashes(D, REGRAS.iteracoes);
    P = new Programa(D, HASHES);
    $("#carregando").hidden = true;
    $("#app").hidden = false;
    renderEscolhaCliente();
    preencherFormVisita();
    preencherLoginEquipe();
    renderBateria();
    const u = P.usuarios.find((x) => x.login === "gerente.centro");
    $("#hash-exemplo").textContent = u.senhaHash;
    ligarCliente();
    ligarEquipe();
    document.querySelectorAll(".aba").forEach((b) => b.addEventListener("click", () => abrirAba(b.dataset.aba)));
    $("#btn-bateria").addEventListener("click", rodarBateria);
    abrirAba("cliente");
  }

  window.__demo = { entrarCliente, abrirAba, get P() { return P; }, rodarBateria };
  iniciar();
})();
