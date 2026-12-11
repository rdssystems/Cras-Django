# CLAUDE.md — Gestão CRAS (Django)

## ⚠️ Regras para o agente (leia primeiro)

1. **Leia este arquivo inteiro antes de qualquer mudança.** O Claude Code o carrega no início da sessão; se ele for editado durante a sessão, leia de novo.
2. **Para detalhes**, use o [MAPA_DO_PROJETO.md](MAPA_DO_PROJETO.md): diagrama de modelos, tabela de rotas, histórico de bugs (A1–A7, C1–C2) e achados de risco (B1–B12).
   - Para tudo sobre **várias unidades**, leia o [PLANO_MULTIUNIDADE.md](PLANO_MULTIUNIDADE.md).
   - Para a próxima leva (atendimento em tela própria, histórico do atendido, visitas e entrevistas), leia o [PLANO_ATENDIMENTO_E_HISTORICO.md](PLANO_ATENDIMENTO_E_HISTORICO.md).
3. **Depois de toda mudança, atualize este arquivo na mesma tarefa.** Vale para mudança de comportamento, modelo, rota, regra de negócio, comando, dependência, convenção ou decisão do usuário.
   - Também atualize o MAPA quando a mudança tocar modelos, rotas, regras ou achados.
   - Registre decisões com data (DD/MM/AAAA) na seção 11.
   - Tire da seção 12 o que for resolvido.
   - **Uma tarefa só termina com a documentação em dia.**
4. Ao terminar, diga ao usuário o que mudou aqui e no MAPA.
5. Fale com o usuário em **português do Brasil**. A interface do sistema também é toda em pt-BR.

---

## 1. O que é

Sistema web interno que **substitui a planilha de controle do CRAS** (Centro de Referência de Assistência Social). Cada aba da planilha virou um app Django, exceto o histórico administrativo antigo, **removido em 27/11/2026** (seção 7).

O núcleo é o fluxo **triagem → fila → atendimento**:

1. A recepção registra quem chegou, com o tipo de fila e a prioridade.
2. A pessoa entra numa de **duas filas**: Atendimento administrativo ou Atendimento psicossocial.
3. Um servidor com o cargo certo clica em **Atender**. O sistema grava o atendimento (`RegistroAtendimento`) e tira a pessoa da fila.

O sistema atende **várias unidades de CRAS** (desde 01/12/2026): cada unidade vê só os próprios dados (seção 4.0).

O atendimento é **só presencial**: não existe agendamento online, que foi removido em 23/11/2026.

## 2. Stack e como rodar

