# Plano de implementação: atendimento em tela própria, histórico do atendido e visitas

> **Situação (10/12/2026): etapas 1, 2 e 3 publicadas na VPS; etapa 5 implementada no localhost. Etapas 4, 6 e 7 estão por fazer.**

## 1. Ordem de execução

Cada etapa pode ser publicada sozinha (testes, validação no localhost, cópia do banco e VPS). A ordem segue as dependências: o que muda o banco e é usado por outras etapas vem antes.

| # | Etapa | Depende de | Muda o banco? |
|---|---|---|---|
| 1 | Tipos de atendimento e motivos configuráveis | — | Sim (tabela de motivos) |
| 2 | Atendimento em tela própria, com reserva "Em atendimento" | 1 | Sim (2 campos) |
| 3 | O atendido: cadastro por CPF e vínculo dos registros | — | Sim (maior mudança) |
| 4 | Histórico do atendido | 3 | Não |
| 5 | Atalhos dos formulários, em janela, com os dados já preenchidos | 2 e 3 | Sim (vínculos) |
| 6 | Cargo Coordenador e Visita Domiciliar | 3 | Sim (tabela de visitas) |
| 7 | Entrevista Domiciliar | 6 | Não |

Por que essa ordem:

- **1 antes de 2:** a tela do atendimento já nasce com o formulário final (dois tipos e motivos configuráveis).
- **3 antes de 4, 5 e 6:** histórico, atalhos e visitas dependem de reconhecer a mesma pessoa pelo CPF. Fazer o vínculo uma vez evita refazer as tabelas depois.
- **4 logo depois de 3:** é a forma de conferir se o vínculo ficou certo antes de construir o resto sobre ele.
- **7 depois de 6:** reaproveita a mesma tabela e as mesmas telas.

## 2. Verificação do CPF (feita em 04/12/2026)

- **O cálculo está correto.** Foram testados 11 casos: válido, válido com zero à esquerda, dígito errado, números repetidos, 10 e 12 dígitos, letras, espaços e pontuação. Todos tiveram a resposta esperada.
- **Colar com pontos e traço funciona** na triagem e nas fichas: os pontos são tirados na hora.
- **Fraqueza real: o CPF é opcional.** Sem CPF, a pessoa não entra no histórico. Ver a decisão 2.
- **Dados da produção** (só contagens): dos 960 registros de atendimento, 949 têm CPF e 924 são válidos depois de limpar a pontuação, o que dá **784 pessoas diferentes**.
  - 25 CPFs são inválidos (provável erro de digitação) e ficam sem vínculo.
  - 31 CPFs aparecem com mais de um nome.
  - As 490 certidões e os 7 DSF vindos da planilha **não têm CPF**: não entram no histórico até alguém informar.

## 3. Etapas

### Etapa 1: Tipos de atendimento e motivos configuráveis (feita e publicada em 04/12/2026)

- **Tipos:** o formulário passa a oferecer só *Atendimento administrativo* e *Atendimento psicossocial* (já vem marcado conforme a fila). *Orientação* e *Outro* continuam apenas para exibir os registros antigos.
- **Motivos:** viram uma tabela (`MotivoDoAtendimento`), em vez de lista no código.
  - Valores iniciais: a lista atual **sem** *Psicossocial* e *Segunda via RG*.
  - **Cada unidade tem a sua lista** (decisão 4). Toda unidade nova já nasce com os valores iniciais.
  - Tela em *Administrador → Motivos do atendimento*, na unidade escolhida: criar e remover, só para o administrador do sistema.
  - Remover não mexe no histórico, porque cada atendimento guarda o texto do motivo. Por isso a tela não renomeia: um nome novo não alcançaria os registros antigos.
  - "Outro" fica sempre por último.
- **Também ajusta:** a demonstração (`demo_triagens`) e a importação, que usam a lista antiga.
- **Cuidado:** os registros antigos com *Psicossocial* e *Segunda via RG* continuam existindo; só deixam de ser oferecidos.

### Etapa 2: Atendimento em tela própria, com reserva (feita e publicada em 04/12/2026)

**Reserva ("Em atendimento")**

- Dois campos novos em `Atendimento`: quem atende (`atendente`) e quando começou (`iniciado_em`). O status continua o da fila, e assim a prioridade e o tipo de fila não se perdem se o atendimento for devolvido.
- *Em atendimento* é: pessoa ainda na fila **e** com atendente.
- Ao clicar em *Atender*, o servidor reserva a pessoa com uma única atualização condicional ("só se ainda não tiver atendente"). Dois cliques ao mesmo tempo: só um consegue, e o outro vê "Fulano já está atendendo". É o mesmo cuidado que hoje evita atendimento duplicado.
- Na tela Filas, para os demais usuários: **Em atendimento · Nome**, sem botão. A tela já se atualiza a cada 5 s. Para quem está atendendo, o botão vira *Continuar*.
- Quem está *em atendimento* não conta como *aguardando* (Painel e contador da fila) e não é o "próximo a chamar". O Painel ganha o número de pessoas em atendimento.
- Não muda o TAP, que conta quem entrou numa fila.

