# Mapa do Projeto — Gestão CRAS (Django)

> **Guia principal para agentes: [CLAUDE.md](CLAUDE.md).** Este mapa é a referência detalhada (modelos, rotas, histórico de bugs e achados).

> Levantamento feito em **17/11/2026** a partir da leitura de todo o código, do `manage.py check` e do banco `db.sqlite3` local.
> Serve como referência rápida do que existe hoje, como as peças se ligam e o que precisa de atenção.
> **Atualizado no mesmo dia:** os bugs A1–A7 e dois bugs do importador foram corrigidos. Ver a seção 10.

---

## 1. O que é

Sistema web que **substitui a planilha `PROJETO BANCO DE DADOS - CRAS.xlsx`** usada no CRAS. Cada aba da planilha virou um app Django.

O núcleo é o fluxo **triagem → fila → atendimento**:

- a recepção registra quem chegou;
- a pessoa entra na fila do seu status (prioridade / psicossocial);
- o servidor com o cargo certo clica em *Atender agora*, e o sistema grava o atendimento.

| Aba da planilha | App Django | Modelo | Situação |
|---|---|---|---|
| CONTROLE DE ATENDIMENTOS DIÁRIO | `triagem` | `Atendimento` | Operacional (registrar, filas, atender, controle) |
| REGISTRO DE ATENDIMENTOS | `atendimentos` | `RegistroAtendimento` | Só listagem; criado automaticamente ao atender |
| CERTIDÕES | `certidoes` | `Certidao` | Ficha de solicitação de 2ª via, acompanhamento até a entrega: lista, cria e edita |
| DSF CONCLUÍDO | `dsf` | `Dsf`, `MembroFamiliar` | Menu "DSF": ficha do Diagnóstico Sócio Familiar, com lista, criação e edição enquanto pendente |
| *(documento Word)* | `dmae` | `IsencaoDmae`, `MembroDmae`, `EvolucaoDmae` | Menu "Isenção DMAE": Requerimento DMAE, com lista, criação e edição enquanto pendente |
| *(documento Word)* | `propao` | `RequerimentoProPao`, `PessoaProPao`, `ProcedimentoProPao` | Menu "PRÓ-PÃO": requerimento, com lista, criação e edição enquanto pendente |
| 2026 TAP MENSAL | `tap` | — | Desde 02/12/2026 o TAP é **calculado** das triagens; a tabela digitada (`TapDiario`) foi apagada |
| 1S2024 ATENDIMENTO ADMINISTRATI | — | — | Removida do sistema em 27/11/2026 (não deveria ter sido importada) |
| *(nova)* | `usuarios` | `Usuario` | Usuário customizado com `unidade` e `cargo` |
| *(nova)* | `unidades` | `Unidade` | Unidades de CRAS (desde 01/12/2026). Todos os modelos de registro acima têm a FK `unidade`; regras na seção 4.0 do CLAUDE.md |

---

## 2. Stack e como rodar

| Item | Valor |
|---|---|
| Python | 3.12.3 |
| Django | 5.2.8 |
| openpyxl | 3.1.5 (só para importar a planilha) |
| Banco | SQLite (`db.sqlite3`) |
| Front | Templates Django + CSS próprio ([cras/static/cras/css/tema.css](cras/static/cras/css/tema.css)), Google Fonts (Inter, Plus Jakarta Sans, Material Symbols). Sem framework JS; só o **Apache ECharts 6.1.0** no Painel, servido localmente de `cras/static/cras/js/echarts.min.js` (funciona sem internet). |
| Idioma / fuso | `pt-br` / `America/Sao_Paulo`, `USE_TZ=True` |

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py importar_planilha          # ATENÇÃO: já foi rodado, veja a seção 9
python manage.py runserver