| Item | Valor |
|---|---|
| Python / Django | 3.12 / **6.1.2**, versões fixadas em `requirements.txt` (com `openpyxl`, `gunicorn` e `whitenoise`) |
| Ambiente local | `.venv` na pasta do projeto (ignorado pelo git). O Python global da máquina tem Django 5.2 e **não** tem whitenoise: não rode o projeto por ele |
| Banco | SQLite em modo WAL (`db.sqlite3` local, **com dados reais**: ver seção 7). Em produção, o caminho vem de `DJANGO_DB_PATH` |
| Front | Templates Django + CSS próprio (`tema.css`), Bootstrap 5.3 e Bootstrap Icons via CDN. **Apache ECharts 6.1.0** servido localmente, só no Painel |
| Fontes | Google Fonts: Lexend (texto), Kalam (fita da marca), Material Symbols Outlined. Dependem de internet |
| Idioma / fuso | `pt-br` / `America/Sao_Paulo`, `USE_TZ=True` |
| Usuário | `AUTH_USER_MODEL = 'usuarios.Usuario'` |

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt   # uma vez
.venv/Scripts/python manage.py migrate
.venv/Scripts/python manage.py runserver 127.0.0.1:8030   # nesta máquina 80, 3005, 5432-5436, 8000, 8001, 8020, 8080 e 8081 são do Docker
.venv/Scripts/python manage.py test
```

Outras formas de rodar:
- **Docker de desenvolvimento:** `compose.yaml`, com `runserver` na porta 8031 e o `db.sqlite3` local montado. É o caminho do README e do Isaque.
- **Produção:** `compose.prod.yaml`, com gunicorn, configurado por `.env`. Ver a seção 7.1.

**Configuração por ambiente** (`cras/settings.py`):
- Sem variáveis, vale o modo de desenvolvimento: `DEBUG` ligado e chave pública `django-insecure-…`.
- Com `DJANGO_DEBUG=False`, a `DJANGO_SECRET_KEY` é **obrigatória** (sem ela o sistema não sobe), os cookies ficam `Secure` e os estáticos são servidos pelo whitenoise.
- Outras variáveis: `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` (com a porta) e `DJANGO_DB_PATH`. O modelo está em `.env.example`.

## 3. Estrutura

| App | Modelo | Papel |
|---|---|---|
| `cras` | — | Projeto: `settings.py`, `urls.py`, Painel (`views.inicio`), gráficos (`graficos.py`), cópia de segurança (`backup.py`, comando `backup_banco`), template tags (`templatetags/cras_extras.py`), CSS/JS (`static/cras/`) |
| `unidades` | `Unidade` | Unidades de CRAS, unidade atual de cada pedido (middleware), cadastro e testes de separação. Ver 4.0 |
| `pessoas` | `Pessoa` | O atendido, reconhecido pelo CPF dentro da unidade, a busca do nome pelo CPF e a lista e o histórico dos atendidos (`historico.py`). Ver 4.7 |
| `triagem` | `Atendimento` | Triagem, filas, atender e Controle diário. Comandos `importar_planilha` e `demo_triagens` |
| `atendimentos` | `RegistroAtendimento`, `MotivoDoAtendimento` | Registro criado ao concluir o atendimento, lista (um dia por vez; colunas Data, Atendido com CPF, entrada, atendimento e tipo em letra menor embaixo do nome, Motivo, Responsável só com o primeiro nome e Obs. como ícone que abre o texto numa janela; o *Excluir* do administrador pede confirmação numa janela e avisa com toast, desde 11/12/2026) e a tela de motivos do administrador. Ver 4.3 |
| `certidoes` | `Certidao` | Solicitação de 2ª via (ficha do cartório) e acompanhamento até a entrega: lista, cria e edita. Ver 4.6 |
| `dsf` | `Dsf`, `MembroFamiliar` | Menu "DSF": ficha do Diagnóstico Sócio Familiar (cria e edita). Ver 4.6 |
| `dmae` | `IsencaoDmae`, `MembroDmae`, `EvolucaoDmae` | Menu "Isenção DMAE": Requerimento DMAE (lista, cria e edita). Ver 4.6 |
| `propao` | `RequerimentoProPao`, `PessoaProPao`, `ProcedimentoProPao` | Menu "PRÓ-PÃO": Requerimento do PRÓ-PÃO (lista, cria e edita). Ver 4.6 |
| `tap` | — | TAP mensal **calculado** a partir das triagens, sem digitação e sem modelo próprio. Ver 4.6 |
| `administrativo` | — | **Desativado em 27/11/2026.** Só as migrações, que apagam o antigo histórico de qualquer banco. Não recriar |
| `usuarios` | `Usuario`, `FalhaDeLogin` | Usuário com `unidade` e `cargo`; gestão de contas em `/usuarios/`; limite de tentativas de senha (7.2) |

- **Templates:** ficam em `templates/` (uma pasta por app), mais `base.html`, `inicio.html` e `_campo.html`.
- **Mockup de referência:** `stitch_sistema_de_atendimento_cras/` (`DESIGN.md`, `code.html`, `screen.png`). É só inspiração e os nomes nele são fictícios.

Pontos do modelo de dados:
- Todo FK para `Usuario` usa `SET_NULL`: apagar um servidor não apaga histórico.
- Não existe entidade "Cidadão". Nome e CPF se repetem em cada tabela. O CPF só é validado na triagem, no DSF, em Certidões, na Isenção DMAE e no PRÓ-PÃO, com a mesma função (`cras/validadores.py`).
- Peças comuns às fichas ficam no projeto: `cras/campos.py` (campos de modelo), `cras/escolhas.py` (Sim/Não, estado civil, tipo de solicitação, resultado do deferimento), `cras/formularios.py` (datas, `ReaisField`, CPF, linhas das tabelas), `cras/validadores.py` (CPF e CEP) e `cras/fichas.py` (fluxo de salvar a ficha e totais da lista).

## 4. Regras de negócio

### 4.0 Unidades (multiunidade) — LEIA antes de mexer em qualquer consulta

- **Modelos com unidade:** `Atendimento`, `RegistroAtendimento`, `Certidao`, `Dsf`, `IsencaoDmae`, `RequerimentoProPao`, `MotivoDoAtendimento` e `Pessoa` herdam de `ModeloDaUnidade` (FK `unidade`, obrigatória, `PROTECT`). Linhas das fichas herdam a unidade da ficha.
- **Toda consulta de tela filtra** com `Modelo.objects.da_unidade(request.unidade)`, inclusive no `get_object_or_404` (registro de outra unidade = 404). Com `None`, não devolve nada.
- **Ao criar**, grave `unidade=request.unidade` (nas fichas, `tela_de_ficha()` já faz). A unidade **nunca** vem do formulário: forms com `exclude` precisam listar `unidade`.
- **Rota nova:** classifique-a em [unidades/tests_isolamento.py](unidades/tests_isolamento.py), senão o teste falha.
- **`request.unidade`** ([unidades/middleware.py](unidades/middleware.py)):
  - servidor: a unidade da conta. Sem unidade ativa, recebe uma página de bloqueio (403) e só consegue sair;
  - administrador do sistema: a escolhida no seletor da barra superior (sessão); sem escolha, a da conta ou a primeira ativa. Sem nenhuma unidade ativa, é levado a *Nova unidade*.
- **Troca em outra aba:** para o administrador, o `base.html` põe em cada formulário POST de `main` o campo `unidade_da_pagina`; se a unidade mudou, nada é salvo.
- **Unidades** (`/unidades/`, só administrador): nome (único), cidade (já vem na ficha de certidão) e ativa. Não há exclusão.
- **Senha da fila** é única por unidade.
- **Transferência:** mudar a unidade de uma conta não move os registros que ela fez.

### 4.1 Triagem (`/triagem/registrar/`)
- **Campos:** CPF válido **obrigatório** (ver 4.7), nome, **tipo de fila** e **prioridade**. O **CPF vem primeiro** e recebe o foco: o nome fica travado até o CPF ter 11 números e ser conferido (ao digitar o 11º número ou ao dar Tab). Se a unidade já tem esse atendido, o nome é preenchido e continua travado; se não tem, o nome é liberado e recebe o foco. Mudar o CPF apaga o nome que veio do cadastro. Se o formulário voltar com erro, tudo fica editável. Sem JavaScript, os campos funcionam normalmente.
  - Tipo de fila: *Atendimento administrativo* ou *Atendimento psicossocial*.
  - Prioridade: sem prioridade, 60+, 80+, PcD, Autista, Gestante ou criança de colo, Libras.
- **Status combinado:** o banco guarda um só `status`, no vocabulário da planilha (ex.: `AGUARDANDO ATENDIMENTO PSICOSSOCIAL 60+`). A conversão está em `STATUS_DA_FILA` ([triagem/models.py](triagem/models.py)) e é feita no `save()` do [triagem/forms.py](triagem/forms.py).
- **Resolvido na triagem:** a caixa *Orientações Realizadas na triagem* grava `ATENDIDO TRIAGEM / ORIENTAÇÃO`, e a pessoa não entra na fila.
- **Status ao todo:** são 17. Destes, **15 são de fila** (`FILAS` / `STATUS_FILA`) e 2 são finais (`ATENDIDO` e `ATENDIDO TRIAGEM / ORIENTAÇÃO`).
  - `REUNIÃO` continua no modelo só para registros antigos e não é oferecido na triagem.
- **Senha:** o `numero` é sequencial por dia **em cada unidade**, com constraint única (`unidade`, `data`, `numero`). Se houver colisão, o `save()` tenta o próximo número (até 5 vezes).
- **Hora de entrada:** `hora_entrada` usa `default=hora_atual`, e não `auto_now_add`, para o importador gravar a hora da planilha.

### 4.2 Filas e ordem de chamada
- **As duas filas:** `listas_de_chamada(unidade, dia)` devolve a fila administrativa e a psicossocial, cada uma com `itens`, `count` e `espera_max`.
- **Ordem de chamada:** **80+** → **demais prioritários** (60+, PcD, Autista, Gestante/colo, Libras) → **geral**. Empate pela senha, ou seja, pela ordem de chegada.
- **Painel (`/`):** mostra as duas filas com os 5 próximos (`ITENS_POR_FILA_NO_PAINEL`).
- **Tela Filas (`/triagem/filas/`):** mostra a lista completa de cada fila. Cada pessoa tem o botão *Atender* e, se alguém já estiver atendendo, a etiqueta **Em atendimento** com o nome e "há X min" (ver 4.3). Quem está em atendimento fica na mesma posição, sem número de ordem, e **não conta como aguardando** (contador da fila, Painel e espera média).
- **Atualização automática (02/12/2026):** Filas (a cada 5 s), Controle diário de hoje (10 s) e os indicadores do Painel (15 s) se atualizam sozinhos.
  - O servidor responde `{versao}` se nada mudou ou `{versao, html}` se mudou (`cras/atualizacao.py`: `versao_de` e `resposta_atualizavel`); as rotas são `triagem:filas_atualizar`, `triagem:controle_atualizar` e `indicadores`.
  - No navegador, `cras/js/atualizar.js` lê `data-atualizar` (endereço), `data-versao`, `data-unidade` e `data-intervalo`. Mostra "Atualizado às HH:MM:SS" (`data-atualizado`).
  - Não troca o HTML com um modal aberto (ninguém perde o que digitou); aba em segundo plano não consulta; 3 falhas seguidas espaçam as tentativas (até 60 s); sessão encerrada ou acesso negado para de consultar; unidade diferente da página (administrador trocou em outra aba) recarrega.
  - Os modais usam um ouvinte único no documento (`base.html`), para valerem depois que a lista é redesenhada; `window.marcarFormularios()` refaz o campo `unidade_da_pagina`.
  - É polling com resposta mínima, e não WebSocket, porque o gunicorn usa processos síncronos. Para atualizar outra tela: parte da página em um `_parcial.html`, rota que usa `resposta_atualizavel`, `data-atualizar` no contêiner e a rota classificada em `unidades/tests_isolamento.py`.

### 4.3 Atender: reserva, página do atendimento e motivos (04/12/2026)
- **Fluxo:** *Atender* (na fila) → página do atendimento → *Concluir* ou *Devolver*. Não há mais janela (modal) com o formulário.
- **Reserva "Em atendimento":** `Atendimento.atendente` e `iniciado_em`. O status continua o da fila, e assim a prioridade volta intacta se for devolvido. `em_atendimento` = ainda na fila **e** com atendente.
  - `POST /triagem/atender/<pk>/` reserva com `UPDATE ... WHERE status = <lido> AND atendente IS NULL`: dois cliques ao mesmo tempo, só um leva; o outro vê "Fulano já está atendendo". Quem já reservou e clica de novo vai direto para a página (*Continuar*).
  - `GET /triagem/atendimento/<pk>/`: página com os dados da pessoa, tipo, motivos e observações. Só quem reservou e o administrador do sistema abrem; sem reserva, volta à lista.
  - `POST .../concluir/`: grava o `RegistroAtendimento` e tira a pessoa da fila (`ATENDIDO`, `hora_atendimento`, `servidor1`), tudo numa transação. Só quem reservou (ou o administrador) conclui; duplo clique ou reserva perdida não grava nada.
  - `POST .../devolver/`: solta a reserva. Quem atende devolve; **Coordenador e administrador liberam** o atendimento de outro. Não há tempo limite automático: a lista mostra "há X min".
- **Tipo de atendimento:** só *Atendimento administrativo* e *Atendimento psicossocial* são oferecidos (`RegistroAtendimento.TIPOS_OFERECIDOS`; já vem marcado conforme a fila). *Orientação* e *Outro* continuam em `Tipo` só para exibir registros antigos; um tipo não oferecido vira administrativo.
- **Motivos configuráveis por unidade:** tabela `MotivoDoAtendimento` (cada unidade tem a sua lista).
  - Toda unidade nova nasce com `MOTIVOS_PADRAO` (sinal em `atendimentos/signals.py`), que **não** tem *Psicossocial* nem *Segunda via RG* (retirados em 04/12/2026). As unidades que já existiam receberam a lista pela migração `atendimentos/0009`.
  - Tela `/atendimentos/motivos/` (menu *Administrador → Motivos do atendimento*, só administrador, na unidade escolhida): **criar** (maiúsculas, sem repetir) e **remover**. Não há renomear: o texto gravado nos atendimentos antigos não acompanharia. Remover não muda o histórico.
  - `motivos_da_unidade(unidade)` devolve a lista com **OUTRO sempre por último**. São gravados em `motivo` (texto), separados por `; `, na ordem da lista; `RegistroAtendimento.juntar_motivos(escolhidos, validos)` descarta o que não estiver na lista da unidade; a propriedade `.motivos` devolve a lista.

### 4.4 Cargos e permissões
- **Cargos (4):** Assistente Social (`ASSISTENTE_SOCIAL`), Psicólogo(a) (`PSICOLOGO`), Coordenador(a) (`COORDENADOR`, de volta em 04/12/2026) e Administrativo (valor gravado `TECNICO_ADMINISTRATIVO`, rótulo "Administrativo").
- **Administrador do sistema:** é o superusuário, que pode não ter cargo.
- **Quem atende o quê:** `pode_atender(usuario, status)`:

| Usuário | Fila psicossocial | Fila administrativa |
|---|---|---|
| Administrador (superusuário) | ✅ | ✅ |
| Psicólogo(a), Assistente Social, Coordenador(a) | ✅ | ✅ |
| Administrativo | ❌ | ✅ |

- **Coordenador(a)** (04/12/2026): acesso a tudo, **só na unidade dele**. Atende as duas filas, faz a ficha do DSF (`CARGOS_DO_DSF`) e pode **liberar** o atendimento que outro servidor deixou aberto (`pode_liberar`). Não gerencia contas, unidades nem motivos: isso é só do administrador do sistema. As permissões finas de cada cargo serão trazidas pelo usuário depois.
- **Visualização e outras telas:** todo usuário logado vê as duas filas e acessa as outras telas, com uma exceção: a ficha do DSF (só Assistente Social, Psicólogo(a) e administrador, seção 4.6). **O restante ainda não foi decidido pelo usuário** (seção 12).

### 4.5 Contas de usuário (`/usuarios/`)
- **Acesso:** só para superusuário (decorator `somente_administrador`). O menu *Administrador* (Usuários, Unidades e Motivos do atendimento) só aparece para ele.
- **Unidade:** obrigatória, exceto para administrador. A nova conta já vem com a unidade em uso.
- **Só o administrador do sistema** cria contas e unidades; também é o único que entra no `/admin/` (que mostra todas as unidades).
- **O que dá para fazer:** criar (a senha é digitada pelo administrador, com os validadores do Django), editar, definir nova senha e desativar/reativar.
- **Sem exclusão:** desativar impede o login e mantém o histórico.
- **Cargo:** obrigatório, exceto para administrador.
- **Administrador do sistema:** a caixa liga `is_superuser` e `is_staff`.
- **Proteção contra se trancar fora:** o administrador não consegue tirar o próprio acesso nem desativar a própria conta.
- **Limite de tentativas de senha:** ver 7.2. Quem foi bloqueado volta sozinho em até 15 minutos; o administrador libera antes com `liberar_login` (seção 8) ou apagando as linhas em *Tentativas de login que falharam*, no `/admin/`.

### 4.6 Outros módulos
- **Quatro formulários (26/11/2026):** o menu *Gestão* tem uma opção para cada página: **DSF** (`/dsf/`), **Certidões** (`/certidoes/`), **Isenção DMAE** (`/isencao-dmae/`) e **PRÓ-PÃO** (`/pro-pao/`). Não há abas dentro das páginas (foram criadas e retiradas no mesmo dia, a pedido).
  - Cada página vai ter o próprio botão (*Novo DSF*, *Nova Certidão*…), o próprio formulário e a própria lista, e os registros precisarão ser **deferidos depois**. O usuário enviou um documento Word por página: **não inventar campos que não estejam neles**.
  - Hoje: **as quatro páginas têm a ficha nova** (abaixo). Faltam o deferimento e os PDFs.
- **Ficha do DSF (26/11/2026)**, cópia do documento Word "Diagnóstico Sócio Familiar – DSF" do CRAS Morumbi:
  - *Novo DSF* (`/dsf/novo/`) e *Editar* (`/dsf/<pk>/editar/`), em `templates/dsf/form.html`, na ordem do papel: 1. Solicitação; I. Identificação; II. Composição familiar (4 linhas, com adicionar e remover); III. Condição socioeconômica; 2. Abordagem domiciliar: IV. Habitabilidade, VI. Saúde (o documento não tem a seção V), VII. Benefícios sociais e as duas abordagens (data e técnico).
  - Obrigatórios: **data, benefício e nome**. O resto é preenchido aos poucos, porque a visita domiciliar vem depois da solicitação.
  - **Quem faz a ficha:** só **Assistente Social** e **Psicólogo(a)**, além do administrador do sistema (`pode_preencher_dsf` em `dsf/models.py`). O Administrativo vê a lista, mas não tem *Novo DSF* nem *Editar*, e as rotas o recusam.
  - A ficha nasce **PENDENTE** (`resultado` vazio). Só um DSF pendente pode ser editado (`Dsf.pendente`).
  - **VIII. Parecer não está na ficha**: Deferida/Indeferida, texto do parecer, técnico, CRESS/MG e data serão a etapa de deferimento (a fazer). Depois dela vem o **PDF** no layout do documento (a fazer).
  - `tecnico_responsavel` é quem criou a ficha; editar não troca.
  - Valores em reais aceitam `1.412,50`, `1412,5` ou `R$ 600` (`ReaisField`). Renda familiar e per capita são digitadas, sem cálculo automático.
  - Registros da planilha têm `ficha_preenchida=False`: não contam como pendentes e não abrem a ficha.
- **DSF:** *Benefício solicitado* é uma escolha entre `Dsf.Beneficio`: Cesta Básica, Fralda e Absorvente.
  - O técnico é a conta de quem cadastrou (`tecnico_responsavel`) ou o nome vindo da planilha (`tecnico_legado`). As telas usam `tecnico_nome`.
- **Ficha de Certidões (26/11/2026)**, cópia do documento Word "Solicitação de Registro Civil":
  - *Nova certidão*: 2ª via de **Nascimento, Casamento, Óbito** e **Com averbação** (pelo menos uma marcada), data e cidade do cartório (já vem a cidade da unidade); registrado(a): nome (`de_quem`), filiação, nascimento, CPF, telefone, endereço, bairro, CadÚnico e NIS; responsável que assina (`quem_solicitou`) e parentesco.
  - Obrigatórios: tipo, data, nome e nome do responsável.
  - **Acompanhamento** (recebimento, contato, entrega, observações) aparece só no *Editar*.
  - Qualquer usuário logado cria e edita (o usuário não definiu cargo para certidões).
  - Registros da planilha (`ficha_preenchida=False`) podem ter o acompanhamento editado sem marcar o tipo.
  - Falta: deferimento e PDF. O texto legal, o cabeçalho e as assinaturas são fixos e entram só no PDF. No documento original há "CADSTRADO" e um número de 11 dígitos solto no meio da declaração: **não copiar esses erros para o PDF** (o número não é registrado em lugar nenhum do projeto).
- **Certidões:** o servidor é a conta (`servidor`) ou o nome vindo da planilha (`servidor_legado`). As telas usam `servidor_nome`. Há também um campo livre de `observacoes`.
- **Ficha da Isenção DMAE (26/11/2026)**, cópia do documento Word "Requerimento DMAE" (Leis 309 e 315 de 2003):
  - *Novo Requerimento DMAE* (`/isencao-dmae/novo/`) e *Editar* (`/isencao-dmae/<pk>/editar/`): solicitação (**1ª vez** ou **Renovação**), data e código do imóvel; I. Identificação; II. Composição familiar (2 linhas, com adicionar e remover) e renda familiar digitada; III. Situação habitacional, separada em **tipo** (casa, barraco, apartamento) e **situação** (própria, alugada, financiada, cedido, invasão), e "possui mais de um imóvel?"; IV. Consumo de água de 3 meses (`MM/AAAA` e m³); V. Evolução (data e procedimento, quantas linhas quiser); VI. Parecer social.
  - Obrigatórios: tipo de solicitação, data e nome. Na evolução, uma linha começada exige data e procedimento.
  - O **consumo médio é calculado** (`IsencaoDmae.consumo_medio`): média dos meses preenchidos, com 1 casa decimal. Não é gravado.
  - Nasce **PENDENTE** (`resultado` vazio) e só pode ser editado enquanto pendente. `servidor` é quem criou.
  - Qualquer usuário logado cria e edita, inclusive o parecer social (o usuário não definiu cargo).
  - Falta: deferimento e PDF (cabeçalho, leis e assinaturas entram só no PDF). Ao fazer o deferimento, decidir se a evolução continua aberta depois dele.
- **Ficha do PRÓ-PÃO (26/11/2026)**, cópia do documento Word "Requerimento do PRÓ-PÃO":
  - *Novo Requerimento PRÓ-PÃO* (`/pro-pao/novo/`) e *Editar* (`/pro-pao/<pk>/editar/`): tipo (**1ª vez** ou **Renovação**) e data; I. Identificação (com data de nascimento, número, complemento, CEP, documento de identidade e SSP/UF); II. Composição familiar (4 linhas na tela, o papel tem 8); III. Renda familiar; IV. Situação habitacional (própria, cedida, alugada, financiada ou ocupação, com valor e detalhe da ocupação); V. Análise do sistema (2º imóvel, em nome de titular e/ou cônjuge, endereço, sistema e data); Procedimentos (data e texto, quantas linhas quiser).
  - Obrigatórios: tipo, data e nome. **Titular/Cônjuge** só podem ser marcados com "Possui 2º imóvel". O CEP é gravado como `00000-000`.
  - Nasce **PENDENTE** e só pode ser editado enquanto pendente. `servidor` é quem criou. Qualquer usuário logado preenche tudo, inclusive a seção V.
  - Falta: deferimento e PDF (cabeçalho, declaração de veracidade e assinaturas entram só no PDF).
- **TAP (02/12/2026, `/tap/`):** é **calculado**, sem campos para digitar. O TAP do dia é o número de pessoas que entraram numa das duas filas (administrativa ou psicossocial) na unidade, **sem** as resolvidas na triagem (a caixa *Orientações Realizadas na triagem*, status `ATENDIDO TRIAGEM / ORIENTAÇÃO`).
  - Conta todo `Atendimento` do dia, **menos** esse status: quem ainda aguarda, quem já foi atendido e quem foi embora sem atendimento. A tela mostra só os dias com TAP maior que zero, o total do mês e a navegação entre meses (sem meses futuros).
  - O antigo `TapDiario` (valores digitados) foi **apagado** em 02/12/2026, a pedido do usuário (migração `tap/0004`); não recriar. A aba do TAP da planilha não é importada.
- **Indicador "Atendidos" do Painel:** conta só `ATENDIDO`, sem os resolvidos na triagem. É uma decisão de negócio em aberto (B9 no MAPA).

### 4.7 O atendido (cadastro por CPF, 04/12/2026)

- **`Pessoa`** (app `pessoas`): unidade, CPF (11 números) e nome. **Um CPF por unidade** (restrição no banco; sem CPF pode repetir). Cada unidade enxerga só os seus atendidos.
- **Vínculo:** campo opcional `pessoa` em `Atendimento`, `RegistroAtendimento`, `Dsf`, `IsencaoDmae` e `RequerimentoProPao`. **Certidões** também têm `pessoa` (migração `certidoes/0008`, 11/12/2026), mas vinda do **atendimento de origem** e não do CPF da ficha (que é da pessoa registrada, outra). As anteriores sem atendimento de origem ficam sem vínculo. Quem não tem CPF válido fica sem vínculo.
- **Regras** (`pessoas/servicos.py`): `cpf_limpo()` tira a pontuação e recupera o zero à esquerda que a planilha perdeu (só vale se fechar nos dígitos verificadores); `pessoa_do_cpf(unidade, cpf, nome)` acha ou cria a pessoa e **mantém o nome do primeiro cadastro** (cada registro guarda o nome que foi digitado nele).
- **Triagem:** o CPF válido é **obrigatório**, sem a antiga opção *Pessoa sem CPF*. Ao registrar, o atendido é achado ou criado e vinculado. Ao digitar os 11 números, a tela completa o nome de quem já foi atendido na unidade (`GET /atendidos/buscar/?cpf=`, que devolve `{encontrado, nome}` só da unidade em uso).
- **Atendimento:** não permite abrir, usar fichas ou concluir sem CPF válido. Triagens antigas sem CPF são completadas pela fila (`triagem:completar_cpf`), antes de avançar; uma reserva antiga é preservada, e só seu responsável ou o administrador pode completá-la. Um atendimento antigo com CPF válido ainda sem vínculo é associado automaticamente ao reservar ou concluir; o registro concluído leva a mesma pessoa.
- **Fichas** (DSF, Isenção DMAE, PRÓ-PÃO): ao salvar, o CPF da ficha vincula (ou troca, ou solta) o atendido (`tela_de_ficha`); se a ficha nova, aberta de um atendimento, não tiver CPF válido, vale o atendido desse atendimento. O formulário nunca recebe `pessoa`.
- **Importação:** CPF válido da planilha (com pontuação ou sem o zero à esquerda) vira atendido e é gravado só com números; CPF inválido fica como estava, sem vínculo.
- **Carga dos dados existentes** (migração `pessoas/0002`, 04/12/2026): criou os atendidos dos CPFs já gravados, por unidade; CPF com vários nomes virou uma pessoa só, com o nome do registro mais recente. As **certidões e os DSF da planilha não têm CPF** e continuam fora do histórico.
- **Lista e histórico (etapa 4, 11/12/2026):** menu *Gestão → Atendidos*, para todo usuário logado da unidade.
  - `/atendidos/`: busca por nome ou CPF (com ou sem pontuação), 25 por página, com idas ao CRAS (triagens), atendimentos e última ida.
  - `/atendidos/<pk>/`: totais (idas, atendimentos, DSF, certidões, DMAE, PRÓ-PÃO, Cad-único) e a linha do tempo, da mais recente para a mais antiga, com atendimentos, triagens sem registro de atendimento (orientação, quem foi embora, quem aguarda), as quatro fichas e os Cad-único marcados no atendimento. Cada linha tem *Abrir* (a ficha, se ainda editável, ou a lista do dia/da ficha).
  - Montado em `pessoas/historico.py`: **tela nova de registro deve acrescentar o seu tipo ali** (visitas e entrevistas, etapas 6 e 7).
  - Só entra o que está ligado à pessoa: certidões e DSF da planilha, sem CPF, ficam de fora.

## 5. Painel e gráficos

- **Arquivos:** os dados são agregados em [cras/graficos.py](cras/graficos.py) e desenhados por [cras/static/cras/js/painel-graficos.js](cras/static/cras/js/painel-graficos.js).
  - O Django entrega tudo via `json_script` e o JS não faz requisições.
- **Seção "Últimos 30 dias"** (sistema novo): atendimentos por dia (colunas empilhadas por desfecho), tipo de atendimento e chegadas por horário.
  - Quem ainda está na fila **hoje** aparece como "Aguardando" (cinza `#7c8ba1`), não como "Sem atendimento".