**A página do atendimento** (`/triagem/atendimento/<pk>/`, substitui a janela)

- **Cabeçalho:** senha, nome, CPF, chegada, prioridade e fila.
- **Formulário:** tipo, motivos e observações (o que hoje está na janela).
- **Ações:**
  - *Concluir atendimento*: grava o registro de atendimento e tira a pessoa da fila, como hoje.
  - *Devolver à fila*: solta a reserva.
- **Quem abre:** só quem reservou, e o administrador do sistema. Os demais voltam à lista com o aviso.
- **Atendimento esquecido:** fica visível "há 25 min" na lista. O atendente devolve; o Coordenador ou o administrador podem liberar (decisão 3).
- **Fica reservado o espaço** para os atalhos das fichas (etapa 5).

### Etapa 3: O atendido (cadastro por CPF) (feita e publicada em 04/12/2026)

- **Novo modelo `Pessoa`** (o atendido): unidade, CPF e nome. Um CPF por unidade, sem repetição. Continua o **isolamento total** entre unidades: o histórico de uma não aparece na outra.
- **Vínculo:** campo `pessoa` (opcional) em atendimentos, registros de atendimento, DSF, Isenção DMAE e PRÓ-PÃO. A certidão entra no histórico pelo atendimento de origem, porque o CPF da ficha é de quem consta no registro civil, e não de quem pediu.
- **Triagem:** ao registrar com CPF válido, acha ou cria o atendido e vincula. Sem CPF (se a decisão 2 permitir), fica sem vínculo e a pessoa pode ser vinculada depois, na tela do atendimento.
- **Carga dos dados existentes** (migração, com cópia do banco antes):
  - limpa a pontuação, recupera o zero à esquerda e valida o CPF;
  - cria as pessoas por unidade (na produção, cerca de 784) e vincula os registros;
  - CPF com vários nomes: fica o nome mais recente, e cada registro mantém o nome que tinha;
  - CPF inválido: não vincula (a lista fica para revisão).
- **Busca por CPF:** rota que devolve o nome de quem já existe na unidade (só para logados). A visita, a entrevista e a triagem usam para preencher o nome ao digitar o CPF.
- **Cuidado:** é a mudança de maior risco do plano, porque mexe em dados reais. Cópia do banco antes, ensaio da migração numa cópia e conferência das quantidades (como na multiunidade).

### Etapa 4: Histórico do atendido (feita em 11/12/2026)

- **Lista** (`/atendidos/`, no menu *Gestão*): busca por nome ou CPF, 25 por página, com quantidade de atendimentos e data do último.
- **Ficha do atendido** (`/atendidos/<pk>/`): todos os serviços já prestados, do mais recente para o mais antigo: atendimentos (data, tipo, motivos, responsável), DSF, certidões, Isenção DMAE, PRÓ-PÃO e, depois, visitas e entrevistas. Cada linha leva ao registro.
- **Limites:** certidões e DSF antigos sem CPF não aparecem (seção 2). Cada etapa seguinte acrescenta o seu tipo de registro à lista.

### Etapa 5: Atalhos dos formulários (feita no localhost em 10/12/2026)

- **Botões** na página do atendimento: DSF, Certidão, Isenção DMAE e PRÓ-PÃO. O botão do DSF só aparece para quem pode preencher a ficha (Assistente Social, Psicólogo(a), Coordenador e administrador).
- **Janela com a ficha real:** a janela carrega a própria tela da ficha (a mesma validação e as mesmas tabelas), sem o menu, e já com os dados do atendido. Ao salvar, a janela fecha e a página indica automaticamente o preenchimento.
- **Preenchimento:** nome e CPF no DSF, na Isenção DMAE e no PRÓ-PÃO. Na Certidão, só o campo *Quem solicitou* (decisão 5). Os dados vêm do atendimento no servidor: **nome e CPF não vão no endereço da página**.
- **Vínculo:** cada ficha guarda o atendimento de origem (`atendimento`, opcional).
- **Detalhe técnico:** a rota dos formulários aceita exibição em janela só pelo próprio endereço (`SAMEORIGIN`).
- **No celular:** a janela ocupa a tela toda.
- **Confirmação:** as quatro fichas salvas são identificadas pelo vínculo ao atendimento. As duas fichas CadÚnico têm o botão Concluir preenchimento; seus dados não são gravados e a impressão/PDF continua separada. As indicações são registradas ao concluir o atendimento.

