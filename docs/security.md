# Segurança: as camadas, em linguagem clara

Um programa de fidelidade guarda nome e telefone de clientes e distribui algo
que tem valor. São dois tipos de ataque diferentes: alguém querendo **os
dados**, e alguém querendo **o benefício sem ter direito**. As camadas abaixo
cobrem os dois. Cada uma tem um caso na bateria (`python -m fidelidade
ataques`) e um uso legítimo que precisa continuar passando.

## 1. Quem é você (autenticação)

**Senha nunca é guardada.** O que fica salvo é o resultado do PBKDF2-SHA256
com 240 mil iterações e um sal aleatório por senha. Duas pessoas com a mesma
senha geram registros diferentes, e não existe caminho de volta do registro
para a senha. A comparação é feita em tempo constante.

**Senha óbvia é recusada** no cadastro e na troca (curta, só números ou da
lista das mais usadas).

**Mesma mensagem para tudo que dá errado no login.** "Login ou senha
inválidos", exista a conta ou não. Para o tempo de resposta também não
entregar, o login inexistente confere a senha contra um hash fantasma com o
mesmo custo.

**Trava contra força bruta.** Oito erros numa janela de 15 minutos bloqueiam
aquele login e aquela origem, e o bloqueio vale até para a senha certa: senão
o atacante só precisa continuar tentando. A mesma trava vale para o balcão
digitando códigos de resgate errados e para quem varre números no cadastro
tentando descobrir quem é cliente.

## 2. Por quanto tempo (sessão)

**Token aleatório de verdade** (`secrets`, 256 bits), não um id previsível.

**Sessão expira.** Equipe em 12 horas (um turno), cliente em 30 dias.

**Mudou a senha, as outras sessões caem.** Quem troca a própria senha segue
logado no aparelho onde trocou; todos os outros aparelhos precisam entrar de
novo. Reset feito pela gestão derruba todas.

**Acesso revogado cai na hora.** O perfil é reconferido a cada ação, não só no
login. Quem saiu da equipe não continua com a sessão aberta até o fim do turno.

## 3. O que você pode fazer (autorização)

**A identidade vem da sessão, nunca do pedido.** Nenhuma ação aceita "o id do
cliente" vindo de fora: o motor descobre quem é pelo token. Trocar um número
na requisição não dá acesso à carteira de outra pessoa.

**Permissão por perfil e recorte por loja.** A tabela de permissões está em
[`design.md`](design.md). Atendente e gerente só agem na própria unidade, e a
unidade precisa estar ativa no programa.

**Recusa que não confirma nada.** Avaliar a visita de outro cliente responde
igual a "visita não encontrada", para não servir de sonda.

## 4. O que você pode ver (minimização)

**A equipe vê o mínimo para atender.** Telefone mascarado, sem data de
nascimento, sem hash. A loja só vê clientes que passaram por ela. A lista
completa é da gestão da rede, e mesmo ela recebe o telefone mascarado.

**Auditoria é só da gestão.** O registro de quem fez o quê também é dado
sensível (mostra a rotina da equipe).

## 5. O que aconteceu (auditoria)

Login da equipe, registro e confirmação de visita, resgate, cancelamento,
reset de senha, revogação de acesso, mudança de opt-in e exclusão de conta
entram no registro com data, autor, perfil, ação e alvo. **Nunca** senha,
hash, token de sessão ou código de resgate: há um teste que procura esses
valores no registro e falha se achar.

## 6. O que você pode pedir (LGPD)

- Termos e privacidade são aceite obrigatório; **marketing é aceite separado**,
  desligado por padrão, e o cliente muda quando quiser.
- O cliente **exporta os próprios dados**.
- O cliente **exclui a conta**: nome, telefone, nascimento e senha são
  apagados, códigos ativos são revogados e as sessões caem. As visitas ficam,
  anônimas, para os números da rede não mudarem retroativamente.

## 7. Integridade (anti-fraude e concorrência)

As regras de visita e resgate estão em [`design.md`](design.md). Do ponto de
vista de segurança, o que importa:

- Toda ação que muda dado roda sob uma trava única; no servidor real isso é
  uma transação do banco. Há um teste com 8 threads tentando o mesmo código ao
  mesmo tempo: exatamente um resgate passa.
- Saldo, validade do código e permissão são reconferidos no momento da ação.

## Na demonstração do navegador

- A página carrega com uma Content-Security-Policy que só permite scripts e
  estilos do próprio site (sem script inline, sem origem externa).
- Todo texto vindo de usuário é escapado antes de ir para a tela.
- Nada sai do navegador: não há servidor, chamada de rede ou armazenamento.

## O que um servidor de produção soma a isso

Fora do escopo deste repositório, mas parte do mesmo pacote no sistema real:
HTTPS obrigatório e cabeçalhos de segurança (HSTS, CSP, nosniff, anti
clickjacking), segredos fora do código e do repositório, backup automático com
cópia fora da hospedagem, e rotina de atacar o próprio sistema antes de cada
entrega, com um caso que tem que ser barrado e outro que tem que passar.

## Limites conhecidos (de propósito)

- A conta digitada pelo cliente não é prova de pagamento. A confirmação humana
  da loja e as travas acima reduzem o risco; a defesa forte é conferir contra
  o sistema de vendas, que depende de cada rede.
- O tamanho da defesa acompanha o valor do benefício. Um benefício simples não
  justifica o mesmo atrito de um benefício caro; se o prêmio
  crescer, as travas crescem junto.
