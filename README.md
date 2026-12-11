# Clube de Fidelidade

[![testes](https://github.com/caioalmeida29/loyalty-crm/actions/workflows/testes.yml/badge.svg)](https://github.com/caioalmeida29/loyalty-crm/actions/workflows/testes.yml)

Programa de fidelidade para uma rede de restaurantes de salão. O cliente
registra a visita com o número da conta, a equipe da loja confirma, cada visita
vira um carimbo e os carimbos viram benefício resgatado no balcão por um código
que expira em minutos. Por trás, um motor de regras que barra fraude de
carimbo, recorta o acesso por perfil e por loja e deixa rastro de quem fez o
quê.

**[▶ Ver demonstração ao vivo](https://caioalmeida29.github.io/loyalty-crm/app/)**
(abre no navegador, nada para instalar; a aba "Blindagem" roda a bateria de
ataques na hora)

## O problema que resolve

Restaurante de salão não tem o cadastro de graça que o delivery tem: o cliente
paga e vai embora, e a rede não sabe quem voltou. Um cartão de papel resolve a
fidelidade, mas não gera dado nenhum. Um programa digital resolve o dado, mas
abre outra porta: se o carimbo vale alguma coisa, alguém vai tentar ganhar
carimbo sem ter vindo, e um banco com telefone de cliente é alvo.

A ferramenta junta as duas coisas: captura a visita com pouca fricção para o
cliente, sem pedir nada extra da equipe além de um clique de confirmação, e
trata segurança como parte da regra de negócio, não como acabamento.

![Carteira do cliente](docs/screenshots/tela-cliente.png)

## Como funciona

1. O cliente entra com celular e senha e informa a conta paga: unidade, número
   da conta, valor e data.
2. A visita nasce **em análise**. Só vira carimbo quando alguém da equipe
   daquela loja confirma (ou recusa, com motivo que o cliente vê).
3. Com carimbos suficientes, o cliente gera um **código de 6 dígitos que vale 10
   minutos** e mostra no balcão.
4. O atendente digita o código, marca que conferiu a conta e confirma. O
   benefício vale em qualquer unidade da rede.
5. O gerente pode cancelar um resgate com motivo: os carimbos voltam e o
   histórico fica.
6. A gestão da rede vê indicadores, clientes e o registro de auditoria. Cada
   loja vê só o que é dela.

## Principais funcionalidades

- Carteira com carimbos válidos, próximo benefício e histórico de visitas.
- Anti-fraude de carimbo: conta repetida (mesmo com outra formatação), conta
  abaixo do consumo mínimo, conta antiga ou com data futura, mais de uma visita
  por dia na rede.
- Resgate por código curto, de uso único, que expira em 5 minutos e é
  reconferido no momento do resgate.
- Quatro perfis (cliente, atendente, gerente, gestão da rede) com permissões
  explícitas e recorte por unidade.
- Senha com hash PBKDF2 e sal próprio, trava contra força bruta, sessões que
  expiram e caem quando a senha muda ou o acesso é revogado.
- Auditoria das ações sensíveis, sem senha, hash, token ou código no registro.
- LGPD: marketing com aceite separado, exportar os próprios dados e excluir a
  conta (anonimiza a pessoa e preserva os números da rede).
- Avaliação pós-visita de 1 a 5, que alimenta a nota média do painel.
- Interface responsiva: o cliente usa no celular, a loja no computador do caixa.

## Experimente (sem instalar nada)

- **Online:** [demonstração ao vivo](https://caioalmeida29.github.io/loyalty-crm/app/).
- **Local:** clone o repositório e abra `app/index.html` no navegador (funciona
  offline).

Um roteiro de 2 minutos:

1. Aba **Cliente**, entre como *Bruno Teste* (6 carimbos) e gere o código da
   bebida.
2. Aba **Equipe da loja**, entre como *Atendente Norte*, digite o código e
   confirme: o resgate passa em outra unidade. Tente o mesmo código de novo.
3. Ainda no Cliente, tente registrar a conta `nº 0001170` com data de
   anteontem na Loja Centro: é a conta que já deu carimbo para outra pessoa.
4. Aba **Blindagem**, "Rodar todos os casos".

## Mais telas

**Loja (gerente): fila de visitas, resgate e indicadores só da própria unidade:**

![Visão da loja](docs/screenshots/tela-equipe.png)

**Gestão da rede: todas as unidades, clientes com telefone mascarado e auditoria:**

![Visão da gestão](docs/screenshots/tela-gestao.png)

**Blindagem: ataques que têm que ser barrados e usos legítimos que têm que passar:**

![Bateria de ataques](docs/screenshots/tela-blindagem.png)

**No celular, onde o cliente usa:**

<img src="docs/screenshots/tela-mobile.png" width="320" alt="Versão mobile">

## Para quem quiser aprofundar

O motor de regras existe isolado em Python, com CLI e testes, só com a
biblioteca padrão:

```bash
PYTHONPATH=src python -m fidelidade                          # operação simulada + resgate
PYTHONPATH=src python -m fidelidade ataques                  # 35 casos: ataques e contraprovas
PYTHONPATH=src python -m unittest discover -s tests -v       # 23 testes
```

No Windows PowerShell, use `$env:PYTHONPATH="src"` antes dos comandos.

A bateria de ataques tem dois lados de propósito: cada defesa vem com um uso
legítimo parecido que precisa continuar funcionando, e existe um teste que
desliga uma defesa e confirma que a bateria acusa. Uma checagem que nunca
falha não prova nada.

- Regras de negócio e o porquê de cada uma: [`docs/design.md`](docs/design.md)
- Camadas de segurança em linguagem clara: [`docs/security.md`](docs/security.md)

```
loyalty-crm/
├─ app/                ← a demonstração (abra index.html)
├─ src/fidelidade/     ← motor de regras em Python, com CLI e bateria de ataques
├─ data/               ← lojas, equipe, clientes e contas fictícias em CSV
├─ tests/              ← unittest (stdlib), 23 testes
└─ docs/               ← design.md, security.md e screenshots
```

## Nota

Reconstrução demonstrativa, com dados 100% fictícios, de um sistema profissional
real de relacionamento e fidelidade construído para uma rede de restaurantes.
Marca, lojas, pessoas, valores e regras de campanha foram inventados. No
sistema real as regras rodam num servidor com banco de dados e transação; aqui
o motor roda em memória (Python e navegador) para a demonstração ser
autocontida.