### Etapa 6: Cargo Coordenador e Visita Domiciliar

- **Cargo Coordenador:** volta a existir (foi retirado em 23/11/2026 por não ter nenhuma conta). Ver permissões na seção 4 e a decisão 1.
- **Visita Domiciliar** (menu para Assistente Social, Psicólogo(a), Coordenador e administrador): CPF, nome, data, horário e motivo (*DSF* ou *Acompanhamento Familiar*).
  - Ao digitar o CPF, o nome aparece se a pessoa já estiver na unidade. Se não estiver, o nome é digitado e a pessoa é criada ao enviar.
  - Data e horário já vêm preenchidos com hoje e agora (decisão 7).
  - Ao enviar, entra no histórico do atendido.
  - A página lista as visitas registradas.
- **Modelo:** uma tabela só (`VisitaDomiciliar`) com o campo `tipo` (visita ou entrevista), para facilitar o histórico e a etapa 7.

### Etapa 7: Entrevista Domiciliar

- Menu para Administrativo, Coordenador e administrador.
- Mesma tela da visita, com os motivos *Atualização de CadÚnico*, *Novo CadÚnico* e *PRÓ-PÃO*.
- Entra no histórico do atendido.

## 4. Permissões propostas

| Função | Administrador | Coordenador | Assist. Social | Psicólogo(a) | Administrativo |
|---|---|---|---|---|---|
| Atender fila administrativa | ✅ | ✅ | ✅ | ✅ | ✅ |
| Atender fila psicossocial | ✅ | ✅ | ✅ | ✅ | ❌ |
| Liberar atendimento de outra pessoa | ✅ | ✅ | ❌ | ❌ | ❌ |
| Preencher a ficha do DSF | ✅ | ✅ | ✅ | ✅ | ❌ |
| Certidões, Isenção DMAE e PRÓ-PÃO | ✅ | ✅ | ✅ | ✅ | ✅ |
| Ver o histórico do atendido | ✅ | ✅ | ✅ | ✅ | ✅ |
| Visita Domiciliar | ✅ | ✅ | ✅ | ✅ | ❌ |
| Entrevista Domiciliar | ✅ | ✅ | ❌ | ❌ | ✅ |
| Motivos, contas e unidades | ✅ | ❌ | ❌ | ❌ | ❌ |

As demais regras continuam as de hoje. A matriz fecha a pendência de permissões só para o que foi pedido aqui.

## 5. Decisões (respondidas em 04/12/2026)

| # | Pergunta | Resposta |
|---|---|---|
| 1 | Voltar o cargo **Coordenador**? | **Sim**, com acesso a tudo, **só na unidade dele**. As permissões de cada cargo serão trazidas depois |
| 2 | **CPF obrigatório** na triagem? | **Sim**, sem exceção desde 10/12/2026; a opção "Pessoa sem CPF" foi removida a pedido. |
| 3 | **Atendimento esquecido**: como liberar? | Sem limite automático; aparece "há X min"; Coordenador e administrador liberam |
| 4 | **Motivos**: uma lista ou uma por unidade? | **Uma por unidade** ("mesmo padrão de hoje, cada unidade com a sua lista"; a recomendação era lista única) |
| 5 | **Certidão**: o que preencher com o atendido? | Só *Quem solicitou* |
| 6 | **Quem vê** o histórico do atendido? | Todos da unidade, por enquanto |
| 7 | **Data autocomplete** da visita | Já vir com hoje e agora, editáveis |
| 8 | Quem está **em atendimento** continua na lista? | Sim |

## 6. Riscos e cuidados

- **Dados reais:** as etapas 1, 2, 3, 5 e 6 mudam o banco. Cada uma tem cópia do banco antes e ensaio da migração numa cópia.
- **Isolamento entre unidades:** toda rota nova (histórico, busca de CPF, visitas, motivos) entra no teste que percorre todas as páginas com duas unidades.
- **Privacidade:** a busca por CPF mostra o nome de quem está na unidade; vale só para a unidade da conta e para quem está logado. O CPF não vai em endereços de página.
- **Atendimentos em andamento durante a publicação:** a etapa 2 troca a janela por uma página; vale publicar fora do horário de atendimento.
- **Cópia de segurança automática e limite de tentativas de senha** continuam pendentes e seguem como prioridade antes de abrir novas unidades.

## 7. Fora deste plano

Painel com todas as unidades juntas, deferimento e PDFs das fichas, e unir cadastros de uma mesma pessoa entre unidades.