- É a única seção. A *Histórico administrativo* (5 gráficos da planilha) foi removida em 27/11/2026.
- **Cores dos gráficos** (validadas para daltonismo): teal `#0d9488`, azul `#3b82f6`, âmbar `#d97706`. Não use o teal da marca (`#0f766e`) em gráficos.
- **Gotcha do ECharts 6:** o `containLabel` mede os rótulos **sem** a fonte global. Ponha `fontFamily` em cada `axisLabel`, `label` e `legend.textStyle`, usando o helper `texto()`, senão o rótulo sai cortado.
- **Tabela:** cada gráfico tem um botão que troca para uma tabela com os mesmos números.

## 6. Front-end: convenções

- **Padrão visual da Secretaria** (desde 24/11/2026): siga o [front-rules.md](front-rules.md), que é o manual comum aos sistemas (referência: Naicas).
- **Tema:** tudo em [cras/static/cras/css/tema.css](cras/static/cras/css/tema.css).
  - Um segundo bloco `:root` aplica a paleta da Secretaria sobre os tokens antigos: `--cor-primaria` anil `#2b3a8c`, `--cor-critica` urucum `#c8471f`, `--cor-atencao` ipê `#f2b705`, `--cor-sucesso` folha `#2e7a4c` e `--cor-fundo` `#f3f4f8`.
  - Fonte Lexend; a marca é a "fita" `marca-fita` (Kalam). A navegação fica numa barra superior, com o menu "Gestão" recolhível.
  - Não há modo escuro.
