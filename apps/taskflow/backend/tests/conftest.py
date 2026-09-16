"""Fixtures compartilhadas.

Os testes de autenticação precisam de persistência real (índice único de
e-mail, cascata de refresh tokens, enum no banco), então rodam contra um
PostgreSQL de verdade — o mesmo que o CI sobe como serviço. Testes que não
tocam no banco continuam usando a StubSession.
"""

import os

# Precisa vir antes de importar app.*: Settings lê o ambiente na importação de
# app.db.session, e jwt_secret não tem padrão de propósito.
os.environ.setdefault("JWT_SECRET", "segredo-de-teste-nao-use-em-producao")
os.environ.setdefault("POSTGRES_DB", "taskflow_test")
os.environ.setdefault("REFRESH_COOKIE_SECURE", "false")

import asyncio  # noqa: E402
from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

import app.models  # noqa: E402,F401  (registra o metadata antes do create_all)
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.user import Role, User  # noqa: E402

SENHA_PADRAO = "senha-de-teste-123"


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


# --------------------------------------------------------------------------- #
# Banco real                                                                    #
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="session")
async def db_engine():
    from app.core.config import get_settings

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db(db_engine) -> AsyncIterator[AsyncSession]:
    """Sessão limpa por teste.

    Trunca em vez de usar transação aninhada: os endpoints fazem commit, o que
    encerraria a transação externa e deixaria o rollback sem efeito.
    """
    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with sessionmaker() as session:
        yield session

    async with db_engine.begin() as conn:
        from sqlalchemy import text

        await conn.execute(text("TRUNCATE users, refresh_tokens RESTART IDENTITY CASCADE"))


@pytest.fixture
async def api(app, db) -> AsyncIterator[AsyncClient]:
    """Cliente HTTP ligado ao banco real."""

    async def _get_db() -> AsyncIterator[AsyncSession]:
        yield db

    app.dependency_overrides[get_db] = _get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
def fazer_usuario(db):
    async def _criar(
        email: str = "membro@exemplo.com",
        name: str = "Membro",
        role: Role = Role.member,
        senha: str = SENHA_PADRAO,
        is_active: bool = True,
    ) -> User:
        user = User(
            email=email,
            name=name,
            role=role,
            is_active=is_active,
            password_hash=hash_password(senha),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    return _criar


@pytest.fixture
def autenticar(api):
    async def _login(email: str, senha: str = SENHA_PADRAO) -> str:
        resposta = await api.post("/api/v1/auth/login", json={"email": email, "password": senha})
        assert resposta.status_code == 200, resposta.text
        return resposta.json()["access_token"]

    return _login


@pytest.fixture(autouse=True)
def limpar_rate_limiter():
    """O limitador é de processo: sem reset, um teste de 429 contamina o seguinte."""
    from app.api.v1 import auth as auth_router

    auth_router._limiter._hits.clear()
    yield
    auth_router._limiter._hits.clear()
