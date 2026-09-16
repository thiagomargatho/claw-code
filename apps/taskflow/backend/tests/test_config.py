from app.core.config import Settings


def test_database_url_escapa_caracteres_especiais_na_senha():
    settings = Settings(postgres_password="p@ss:w/rd", postgres_host="db", postgres_db="taskflow")

    assert "p%40ss%3Aw%2Frd" in settings.database_url
    assert settings.database_url.startswith("postgresql+asyncpg://")


def test_cors_origins_aceita_lista_separada_por_virgula():
    settings = Settings(cors_origins="http://a.test, http://b.test")

    assert settings.cors_origins == ["http://a.test", "http://b.test"]