- **Barra superior:** `.topbar-unidade` mostra o nome da unidade (servidor) ou o seletor (administrador).
- **CSS e JS próprios sempre com `{% static_v 'caminho' %}`** (`cras_extras`), que acrescenta `?v=<mtime>`. Sem isso, o navegador usa o arquivo velho do cache e a página aparece quebrada (aconteceu em 23/11/2026).
- **Campos de formulário:** use `{% include '_campo.html' with campo=form.x %}`, que mostra rótulo, asterisco de obrigatório e erros, e também trata checkbox. Os forms com `novalidate` mostram os erros do Django.
- **Escolha única em botões:** `{% include '_opcoes.html' with campo=form.x %}` (radio). Fichas longas usam a classe `ficha`.
- **Linhas que entram e saem** (composição familiar, evolução): `{% include '_tabela_linhas.html' with formset=... botao='...' icone='...' %}` com o script `cras/js/ficha.js`, que também limpa o campo de CPF. O formset precisa de `can_delete=True` e prefixo próprio.
- **Ficha nova com tabelas:** a view usa `tela_de_ficha()` e `contar_situacoes()` (`cras/fichas.py`); as linhas usam `LinhaForm` ou `LinhaDePessoaForm` e `formset_de_linhas()`. Não copie esse fluxo para dentro do app.
- **Lista com deferimento:** `_cartoes_de_situacao.html` (pendentes, deferidos, indeferidos) e `_situacao.html` (etiqueta; o objeto precisa de `resultado` e `pendente`).
- **Nada de alerta do navegador** (`confirm()`, `alert()`, `prompt()`; um teste em `cras/tests.py` cobra). Para confirmar uma ação, ponha no botão de envio `data-confirmar="texto"` (mais `data-confirmar-titulo`, `data-confirmar-botao` e `data-confirmar-perigo`): o `base.html` abre a janela e, ao confirmar, envia o formulário com o mesmo botão (vale `formaction` e `formnovalidate`). Em JavaScript, `window.confirmarAcao({titulo, texto, botao, perigo}, funcao)`.
- **Aviso depois da ação:** `messages.success(request, '…', extra_tags='toast')` mostra o aviso temporário (toast, some em 6 s). Hoje usam: excluir atendimento, adicionar e remover motivo, devolver e liberar atendimento e ativar ou desativar conta; as demais mensagens de sucesso continuam como faixa fixa.
- **Datas:** sempre com `campo_de_data()` de `cras/formularios.py`; sem o formato ISO, o `<input type="date">` abre vazio na edição.
- **Componentes existentes:**
  - estrutura: `card`, `card-pad`, `topo-pagina`, `titulo-secao`, `form-row`;
  - botões: `btn btn-primario` / `btn-secundario` / `btn-verde` / `btn-sm`;
  - etiquetas: `badge-pill badge-{verde,ambar,azul,teal,vermelho,neutro}`;
  - modal: `data-modal-abrir` / `data-modal-fechar`, no `base.html` (sem uso hoje; volta nos atalhos dos formulários);
  - cores por fila: `tone-teal` = administrativo e `tone-azul` = psicossocial, via variável `--tone`.
