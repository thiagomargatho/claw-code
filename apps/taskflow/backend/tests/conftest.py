"""Fixtures compartilhadas.

A fase 1.1 ainda não tem modelos, então os testes exercitam a aplicação com a
dependência de banco substituída — não exigem um Postgres de pé. A partir da
fase 1.3 entra uma fixture de banco efêmero de verdade.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.db.session import get_db
from app.main import create_app


class StubSession:
    """Sessão mínima: registra o que foi executado, falha ou trava sob demanda."""

    def __init__(self, error: Exception | None = None, hang: bool = False) -> None:
        self.error = error
        self.hang = hang
        self.executed: list[str] = []

    async def execute(self, statement, *args, **kwargs):
        if self.hang:
            await asyncio.sleep(3600)
        if self.error is not None:
            raise self.error
        self.executed.append(str(statement))
        return None


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def override_db(app):
    """Troca get_db por uma sessão controlada pelo teste."""

    def _override(session: StubSession) -> StubSession:
        async def _get_db() -> AsyncIterator[StubSession]:
            yield session

        app.dependency_overrides[get_db] = _get_db
        return session

    yield _override
    app.dependency_overrides.clear()


@pytest.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
