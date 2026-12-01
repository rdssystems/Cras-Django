# Plano: várias unidades de CRAS (multiunidade)

> **Situação (01/12/2026): publicado na VPS (commit `9cd365f`).** Todos os dados estão no CRAS Morumbi. As recomendações da seção 8 foram aprovadas.

## 1. Objetivo

Um só sistema atendendo várias unidades de CRAS:

- cada usuário é vinculado a uma unidade, com o seu cargo;
- cada unidade enxerga apenas os próprios registros;
- os dados que já estão em produção são do **CRAS Morumbi**;
- tudo é feito e validado no localhost antes de atualizar a VPS.

## 2. Abordagem

**Um banco só, com a unidade marcada em cada registro.** É o caminho que cabe no que existe hoje (Django, SQLite, um endereço público).

| Alternativa | Por que não |
|---|---|
| Um banco por unidade | Cada mudança de estrutura roda várias vezes, o login precisa descobrir o banco e relatórios gerais ficam difíceis |
| Um esquema por unidade (`django-tenants`) | Exige PostgreSQL e um endereço por unidade |
| Uma instalação por unidade | Contas, atualizações e cópias de segurança repetidas; não há portas públicas livres no servidor |

## 3. Regras propostas

Valem se as recomendações da seção 8 forem aceitas.

1. **Unidade:** nome, cidade e ativa/inativa. Não é excluída; é desativada.
2. **Usuário:** pertence a uma unidade e tem um cargo. Sem unidade, não usa o sistema.
3. **Administrador do sistema:** não precisa de unidade. Escolhe na barra superior em qual unidade está trabalhando; tudo o que ele vê e cria vale para ela.
4. **Isolamento:** filas, registros, fichas, TAP e Painel mostram só a unidade atual. Abrir o endereço de um registro de outra unidade responde "não encontrado".
5. **Senha da fila:** a numeração do dia é separada por unidade.
6. **Transferência:** se um servidor muda de unidade, os registros que ele fez continuam na unidade de origem, com o nome dele.
7. **Unidade desativada:** as contas dela não entram; os dados são mantidos.
8. **Login:** não muda. A unidade vem da conta.

## 4. O que muda no sistema

| Parte | Mudança |
|---|---|
| Novo app `unidades` | Modelo `Unidade` e telas de cadastro (só o administrador do sistema) |
| `usuarios` | Campo unidade, obrigatório para quem não é administrador; lista mostra a unidade |
| Acesso | Um passo comum a todas as páginas define a unidade atual (`request.unidade`) |
| Modelos que ganham a unidade | `Atendimento`, `RegistroAtendimento`, `Certidao`, `Dsf`, `IsencaoDmae`, `RequerimentoProPao`, `TapDiario` |
| Linhas das fichas | Pessoas, evoluções e procedimentos herdam a unidade da ficha; não ganham campo |
| Regras de unicidade | Senha: unidade + data + número. TAP: unidade + data |
| Consultas | Todas as listas, edições, o *Atender*, as filas, o Painel e os totais passam a filtrar pela unidade |
| Certidões | A cidade que já vem preenchida passa a ser a da unidade |
| `importar_planilha` | Exige informar a unidade; a trava contra importação repetida vale por unidade |
| `demo_triagens` | Cria e remove a demonstração de uma unidade |
| `/admin/` | Mostra e filtra por unidade |
| Telas | Nome da unidade na barra superior |

O vínculo com a unidade **não permite exclusão em cascata**: uma unidade com registros não pode ser apagada.

## 5. Dados que já existem

Feito por migrações, automaticamente no `migrate`:

1. Cria a unidade **CRAS Morumbi**, se o banco já tiver dados.
2. Marca todos os registros e as contas sem acesso de administrador como dessa unidade.
3. Torna a unidade obrigatória nos registros e troca as regras de unicidade.

O mesmo acontece no localhost, onde os dados de teste e de demonstração também ficam no CRAS Morumbi.

