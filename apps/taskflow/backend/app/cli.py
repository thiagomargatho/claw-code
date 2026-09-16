"""Comandos administrativos.

    python -m app.cli create-admin --email voce@exemplo.com --name "Seu Nome"

A senha é lida do terminal (ou de TASKFLOW_ADMIN_PASSWORD, para provisionamento
automatizado) — nunca de um argumento, que ficaria no histórico do shell e na
lista de processos.
"""

import argparse
import asyncio
import getpass
import os
import sys

from pydantic import ValidationError

from app.db.session import SessionLocal, engine
from app.models.user import Role
from app.schemas.user import UserCreate
from app.services import users as users_service

SENHA_MINIMA = 10


def _ler_senha() -> str:
    do_ambiente = os.environ.get("TASKFLOW_ADMIN_PASSWORD")
    if do_ambiente:
        return do_ambiente

    if not sys.stdin.isatty():
        print(
            "erro: sem terminal interativo. Defina TASKFLOW_ADMIN_PASSWORD.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    senha = getpass.getpass("Senha: ")
    if len(senha) < SENHA_MINIMA:
        print(f"erro: a senha precisa de ao menos {SENHA_MINIMA} caracteres.", file=sys.stderr)
        raise SystemExit(2)
    if senha != getpass.getpass("Confirme a senha: "):
        print("erro: as senhas não conferem.", file=sys.stderr)
        raise SystemExit(2)
    return senha


async def _create_admin(email: str, name: str) -> int:
    senha = _ler_senha()
    try:
        dados = UserCreate(email=email, name=name, password=senha, role=Role.admin)
    except ValidationError as exc:
        for erro in exc.errors():
            print(f"erro: {erro['loc'][0]}: {erro['msg']}", file=sys.stderr)
        return 2

    async with SessionLocal() as db:
        if await users_service.buscar_por_email(db, dados.email):
            print(f"erro: já existe um usuário com o e-mail {dados.email}.", file=sys.stderr)
            return 1
        user = await users_service.criar(db, dados)
        print(f"Administrador criado: {user.name} <{user.email}>")
    return 0


async def _listar() -> int:
    async with SessionLocal() as db:
        usuarios = await users_service.listar(db)
    if not usuarios:
        print("Nenhum usuário cadastrado.")
        return 0
    largura = max(len(u.email) for u in usuarios)
    for u in usuarios:
        estado = "ativo" if u.is_active else "inativo"
        print(f"{u.email:<{largura}}  {u.role.value:<6}  {estado:<7}  {u.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli", description="Administração do TaskFlow"
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    criar = sub.add_parser("create-admin", help="Cria o primeiro usuário administrador")
    criar.add_argument("--email", required=True)
    criar.add_argument("--name", required=True)

    sub.add_parser("list-users", help="Lista os usuários cadastrados")

    args = parser.parse_args(argv)

    async def executar() -> int:
        try:
            if args.comando == "create-admin":
                return await _create_admin(args.email, args.name)
            return await _listar()
        finally:
            await engine.dispose()

    return asyncio.run(executar())


if __name__ == "__main__":
    raise SystemExit(main())