python manage.py demo_triagens              # enche o app de triagens fictícias (apaga a demo anterior)
python manage.py demo_triagens --remover    # apaga só a demonstração
```

O `demo_triagens` cria:
- 7 servidores fictícios `demo_*`, sem senha;
- cerca de 950 triagens dos últimos 30 dias úteis, sem feriados nacionais;
- os registros de atendimento de quem foi atendido;
- 28 pessoas aguardando hoje.

Tudo fica ligado aos usuários `demo_*`, e é por eles que o `--remover` encontra o que apagar, sem tocar nos dados reais. A espera de hoje é contada a partir da hora em que o comando roda, então rode de novo em outro dia para "hoje" continuar cheio.

> Não existe `requirements.txt`. As dependências estão só no ambiente global do Python.

---

## 3. Estrutura de pastas

```
Gestao Cras Django/
├── manage.py
├── db.sqlite3                         # banco local (já contém dados reais importados)
├── PROJETO BANCO DE DADOS - CRAS.xlsx # planilha original (dados pessoais: nome, CPF, telefone)
├── summary.json                       # amostra/estrutura das abas da planilha (gerado para análise)
├── cras/                              # projeto: settings, urls, painel inicial, CSS, templatetags
│   ├── settings.py
│   ├── urls.py
│   ├── views.py                       # view "inicio" (Painel)
│   ├── templatetags/cras_extras.py    # filtros get_item, split, startswith, status_classe
│   └── static/cras/css/tema.css
├── unidades/                          # Unidade, middleware da unidade atual, testes de separação
├── usuarios/                          # Usuario(AbstractUser) + unidade + cargo
├── triagem/                           # Atendimento, filas, regras de prioridade/permissão
│   └── management/commands/importar_planilha.py
├── atendimentos/                      # RegistroAtendimento
├── certidoes/                         # Certidao
├── dsf/                               # Dsf
├── dmae/                              # IsencaoDmae (Requerimento DMAE)
├── propao/                            # RequerimentoProPao
├── tap/                               # TAP mensal calculado (sem modelo)
├── administrativo/                    # desativado: só as migrações que apagam o antigo histórico
├── templates/                         # todos os templates (base.html + 1 pasta por app)
└── stitch_sistema_de_atendimento_cras/
    ├── DESIGN.md                      # design system "Assistência Social Integrada"
    ├── code.html                      # mockup estático (Tailwind CDN) que inspirou o layout
    └── screen.png
