"""Gestão de usuários. Todas as rotas exigem perfil de administrador."""

import uuid

from fastapi import APIRouter, HTTPException, status

from app.api.deps import AdminUser, DbSession
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services import users as users_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut], summary="Listar usuários")
async def listar(db: DbSession, _: AdminUser) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in await users_service.listar(db)]


@router.post(
    "", response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="Criar usuário"
)
async def criar(dados: UserCreate, db: DbSession, _: AdminUser) -> UserOut:
    try:
        user = await users_service.criar(db, dados)
    except users_service.EmailJaUsado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Já existe um usuário com este e-mail"
        ) from None
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut, summary="Atualizar usuário")
async def atualizar(
    user_id: uuid.UUID, dados: UserUpdate, db: DbSession, admin: AdminUser
) -> UserOut:
    user = await users_service.buscar_por_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado")

    # Um admin que se rebaixa ou se desativa pode deixar a instância sem
    # nenhum administrador — e não há como recuperar isso pela interface.
    if user.id == admin.id:
        if dados.role is not None and dados.role != user.role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Você não pode alterar o próprio perfil de acesso",
            )
        if dados.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Você não pode desativar a própria conta",
            )

    return UserOut.model_validate(await users_service.atualizar(db, user, dados))