- **Ícones:** Material Symbols, com `<span class="material-symbols-outlined">nome</span>`.
- **Preferência do usuário: interface enxuta.**
  - Nada de caixas "Como funciona", dicas, referências à lei de prioridade ou subtítulos explicativos.
  - Subtítulo só quando mostra um dado (ex.: "5.862 sem motivo informado").
- **Nomes:** os vindos da planilha são em MAIÚSCULAS, e as telas exibem como estão.

## 7. Dados, privacidade e git — CRÍTICO

- **Dados reais de cidadãos:** `db.sqlite3`, `PROJETO BANCO DE DADOS - CRAS.xlsx` e `summary.json` têm **nome, CPF e telefone reais**. Eles **nunca** vão para o git, e o `.gitignore` já os exclui.
- **Repositório:** `origin` = https://github.com/rdssystems/Cras-Django (branch `main`), e é **PÚBLICO**.
  - Antes de qualquer commit, confira `git diff --cached --name-only`.
  - Não coloque dados reais em testes, fixtures, docs ou commits.
- **Git da pasta pessoal:** a pasta do projeto fica dentro de um repositório git acidental na pasta pessoal do usuário.
  - Rode git **sempre de dentro da pasta do projeto**, que tem `.git` próprio.
  - Nunca faça `git add -A` a partir da pasta pessoal.
- **Commit e push: liberados** (autorização permanente do usuário, 26/11/2026).
  - Commite e envie ao terminar cada mudança testada, e depois atualize a VPS quando a mudança for para produção.
  - A permissão fica em `.claude/settings.local.json` (local, fora do git).
  - Continue conferindo o que entra no commit: nada de dados reais, `.env` ou o `klisman-note` local do `settings.py`.
- **Demonstração no banco:** desde 23/11/2026 o banco local tem **dados fictícios de demonstração** (`demo_triagens`).
  - Avise o usuário antes de qualquer uso real, exportação ou relatório.
  - Para limpar: `python manage.py demo_triagens --remover`.
- **Antes de mudar o schema ou rodar comandos que escrevem no banco:** faça uma cópia do `db.sqlite3` fora do projeto.
- **O banco da VPS é outro**, separado do local. Ele começou vazio em 26/11/2026 e, no mesmo dia, recebeu a planilha atual do CRAS Morumbi (`BANCO DE DADOS MORUMBI.xlsx`, a pedido do usuário). Nunca copie o banco local (com dados antigos e com a demonstração) para a VPS sem o usuário pedir.
- **Histórico administrativo removido (27/11/2026):** os registros da aba `1S2024 ATENDIMENTO ADMINISTRATI` não deveriam estar no sistema. Página, menu, gráficos, modelo e dados foram apagados.
  - Não voltar a importar essa aba. Uma cópia antiga do banco só pode ser restaurada rodando o `migrate` em seguida, que apaga o histórico de novo.
- **Banco local e VPS já estão no formato multiunidade** (01/12/2026). Para desfazer no banco local: `python manage.py migrate unidades zero` (testado; só funciona com uma única unidade com dados) ou restaurar uma cópia anterior.
- **Planilhas:** toda planilha `.xlsx` na pasta tem dados reais e fica fora do git. Depois de importada na VPS, o arquivo é apagado de lá.

### 7.1 Produção (VPS, desde 26/11/2026)

- **Endereço público:** https://servidor-test.taile3dafe.ts.net:10000, pelo **Tailscale Funnel** (público na internet).
  - No mesmo host, a 443 é o Naicas e a 8443 é o Jellyfin. A 10000 era a última porta de Funnel livre.
- **Servidor:** `servidor-test` (ZimaOS), alcançado pelo IP do Tailscale. O usuário e a senha do SSH ficam com o usuário e não são registrados em lugar nenhum.
  - Docker exige `sudo` (com senha).
  - O OpenSSH 10 de lá bloqueia por alguns segundos quem errou o login (PerSourcePenalties). Espere e tente de novo; não fique testando usuários.
- **Pasta:** `/DATA/AppData/Cras-django`, um `git clone` do GitHub, como o Naicas.
  - `.env` com `chmod 600`, chave própria gerada no servidor.
  - O banco fica em `dados/db.sqlite3`, uma pasta montada inteira por causa dos arquivos do WAL.
- **Container:** `cras-app` (`compose.prod.yaml`), escutando só em `127.0.0.1:8031`.
  - Ao subir, roda `migrate`, `collectstatic` e gunicorn com 3 workers.
- **Funnel:** `docker exec tailscale tailscale funnel --bg --https=10000 http://127.0.0.1:8031`.
  - O Tailscale roda no container `tailscale`, com rede do host.
  - Para ver a configuração: `docker exec tailscale tailscale funnel status`.
- **Multiunidade no ar (01/12/2026):** uma unidade, *CRAS Morumbi*, com todos os dados. As 3 contas existentes são de administrador (sem unidade e sem cargo): quando houver outras unidades, a equipe de cada uma precisa de conta comum, com unidade e cargo.
- **Voltar atrás na multiunidade:** restaurar `dados/backup-antes-multiunidade-20261201.sqlite3` e usar o commit `67c36a8`.
- **Cópia de segurança automática (04/12/2026):** todo dia às **2h** (horário de Brasília), o temporizador `cras-backup.timer` (systemd) chama `docker exec cras-app python manage.py backup_banco`. A cópia vai para `/DATA/AppData/Cras-django/backups/` (`db-AAAAMMDD-HHMMSS.sqlite3`, modo 600), é conferida (`integrity_check`) e o rodízio guarda a mais nova de cada um dos **últimos 14 dias** e de cada uma das **últimas 8 semanas**.
  - Instalação (já feita): `cd /DATA/AppData/Cras-django && sudo bash deploy/instalar_backup.sh` (arquivos em `deploy/`).
  - Ver: `systemctl list-timers cras-backup.timer`, `journalctl -u cras-backup.service` e `ls backups/`. Rodar agora: `sudo systemctl start cras-backup.service`.
  - O **Painel do administrador** mostra "Cópia de segurança: dd/mm hh:mm" e fica vermelho se a última tiver mais de 36 h (ou não houver nenhuma).
  - **Restaurar:** parar o `cras-app`, copiar a cópia escolhida sobre `dados/db.sqlite3` (apagando `db.sqlite3-wal` e `-shm`) e subir de novo. As cópias manuais `backup-antes-*.sqlite3` em `dados/` não entram no rodízio.
  - **Fora da VPS ainda não existe:** a ideia é o Cloudflare R2 com cifragem `age` (pendência 0); sem isso, uma falha do disco perde banco e cópias juntos.
- **Atualizar:** `cd /DATA/AppData/Cras-django && git pull && sudo docker compose -f compose.prod.yaml up -d --build`.
- **Versão no ar (11/12/2026):** commit `9716688` (ajustes da triagem e do atendimento, do Isaque, sem migração), antes o `28fb4e3` (janelas de confirmação e toasts), `1880163` (lista de atendimentos), `761edb5` (lista e histórico dos atendidos, sem migração nova), antes o `5bb180b` (certidão ligada ao atendido, migração `certidoes/0008`) e o `86a29d8` (formulários integrados ao atendimento e CPF na triagem, do Isaque; migrações `atendimentos/0011`, `certidoes/0007`, `dmae/0005`, `dsf/0009`, `propao/0005`), antes o `0658afa` (formulário de consulta do CadÚnico), em cima do `57d97a3`, de 04/12/2026: atendidos por CPF (`pessoas/0001` e `0002`, 785 atendidos criados no CRAS Morumbi), exclusão de atendimento pelo administrador, limite de tentativas de senha e cópia automática diária (cópia manual antes: `dados/backup-antes-etapa-3-20261204.sqlite3`). Antes, commit `359e7ca`, com o atendimento em página própria e a reserva "Em atendimento", os tipos e motivos por unidade e o cargo Coordenador (migrações `atendimentos/0008` e `0009`, `triagem/0007` e `usuarios/0004`). Antes dela: TAP calculado, filas/Controle/Painel que se atualizam sozinhos e a lista de Atendimentos paginada (02/12/2026) e a multiunidade (01/12/2026, commit `9cd365f`). Cópias manuais do banco ficam em `dados/` (`backup-antes-*.sqlite3`; a mais recente é `backup-antes-etapas-1-2-20261204.sqlite3`); o histórico administrativo também foi retirado delas.
- **Logs:** `sudo docker logs -f cras-app`.
- **Verificar de fora sem SSH:** `nslookup servidor-test.taile3dafe.ts.net 1.1.1.1` e `curl --resolve servidor-test.taile3dafe.ts.net:10000:<IP público do relay> https://servidor-test.taile3dafe.ts.net:10000/login/`.

