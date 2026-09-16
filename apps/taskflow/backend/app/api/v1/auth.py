"""Login, rotação de sessão e logout."""

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import create_access_token
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

_settings = get_settings()
_limiter = SlidingWindowLimiter(
    max_attempts=_settings.login_max_attempts,
    window_seconds=_settings.login_window_seconds,
)

_CREDENCIAIS_INVALIDAS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="E-mail ou senha incorretos",
)


def _chave_limite(request: Request, email: str) -> str:
    """Limita por IP + e-mail.

    Só por e-mail, qualquer um tranca a conta alheia; só por IP, uma equipe
    atrás de um NAT compartilha a cota. O par cobre os dois casos.
    """
    ip = request.client.host if request.client else "desconhecido"
    return f"{ip}:{email}"


def _definir_cookie_refresh(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        path="/api/v1/auth",
    )


@router.post("/login", response_model=TokenResponse, summary="Autenticar e abrir sessão")
async def login(dados: LoginRequest, request: Request, response: Response, db: DbSession):
    chave = _chave_limite(request, dados.email)
    if not _limiter.check(chave):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas de login. Tente novamente em instantes.",
            headers={"Retry-After": str(_limiter.retry_after(chave))},
        )

    try:
        user = await auth_service.autenticar(db, dados.email, dados.password)
    except auth_service.CredenciaisInvalidas:
        _limiter.record_failure(chave)
        raise _CREDENCIAIS_INVALIDAS from None

    _limiter.reset(chave)

    raw_refresh = await auth_service.emitir_refresh(db, user)
    _definir_cookie_refresh(response, raw_refresh)

    token, expira_em = create_access_token(user.id, user.role.value)
    return TokenResponse(access_token=token, expires_in=expira_em)


@router.post("/refresh", response_model=TokenResponse, summary="Renovar o access token")
async def refresh(request: Request, response: Response, db: DbSession):
    settings = get_settings()
    raw = request.cookies.get(settings.refresh_cookie_name)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão ausente ou expirada"
        )

    try:
        user, raw_novo = await auth_service.rotacionar(db, raw)
    except auth_service.RefreshInvalido:
        response.delete_cookie(settings.refresh_cookie_name, path="/api/v1/auth")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão ausente ou expirada"
        ) from None

    _definir_cookie_refresh(response, raw_novo)
    token, expira_em = create_access_token(user.id, user.role.value)
    return TokenResponse(access_token=token, expires_in=expira_em)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Encerrar a sessão")
async def logout(request: Request, response: Response, db: DbSession) -> None:
    settings = get_settings()
    raw = request.cookies.get(settings.refresh_cookie_name)
    if raw:
        await auth_service.revogar(db, raw)
    response.delete_cookie(settings.refresh_cookie_name, path="/api/v1/auth")


@router.get("/me", response_model=UserOut, summary="Usuário da sessão atual")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
