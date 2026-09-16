"""Autenticação: login, rotação de refresh token e detecção de reuso."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    verify_password,
)
from app.models.user import RefreshToken, User
from app.services import users as users_service

# Hash descartável com o mesmo custo de um real. Verificar a senha mesmo quando
# o e-mail não existe mantém o tempo de resposta constante — sem isso, medir a
# latência do login revela quais e-mails estão cadastrados.
_HASH_FANTASMA = hash_password("senha-inexistente-para-tempo-constante")


class CredenciaisInvalidas(Exception):
    pass


class RefreshInvalido(Exception):
    pass


async def autenticar(db: AsyncSession, email: str, password: str) -> User:
    user = await users_service.buscar_por_email(db, email)

    if user is None:
        verify_password(password, _HASH_FANTASMA)
        raise CredenciaisInvalidas

    if not verify_password(password, user.password_hash):
        raise CredenciaisInvalidas

    # Conta desativada falha como credencial inválida, com a mesma mensagem:
    # distinguir os dois casos confirmaria a existência do e-mail.
    if not user.is_active:
        raise CredenciaisInvalidas

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        await db.commit()

    return user


async def emitir_refresh(db: AsyncSession, user: User) -> str:
    settings = get_settings()
    raw, token_hash = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
        )
    )
    await db.commit()
    return raw


async def _revogar_familia(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


async def rotacionar(db: AsyncSession, raw_token: str) -> tuple[User, str]:
    """Troca um refresh token por um novo par, invalidando o antigo.

    Reapresentar um token já rotacionado é sinal de sessão copiada: a família
    inteira do usuário é revogada, forçando novo login em todos os aparelhos.
    """
    resultado = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )
    token = resultado.scalar_one_or_none()

    if token is None:
        raise RefreshInvalido

    if token.revoked_at is not None:
        await _revogar_familia(db, token.user_id)
        raise RefreshInvalido

    if token.expires_at <= datetime.now(UTC):
        raise RefreshInvalido

    user = await db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise RefreshInvalido

    settings = get_settings()
    raw_novo, hash_novo = generate_refresh_token()
    novo = RefreshToken(
        user_id=user.id,
        token_hash=hash_novo,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
    )
    db.add(novo)
    await db.flush()

    token.revoked_at = datetime.now(UTC)
    token.replaced_by = novo.id
    await db.commit()

    return user, raw_novo


async def revogar(db: AsyncSession, raw_token: str) -> None:
    """Logout. Silencioso para token desconhecido — não há o que vazar."""
    resultado = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )
    token = resultado.scalar_one_or_none()
    if token is not None and token.revoked_at is None:
        token.revoked_at = datetime.now(UTC)
        await db.commit()