### 7.2 Limite de tentativas de senha (04/12/2026)

- **Regra** (`usuarios/limite.py`): **5 senhas erradas em 15 minutos** para o mesmo usuário bloqueiam o login dele. Enquanto bloqueado, nem a senha certa entra; a tela avisa "Muitas tentativas. Aguarde N minuto(s)", e tentar de novo **não estende** o bloqueio. O login volta quando a falha mais antiga sai da janela. Entrar com sucesso zera a contagem.
- **Por usuário, não por endereço:** maiúsculas e minúsculas contam como o mesmo usuário, e usuário que não existe também é bloqueado (não revela quais contas existem). Pelo Tailscale Funnel o servidor **não** enxerga o endereço de quem acessa (verificado em 04/12/2026: o que chega é um endereço interno 100.x do Tailscale); por isso o endereço (`X-Forwarded-For` ou o da conexão) só é guardado para consulta e **nunca** usado para bloquear, senão um atacante travaria todo mundo junto.
- **Onde vale:** `ModelBackendComLimite` (`AUTHENTICATION_BACKENDS`) cobre todas as portas, inclusive o `/admin/`; a tela `/login/` usa `LoginComLimite` para a mensagem. As falhas ficam em `FalhaDeLogin` (apagadas depois de 1 dia).
- **Risco aceito:** quem digitar o usuário de outra pessoa 5 vezes bloqueia a conta dela por 15 minutos. Liberar na hora: `docker exec cras-app python manage.py liberar_login <usuario>` (ou `--todos`).

## 8. Comandos de gestão

| Comando | O que faz |
|---|---|
| `importar_planilha --unidade "Nome" --arquivo <xlsx>` | Importa a planilha do CRAS **para a unidade informada** (obrigatória): controle diário (`Atendimento`), Registro de Atendimentos, **Certidões** e **DSF**. As abas do histórico administrativo e do TAP são ignoradas (o TAP é calculado). Detalhes abaixo. |
| `demo_triagens [--unidade "Nome"]` | Apaga a demonstração **da unidade** e cria cerca de 950 triagens fictícias: 30 dias úteis sem feriados nacionais, mais hoje com cerca de 28 pessoas na fila. Também cria 7 servidores `demo_*_<id da unidade>` sem senha. `--unidade` só é dispensado se houver uma única. A espera de "hoje" é contada a partir da hora em que o comando roda. |
| `demo_triagens --remover [--unidade "Nome"]` | Apaga só o que está ligado aos usuários `demo_*` da unidade, sem tocar em dados reais. |
| `backup_banco` | Copia o banco para a pasta de cópias (`DJANGO_BACKUP_DIR`), confere a cópia e faz o rodízio (14 diárias e 8 semanais). Agendado todo dia às 2h na VPS (seção 7.1). Termina com erro se a cópia falhar. |
| `liberar_login <usuario>` / `--todos` | Libera o login de quem foi bloqueado por excesso de tentativas de senha (seção 7.2). |

**Como o `importar_planilha` funciona:**
- **Tudo ou nada:** roda numa transação única. Se algo falhar, o banco fica como estava.
- **Trava:** recusa rodar se **a unidade** já tiver triagem, atendimento, certidão ou DSF, porque a importação pode **duplicar** os dados. Para forçar, use `--forcar`.
- **Já rodado:** no banco local, com a planilha antiga; na VPS, em 26/11/2026, com `BANCO DE DADOS MORUMBI.xlsx`.
- **Motivos:** as 4 colunas de motivo viram a lista separada por `; `, como na múltipla escolha. Os textos ficam como estão na planilha, sem trocar pela lista oficial.
- **Certidões:**
  - quando a coluna de data traz texto (ex.: "entregue para a mãe em 20/02/2026"), o importador usa a primeira data do texto e guarda o texto inteiro em `observacoes`;
  - datas digitadas na coluna de nome viram texto `dd/mm/aaaa`;
  - o nome do servidor vai para `servidor_legado`;
  - linhas sem data de solicitação são ignoradas.
- **DSF:**
  - "CESTA BÁSICA - DSF" vira `CESTA BÁSICA`;
  - o nome do técnico vai para `tecnico_legado`;
  - sem resultado na planilha, fica `''` e a lista mostra "—", sem inventar "deferido".

## 9. Testes

`.venv/Scripts/python manage.py test` → **286 testes, 285 passando** (11/12/2026).

A falha é `test_sao_duas_filas_administrativa_e_psicossocial`: o commit `c1c2cae` (24/11) tirou do Painel os cards das duas filas, e o teste ainda os procura. Falta o usuário decidir entre ajustar o teste e devolver as filas ao Painel (seção 12).

| Arquivo | O que cobre |
|---|---|
| [triagem/tests.py](triagem/tests.py) | Atualização automática das telas, filas, ordem de chamada, reserva e conclusão do atendimento (corrida entre servidores, Em atendimento, liberar), numeração, importador, triagem com fila + prioridade, motivos múltiplos e demonstração |
| [cras/tests.py](cras/tests.py) | Gráficos do Painel e `static_v` |
| [usuarios/tests.py](usuarios/tests.py) | Contas e cargos |
| [dsf/tests.py](dsf/tests.py) | Ficha do DSF (criar, editar, pendente, valores, composição familiar, permissão) e menu Gestão |
| [certidoes/tests.py](certidoes/tests.py) | Ficha da certidão, edição e datas na tela |
| [dmae/tests.py](dmae/tests.py) | Requerimento DMAE: criar, editar, consumo médio, mês/ano, evolução e deferido sem edição |
| [propao/tests.py](propao/tests.py) | Requerimento do PRÓ-PÃO: criar, editar, CEP, 2º imóvel, procedimentos e deferido sem edição |
| [tap/tests.py](tap/tests.py) | Cálculo do TAP: soma das filas, sem as orientações da triagem, só dias contabilizados, mês a mês e por unidade |
| [atendimentos/tests.py](atendimentos/tests.py) | Lista de atendimentos (um dia por vez, paginação, observação em ícone, primeiro nome do responsável, excluir só pelo administrador) e motivos por unidade: lista inicial, criar, remover, só administrador |
| [unidades/tests.py](unidades/tests.py) | Acesso por unidade, seletor do administrador, cadastro, contas e a migração dos dados antigos |
| [unidades/tests_isolamento.py](unidades/tests_isolamento.py) | Duas unidades em **todas as rotas**: nada de uma aparece nem muda pela outra |
| [pessoas/tests.py](pessoas/tests.py) | O atendido: CPF, `pessoa_do_cpf`, busca por CPF (por unidade), triagem com CPF obrigatório, completar triagem antiga, vínculo pelas fichas e pelo importador, e a migração que criou os atendidos |
| [pessoas/tests_historico.py](pessoas/tests_historico.py) | Lista de atendidos (busca por nome e CPF) e histórico: junta as fichas e os atendimentos só da pessoa, ordem, triagem sem duplicar, totais e só leitura |
| [cras/tests.py](cras/tests.py) (`SemAlertasDoNavegadorTests`) | Nenhum template ou JS chama `confirm()`, `alert()` ou `prompt()` |
| [cras/tests_backup.py](cras/tests_backup.py) | Cópia de segurança: copiar e conferir, rodízio, comando e aviso no Painel do administrador |
| [usuarios/tests_login.py](usuarios/tests_login.py) | Limite de tentativas de senha: bloqueio, janela, zerar, `/admin/`, usuário inexistente e `liberar_login` |

Nos testes, use `unidade_de_teste()` ([unidades/testing.py](unidades/testing.py)) em contas e registros.

Toda mudança de regra deve vir com teste.

## 10. Ambiente (Windows) — gotchas

- **Shells:** há PowerShell e Git Bash. No Git Bash, argumentos que começam com `/` viram caminhos do Windows (`/triagem/` → `C:/Program Files/Git/triagem/`). Passe URLs sem a barra inicial ou use `MSYS_NO_PATHCONV=1`.
- **Rodar código Django avulso:** pipe para `manage.py shell` quebra com BOM. Use:
  `python -c "import django,os,sys; sys.path.insert(0,'.'); os.environ['DJANGO_SETTINGS_MODULE']='cras.settings'; django.setup(); ..."`
