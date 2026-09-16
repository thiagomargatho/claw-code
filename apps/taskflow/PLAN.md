# TaskFlow — Plano faseado (v1 core → v2 conveniências → v3 integrações)

Documento de planejamento. **Nenhum código de aplicação foi escrito ainda** — este plano
existe para ser aprovado/ajustado antes da implementação.

- **Repositório:** `thiagomargatho/claw-code`, pasta `apps/taskflow/`
- **Branch de desenvolvimento:** `claude/phased-plan-v1-v2-v3-lg4ro7`
- **Backend escolhido:** Python + FastAPI (decisão confirmada)
- **Público:** equipe pequena/média, uso pesado no celular, self-hosted em Ubuntu 24.04 com acesso via Tailscale

---

## 1. Stack definida

| Camada | Escolha | Por quê |
|---|---|---|
| API | FastAPI (async) + Pydantic v2 | OpenAPI/Swagger gerado automaticamente — entrega direta do requisito "API REST documentada" e do futuro n8n |
| ORM/Migrações | SQLAlchemy 2.0 (async) + Alembic | Modelagem de hierarquia, dependências e regras de visibilidade fica explícita e testável |
| Banco | PostgreSQL 16 | Recursivas (`WITH RECURSIVE`) para árvore de tarefas, `tsvector` para busca, constraints de integridade |
| Auth | JWT access (15 min) + refresh (7 dias, rotativo, httpOnly cookie) + Argon2id | Sessão longa no celular sem manter access token de vida longa |
| Frontend | React 18 + Vite + TypeScript + Tailwind CSS | Mobile-first; build estático servido por Nginx |
| Estado/dados | TanStack Query + Zustand (UI local) | Cache, revalidação e optimistic updates (essencial para drag-and-drop) |
| Drag & drop | `@dnd-kit` | Suporte a touch/pointer events de verdade — `react-beautiful-dnd` é fraco no mobile |
| Infra | Docker Compose: `db` + `api` + `web` + `proxy` (Caddy) | Um comando para subir; Caddy resolve TLS interno e cabeçalhos |
| Testes | pytest + httpx + Postgres efêmero; Vitest + Playwright (smoke) | Verificação por fase, não só no final |

### Layout de pastas
```
apps/taskflow/
├── backend/
│   ├── app/
│   │   ├── api/v1/            # routers: auth, users, tasks, types, visibility, activity
│   │   ├── core/              # config, security, deps
│   │   ├── db/                # session, base
│   │   ├── models/            # SQLAlchemy
│   │   ├── schemas/           # Pydantic
│   │   ├── services/          # regras de negócio (visibilidade, ordenação, dependências)
│   │   └── cli.py             # create-admin, seed
│   ├── alembic/
│   └── tests/
├── frontend/
│   ├── src/{pages,components,features,hooks,lib}/
│   └── public/                # manifest PWA, ícones
├── docker-compose.yml
├── docker-compose.prod.yml
├── .env.example
└── README.md
```

---

## 2. Modelo de dados (definido já na v1)

```
users(id, email unique, password_hash, name, role[admin|member], is_active,
      timezone, created_at)

workspaces(id, name, slug, created_at)            -- v1 cria 1 workspace padrão; UI só na v2
workspace_members(workspace_id, user_id)

task_types(id, workspace_id, name, color, is_archived)   -- cadastrável pelo admin

tasks(id, workspace_id, parent_id FK tasks NULL, title, status,
      due_date DATE NULL, type_id FK NULL, notes TEXT,
      position TEXT,                    -- índice fracionário (ver §3)
      created_by, created_at, updated_at, completed_at NULL)

task_assignees(task_id, user_id)                  -- N responsáveis por tarefa

task_dependencies(task_id, depends_on_task_id)    -- B depende de A; DAG validado

visibility_grants(viewer_user_id, target_user_id, granted_by, created_at)
      -- "quem pode ver as tarefas de quem"

task_activity(id, task_id, actor_id, action, field, old_value, new_value, created_at)
```

