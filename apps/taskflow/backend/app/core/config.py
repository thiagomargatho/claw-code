"""Configuração da aplicação, carregada de variáveis de ambiente."""

import json
from functools import lru_cache
from typing import Annotated
from urllib.parse import quote_plus

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "TaskFlow"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_user: str = "taskflow"
    postgres_password: str = "taskflow"
    postgres_db: str = "taskflow"

    # Origens liberadas no CORS. Como enviamos o refresh token em cookie,
    # allow_credentials fica ligado e "*" não é aceitável — liste as origens reais.
    #
    # NoDecode desliga o parse JSON que o pydantic-settings aplica a campos de
    # tipo complexo lidos do ambiente. Sem ele, CORS_ORIGINS=a,b estoura na
    # leitura da variável, antes de qualquer validator rodar.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Obrigatório e sem padrão: um segredo de fallback em código é um segredo
    # público. O mínimo de 32 bytes é o que a RFC 7518 §3.2 exige para HS256 —
    # abaixo disso o PyJWT apenas emite um aviso, que ninguém lê em produção.
    # Gere com `openssl rand -base64 48`.
    jwt_secret: str = Field(min_length=32)
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    # Cookie do refresh: Secure exige HTTPS, então fica desligável para o acesso
    # em rede local sem TLS descrito no README.
    refresh_cookie_name: str = "taskflow_refresh"
    refresh_cookie_secure: bool = True
    refresh_cookie_samesite: str = "lax"

    login_max_attempts: int = 8
    login_window_seconds: int = 300

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Aceita "a,b" e também a lista JSON \'["a","b"]\'."""
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                return json.loads(text)
            return [item.strip() for item in text.split(",") if item.strip()]
        return value

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        return (
            f"postgresql+asyncpg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