- **Arquivos com aspas e acentos:** heredoc no Bash já falhou com esse conteúdo. Prefira a ferramenta de escrita de arquivos.
- **Migrações:** são aplicadas na hora com `migrate`. Mudança no `settings.py` exige reiniciar o `runserver`.
- **Python:** use sempre o do `.venv` (`.venv/Scripts/python`). O global não tem as dependências do `requirements.txt`.
- **Servidor esquecido rodando:** um `runserver` de uma sessão anterior pode continuar ocupando a 8030, e o recarregador troca o PID do processo filho a cada mudança de arquivo. Para encontrá-lo: `Get-NetTCPConnection -LocalPort 8030 -State Listen` e, depois, o `ParentProcessId` do processo.
- **Screenshots para conferir telas:**
  - Use `playwright-core` (npm, numa pasta temporária fora do projeto) com `channel: 'msedge'`; o Python daqui não tem playwright.
  - Para logar, crie uma sessão por `SessionStore` / `force_login` e **apague a sessão depois**.
  - Num formulário, clique em `main form button[type=submit]`: o primeiro submit da página é o "Sair" da barra superior.

## 11. Decisões do usuário (registro)

| Data | Decisão |
|---|---|
| 17/11/2026 | Tela Filas em linhas, duas listas; ordem 80+ → demais prioritários → geral, empate pela senha. Libras como prioritário foi suposição do agente; confirmar se o usuário questionar. |
| 17/11/2026 | Interface enxuta, sem textos explicativos (seção 6). |
| 23/11/2026 | Gráficos com Apache ECharts no Painel, servido localmente. |
| 23/11/2026 | Atendimento só presencial: status `AGENDAMENTO ONLINE` removido (migração `triagem/0004`). |
| 23/11/2026 | Cargos: só Assistente Social, Psicólogo(a) e Administrativo; Coordenador(a) removido. Contas criadas no front pelo administrador. |
| 23/11/2026 | Triagem com tipo de fila + prioridade; Painel com duas filas; motivos de múltipla escolha; benefício do DSF como lista de seleção. |
| 23/11/2026 | A caixa "Resolvido na própria triagem" e a saída de `REUNIÃO` da triagem foram escolhas do agente para não perder funções; confirmar se o usuário questionar. |
| 23/11/2026 | Código publicado no GitHub (repositório público), sem os dados reais. |
| 24/11/2026 | Commits do Isaque Miranda, colaborador:<br>• identidade visual da Secretaria (`front-rules.md`);<br>• Docker de desenvolvimento e `requirements.txt` com Django 6.1.2;<br>• validação do CPF na triagem (11 números e dígitos verificadores);<br>• Controle diário fora do menu principal, como aba do Painel;<br>• Painel sem os cards das filas. |
| 26/11/2026 | Deploy na VPS com **banco vazio** e acesso **público pelo Funnel (porta 10000)**; ajustes de produção commitados no GitHub (seção 7.1). |
| 26/11/2026 | O banco local é antigo. A planilha atual do CRAS Morumbi foi importada direto na VPS, com o importador ampliado para Certidões e DSF. Multiunidade (ex.: "CRAS Morumbi") ficou para depois. |
| 26/11/2026 | Commit e push liberados de forma permanente: o agente commita, envia e atualiza a VPS sem pedir. |
| 26/11/2026 | Novos motivos no *Atender* e "Cesta básica" renomeada para "Solicitação de cesta básica". **Só no localhost** até o usuário mandar subir (pendência 2.1). |
| 26/11/2026 | Na triagem, a caixa passa a se chamar "Orientações Realizadas na triagem (não entra na fila)". No menu, "DSF Concluído" vira "DSF", sem o botão *Novo DSF*, com 4 abas (DSF, Certidões, Isenção DMAE e PRÓ-PÃO), cada uma com formulário próprio a enviar (seção 4.6). Por enquanto só no localhost (pendência 2.1). |
| 26/11/2026 | Ficha completa do DSF a partir do documento Word do CRAS, com lista e situação Pendente. Deferimento e PDF ficam para depois. A divisão (parecer fora da ficha, obrigatórios, quem pode editar) foi escolha do agente; confirmar se o usuário questionar. Só no localhost. |
| 26/11/2026 | A ficha do DSF é feita por Assistente Social ou Psicólogo(a). O acesso do administrador do sistema foi mantido pelo agente, como no *Atender*. Logos ficam para mais adiante. |
| 26/11/2026 | Abas dentro do DSF retiradas: DSF, Certidões, Isenção DMAE e PRÓ-PÃO viram opções do menu *Gestão*. |
| 26/11/2026 | Ficha nova de Certidões a partir do documento Word. Escolhas do agente: tipos como caixas de marcar, acompanhamento só na edição, sem restrição de cargo. Só no localhost. |
| 26/11/2026 | Ficha da Isenção DMAE a partir do documento Word, com a Evolução em linhas adicionáveis (sugestão do usuário). Escolhas do agente: app próprio `dmae`, situação habitacional em dois grupos, consumo médio calculado, parecer social dentro da ficha, sem restrição de cargo. Só no localhost. |
| 26/11/2026 | Ficha do PRÓ-PÃO a partir do documento Word, último dos quatro formulários. Escolhas do agente: app próprio `propao`, 4 linhas iniciais na composição familiar, tabela final chamada "Procedimentos", seção V sempre visível e sem restrição de cargo. Só no localhost. |
| 27/11/2026 | O usuário autorizou subir só a correção das datas de certidão (commit `9e96669`); VPS atualizada no mesmo dia. Conferidas as 490 certidões contra a planilha: nenhuma data perdida. O restante continua apenas no localhost. |
| 27/11/2026 | O usuário mandou publicar o que estava só no localhost: motivos novos, rótulo da triagem, menu *Gestão* e os quatro formulários. Os "só no localhost" acima são anteriores a esta publicação. |
| 27/11/2026 | **Histórico administrativo removido** do sistema, do localhost e da produção, com os gráficos do Painel que o usavam: os dados vieram da planilha no início do desenvolvimento e não deveriam ter subido. Escolhas do agente: apagar também o modelo e a importação, compactar o banco e tirar o histórico das cópias de segurança. |
| 01/12/2026 | O sistema vai atender **várias unidades de CRAS**, com cada conta vinculada à sua unidade e ao seu cargo. Os dados em produção são do **CRAS Morumbi**. Fazer e validar no localhost antes de atualizar a VPS (isso suspende, para esta mudança, a publicação automática). Por enquanto, só o planejamento. |
| 01/12/2026 | O usuário aprovou as recomendações do plano: **uma unidade por conta**, **só o administrador do sistema cria contas e unidades**, painel geral **depois** e **isolamento total**. Escolhas do agente: bloqueio da troca de unidade em outra aba, `/admin/` só para o administrador, `--unidade` obrigatório na importação e sufixo nos usuários de demonstração. |
| 01/12/2026 | O usuário mandou publicar a multiunidade na VPS e, em seguida, fazer a **cópia de segurança automática** e o **limite de tentativas de senha**. Publicado no mesmo dia (commit `9cd365f`), com cópia do banco antes: tudo ficou no CRAS Morumbi. |
| 02/12/2026 | O usuário pediu a **atualização automática das filas de cada unidade** (a cada poucos segundos) e a melhoria da lista de Atendimentos: **mostrar pouco e deixar as listas grandes só para o administrador**. Feito: Filas, Controle de hoje e indicadores do Painel se atualizam sozinhos; Atendimentos mostra um dia por vez, 25 por página, e só o administrador vê todas as datas (50 por página). Os intervalos (5, 10 e 15 s) e o limite de um dia para os demais foram escolha do agente. Cópia de segurança automática e limite de tentativas de senha ficam para depois. |
| 04/12/2026 | O usuário pediu para **estruturar em ordem de execução**: *Em atendimento* na fila (dois usuários não atendem a mesma pessoa), página do atendimento no lugar da janela com atalhos dos formulários, tipos e motivos configuráveis, histórico do atendido por CPF, Visita Domiciliar e Entrevista Domiciliar (e o cargo **Coordenador** de volta). Plano em [PLANO_ATENDIMENTO_E_HISTORICO.md](PLANO_ATENDIMENTO_E_HISTORICO.md), em 7 etapas, aguardando 8 decisões. **Nada implementado.** CPF verificado: o cálculo está correto e colar com pontuação funciona; a fraqueza é o CPF opcional. |
| 04/12/2026 | O usuário respondeu às 8 decisões do plano: **1** Coordenador volta, com acesso a tudo só na unidade dele (permissões finas virão depois); **2** CPF obrigatório na triagem (com "Pessoa sem CPF"); **3** atendimento esquecido sem tempo limite, liberado por Coordenador ou administrador; **4** motivos **por unidade** ("mesmo padrão de hoje, cada unidade com a sua lista"; a recomendação do agente era lista única, e o usuário escolheu outra); **5** certidão só com *Quem solicitou*; **6** histórico visível a todos da unidade por enquanto; **7** visita com hoje e agora preenchidos; **8** quem está em atendimento continua na lista. **Etapas 1 e 2 feitas e publicadas na VPS em 04/12/2026**, a pedido do usuário (commit `359e7ca`, com cópia do banco antes). | 02/12/2026 | O usuário pediu o **TAP calculado**: soma das duas filas (administrativa e psicossocial) do dia, sem as pessoas marcadas com *Orientações Realizadas na triagem*, mostrando só o que foi contabilizado (nada de campos para digitar). Escolha do agente: contar todo mundo que entrou numa fila, tenha sido atendido ou não (se o usuário quiser só os já atendidos, é trocar o filtro); a tabela antiga com os valores digitados foi **apagada** na mesma data, a pedido (migração `tap/0004`). |
| 04/12/2026 | O usuário mandou **executar tudo o que foi sugerido** e o **atendido por CPF**, e pediu para o administrador poder **excluir atendimento** em `/atendimentos/`. Feito e publicado no mesmo dia: cópia de segurança automática diária (2h, 14 diárias e 8 semanais, aviso no Painel); limite de 5 senhas erradas em 15 minutos, por usuário; etapa 3 (o atendido por CPF, com CPF obrigatório na triagem); botão Excluir (só administrador, o `/admin/` guarda quem apagou, a triagem não muda). Escolhas do agente: bloqueio por usuário (o endereço não é confiável pelo Funnel), cópia local primeiro e R2 depois (depende de conta), e carga dos CPFs existentes com limpeza da pontuação. Etapas 4 a 7 ficam para depois. |
| 10/12/2026 | Na página do atendimento, nova divisão com botões para DSF, Certidões, Isenção DMAE, PRÓ-PÃO e consultas CadÚnico de atualização e novo cadastro, abertas em modais. Motivos não abrem mais fichas. Cada botão tem confirmação manual e opcional, gravada no atendimento ao concluir. As quatro fichas salvas guardam o atendimento de origem; nome e CPF são pré-preenchidos, exceto na certidão, que recebe apenas quem solicitou. A ficha CadÚnico continua apenas para impressão/PDF. DSF mantém a restrição de cargo. Feito no localhost; não publicado na VPS. |
| 10/12/2026 | Nas fichas CadÚnico, o campo 3 é opcional e só aparece, inclusive na impressão, quando se marca Visita domiciliar, opção destacada em azul logo após o campo 2. Desmarcar oculta o campo sem apagar o que foi digitado durante a sessão. Feito no localhost. |
| 10/12/2026 | Na página do atendimento, os formulários ficam ao lado dos motivos em telas largas e abaixo deles no celular. A indicação de preenchimento das quatro fichas salvas passa a ser automática e recuperada do vínculo com o atendimento, inclusive depois de atualizar a página. No CadÚnico, cuja ficha não é salva no sistema, o botão Concluir preenchimento marca a indicação; a impressão/PDF continua separada. Feito no localhost. |
| 10/12/2026 | O vínculo ao cadastro do atendido é automático pelo CPF válido na triagem e, para atendimentos antigos sem vínculo, ao reservar ou concluir. Na ausência de CPF válido, a tela oferece *Salvar CPF*, que vincula automaticamente, sem exigir uma ação separada para vincular ao histórico. Feito no localhost. |
| 10/12/2026 | Na página do atendimento, motivos ocupam duas colunas e formulários uma terceira mais estreita em telas largas. Os botões de fichas preenchidas ficam verdes; o estado também é informado aos leitores de tela. Feito no localhost. |
| 10/12/2026 | Na página do atendimento, divisória separa os formulários dos motivos e os itens usam alturas e espaçamentos alinhados; a explicação sob o título dos formulários foi retirada. Feito no localhost. |
| 10/12/2026 | CPF válido passou a ser obrigatório na triagem, sem exceção; foi retirado o preenchimento de CPF da tela de atendimento. Triagens antigas sem CPF precisam ser completadas pela fila antes de atender. Motivos e formulários usam proporção 40/40/20 em telas largas. Feito no localhost. |
| 11/12/2026 | O usuário pediu para **ligar ao atendido tudo o que for possível**, para o histórico mostrar tudo dele. Feito: `Certidao.pessoa` (vinda do atendimento de origem) e as fichas sem CPF válido usam o atendido do atendimento. Não feito, por escolha do agente: ligar certidões e DSF antigos da planilha por nome (sem CPF, risco de juntar pessoas diferentes; só com conferência do usuário) e gravar o conteúdo do Cad-único (hoje só a indicação em `formularios_preenchidos`; aguarda decisão). |
| 11/12/2026 | O usuário mandou fazer a **etapa 4**: lista de atendidos e histórico de cada um (`/atendidos/`, menu Gestão). Escolhas do agente: aparecem triagens sem registro de atendimento (orientação, quem foi embora) e os Cad-único marcados; todo usuário da unidade vê (decisão 6 de 04/12); ligar certidões e DSF antigos por nome continua dependendo do usuário. |
| 11/12/2026 | O usuário pediu para trocar os alertas do navegador por janelas e usar toast onde couber. Feito: janela de confirmação única no `base.html` (`data-confirmar`) para excluir atendimento, remover motivo, liberar e devolver atendimento, desativar conta e concluir com consulta CadÚnico não impressa; toast nas ações de excluir, motivo, liberar/devolver e ativar/desativar conta. As outras mensagens de sucesso continuam como faixa fixa (escolha do agente: não mexer no que não tinha confirmação). Conferido no navegador. |
| 12/12/2026 | Na Nova Triagem, o CPF passa a ser o primeiro campo: ao dar Tab, o nome do atendido já cadastrado é carregado e travado; sem cadastro, o nome é liberado para digitar. Sugestão do usuário, aceita; escolha do agente: travar o nome do cadastrado (evita grafias diferentes da mesma pessoa). Conferido no navegador. |

