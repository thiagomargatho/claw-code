import asyncio

from sqlalchemy.exc import OperationalError

from app.api.v1 import health
from tests.conftest import StubSession


async def test_healthz_nao_depende_do_banco(client):
    response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readyz_ok_quando_banco_responde(client, override_db):
    session = override_db(StubSession())

    response = await client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "up"}
    assert session.executed == ["SELECT 1"]


async def test_readyz_503_em_erro_do_sqlalchemy(client, override_db):
    override_db(StubSession(error=OperationalError("SELECT 1", {}, Exception("down"))))

    response = await client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "down"}


async def test_readyz_503_quando_conexao_e_recusada(client, override_db):
    """Regressão: com o Postgres fora, o asyncpg levanta ConnectionRefusedError
    cru — que NÃO é SQLAlchemyError. Antes desta correção a sonda estourava 500.
    """
    override_db(StubSession(error=ConnectionRefusedError(111, "Connection refused")))

    response = await client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "down"}


async def test_readyz_503_quando_banco_nao_responde_no_prazo(client, override_db, monkeypatch):
    """Banco que aceita a conexão mas trava não pode pendurar a sonda."""
    monkeypatch.setattr(health, "PROBE_TIMEOUT_SECONDS", 0.05)
    override_db(StubSession(hang=True))

    response = await asyncio.wait_for(client.get("/readyz"), timeout=5)

    assert response.status_code == 503


async def test_openapi_publicado(client):
    response = await client.get("/api/openapi.json")

    assert response.status_code == 200
    assert "/healthz" in response.json()["paths"]
