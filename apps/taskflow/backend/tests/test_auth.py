"""Login, sessão e proteção das rotas."""

import pytest

from app.models.user import Role
from tests.conftest import SENHA_PADRAO


async def test_login_devolve_access_token_e_cookie_de_refresh(api, fazer_usuario):
    user = await fazer_usuario(email="ana@exemplo.com")

    r = await api.post("/api/v1/auth/login", json={"email": user.email, "password": SENHA_PADRAO})

    assert r.status_code == 200
    corpo = r.json()
    assert corpo["token_type"] == "bearer"
    assert corpo["expires_in"] > 0
    assert corpo["access_token"]

    cookie = r.cookies.get("taskflow_refresh")
    assert cookie
    # O refresh nunca pode ser legível por JavaScript.
    set_cookie = r.headers["set-cookie"]
    assert "HttpOnly" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie


async def test_login_normaliza_caixa_do_email(api, fazer_usuario):
    await fazer_usuario(email="ana@exemplo.com")

    r = await api.post(
        "/api/v1/auth/login", json={"email": "ANA@Exemplo.com ", "password": SENHA_PADRAO}
    )

    assert r.status_code == 200


async def test_senha_errada_falha_sem_revelar_se_o_email_existe(api, fazer_usuario):
    await fazer_usuario(email="ana@exemplo.com")

    existente = await api.post(
        "/api/v1/auth/login", json={"email": "ana@exemplo.com", "password": "senha-errada-aqui"}
    )
    inexistente = await api.post(
        "/api/v1/auth/login", json={"email": "ninguem@exemplo.com", "password": "senha-errada-aqui"}
    )

    assert existente.status_code == inexistente.status_code == 401
    assert existente.json() == inexistente.json()


async def test_conta_desativada_nao_entra(api, fazer_usuario):
    await fazer_usuario(email="ex@exemplo.com", is_active=False)

    r = await api.post(
        "/api/v1/auth/login", json={"email": "ex@exemplo.com", "password": SENHA_PADRAO}
    )

    assert r.status_code == 401


async def test_login_bloqueia_apos_tentativas_repetidas(api, fazer_usuario):
    await fazer_usuario(email="alvo@exemplo.com")

    for _ in range(8):
        r = await api.post(
            "/api/v1/auth/login", json={"email": "alvo@exemplo.com", "password": "errada-de-novo"}
        )
        assert r.status_code == 401

    bloqueado = await api.post(
        "/api/v1/auth/login", json={"email": "alvo@exemplo.com", "password": "errada-de-novo"}
    )

    assert bloqueado.status_code == 429
    assert int(bloqueado.headers["retry-after"]) > 0
    # Mesmo com a senha certa o bloqueio vale — senão o limite não protege nada.
    com_senha_certa = await api.post(
        "/api/v1/auth/login", json={"email": "alvo@exemplo.com", "password": SENHA_PADRAO}
    )
    assert com_senha_certa.status_code == 429


async def test_login_bem_sucedido_zera_o_contador(api, fazer_usuario):
    await fazer_usuario(email="ana@exemplo.com")

    for _ in range(5):
        await api.post(
            "/api/v1/auth/login", json={"email": "ana@exemplo.com", "password": "errada"}
        )

    ok = await api.post(
        "/api/v1/auth/login", json={"email": "ana@exemplo.com", "password": SENHA_PADRAO}
    )
    assert ok.status_code == 200

    for _ in range(5):
        r = await api.post(
            "/api/v1/auth/login", json={"email": "ana@exemplo.com", "password": "errada"}
        )
        assert r.status_code == 401, "o contador deveria ter zerado após o acerto"


async def test_me_exige_token(api):
    assert (await api.get("/api/v1/auth/me")).status_code == 401


async def test_me_rejeita_token_invalido(api):
    r = await api.get("/api/v1/auth/me", headers={"Authorization": "Bearer nao-e-um-jwt"})
    assert r.status_code == 401


async def test_me_devolve_o_usuario_da_sessao(api, fazer_usuario, autenticar):
    await fazer_usuario(email="ana@exemplo.com", name="Ana")
    token = await autenticar("ana@exemplo.com")

    r = await api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert r.status_code == 200
    assert r.json()["email"] == "ana@exemplo.com"
    assert r.json()["name"] == "Ana"
    assert "password_hash" not in r.json()


async def test_desativar_usuario_derruba_o_token_ainda_valido(api, db, fazer_usuario, autenticar):
    user = await fazer_usuario(email="ana@exemplo.com")
    token = await autenticar("ana@exemplo.com")
    cabecalho = {"Authorization": f"Bearer {token}"}
    assert (await api.get("/api/v1/auth/me", headers=cabecalho)).status_code == 200

    user.is_active = False
    await db.commit()

    # O access token continua criptograficamente válido; o acesso não.
    assert (await api.get("/api/v1/auth/me", headers=cabecalho)).status_code == 401


@pytest.mark.parametrize("rota", ["/api/v1/users"])
async def test_rotas_de_admin_recusam_membro(api, fazer_usuario, autenticar, rota):
    await fazer_usuario(email="membro@exemplo.com", role=Role.member)
    token = await autenticar("membro@exemplo.com")

    r = await api.get(rota, headers={"Authorization": f"Bearer {token}"})

    assert r.status_code == 403
