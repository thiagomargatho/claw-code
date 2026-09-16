"""Regras de negócio de usuários."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import Role, User
from app.schemas.user import UserCreate, UserUpdate


class EmailJaUsado(Exception):
    """E-mail já pertence a outro usuário."""


async def buscar_por_email(db: AsyncSession, email: str) -> User | None:
    resultado = await db.execute(select(User).where(User.email == email.strip().lower()))
    return resultado.scalar_one_or_none()


async def buscar_por_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.get(User, user_id)


async def listar(db: AsyncSession) -> list[User]:
    resultado = await db.execute(select(User).order_by(User.name))
    return list(resultado.scalars())


async def criar(db: AsyncSession, dados: UserCreate) -> User:
    if await buscar_por_email(db, dados.email):
        raise EmailJaUsado(dados.email)
    user = User(
        email=dados.email.strip().lower(),
        name=dados.name,
        password_hash=hash_password(dados.password),
        role=dados.role,
        timezone=dados.timezone,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def atualizar(db: AsyncSession, user: User, dados: UserUpdate) -> User:
    if dados.name is not None:
        user.name = dados.name
    if dados.role is not None:
        user.role = dados.role
    if dados.is_active is not None:
        user.is_active = dados.is_active
    if dados.timezone is not None:
        user.timezone = dados.timezone
    if dados.password is not None:
        user.password_hash = hash_password(dados.password)
    await db.commit()
    await db.refresh(user)
    return user


async def existe_admin(db: AsyncSession) -> bool:
    resultado = await db.execute(select(User.id).where(User.role == Role.admin).limit(1))
    return resultado.first() is not None
