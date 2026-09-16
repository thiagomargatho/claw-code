"""Rotação do refresh token e detecção de reuso."""

from tests.conftest import SENHA_PADRAO

COOKIE = "taskflow_refresh"


async def _login(api, email: str) -> str:
    r = await api.post("/api/v1/auth/login", json={"email": email, "password": SENHA_PADRAO})
    assert r.status_code == 200
    return r.cookies[COOKIE]


async def _refresh_com(api, token: str):
    """O cookie vai no cliente, não na chamada: o httpx depreciou cookies por request."""
    api.cookies.set(COOKIE, token)
    return await api.post("/api/v1/auth/refresh")


async def test_refresh_emite_novo_par_e_invalida_o_anterior(api, fazer_usuario):
    await fazer_usuario(email="ana@exemplo.com")
    primeiro = await _login(api, "ana@exemplo.com")

    r = await _refresh_com(api, primeiro)

    assert r.status_code == 200
    assert r.json()["access_token"]
    segundo = r.cookies[COOKIE]
    assert segundo != primeiro, "o refresh token precisa rotacionar"

    assert (await _refresh_com(api, segundo)).status_code == 200


async def test_reuso_de_token_rotacionado_revoga_a_familia(api, fazer_usuario):
    await fazer_usuario(email="ana@exemplo.com")
    primeiro = await _login(api, "ana@exemplo.com")

    segundo = (await _refresh_com(api, primeiro)).cookies[COOKIE]

    # Reapresentar o primeiro é sinal de sessão copiada.
    assert (await _refresh_com(api, primeiro)).status_code == 401

    # E derruba também o token legítimo: na dúvida, todo mundo faz login de novo.
    assert (await _refresh_com(api, segundo)).status_code == 401


async def test_refresh_sem_cookie_falha(api):
    api.cookies.clear()
    assert (await api.post("/api/v1/auth/refresh")).status_code == 401


async def test_refresh_com_token_desconhecido_falha(api):
    assert (await _refresh_com(api, "token-inventado")).status_code == 401


async def test_logout_invalida_a_sessao(api, fazer_usuario):
    await fazer_usuario(email="ana@exemplo.com")
    refresh = await _login(api, "ana@exemplo.com")

    api.cookies.set(COOKIE, refresh)
    saida = await api.post("/api/v1/auth/logout")
    assert saida.status_code == 204

    assert (await _refresh_com(api, refresh)).status_code == 401
