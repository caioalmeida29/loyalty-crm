// Cenário 100% fictício. As datas são relativas a "hoje", então a demonstração
// nunca envelhece (carimbo de seed não vence sozinho com o passar dos meses).
window.DADOS = {
  marca: "Café Exemplo",
  lojas: [
    { id: "L1", nome: "Loja Centro", ativa: true },
    { id: "L2", nome: "Loja Norte", ativa: true },
    { id: "L3", nome: "Loja Sul", ativa: false }
  ],
  beneficios: [
    { id: "B1", titulo: "Bebida quente da casa", carimbos: 5 },
    { id: "B2", titulo: "Petisco da casa", carimbos: 10 }
  ],
  equipe: [
    { login: "atendente.centro", nome: "Atendente Centro", perfil: "atendente", loja: "L1", senha: "demo-balcao-centro" },
    { login: "gerente.centro", nome: "Gerente Centro", perfil: "gerente", loja: "L1", senha: "demo-gerencia-centro" },
    { login: "atendente.norte", nome: "Atendente Norte", perfil: "atendente", loja: "L2", senha: "demo-balcao-norte" },
    { login: "gerente.norte", nome: "Gerente Norte", perfil: "gerente", loja: "L2", senha: "demo-gerencia-norte" },
    { login: "gestao.rede", nome: "Gestão da Rede", perfil: "franqueadora", loja: null, senha: "demo-gestao-rede" }
  ],
  clientes: [
    { nome: "Ana Exemplo", telefone: "00900000001", senha: "demo-cliente-ana", marketing: true },
    { nome: "Bruno Teste", telefone: "00900000002", senha: "demo-cliente-bruno", marketing: false },
    { nome: "Carla Fictícia", telefone: "00900000003", senha: "demo-cliente-carla", marketing: true },
    { nome: "Diego Modelo", telefone: "00900000004", senha: "demo-cliente-diego", marketing: false }
  ],
  // Histórico: diasAtras = data da conta.
  visitas: [
    { cliente: "Bruno Teste", loja: "L1", comprovante: "1001", valor: 72.5, diasAtras: 40, status: "confirmada", nota: 5 },
    { cliente: "Bruno Teste", loja: "L2", comprovante: "2001", valor: 88.0, diasAtras: 33, status: "confirmada" },
    { cliente: "Bruno Teste", loja: "L1", comprovante: "1044", valor: 64.0, diasAtras: 27, status: "confirmada", nota: 4 },
    { cliente: "Bruno Teste", loja: "L1", comprovante: "1090", valor: 120.0, diasAtras: 19, status: "confirmada" },
    { cliente: "Bruno Teste", loja: "L2", comprovante: "2050", valor: 95.3, diasAtras: 12, status: "confirmada" },
    { cliente: "Bruno Teste", loja: "L1", comprovante: "1133", valor: 61.0, diasAtras: 5, status: "confirmada" },
    { cliente: "Ana Exemplo", loja: "L1", comprovante: "1170", valor: 83.9, diasAtras: 2, status: "confirmada", nota: 5 },
    { cliente: "Ana Exemplo", loja: "L2", comprovante: "2102", valor: 77.0, diasAtras: 1, status: "confirmada" },
    { cliente: "Carla Fictícia", loja: "L2", comprovante: "2140", valor: 69.9, diasAtras: 0, status: "recusada", motivo: "Conta não localizada no caixa." },
    { cliente: "Diego Modelo", loja: "L1", comprovante: "1201", valor: 140.0, diasAtras: 0, status: "pendente" },
    { cliente: "Carla Fictícia", loja: "L1", comprovante: "1215", valor: 66.4, diasAtras: 0, status: "pendente" }
  ]
};
