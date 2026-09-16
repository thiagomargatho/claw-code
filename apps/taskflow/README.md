# TaskFlow

Gerenciador de tarefas da equipe — web responsivo, self-hosted via Docker Compose.

> **Estado:** fases 1.1 (fundação) e 1.2 (autenticação e usuários) concluídas. A API sobe,
> aplica migrações, autentica com JWT e gerencia usuários; o frontend ainda mostra apenas o
> estado da API. As telas de tarefas entram a partir da fase 1.3. O roteiro completo está em
> [`PLAN.md`](./PLAN.md), e a identidade visual em [`docs/paleta.md`](./docs/paleta.md).

## Arquitetura

```
           ┌────────┐
 :8080 ──► │ proxy  │ Caddy — roteia /api, /healthz, /readyz → api; resto → web
           └───┬────┘
      ┌────────┴────────┐
 ┌────▼────┐       ┌────▼────┐
 │   web   │       │   api   │ FastAPI + Uvicorn
 │  nginx  │       └────┬────┘
 └─────────┘            │
                   ┌────▼────┐
                   │   db    │ PostgreSQL 16 (sem porta publicada)
                   └─────────┘
```

## Rodar localmente com Docker

```bash
cd apps/taskflow
cp .env.example .env
# POSTGRES_PASSWORD e JWT_SECRET são obrigatórios e não têm padrão —
# o compose se recusa a subir sem eles.
openssl rand -base64 32   # cole em POSTGRES_PASSWORD
openssl rand -base64 48   # cole em JWT_SECRET
docker compose up --build
```

App em <http://localhost:8080>, documentação da API em <http://localhost:8080/api/docs>.

As migrações rodam sozinhas no start da API (`alembic upgrade head` no entrypoint), depois que
o healthcheck do Postgres passa.

## Desenvolvimento sem Docker

**Backend** (precisa de um Postgres acessível):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export POSTGRES_HOST=localhost POSTGRES_PASSWORD=...
export JWT_SECRET=$(openssl rand -base64 48)
alembic upgrade head
uvicorn app.main:app --reload
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev -- --host     # --host expõe na rede local para testar no celular
```

O dev server faz proxy de `/api`, `/healthz` e `/readyz` para `http://localhost:8000`
(configurável por `VITE_API_TARGET`).

## Verificação

```bash
cd backend  && ruff check . && ruff format --check . && pytest
cd frontend && npm run build          # roda tsc --noEmit antes do build
docker compose config -q              # valida o compose sem subir nada
```

Os testes do backend precisam de um PostgreSQL acessível (índice único de e-mail, cascata de
refresh tokens e o tipo enum são verificados no banco de verdade, não em dublê). Aponte
`POSTGRES_*` para uma instância descartável e use um banco separado:

```bash
export POSTGRES_DB=taskflow_test JWT_SECRET=$(openssl rand -base64 48)
pytest
```

O mesmo pipeline roda no CI (`.github/workflows/taskflow-ci.yml`), que ainda verifica que a
migração aplica, reverte e reaplica, e que modelos e migrações não divergiram
(`alembic check`).

## Deploy no servidor (Ubuntu 24.04)

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
sudo usermod -aG docker "$USER" && newgrp docker

git clone https://github.com/thiagomargatho/claw-code.git
cd claw-code/apps/taskflow
cp .env.example .env && ${EDITOR:-nano} .env    # senha do banco e CORS_ORIGINS
docker compose up -d --build
docker compose ps                                # todos os serviços healthy
curl -fsS http://127.0.0.1:8080/readyz           # {"status":"ready","database":"up"}
```

### Primeiro usuário admin

Não há cadastro aberto: o primeiro administrador é criado pela linha de comando, e a partir
dele todos os outros usuários são criados pela API.

```bash
docker compose exec api python -m app.cli create-admin \
  --email voce@exemplo.com --name "Seu Nome"