**Conferência:** a quantidade de cada tipo de registro antes e depois deve ser igual, e nenhum registro pode ficar sem unidade.

## 6. Garantia da separação

O maior risco é uma consulta esquecida mostrar dados de outra unidade. Para evitar:

- um único jeito de filtrar (`Modelo.objects.da_unidade(unidade)`), usado por todas as telas;
- testes com duas unidades que percorrem **todas as páginas e ações** e falham se um dado cruzar;
- um teste que falha se surgir uma página nova sem entrar nessa verificação.

## 7. Etapas

O trabalho foi feito numa branch separada (`multi-unidade`), para a versão publicada continuar recebendo correções; já foi juntada à `main`. **Só vai para a VPS completo:** separação pela metade expõe dados.

| Etapa | Entrega | Como validar no localhost |
|---|---|---|
| 1. Base | Unidade, vínculo das contas, migração dos dados para o CRAS Morumbi, unidade na barra | Tudo continua funcionando como CRAS Morumbi |
| 2. Fluxo principal | Triagem, filas, atender, Controle diário, Atendimentos e Painel | Duas unidades com filas e senhas independentes |
| 3. Fichas e TAP | Certidões, DSF, Isenção DMAE, PRÓ-PÃO e TAP | O que é criado numa unidade não aparece na outra |
| 4. Administração | Cadastro de unidades, contas por unidade, seletor do administrador, comandos e `/admin/` | Criar uma unidade de teste e contas de cada cargo |
| 5. Conferência final | Testes de separação e roteiro de uso | Aprovação do usuário |
| 6. Publicação | VPS | Ver abaixo |

**Publicação na VPS:** cópia do banco, junção da branch na `main`, atualização do container, conferência de que todos os registros estão no CRAS Morumbi. Para voltar atrás: restaurar a cópia e a versão anterior do código.

**Colaboração:** a mudança toca quase todos os apps. Vale combinar com o Isaque para evitar alterações grandes nos mesmos arquivos nesse período.

## 8. Decisões (aprovadas em 01/12/2026: valem as recomendações)

| # | Pergunta | Recomendação |
|---|---|---|
| 1 | Um mesmo servidor trabalha em mais de uma unidade? | **Não:** uma unidade por conta. Se sim, é preciso um vínculo por unidade (com cargo em cada uma) e a troca de unidade na barra |
| 2 | Quem cria as contas? | **Só o administrador do sistema.** A alternativa é um responsável por unidade, que gerencia apenas as contas dela |
| 3 | É preciso um painel com os números de todas as unidades juntas? | **Depois.** Primeiro o administrador vê uma unidade por vez |
| 4 | Alguém além do administrador consulta dados de outra unidade (busca de pessoa, Secretaria)? | **Não:** isolamento total |

Não é necessário agora: a lista das outras unidades, que pode ser cadastrada pela tela.

## 9. Roteiro para validar no localhost

1. Entrar com o administrador. A barra superior mostra o seletor **Unidade**, em *CRAS Morumbi*, com os dados de sempre.
2. *Administrador → Unidades → Nova unidade*: criar uma unidade de teste.
3. *Administrador → Usuários → Nova conta*: criar uma conta de cada cargo na unidade de teste.
4. Entrar com uma dessas contas (de preferência em uma janela anônima): filas, Painel, fichas e TAP devem estar vazios.
5. Registrar uma triagem: a senha começa em 1. Atender e conferir o Controle diário.
6. Criar uma certidão, um DSF, um requerimento DMAE, um PRÓ-PÃO e preencher o TAP.
7. Voltar ao administrador: no *CRAS Morumbi* nada disso aparece; ao trocar para a unidade de teste, aparece.
8. Desativar a unidade de teste: a conta dela passa a ver o aviso de conta sem unidade.

## 10. Fora deste plano

Cadastro único de cidadão, transferência de registros entre unidades, deferimento e PDFs das fichas, e as permissões por cargo ainda em aberto. Quando os PDFs forem feitos, o nome da unidade no cabeçalho virá do cadastro.
