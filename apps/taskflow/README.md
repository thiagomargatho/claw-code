# TaskFlow

Gerenciador de tarefas da equipe — web responsivo, self-hosted via Docker Compose.

> **Estado:** fase 1.1 (fundação) concluída. A API sobe, aplica migrações e responde às sondas
> de saúde; o frontend build e exibe o estado da API. As telas de tarefas entram a partir da
> fase 1.3. O roteiro completo está em [`PLAN.md`](./PLAN.md).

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
# POSTGRES_PASSWORD é obrigatório e não tem padrão — o compose falha sem ele.
openssl rand -base64 32   # cole o resultado em POSTGRES_PASSWORD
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

O comando `python -m app.cli create-admin` chega na **fase 1.2**, junto com a autenticação.
Enquanto isso não existe, não há login — a fundação sobe sem usuários.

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
- **Acesso para quem não está no tailnet:** `tailscale funnel` expõe à internet. Só ative
  depois da fase 1.2 (autenticação) estar no ar.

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
| `BIND_ADDRESS` | `127.0.0.1` | Interface onde o proxy escuta |
| `HTTP_PORT` | `8080` | Porta do proxy no host |
