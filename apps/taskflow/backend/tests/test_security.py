"""Hash de senha e emissão de token, sem tocar no banco."""

import uuid

from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_hash_nao_guarda_a_senha_e_verifica_de_volta():
    hash_ = hash_password("senha-de-teste-123")

    assert "senha-de-teste-123" not in hash_
    assert hash_.startswith("$argon2id$")
    assert verify_password("senha-de-teste-123", hash_)
    assert not verify_password("senha-de-teste-124", hash_)


def test_hashes_da_mesma_senha_sao_diferentes():
    """Salt por hash: senhas iguais não podem produzir o mesmo registro."""
    assert hash_password("mesma-senha-aqui") != hash_password("mesma-senha-aqui")


def test_verificar_hash_corrompido_nao_estoura():
    assert not verify_password("qualquer-coisa", "isto-nao-e-um-hash")


def test_access_token_carrega_sujeito_e_papel():
    user_id = uuid.uuid4()

    token, expira_em = create_access_token(user_id, "admin")
    payload = decode_access_token(token)

    assert expira_em == 15 * 60
    assert payload["sub"] == str(user_id)
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_token_assinado_com_outro_segredo_e_rejeitado():
    import jwt

    forjado = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "access"},
        "outro-segredo-mas-longo-o-bastante-para-hs256",
    )

    assert decode_access_token(forjado) is None


def test_refresh_token_e_opaco_e_so_o_hash_e_guardado():
    bruto, guardado = generate_refresh_token()

    assert len(bruto) >= 43
    assert guardado == hash_refresh_token(bruto)
    assert bruto not in guardado
    assert generate_refresh_token()[0] != bruto