## 12. Pendências (próximos passos)

**Formulário de consulta do CadÚnico:** os botões de cadastro novo e atualização abrem a ficha em modais separados para imprimir ou salvar em PDF. O campo 3 só aparece com Visita domiciliar marcada; o campo 4 e as consultas extras saem em branco. A ficha não é salva no banco; Concluir preenchimento registra a indicação na página, e a tela pede confirmação antes de concluir o atendimento se houve edição. Ainda não publicado na VPS.

0. **Cópia de segurança fora da VPS** (Cloudflare R2 com cifragem `age`): aguarda o usuário criar a conta, o bucket e o token, e gerar a chave pública (ver a conversa de 02/12/2026). A cópia diária local e o limite de tentativas de senha já estão no ar (7.1 e 7.2).
0.1. **Plano do atendimento em tela própria, histórico do atendido e visitas:** [PLANO_ATENDIMENTO_E_HISTORICO.md](PLANO_ATENDIMENTO_E_HISTORICO.md). Etapas 1 a 5 feitas (a 4, histórico do atendido, em 11/12/2026). Faltam: 6 (Visita Domiciliar) e 7 (Entrevista Domiciliar), que devem entrar no `pessoas/historico.py`.
1. **Permissões por cargo:** aguarda a resposta do usuário. Hoje, a sugestão do agente é:
   - Psicólogo(a) e Assistente Social continuam atendendo a fila administrativa.
   - O Administrativo continua vendo os nomes da fila psicossocial.
   - "Atendimento psicossocial" só pode ser registrado por Psicólogo(a) ou Assistente Social.
   - Já definido: a ficha do DSF é de Assistente Social e Psicólogo(a). Falta definir quem acessa Certidões, TAP, a lista do DSF e as próximas abas.
2. **Teste das filas no Painel:** ajustar o teste ou devolver as filas ao Painel (seção 9).
2.1. **DSF, Certidões, Isenção DMAE e PRÓ-PÃO:** faltam o **deferimento** (quem pode deferir ainda não foi decidido) e os **PDFs** das fichas (os logos ficam para mais adiante, segundo o usuário). Falta confirmar se o Administrativo pode ver a lista do DSF, quem faz Certidões, Isenção DMAE e PRÓ-PÃO, quem escreve o parecer social (DMAE) e quem preenche a análise do sistema (PRÓ-PÃO).
4. **Controle diário com dia cheio** (B12): a tabela estoura o card e o CPF e os nomes quebram em várias linhas.
5. **Registro inválido C1:** um `RegistroAtendimento` de importação com nome vazio. Decidir se apaga.
6. **Indicador "Atendidos"** (B9): decidir se conta os resolvidos na triagem.

A configuração de produção (B2) foi feita em 26/11/2026: settings por ambiente, gunicorn, whitenoise e `compose.prod.yaml`.

## 13. Checklist ao terminar uma tarefa

- [ ] `.venv/Scripts/python manage.py test` passando, com testes novos para a regra nova.
- [ ] Consulta ou rota nova: filtrada por unidade e classificada em `unidades/tests_isolamento.py` (seção 4.0).
- [ ] `.venv/Scripts/python manage.py makemigrations --check` sem pendências, e `migrate` aplicado.
- [ ] Commit e push (liberados, seção 7). Se a mudança vai para produção, depois o "Atualizar" da seção 7.1.
- [ ] Telas conferidas (screenshot) quando houver mudança visual.
- [ ] **Este CLAUDE.md atualizado** (regras, decisões, pendências, contagem de testes) e o MAPA, se for o caso.
- [ ] Nada de dado real ou segredo novo no que vai para o git.