```

---

## 4. Modelos de dados

```mermaid
erDiagram
    Usuario ||--o{ Atendimento : "servidor_triagem / servidor1 / servidor2"
    Usuario ||--o{ RegistroAtendimento : responsavel
    Usuario ||--o{ Certidao : servidor
    Usuario ||--o{ Dsf : tecnico_responsavel
    Dsf ||--o{ MembroFamiliar : membros
    Usuario ||--o{ IsencaoDmae : servidor
    IsencaoDmae ||--o{ MembroDmae : membros
    IsencaoDmae ||--o{ EvolucaoDmae : evolucoes
    Usuario ||--o{ RequerimentoProPao : servidor
    RequerimentoProPao ||--o{ PessoaProPao : pessoas
    RequerimentoProPao ||--o{ ProcedimentoProPao : procedimentos
    Atendimento ||--o{ RegistroAtendimento : "atendimento_origem"

    Usuario {
        string username
        string cargo "PSICOLOGO | ASSISTENTE_SOCIAL | COORDENADOR | TECNICO_ADMINISTRATIVO (Administrativo) | null"
    }
    Pessoa {
        string cpf "11 números; único por unidade (se não vazio)"
        string nome
    }
    FalhaDeLogin {
        string usuario "normalizado"
        datetime quando
    }
    Atendimento {
        int numero "sequencial por dia; único (data, numero)"
        date data
        string nome
        string cpf
        time hora_entrada "default = hora atual; editável/nulo"
        time hora_atendimento
        string status "17 opções (ver seção 6)"
        user atendente "reserva: quem está atendendo agora (nulo = aguardando)"
        pessoa pessoa "o atendido (opcional)"
        datetime iniciado_em
    }
    RegistroAtendimento {
        date data
        string nome
        string cpf
        string tipo_atendimento "ADMINISTRATIVO | PSICOSSOCIAL (ORIENTAÇÃO e OUTRO só em registros antigos)"
        string motivo
        string responsavel_legado "nome em texto, vindo da planilha"
        text observacoes
    }
    Certidao {
        date data_solicitacao
        bool tipos "nascimento, casamento, óbito, averbação"
        string demais_campos "dados do registrado(a) e CadÚnico"
        pessoa pessoa "o atendido (do atendimento de origem)"
        bool ficha_preenchida "False = veio da planilha"
        string quem_solicitou
        string de_quem
        date data_recebimento
        date data_entrega "null = pendente"
    }
    Dsf {
        date data
        string nome
        string cpf
        string beneficio_solicitado "CESTA BÁSICA | FRALDA | ABSORVENTE"
        string resultado "vazio = pendente | DEFERIDO | INDEFERIDO"
        bool ficha_preenchida "False = veio da planilha"
        string demais_campos "seções I a VII da ficha de papel"
    }
    MembroFamiliar {
        string nome
        string parentesco
        int idade
        string ocupacao
        string escolaridade
        decimal renda
    }
    IsencaoDmae {
        date data
        string solicitacao "PRIMEIRA | RENOVACAO"
        string codigo_imovel
        string nome
        string consumo "3 meses (MM/AAAA e m3); média calculada"
        text parecer_social
        string resultado "vazio = pendente | DEFERIDO | INDEFERIDO"
        string demais_campos "identificação, renda e situação habitacional"
    }
    MembroDmae {
        string nome
        string parentesco
        int idade
        string profissao
        decimal renda
    }
    EvolucaoDmae {
        date data
        text procedimento
    }
    RequerimentoProPao {
        date data
        string solicitacao "PRIMEIRA | RENOVACAO"
        string nome
        string situacao_imovel "PROPRIA | CEDIDA | ALUGADA | FINANCIADA | OCUPACAO"
        string segundo_imovel "NAO | SIM, com titular e/ou conjuge"
        string resultado "vazio = pendente | DEFERIDO | INDEFERIDO"
        string demais_campos "identificação, renda e análise do sistema"
    }
    PessoaProPao {
        string nome
        string parentesco
        int idade
        string ocupacao
        decimal renda
    }
    ProcedimentoProPao {
        date data
        text procedimento
    }
```

Pontos importantes:

- **Unidade (01/12/2026):** `Unidade` 1—N com `Usuario` (opcional só para administrador) e com `Atendimento`, `RegistroAtendimento`, `Certidao`, `Dsf`, `IsencaoDmae`, `RequerimentoProPao` (obrigatória, `PROTECT`). Senha da fila única por (`unidade`, `data`, `numero`). Essas relações não estão desenhadas no diagrama.
- **Todos os FKs para `Usuario` usam `SET_NULL`**: apagar um servidor não apaga histórico.
- **Não existe entidade "Cidadão/Pessoa".** Nome e CPF são repetidos em `Atendimento`, `RegistroAtendimento` e nas fichas, sem ligação entre eles. Também não há validação nem normalização de CPF.
- `servidor2` nunca é preenchido por nenhuma tela, só pelo `/admin/`.

---

## 5. Rotas

Todas as views usam `@login_required` e filtram pela unidade atual (`request.unidade`). Fora a regra de fila (seção 6), **qualquer usuário logado acessa e edita tudo**.

| URL | View | Template | O que faz |
|---|---|---|---|
| `/` | `cras.views.inicio` | `inicio.html` | Painel do dia: total, aguardando, atendidos, espera média e as duas filas (administrativa e psicossocial) com os 5 próximos a chamar; abaixo, os gráficos (seção 8.1) |
| `/unidades/`, `nova/`, `<pk>/editar/`, `trocar/` | `unidades.*` | `unidades/lista.html`, `form.html` | Cadastro de unidades e troca da unidade em uso (POST), só administrador |
| `/login/`, `/logout/` | `LoginView` / `LogoutView` | `registration/login.html` | Autenticação (logout via POST) |
| `/admin/` | Django admin | — | Edição bruta de tudo |
| `/usuarios/`, `nova/`, `<pk>/editar/`, `<pk>/senha/`, `<pk>/ativar/` | `usuarios.*` | `usuarios/lista.html`, `form.html`, `senha.html` | Contas de usuário, só para administrador (seção 6.4) |
| `/triagem/registrar/` | `triagem.registrar` | `triagem/registrar.html` | Registra chegada: nome, CPF, **tipo de fila** (administrativa/psicossocial), **prioridade** e "resolvido na triagem" |
| `/triagem/filas/` | `triagem.filas` | `triagem/filas.html`, `_filas.html` | Duas listas em linhas (Administrativo e Psicossocial) já na ordem de chamada, com o botão *Atender*. Atualiza sozinha a cada 5 s |
| `/triagem/filas/atualizar/` | `triagem.filas_atualizar` | `triagem/_filas.html` | JSON `{versao, html}` para a atualização automática da tela Filas |
| `/triagem/atender/<pk>/` | `triagem.atender` | — (POST) | **Reserva** a pessoa ("Em atendimento") e abre a página do atendimento |
| `/triagem/atendimento/<pk>/` | `triagem.atendimento` | `triagem/atendimento.html` | Página do atendimento: tipo, motivos, observações e botões para as seis fichas. Fichas salvas são indicadas automaticamente; no CadÚnico a indicação vem de Concluir preenchimento. As indicações são guardadas em `RegistroAtendimento.formularios_preenchidos` ao concluir o atendimento. |
| `/triagem/atendimento/<pk>/formulario/<tipo>/` | `triagem.formulario_atendimento` | formulários de cada app e `triagem/consulta_modal.html` | Modal para quem reservou ou administrador; DSF respeita sua permissão. DSF, certidões, DMAE e PRÓ-PÃO são salvos com `atendimento_origem`. CadÚnico é somente para impressão/PDF, sem salvar os campos; o campo 3 só aparece se marcada a opção de visita domiciliar. |
| `/triagem/atendimento/<pk>/concluir/` | `triagem.concluir` | — (POST) | Marca como ATENDIDO e cria `RegistroAtendimento` |
| `/triagem/atendimento/<pk>/devolver/` | `triagem.devolver` | — (POST) | Devolve à fila; Coordenador e administrador liberam o de outro |
| `/triagem/pendente/<pk>/cpf/` | `triagem.completar_cpf` | `triagem/completar_cpf.html` | Completa triagem antiga sem CPF válido antes do atendimento; respeita unidade, fila e reserva. |
| `/atendidos/` | `pessoas.lista` | todos | Lista dos atendidos da unidade, com busca por nome ou CPF |
| `/atendidos/<pk>/` | `pessoas.detalhe` | todos | Histórico do atendido: atendimentos, triagens e fichas |
| `/atendidos/buscar/?cpf=` | `pessoas.buscar` | — (JSON) | Nome de quem já foi atendido na unidade com esse CPF |
| `/atendimentos/<pk>/excluir/` | `atendimentos.excluir` | — (POST) | Exclui o registro de atendimento (só administrador); o `/admin/` guarda quem apagou |
| `/atendimentos/motivos/` e `<pk>/remover/` | `atendimentos.motivos`, `motivo_remover` | `atendimentos/motivos.html` | Motivos da unidade em uso: criar e remover (só administrador do sistema) |
| `/triagem/controle/?data=` | `triagem.controle` | `triagem/controle.html`, `_controle.html` | Tabela do dia (equivale à aba CONTROLE DIÁRIO). Atualiza sozinho a cada 10 s quando a data é hoje |
| `/triagem/controle/atualizar/?data=` | `triagem.controle_atualizar` | `triagem/_controle.html` | JSON da atualização automática do Controle |
| `/indicadores/` | `cras.views.indicadores` | `_indicadores.html` | JSON da atualização automática (15 s) dos três indicadores do Painel |
| `/atendimentos/?data=&page=` | `atendimentos.lista` | `atendimentos/lista.html` | Registros de atendimento de **um dia** (hoje por padrão), 25 por página. Só o administrador do sistema vê *Todas as datas* (`?todas=1`), 50 por página |
| `/certidoes/`, `nova/`, `<pk>/editar/` | `certidoes.*` | `certidoes/lista.html`, `form.html` | Ficha completa (acompanhamento só na edição), sem exclusão; conta pendentes (sem `data_entrega`) |
| `/dsf/`, `novo/`, `<pk>/editar/` | `dsf.lista`, `criar`, `editar` | `dsf/lista.html`, `form.html` | Lista com pendentes, deferidos e indeferidos; ficha completa; edição só de DSF pendente. Criar e editar: Assistente Social, Psicólogo(a) ou administrador |
| `/isencao-dmae/`, `novo/`, `<pk>/editar/` | `dmae.lista`, `criar`, `editar` | `dmae/lista.html`, `form.html` | Lista com pendentes, deferidos e indeferidos; ficha completa; edição só de requerimento pendente. Qualquer usuário logado. O endereço antigo `/dsf/isencao-dmae/` redireciona para cá |
| `/pro-pao/`, `novo/`, `<pk>/editar/` | `propao.lista`, `criar`, `editar` | `propao/lista.html`, `form.html` | Mesmo fluxo da DMAE (`cras/fichas.py`). O endereço antigo `/dsf/pro-pao/` redireciona para cá. DSF, Certidões, Isenção DMAE e PRÓ-PÃO são opções do menu *Gestão* |
| `/tap/?ano=&mes=` | `tap.mensal` | `tap/mensal.html` | TAP do mês **calculado**: por dia, pessoas que entraram nas filas sem as resolvidas na triagem; só dias com movimento, total do mês e navegação entre meses. Só leitura |

---

## 6. Regras de negócio (triagem)

Fonte: [triagem/models.py](triagem/models.py)

### 6.1 Fluxo

```mermaid
flowchart LR
    A[Recepção<br>/triagem/registrar/] -->|nome, CPF, status| B[(Atendimento<br>status AGUARDANDO...)]
    B --> C[/triagem/filas/<br>agrupado por status/]
    C -->|Atender: reserva| H[Em atendimento<br>atendente, iniciado_em]
    H --> D[Página do atendimento: tipo, motivos, observações]
    D -->|Concluir| E[Atendimento.status = ATENDIDO<br>hora_atendimento, servidor1]
    D -->|Devolver| C
    D --> F[(RegistroAtendimento<br>atendimento_origem = pk)]
    B -.->|status ATENDIDO TRIAGEM / ORIENTAÇÃO| G[Resolvido na própria triagem<br>não entra em fila]
```

O sistema grava sozinho:

- **ao registrar:** `numero` (sequencial do dia), `data`, `hora_entrada` e `servidor_triagem`;
- **ao atender:** `hora_atendimento`, `servidor1`, status `ATENDIDO` e um `RegistroAtendimento`.

### 6.2 Status e filas

17 status ao todo. **15 viram fila** (`FILAS`) e 2 são finais (`ATENDIDO` e `ATENDIDO TRIAGEM / ORIENTAÇÃO`). O status `AGENDAMENTO ONLINE` foi removido em 23/11/2026 (migração `triagem/0004`), porque o atendimento do CRAS é só presencial. Nenhum registro real usava esse status.

| Grupo | Status | Cor (`tone`) |
|---|---|---|
| Geral | AGUARDANDO ATENDIMENTO | teal |
| Prioridade | 60+, 80+, PCD, AUTISTA, GESTANTE / CRIANÇA DE COLO | âmbar |
| Psicossocial (cada prioridade tem versão psicossocial) | AGUARDANDO ATENDIMENTO PSICOSSOCIAL [+ 60+/80+/PCD/AUTISTA/GESTANTE], LIBRAS PSICOSSOCIAL | azul |
| Outros | LIBRAS, REUNIÃO | cinza |

Detalhes da implementação:

- **Triagem (desde 23/11/2026):** a tela pergunta o **tipo de fila** (Atendimento administrativo ou psicossocial) e a **prioridade** (sem prioridade, 60+, 80+, PcD, Autista, Gestante ou criança de colo, Libras). O banco continua guardando o status combinado, no vocabulário da planilha, via `STATUS_DA_FILA` em [triagem/models.py](triagem/models.py). Exemplo: psicossocial + 60+ = `AGUARDANDO ATENDIMENTO PSICOSSOCIAL 60+`.
  - A caixa *Orientações Realizadas na triagem* grava `ATENDIDO TRIAGEM / ORIENTAÇÃO`, sem entrar na fila.
  - `REUNIÃO` não é mais oferecido na triagem; continua no modelo só para registros antigos.
- **Motivos do atendimento:** no *Atender*, os motivos são de múltipla escolha. Ficam em `RegistroAtendimento.motivo`, separados por `; ` e na ordem da lista de motivos da unidade (`MotivoDoAtendimento`, editável pelo administrador), e a propriedade `.motivos` devolve a lista.
- **Ordem de chamada (tela Filas):** `listas_de_chamada()` em [triagem/models.py](triagem/models.py) separa quem aguarda em duas listas, **Administrativo** e **Psicossocial**, e ordena cada uma por:
  1. **80+**;
  2. **demais prioritários** (60+, PcD, Autista, Gestante / criança de colo, Libras);
  3. **todos os outros** (geral, Reunião).

  Dentro de cada grupo vale a ordem de chegada (senha). Regra definida pelo usuário em 17/11/2026.
- **Painel:** mostra as mesmas duas filas (`listas_de_chamada()`), com os 5 próximos a chamar em cada uma. Até 23/11/2026 havia um card por status; `filas_do_dia()` foi removida.
- **DSF:** *Benefício solicitado* é uma lista de seleção (`Dsf.Beneficio`): Cesta Básica, Fralda ou Absorvente. A ficha nasce pendente; parecer (deferimento) e PDF ainda não existem. Detalhes na seção 4.6 do CLAUDE.md.
- **Atendimento:** `atender` reserva com `UPDATE ... WHERE status = <lido> AND atendente IS NULL`, e `concluir` grava com `UPDATE ... WHERE status = <lido> AND atendente = <quem reservou>` dentro de `transaction.atomic`. Quem perdeu a corrida ou a reserva não grava nada. CPF válido é obrigatório na triagem e vincula o atendido automaticamente. Registros antigos sem CPF são completados pela fila antes de atender. Detalhes na seção 4.3 do CLAUDE.md.
- **Número da senha:** a constraint `triagem_numero_unico_por_dia` garante que o número não se repete no dia. Em caso de colisão, o `save()` tenta o próximo número livre (até 5 vezes).

### 6.3 Quem pode atender (`pode_atender`)

Só quem está com status de fila pode ser atendido. Pessoas já `ATENDIDO` ou `ATENDIDO TRIAGEM / ORIENTAÇÃO` são recusadas para qualquer usuário, inclusive superusuário.

| Usuário | Filas psicossociais | Demais filas |
|---|---|---|
| Administrador do sistema (superusuário) | ✅ | ✅ |
| Psicólogo(a), Assistente Social, Coordenador(a) | ✅ | ✅ |
| Administrativo | ❌ | ✅ |
| Sem cargo | ❌ | ❌ |

### 6.4 Contas de usuário (`/usuarios/`, desde 23/11/2026)

Só o **administrador do sistema** (superusuário) vê o menu *Administração → Usuários*. Quem não é administrador e abre a URL volta para o Painel com aviso.

- **Cargos:** são quatro, *Assistente Social*, *Psicólogo(a)*, *Coordenador(a)* (de volta em 04/12/2026, com acesso a tudo só na unidade dele) e *Administrativo*. O valor gravado de *Administrativo* continua `TECNICO_ADMINISTRATIVO`. O cargo é obrigatório, exceto para administrador.
- **Nova conta:** o administrador digita a senha (as regras de força do Django valem). A caixa *Administrador do sistema* liga `is_superuser` e `is_staff`.
- **Editar, Senha e Desativar/Reativar:** não há exclusão. Desativar impede o login e mantém o histórico de quem atendeu. O administrador não consegue tirar o próprio acesso nem desativar a própria conta.

Código: [usuarios/views.py](usuarios/views.py), [usuarios/forms.py](usuarios/forms.py). Testes: [usuarios/tests.py](usuarios/tests.py).

### 6.5 Indicadores do Painel

| Indicador | Cálculo |
|---|---|
| Total do dia | Todos os `Atendimento` com `data = hoje` |
| Aguardando | Status dentro de `FILAS` |
| Atendidos | Apenas status `ATENDIDO` (não inclui `ATENDIDO TRIAGEM / ORIENTAÇÃO`) |
| % atendidos | atendidos ÷ total do dia |
| Espera média | Média de `agora − hora_entrada` de quem está aguardando |

---

## 7. Importação da planilha

Comando: [triagem/management/commands/importar_planilha.py](triagem/management/commands/importar_planilha.py)

| Aba | Destino | Observação |
|---|---|---|
| 1S2024 ATENDIMENTO ADMINISTRATI | — | **Não importada** (histórico removido em 27/11/2026) |
| CONTROLE DE ATENDIMENTOS DIÁRIO | `Atendimento` | Um `create()` por linha; o `numero` da planilha é ignorado e recalculado. Linhas **sem data são ignoradas** (e contadas no relatório). As horas da planilha são preservadas. |
| REGISTRO DE ATENDIMENTOS | `RegistroAtendimento` | As 4 colunas de motivo são concatenadas; o responsável vira texto em `responsavel_legado`. Linhas **sem nome ou sem data são ignoradas**. |
| 2026 TAP MENSAL | — | **Não importada** desde 02/12/2026 (o TAP é calculado) |
| CERTIDÕES | `Certidao` | Desde 26/11/2026; detalhes na seção 8 do CLAUDE.md |
| DSF CONCLUÍDO | `Dsf` | Desde 26/11/2026; idem |

**Unidade:** desde 01/12/2026, `--unidade "Nome"` é obrigatório.

**Trava:** se a unidade já tiver triagens, atendimentos, certidões ou DSF, o comando **se recusa a rodar**, porque poderia duplicar os dados. Para forçar mesmo assim: `python manage.py importar_planilha --unidade "Nome" --forcar`.

**Situação da planilha atual:**

- A aba CONTROLE DIÁRIO só tem linhas-modelo, sem nenhum nome preenchido.
- A aba REGISTRO tem uma única linha, e ela está sem nome.

---

## 8. Front-end e design

- Layout em [templates/base.html](templates/base.html): sidebar (Operação / Gestão), topbar com usuário e logout, área de mensagens e um script simples de modal via `data-modal-abrir` / `data-modal-fechar`.
- Tema em [cras/static/cras/css/tema.css](cras/static/cras/css/tema.css) (441 linhas), seguindo [stitch_sistema_de_atendimento_cras/DESIGN.md](stitch_sistema_de_atendimento_cras/DESIGN.md):
  - primária teal `#0F766E`, secundária âmbar `#D97706`, terciária azul;
  - títulos em Plus Jakarta Sans e texto em Inter.
- O mockup `code.html` usa Tailwind via CDN, mas o app **não** usa Tailwind: o CSS foi reescrito à mão.
- Filtros de template em [cras/templatetags/cras_extras.py](cras/templatetags/cras_extras.py).
- **CSS e JS próprios entram com `{% static_v '...' %}`** (mesmo módulo), que acrescenta `?v=<data de modificação>` à URL. Sem isso, o navegador continuava usando o `tema.css` antigo do cache depois de uma edição, e a página aparecia quebrada.

### 8.1 Gráficos do Painel (adicionados em 23/11/2026)

Os dados são agregados em [cras/graficos.py](cras/graficos.py) e desenhados por [cras/static/cras/js/painel-graficos.js](cras/static/cras/js/painel-graficos.js). O Django entrega tudo pronto via `json_script`; o JS não faz requisições.

Cada seção abre com um cabeçalho (ícone, título, período) e uma faixa de quatro números (`resumo` no dict da seção):

- **Últimos 30 dias:** Triagens, Atendidas (%), Sem atendimento (%), Horário de pico.

A grade usa container query: 2 colunas quando a seção tem mais de 860px de largura, 1 coluna abaixo disso.

| Seção | Gráfico | Fonte | Forma |
|---|---|---|---|
| Últimos 30 dias | Atendimentos por dia (Atendidos / Resolvidos na triagem / Sem atendimento) | `Atendimento` | Colunas empilhadas |
| Últimos 30 dias | Tipo de atendimento | `RegistroAtendimento` | Barras em ranking |
| Últimos 30 dias | Chegadas por horário | `Atendimento.hora_entrada` | Colunas |

A seção *Histórico administrativo* (5 gráficos) foi removida em 27/11/2026.

- **Cores:** teal `#0d9488`, azul `#3b82f6`, âmbar `#d97706`, validadas para contraste e daltonismo. O teal da marca (`#0f766e`) é acinzentado demais para gráfico.
- Cada gráfico tem um botão que troca para a **tabela** com os mesmos números.

- **Interface enxuta (decisão de 17/11/2026):** o app é interno e a equipe já conhece as diretrizes. Por isso as telas **não** trazem referências à lei de prioridade, caixas de "Como funciona", dicas de campo nem subtítulos explicativos. Os subtítulos só aparecem quando mostram dado: a data ou o total de registros.

---

## 9. Estado atual do banco (`db.sqlite3`)

| Tabela | Registros |
|---|---|
| `Atendimento` | 2 (ambos em 10/11/2026) |
| `RegistroAtendimento` | 1 (09/11/2026; lixo de importação com nome vazio, ver C1) |
| `Certidao` | 0 |
| `Dsf` | 0 |
| `IsencaoDmae` | 0 |
| `RequerimentoProPao` | 0 |
| `Usuario` | 1 (`admin`, sem cargo) |

`manage.py check`: sem problemas. `makemigrations --check`: nenhuma migração pendente. Todas as migrações estão aplicadas, incluindo a `triagem/0003_hora_entrada_editavel_numero_unico` e a `triagem/0004_remove_agendamento_online`.

> Em 23/11/2026 o banco recebeu a demonstração do `demo_triagens`: cerca de 950 triagens e 670 registros de atendimento fictícios, além dos números acima. Para voltar ao estado real: `python manage.py demo_triagens --remover`.

Testes: `python manage.py test` → **265 testes, 264 passando** em 04/12/2026 (a falha é a das filas no Painel; ver CLAUDE.md). Ficam no `tests.py` de cada app, mais [unidades/tests_isolamento.py](unidades/tests_isolamento.py), [cras/tests_backup.py](cras/tests_backup.py) e [usuarios/tests_login.py](usuarios/tests_login.py).

> Desde 01/12/2026 o banco local está migrado para multiunidade: todos os registros são do *CRAS Morumbi*.

> ⚠️ O `importar_planilha` **já foi executado**. Agora o comando se recusa a rodar de novo sem `--forcar`.

---

## 10. Achados da verificação

Todos foram confirmados lendo o código e, quando possível, executando trechos no `manage.py shell`.

### A. Bugs de comportamento — ✅ todos corrigidos em 17/11/2026

| # | Problema original | Correção | Teste |
|---|---|---|---|
| A1 ✅ | A fila aparecia **invertida** (ordem `-id`): quem chegou por último ficava no topo, e o Painel mostrava as 5 pessoas mais recentes em vez das próximas. | `filas_do_dia()` ordena por `numero` crescente e é usada pelo Painel e pela tela de Filas (1 consulta só, com `select_related`). | `OrdemDaFilaTests` |
| A2 ✅ | "Espera máxima" pegava o 1º item, que era o mais recente: mostrava a espera **mínima**. | A view calcula `espera_max = max(esperas)` e os templates exibem esse valor. | `OrdemDaFilaTests` |
| A3 ✅ | `atender` não conferia se a pessoa ainda estava na fila. Duplo clique, F5 ou dois servidores ao mesmo tempo geravam **2 registros** e trocavam o `servidor1`. | Recusa quem não está em fila; `UPDATE` condicional atômico; `pode_atender` passa a negar status fora de fila; tipo de atendimento inválido vira ADMINISTRATIVO. | `AtenderTests` (incluindo a simulação de corrida) |
| A4 ✅ | `hora_entrada` com `auto_now_add` **sobrescrevia** a hora informada, então a importação perdia a hora original. | `default=hora_atual` com campo nulo. Migração `0003`. | `HoraEntradaTests`, `ImportarPlanilhaTests` |
| A5 ✅ | O número da senha podia **repetir** com duas triagens simultâneas. | `UniqueConstraint(data, numero)` mais nova tentativa automática no `save()`. Migração `0003`. | `NumeracaoTests` |
| A6 ✅ | No importador, linha sem data virava "hoje" e podia **cair na fila do dia**. | Linhas sem data são ignoradas e contadas no relatório do comando. | `ImportarPlanilhaTests` |
| A7 ✅ | Salvar o TAP de um mês passado voltava para o mês atual. | Redireciona para `?ano=&mes=` do mês salvo; o POST lê `ano` e `mes` dos campos ocultos. | `TapMensalTests` |

### C. Achados durante a correção

| # | Situação | Detalhe |
|---|---|---|
| C1 ⏳ | Registro inválido no banco | `RegistroAtendimento` id=1 (09/11/2026, nome vazio, "ORIENTÇÕES BPC", PATRICIA) veio da única linha da aba REGISTRO, que não tem nome. O importador agora ignora linhas assim, mas **esse registro continua no banco**: apagar depende da sua decisão. |
| C2 ✅ | `parse_hora` descartava horas | Células só com hora chegam do openpyxl como `datetime.time`, e o parser só aceitava `datetime`. Corrigido. |

### B. Riscos e lacunas

| # | Tema | Detalhe |
|---|---|---|
| B1 ✅ | **Versionamento** | Desde 23/11/2026 a pasta tem repositório git próprio, publicado em [github.com/rdssystems/Cras-Django](https://github.com/rdssystems/Cras-Django). O repositório é **público**. O `.gitignore` exclui `db.sqlite3`, `*.xlsx` e `summary.json`, que têm nome, CPF e telefone de cidadãos. Confira o `git status` antes de cada commit. |
| B2 ✅ | **Configuração de produção** | Resolvido em 26/11/2026. O `settings.py` lê DEBUG, chave, hosts, origens CSRF e caminho do banco de variáveis de ambiente, e sem chave em produção o sistema não sobe. Produção usa gunicorn + whitenoise via `compose.prod.yaml`, publicada na VPS pelo Tailscale Funnel (detalhes na seção 7.1 do CLAUDE.md). A chave `django-insecure-…` do código continua pública, mas só vale no modo de desenvolvimento. |
| B3 | **Testes** | ◐ Cobrem quase tudo, incluindo a separação entre unidades. A lista de atendimentos só é testada nessa separação. |
| B4 ◐ | **Permissões** | Há regra para as filas e para a ficha do DSF (Assistente Social, Psicólogo(a) ou administrador). No resto, qualquer usuário logado edita certidões, Isenção DMAE (com o parecer social), PRÓ-PÃO (com a análise do sistema) e TAP. Não há trilha de auditoria. |
| B5 ◐ | **Importador não idempotente** | Há uma trava que exige `--forcar` para reimportar, e desde 26/11/2026 a importação roda numa transação única (tudo ou nada). Mesmo assim, só o TAP usa `update_or_create`, e o resto duplica quando forçado. Também desde 26/11/2026 importa **Certidões** e **DSF**, com os nomes de servidor e técnico nos campos `*_legado` e o texto das colunas de data em `observacoes`. |
| B6 ✅ | **Performance** | Resolvido em 02/12/2026: `/atendimentos/` mostra um dia por vez, com paginação (25 por página; o administrador pode ver todas as datas, 50 por página). |
| B12 | **Controle diário com dia cheio** | Visto com a demonstração: a tabela fica mais larga que o card. A coluna "Servidor triagem" sai cortada (há rolagem lateral), o CPF quebra em duas linhas e os nomes em três. |
| B7 ✅ | **Atualização automática** | Resolvido em 02/12/2026: Filas, Controle de hoje e indicadores do Painel se atualizam sozinhos (polling com resposta mínima; ver CLAUDE.md, seção 4.2). |
| B8 ✅ | **Listas duplicadas** | Corrigido em 23/11/2026 e refeito em 04/12/2026: a página do atendimento monta os tipos (`TIPOS_OFERECIDOS`) e os motivos (`MotivoDoAtendimento`, por unidade) de uma fonte só. |
| B9 | **Indicador "Atendidos"** | Não conta `ATENDIDO TRIAGEM / ORIENTAÇÃO`. Isso é decisão de negócio, mas hoje o % do Painel exclui quem foi resolvido na triagem. |
| B10 | **Funcionalidades ausentes** | Deferimento e PDF do DSF, das certidões, da Isenção DMAE e do PRÓ-PÃO, exclusão em geral, `servidor2`, relatórios mensais e exportação. |
| B11 ✅ | **Código** | O `__import__` em certidões foi trocado por `timezone.localdate()`. Os horários da triagem passaram a usar `timezone.localtime()` em vez de `datetime.now()`. |

---

## 11. Próximos passos sugeridos (por prioridade)

1. **Definir permissões por cargo** (quem vê a fila psicossocial, quem registra qual tipo de atendimento, quem acessa Certidões/DSF/TAP). Ver B4.
2. **Decidir sobre o registro inválido C1** (apagar ou manter).
3. **Settings por ambiente** (`.env` com `SECRET_KEY` própria, já que a chave atual está pública) e `requirements.txt`.
5. **Importador:** recuperar as datas digitadas como número.
6. Testes para a lista de atendimentos.