`status` é enum fixo: `nao_iniciada | em_andamento | em_revisao | concluida | bloqueada`.

**Decisão arquitetural importante:** `workspace_id` entra no schema desde a v1, mesmo com a
UI de workspaces só aparecendo na v2. Adicionar essa coluna depois obrigaria a reescrever toda
a camada de query de visibilidade e todos os índices — é barato agora e caro depois.

---

## 3. Três pontos técnicos que definem a qualidade do app

Estes são os itens que, se forem mal resolvidos na v1, contaminam todo o resto.

### 3.1 Reordenação manual + hierarquia livre
Usar **índice fracionário** (string base-62) em vez de `position INTEGER`. Mover uma tarefa
entre duas vizinhas gera uma string intermediária (`"a3"` entre `"a2"` e `"a4"`) — uma única
linha atualizada, sem renumerar a lista inteira. Com inteiros, cada arrastar no celular
dispararia um UPDATE em dezenas de linhas e brigaria com o optimistic update.

Ordenação é por `(parent_id, position)`. Mover para outro pai é a mesma operação:
troca `parent_id` e recalcula `position`. Ciclos de parentesco são bloqueados no serviço.

### 3.2 Dependências
Grafo dirigido acíclico em `task_dependencies`, com detecção de ciclo na criação do vínculo.
Ao mover uma tarefa para `concluida` com dependências abertas, a API responde `409` com a
lista de bloqueadores; o front mostra um diálogo "concluir mesmo assim?".

**Decisão confirmada:** **alertar e permitir override**, registrando o override em
`task_activity` (ação `dependency_override`, com a lista de bloqueadores ignorados). Bloqueio
rígido tende a fazer a equipe abandonar o campo de dependência. Configurável por workspace na v2.

### 3.3 Visibilidade granular (o requisito mais delicado)
O conjunto visível para um usuário `U` é:
- admin → todas as tarefas do workspace;
- membro → tarefas cujo responsável ∈ `{U} ∪ grants(U)`, **ou** criadas por `U`.

Isso é implementado como **uma única função de filtro na camada de query**, aplicada por
dependência do FastAPI em todo endpoint que leia tarefas — lista, busca, kanban, calendário,
dashboard, exportação e webhooks. Se o filtro for reimplementado por endpoint, mais cedo ou
mais tarde um deles vaza. Há um teste de suíte que percorre todas as rotas de leitura e falha
se alguma retornar tarefa fora do conjunto permitido.

Casos de borda — **regras confirmadas**:
- **Subtarefa de pai visível, com responsável não visível** → oculta (o vazamento seria pelo título).
- **Dependência apontando para tarefa não visível** → mostrada como "Tarefa restrita", sem título.
- **Tarefa sem responsável** → visível para o criador e para admins.
- **Grants não são transitivos:** se A vê B e B vê C, A **não** vê C. `grants(U)` é sempre a
  consulta direta em `visibility_grants` por `viewer_user_id = U`, sem fecho transitivo — o que
  mantém as permissões auditáveis linha a linha e a query em um único JOIN.

---

## 4. v1 — Core (o mínimo que já dá para a equipe usar em produção)

Objetivo: a equipe consegue trabalhar de verdade no celular, com permissões corretas.
Nada aqui é opcional; cada fase termina com testes verdes e é um PR revisável.

