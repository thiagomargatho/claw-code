#!/bin/sh
# Aplica as migrações pendentes antes de subir a API. Como o compose só inicia
# este serviço depois do healthcheck do banco, o Alembic encontra o Postgres
# pronto — não há laço de espera aqui de propósito: se falhar, o container
# reinicia e o erro aparece no log em vez de ficar mascarado.
set -eu

echo "[entrypoint] aplicando migrações…"
alembic upgrade head

echo "[entrypoint] iniciando: $*"
exec "$@"
