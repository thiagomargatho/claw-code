"""Dependências compartilhadas dos endpoints."""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.services import users as users_service

DbSession = Annotated[AsyncSession, Depends(get_db)]

# auto_error=False para responder 401 com o nosso corpo padrão em vez do 403
# que o HTTPBearer devolve quando falta o cabeçalho.
_bearer = HTTPBearer(auto_error=False)

_NAO_AUTENTICADO = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Credenciais ausentes ou inválidas",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    db: DbSession,
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credenciais is None:
        raise _NAO_AUTENTICADO

    payload = decode_access_token(credenciais.credentials)
    if payload is None:
        raise _NAO_AUTENTICADO

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise _NAO_AUTENTICADO from exc

    user = await users_service.buscar_por_id(db, user_id)
    # Desativar um usuário derruba o acesso no próximo request, sem esperar o
    # access token expirar.
    if user is None or not user.is_active:
        raise _NAO_AUTENTICADO

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta ação exige perfil de administrador",
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