| # | Entrega | Conteúdo | Critério de pronto |
|---|---|---|---|
| 1.1 | Fundação | Estrutura de pastas, Docker Compose (db+api+web+proxy), `.env.example`, Alembic, healthcheck, CI | `docker compose up` sobe tudo; `/healthz` responde |
| 1.2 | Auth e usuários | Registro pelo admin, login JWT, refresh rotativo, papéis, CLI `create-admin` | Login funciona; rota protegida rejeita token inválido; rate limit no login |
| 1.3 | Tarefas — CRUD | Nome, status, prazo, tipo, observações, múltiplos responsáveis; tipos de atividade cadastráveis | CRUD completo testado; tipos criados pelo admin aparecem no seletor |
| 1.4 | Hierarquia e ordenação | Subtarefas, índice fracionário, endpoint `move`, drag-and-drop + botões subir/descer no mobile | Arrastar persiste; mover entre pais funciona; ciclo é rejeitado |
| 1.5 | Dependências | Vínculos, validação de DAG, `409` + override no fechamento, ícone de link na lista | Bloqueador aberto gera aviso; ciclo rejeitado |
| 1.6 | Visibilidade granular | `visibility_grants`, filtro único de query, tela de admin "quem vê quem" | Suíte de vazamento passa em todas as rotas de leitura |
| 1.7 | Histórico | `task_activity` gravado em toda mutação, aba de histórico na tarefa (admin) | Toda alteração de campo registrada com autor e data |
| 1.8 | Frontend mobile-first | Lista hierárquica, detalhe da tarefa, filtros (responsável/status/tipo/prazo), alerta visual de vencido (vermelho) e a vencer (âmbar) | Usável em 360px de largura; sem scroll horizontal |
| 1.9 | Deploy | README: local, deploy Ubuntu 24.04, primeiro admin, variáveis, **Tailscale** (MagicDNS, `tailscale serve`, firewall) e proxy reverso | Terceiro consegue subir seguindo só o README |

**Esforço estimado:** ~9 PRs. 1.6 é a fase mais densa; 1.4 é a de maior risco técnico.

**Fora da v1, propositalmente:** kanban, calendário, comentários, anexos, notificações,
recorrência, tags, prioridade, dark mode. Todos entram na v2/v3 sem migração destrutiva.

---

## 5. v2 — Conveniências (o que torna o uso diário agradável)

| # | Entrega | Observação |
|---|---|---|
| 2.1 | Workspaces na UI | Schema já pronto da v1; só CRUD + seletor de contexto (bar, construtora, imobiliária) |
| 2.2 | Prioridade + etiquetas | `priority` enum com cor; `tags` livres N:N, cruzando com "tipo de atividade" |
| 2.3 | Busca e filtros avançados | `tsvector` em título+observações, filtros combinados, filtros salvos |
| 2.4 | Kanban por status | Colunas fixas; arrastar entre colunas reusa o `move` da v1 |
| 2.5 | Calendário mensal | Por prazo; arrastar para outra data altera `due_date` |
| 2.6 | **Timeline semanal** estilo Google Agenda | Requer colunas novas `scheduled_start`/`scheduled_end` (migração aditiva). Blocos de tempo arrastáveis por dia/horário. É a maior entrega da v2 — tratar como sub-projeto próprio |
| 2.7 | Comentários | Thread por tarefa, separado do campo de observações |
| 2.8 | Anexos | Upload para volume local; abstração de storage para trocar por S3/MinIO depois |
| 2.9 | Tempo estimado vs. gasto | `estimated_hours` + registros de tempo |
| 2.10 | Tarefas recorrentes | Diária/semanal/mensal; gera a próxima ocorrência ao concluir a atual |
| 2.11 | Dashboard + feed de atividade | Atrasadas, por responsável, por status; timeline geral respeitando a visibilidade |
| 2.12 | Modo escuro + PWA | Manifest, ícones, service worker (app shell offline), instalação na tela inicial |
| 2.13 | Exportação CSV/XLSX | Respeitando o mesmo filtro de visibilidade |

**Esforço estimado:** ~13 PRs, sendo 2.6 equivalente a 3–4 dos outros.

---

## 6. v3 — Integrações e automação (o encaixe com o n8n)