# A senha é pedida interativamente (mínimo de 10 caracteres).
```

A senha nunca vai como argumento — ficaria no histórico do shell e na lista de processos.
Para provisionamento automatizado, use a variável `TASKFLOW_ADMIN_PASSWORD`.

Para conferir quem existe:

```bash
docker compose exec api python -m app.cli list-users
```

### Autenticação

| Rota | O que faz |
|---|---|
| `POST /api/v1/auth/login` | Recebe e-mail e senha; devolve o access token e grava o refresh em cookie `HttpOnly` |
| `POST /api/v1/auth/refresh` | Rotaciona a sessão e devolve um novo access token |
| `POST /api/v1/auth/logout` | Revoga o refresh token |
| `GET /api/v1/auth/me` | Usuário da sessão atual |
| `GET,POST /api/v1/users` | Listar e criar usuários — **somente admin** |
| `PATCH /api/v1/users/{id}` | Alterar nome, perfil, senha ou ativação — **somente admin** |

O access token dura 15 minutos e vai no cabeçalho `Authorization: Bearer`. O refresh dura 7
dias, fica em cookie `HttpOnly` restrito a `/api/v1/auth` e **rotaciona a cada uso**: se um
token já rotacionado reaparece, a sessão foi provavelmente copiada e todas as sessões daquele
usuário são revogadas.

Desativar um usuário (`is_active: false`) derruba o acesso no request seguinte, sem esperar o
access token expirar.

**Limite de tentativas:** 8 falhas em 5 minutos por IP + e-mail devolvem `429`. A contagem é
por processo — com mais de uma réplica da API isso precisa migrar para Redis; o ponto de troca
é `app/core/rate_limit.py`.

## Acesso remoto (Tailscale)

O compose publica a porta **apenas em `127.0.0.1` por padrão** (`BIND_ADDRESS`), então nada
fica exposto à internet. A publicação é feita pelo Tailscale:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up

# Publica o app no tailnet com TLS, no nome MagicDNS da máquina:
sudo tailscale serve --bg 8080
sudo tailscale serve status        # mostra a URL https://<host>.<tailnet>.ts.net
```

Depois disso, acrescente essa URL a `CORS_ORIGINS` no `.env` e reinicie a API:

```bash
docker compose up -d api
```

Notas:

- **Rede local sem Tailscale:** defina `BIND_ADDRESS=0.0.0.0` no `.env` e acesse por
  `http://<ip-do-servidor>:8080`. Só faça isso em rede confiável — sem TLS, a senha trafega
  em claro.
- **Não abra a porta no firewall público.** O Tailscale não precisa de porta aberta; se você
  usa UFW, `sudo ufw deny 8080` continua valendo.
- **Acesso para quem não está no tailnet:** `tailscale funnel` expõe à internet. Com a
  autenticação já no ar isso é viável, mas confira antes: `REFRESH_COOKIE_SECURE=true`,
  `CORS_ORIGINS` com a URL pública, e uma senha forte no admin.

## Backup

```bash
docker compose exec -T db pg_dump -U taskflow taskflow | gzip > taskflow-$(date +%F).sql.gz

# Restore:
gunzip -c taskflow-2026-01-01.sql.gz | docker compose exec -T db psql -U taskflow taskflow
```

Um agendamento em cron e o procedimento de restore testado entram na fase 1.9.

## Variáveis de ambiente

| Variável | Padrão | Descrição |
|---|---|---|
| `POSTGRES_USER` | `taskflow` | Usuário do banco |
| `POSTGRES_PASSWORD` | — | **Obrigatória.** Sem padrão de propósito |
| `POSTGRES_DB` | `taskflow` | Nome do banco |
| `ENVIRONMENT` | `production` | Rótulo do ambiente |
| `DEBUG` | `false` | Liga o echo de SQL. Nunca ligar em produção |
| `CORS_ORIGINS` | `http://localhost:8080` | Origens liberadas, separadas por vírgula. Como o refresh token vai em cookie, `*` não é aceito |
| `JWT_SECRET` | — | **Obrigatória.** Mínimo de 32 bytes; a API não sobe com menos |
| `ACCESS_TOKEN_TTL_MINUTES` | `15` | Validade do access token |
| `REFRESH_TOKEN_TTL_DAYS` | `7` | Validade da sessão |
| `REFRESH_COOKIE_SECURE` | `true` | Exige HTTPS no cookie de refresh. Desligue apenas em rede local sem TLS |
| `LOGIN_MAX_ATTEMPTS` | `8` | Tentativas de login antes do bloqueio |
| `LOGIN_WINDOW_SECONDS` | `300` | Janela do bloqueio, em segundos |
| `BIND_ADDRESS` | `127.0.0.1` | Interface onde o proxy escuta |
| `HTTP_PORT` | `8080` | Porta do proxy no host |
