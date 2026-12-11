# Desenho: as regras do programa

## O ponto de partida

Num restaurante de salão o cliente não deixa rastro. Não há pedido pelo app,
não há cadastro no caixa, e a conta comum nem sempre tem um identificador
fiscal. Qualquer programa de fidelidade precisa resolver duas perguntas antes
de qualquer tela: **como saber que a visita aconteceu** e **como impedir que o
benefício vire alvo**.

As respostas viraram regras. Cada uma abaixo tem o motivo, porque regra sem
motivo é a primeira a ser afrouxada quando alguém reclama.

## A visita

**Visita nasce pendente.** O cliente informa a conta, mas o carimbo só nasce
quando alguém da equipe daquela loja confirma. A conta digitada é uma
declaração do cliente, não uma prova. A confirmação é um clique, na fila da
própria loja, sem tirar a equipe do atendimento.

**A conta é identificada por loja + data + número normalizado.** "Nº 0001170",
"N 1170" e "1170" são a mesma conta. Sem normalizar, reaproveitar a conta de
outra pessoa é só mudar a formatação. A impressão fica reservada mesmo se a
visita for recusada: uma conta recusada não volta como nova tentativa.

**Consumo mínimo para contar.** Uma visita de cafezinho não pode valer o mesmo
que uma refeição, senão o programa premia quem fraciona a conta. O mínimo vale
para carimbar e para resgatar.

**Janela curta para registrar (3 dias).** Conta guardada na gaveta e registrada
semanas depois é o caminho mais comum de carimbo que ninguém consegue
conferir. Data no futuro é barrada por motivo óbvio.

**Um carimbo por dia, na rede inteira.** Ir a duas lojas no mesmo dia não gera
dois carimbos. O limite é por cliente, não por unidade.

## O carimbo

**Validade de 180 dias, contada da data da conta.** Carimbo eterno vira passivo
que ninguém controla. A carteira avisa o que está perto de vencer.

**O resgate consome sempre os mais antigos.** É a ordem que mais favorece o
cliente: os carimbos que sobram são os que vão durar mais.

**Cancelar devolve, não apaga.** Quando o gerente cancela um resgate (lançado
na conta errada, cliente desistiu), os carimbos voltam e o resgate fica no
histórico como cancelado, com motivo. Apagar o registro tiraria justamente a
informação de que algo deu errado.

## O resgate

**Código de 6 dígitos, uso único, 10 minutos.** O código é o que o cliente
mostra no balcão. Curto para ser digitado, curto de vida para que um print
mandado para outra pessoa não sirva depois. Gerar um código novo revoga o
anterior do mesmo benefício.

**Tudo é reconferido na hora do resgate.** O código pode ter nascido com
saldo suficiente e um carimbo ter vencido no meio do caminho (há um teste que
gera o código às 23:55 e tenta resgatar depois da meia-noite). Quem decide é o
estado no momento do resgate, nunca o do momento da geração.

**Conferência explícita.** O atendente marca que conferiu a conta e o cliente.
É uma linha de proteção barata e deixa claro de quem foi a decisão.

**Vale em qualquer unidade.** O cliente é da rede, não da loja. Por isso o
resgate de uma loja precisa enxergar carimbos das outras, e a concorrência
importa: duas lojas digitando o mesmo código ao mesmo tempo resultam em um
resgate só (teste com 8 threads simultâneas).

## Perfis

| Ação | Atendente | Gerente | Gestão da rede |
|---|---|---|---|
| Confirmar ou recusar visita | só da sua loja | só da sua loja | qualquer loja |
| Resgatar benefício | sim | sim | não (é ação de balcão) |
| Cancelar resgate | não | só da sua loja | não |
| Ver clientes | só quem passou na loja | só quem passou na loja | todos |
| Indicadores | não | da sua loja | da rede |
| Auditoria e gestão de acessos | não | não | sim |

A tabela vive no código como configuração (`PERMISSOES` em `motor.py`), e cada
ação consulta a tabela, em vez de espalhar `if perfil == ...` pelo sistema.

## O que fica de fora da demonstração

- Validar a conta contra o caixa da loja. É a defesa mais forte contra conta
  inventada e depende do sistema de vendas de cada rede.
- Envio de mensagens (aniversário, cliente sumido). O dado para isso existe
  (opt-in, última visita), o canal é outro projeto.
- Persistência. Aqui o estado vive em memória; num servidor real cada ação
  roda numa transação do banco, e a trava única do motor faz esse papel.
