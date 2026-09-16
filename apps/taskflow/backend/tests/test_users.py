"""Gestão de usuários pelo administrador."""

from app.models.user import Role
from tests.conftest import SENHA_PADRAO


async def _admin(fazer_usuario, autenticar):
    admin = await fazer_usuario(email="admin@exemplo.com", name="Thiago", role=Role.admin)
    token = await autenticar("admin@exemplo.com")
    return admin, {"Authorization": f"Bearer {token}"}


async def test_admin_cria_usuario(api, fazer_usuario, autenticar):
    _, cabecalho = await _admin(fazer_usuario, autenticar)

    r = await api.post(
        "/api/v1/users",
        headers=cabecalho,
        json={"email": "Nova@Exemplo.com", "name": "Nova Pessoa", "password": "uma-senha-longa"},
    )

    assert r.status_code == 201
    assert r.json()["email"] == "nova@exemplo.com", "o e-mail deve ser normalizado"
    assert r.json()["role"] == "member"

    entrou = await api.post(
        "/api/v1/auth/login", json={"email": "nova@exemplo.com", "password": "uma-senha-longa"}
    )
    assert entrou.status_code == 200


async def test_email_duplicado_devolve_409(api, fazer_usuario, autenticar):
    _, cabecalho = await _admin(fazer_usuario, autenticar)
    await fazer_usuario(email="ja@exemplo.com")

    r = await api.post(
        "/api/v1/users",
        headers=cabecalho,
        json={"email": "ja@exemplo.com", "name": "Outra", "password": "uma-senha-longa"},
    )

    assert r.status_code == 409


async def test_senha_curta_e_recusada(api, fazer_usuario, autenticar):
    _, cabecalho = await _admin(fazer_usuario, autenticar)

    r = await api.post(
        "/api/v1/users",
        headers=cabecalho,
        json={"email": "x@exemplo.com", "name": "X", "password": "curta"},
    )

    assert r.status_code == 422


async def test_admin_lista_usuarios(api, fazer_usuario, autenticar):
    _, cabecalho = await _admin(fazer_usuario, autenticar)
    await fazer_usuario(email="b@exemplo.com", name="Bruno")

    r = await api.get("/api/v1/users", headers=cabecalho)

    assert r.status_code == 200
    assert {u["email"] for u in r.json()} == {"admin@exemplo.com", "b@exemplo.com"}


async def test_admin_troca_senha_de_outro_usuario(api, fazer_usuario, autenticar):
    _, cabecalho = await _admin(fazer_usuario, autenticar)
    alvo = await fazer_usuario(email="alvo@exemplo.com")

    r = await api.patch(
        f"/api/v1/users/{alvo.id}", headers=cabecalho, json={"password": "senha-nova-longa"}
    )
    assert r.status_code == 200

    antiga = await api.post(
        "/api/v1/auth/login", json={"email": "alvo@exemplo.com", "password": SENHA_PADRAO}
    )
    nova = await api.post(
        "/api/v1/auth/login", json={"email": "alvo@exemplo.com", "password": "senha-nova-longa"}
    )
    assert antiga.status_code == 401
    assert nova.status_code == 200


async def test_admin_nao_pode_se_rebaixar(api, fazer_usuario, autenticar):
    admin, cabecalho = await _admin(fazer_usuario, autenticar)

    r = await api.patch(f"/api/v1/users/{admin.id}", headers=cabecalho, json={"role": "member"})

    assert r.status_code == 400


async def test_admin_nao_pode_se_desativar(api, fazer_usuario, autenticar):
    admin, cabecalho = await _admin(fazer_usuario, autenticar)

    r = await api.patch(f"/api/v1/users/{admin.id}", headers=cabecalho, json={"is_active": False})

    assert r.status_code == 400


async def test_usuario_inexistente_devolve_404(api, fazer_usuario, autenticar):
    _, cabecalho = await _admin(fazer_usuario, autenticar)

    r = await api.patch(
        "/api/v1/users/00000000-0000-0000-0000-000000000000",
        headers=cabecalho,
        json={"name": "Fantasma"},
    )

    assert r.status_code == 404
