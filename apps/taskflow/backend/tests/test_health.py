from sqlalchemy.exc import OperationalError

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


async def test_readyz_retorna_503_quando_banco_cai(client, override_db):
    override_db(StubSession(error=OperationalError("SELECT 1", {}, Exception("down"))))

    response = await client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "down"}


async def test_openapi_publicado(client):
    response = await client.get("/api/openapi.json")

    assert response.status_code == 200
    assert "/healthz" in response.json()["paths"]