| # | Entrega | Observação |
|---|---|---|
| 3.1 | Tokens de serviço com escopo | **Pré-requisito de tudo aqui.** API key própria para automações, com escopos (`tasks:read`, `tasks:write`) e usuário associado — nunca reusar JWT humano no n8n |
| 3.2 | OpenAPI publicado + guia de integração | Swagger/Redoc versionado, com exemplos de chamadas do n8n |
| 3.3 | Webhooks de saída | `task.created`, `task.updated`, `task.status_changed`, `task.overdue`; assinatura HMAC-SHA256, retry com backoff, log de entregas |
| 3.4 | Criação rápida via WhatsApp/Telegram | Endpoint de entrada + parser leve ("Comprar cimento amanhã 15h @joao #construtora"); autenticado por token de serviço |
| 3.5 | Scheduler de prazos | Worker com APScheduler: varre prazos próximos e vencidos e emite eventos |
| 3.6 | Notificações | E-mail (SMTP), Telegram e webhook genérico; preferências por usuário e por evento |
| 3.7 | Alerta automático de atraso | Muda estado visual e notifica responsável + admin (usa 3.5 e 3.6) |
| 3.8 | Endurecimento | Rate limiting por token, auditoria de chamadas de API, rotação de chaves |

**Esforço estimado:** ~8 PRs. 3.1 vem antes de qualquer outro item da v3.

---

## 7. Identidade visual

Paleta retrô de contraste quente × frio, documentada em
[`docs/paleta.md`](./docs/paleta.md): creme e ameixa como base, petróleo como
ação, e vermelho reservado para urgência de prazo — não para status. Os tokens
vivem em `frontend/src/index.css` e são expostos ao Tailwind via `@theme`; telas
novas usam os tokens, nunca um hex literal, porque um literal só resolve em um
dos dois temas.

O protótipo navegável da interface v1 está em
[`docs/prototipo-v1.html`](./docs/prototipo-v1.html).

---

## 8. Transversal (em todas as fases)

- **Segurança:** Argon2id, rate limit no login, rotação de refresh token, CORS restrito,
  headers de segurança no Caddy, segredos só via `.env` (nunca commitados).
- **Backup:** script `pg_dump` agendado + procedimento de restore documentado no README.
- **Observabilidade:** `/healthz`, `/readyz`, logs estruturados em JSON.
- **Acesso remoto:** app escuta apenas em `127.0.0.1` / rede Docker; exposição via
  `tailscale serve`, sem abrir porta no firewall público. Documentado na v1.
- **Testes:** cada fase entrega os próprios testes. A suíte de vazamento de visibilidade
  (§3.3) roda em toda alteração de rota de leitura.

---

## 9. Decisões

### Confirmadas (2026-09-16) — valem para a implementação da v1
1. **Dependências:** alertar com override, registrando o override no histórico. Sem bloqueio rígido.
2. **Visibilidade — casos de borda:** as três regras de §3.3 estão aprovadas como escritas.
3. **Grants não são transitivos.**

### Ainda abertas (não travam a v1)
4. **Timeline semanal (2.6):** as tarefas precisam de horário de execução (blocos de hora)
   ou basta distribuí-las pelo dia do prazo? Isso define se entram colunas de agendamento.
   Necessária antes da fase 2.6.
5. **Notificações (v3):** SMTP próprio, serviço externo, ou só Telegram/webhook via n8n?
   Necessária antes da fase 3.6.

---

## 10. Estado da execução

- [x] Plano aprovado; decisões 1–3 confirmadas.
- [x] **Fase 1.1 — Fundação:** estrutura de pastas, Docker Compose, `.env.example`, Alembic,
      healthchecks e README de deploy.
- [x] **Fase 1.2 — Auth e usuários:** login JWT com refresh rotativo e detecção de reuso,
      Argon2id, papéis, limite de tentativas, CRUD de usuários restrito ao admin, CLI
      `create-admin`, e o workflow `taskflow-ci.yml`.
- [ ] Fase 1.3 — Tarefas: CRUD, tipos cadastráveis, múltiplos responsáveis (próxima).

**Nota de CI:** o `rust-ci.yml` só dispara em `rust/**`, `docs/**` e nos documentos de raiz —
`apps/**` está fora do filtro, então o TaskFlow tem pipeline próprio (`taskflow-ci.yml`) e não
interfere no existente.
