"""Sondas de saúde.

- /healthz  — liveness: o processo está de pé. Não toca no banco.
- /readyz   — readiness: o banco responde. É esta que o proxy deve consultar
              antes de mandar tráfego para a instância.
"""

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

# Uma sonda que pendura é tão ruim quanto uma que mente: sem teto, um banco que
# aceita a conexão mas não responde deixaria o healthcheck do container travado.
PROBE_TIMEOUT_SECONDS = 5.0


@router.get("/healthz", summary="Liveness probe")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe")
async def readyz(db: DbSession) -> JSONResponse:
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=PROBE_TIMEOUT_SECONDS)
    except Exception:
        # Captura ampla de propósito. Falha de conexão não vem como
        # SQLAlchemyError: o asyncpg levanta ConnectionRefusedError (OSError)
        # cru na abertura do socket, e o SQLAlchemy não a embrulha. Para uma
        # sonda, qualquer falha significa "não pronto" — devolver 500 faria o
        # orquestrador tratar indisponibilidade do banco como bug da aplicação.
        logger.warning("readiness: banco inacessível", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "down"},
        )
    return JSONResponse(status_code=200, content={"status": "ready", "database": "up"})
