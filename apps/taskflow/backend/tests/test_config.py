import pytest

from app.core.config import Settings


def test_database_url_escapa_caracteres_especiais_na_senha():
    settings = Settings(postgres_password="p@ss:w/rd", postgres_host="db", postgres_db="taskflow")

    assert "p%40ss%3Aw%2Frd" in settings.database_url
    assert settings.database_url.startswith("postgresql+asyncpg://")


@pytest.mark.parametrize(
    ("raw", "esperado"),
    [
        ("http://a.test,http://b.test", ["http://a.test", "http://b.test"]),
        ("http://a.test, http://b.test", ["http://a.test", "http://b.test"]),
        ("http://a.test", ["http://a.test"]),
        ('["http://a.test","http://b.test"]', ["http://a.test", "http://b.test"]),
    ],
)
def test_cors_origins_lido_do_ambiente(monkeypatch, raw, esperado):
    """Precisa passar pelo ambiente de verdade.

    Construir Settings(cors_origins=...) direto não exercita o EnvSettingsSource,
    que é justamente onde o parse JSON de tipos complexos quebrava a leitura de
    uma lista separada por vírgula.
    """
    monkeypatch.setenv("CORS_ORIGINS", raw)

    assert Settings().cors_origins == esperado


def test_cors_origins_usa_padrao_quando_ausente(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    assert Settings().cors_origins == ["http://localhost:5173"]
