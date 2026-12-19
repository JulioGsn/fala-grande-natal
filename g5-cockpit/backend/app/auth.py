"""Autenticação e autorização OIDC/JWT integrada ao Keycloak do G1."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from jwt.algorithms import RSAAlgorithm
from pydantic import BaseModel

from app.config import G5Settings, get_settings

logger = logging.getLogger("g5.auth")


class CurrentUser(BaseModel):
    username: str
    email: str | None = None
    roles: list[str] = []
    auth_mode: str = "keycloak"


class KeycloakVerifier:
    """Valida JWTs RS256 emitidos pelo Keycloak usando JWKS interno (com cache)."""

    def __init__(self, settings: G5Settings, cache_ttl_seconds: int = 300) -> None:
        self.settings = settings
        self.cache_ttl_seconds = cache_ttl_seconds
        self._jwks_cache: dict[str, Any] | None = None
        self._cache_loaded_at: float = 0.0

    async def _fetch_jwks(self, force_refresh: bool = False) -> dict[str, Any]:
        now = time.time()
        if (
            not force_refresh
            and self._jwks_cache is not None
            and (now - self._cache_loaded_at) < self.cache_ttl_seconds
        ):
            return self._jwks_cache

        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(self.settings.keycloak_jwks_url)
            resp.raise_for_status()
            jwks = resp.json()
            self._jwks_cache = jwks
            self._cache_loaded_at = now
            return jwks

    def _find_jwk(self, jwks: dict[str, Any], kid: str | None) -> dict[str, Any] | None:
        keys = jwks.get("keys") or []
        if not kid:
            return keys[0] if keys else None
        for key in keys:
            if key.get("kid") == kid:
                return key
        return None

    async def verify_token(self, token: str) -> CurrentUser:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token JWT inválido: {exc}",
            ) from exc

        kid = header.get("kid")
        try:
            jwks = await self._fetch_jwks(force_refresh=False)
            jwk = self._find_jwk(jwks, kid)
            if jwk is None:
                # Chave pode ter rotacionado no Keycloak; tenta atualizar cache uma vez.
                jwks = await self._fetch_jwks(force_refresh=True)
                jwk = self._find_jwk(jwks, kid)
        except httpx.HTTPError as exc:
            logger.error("Erro ao consultar JWKS do Keycloak (%s): %s", self.settings.keycloak_jwks_url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Serviço de autenticação Keycloak indisponível.",
            ) from exc

        if jwk is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Chave pública do token não encontrada no Keycloak.",
            )

        try:
            public_key = RSAAlgorithm.from_jwk(jwk)
            payload = jwt.decode(
                token,
                key=public_key,
                algorithms=["RS256"],
                options={"verify_aud": False, "verify_iss": False},
            )
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sessão expirada. Faça login novamente.",
            ) from exc
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Assinatura do token inválida: {exc}",
            ) from exc

        issuer = str(payload.get("iss", "")).rstrip("/")
        allowed_issuers = [i.rstrip("/") for i in self.settings.keycloak_issuers]
        if issuer not in allowed_issuers:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Emissor (iss) não autorizado: {issuer}",
            )

        realm_roles = (payload.get("realm_access") or {}).get("roles") or []
        resource_roles = (
            ((payload.get("resource_access") or {}).get(self.settings.keycloak_client_id) or {}).get("roles")
            or []
        )
        roles = sorted({str(r) for r in [*realm_roles, *resource_roles]})
        username = str(
            payload.get("preferred_username")
            or payload.get("email")
            or payload.get("sub")
            or "desconhecido"
        )

        return CurrentUser(
            username=username,
            email=payload.get("email"),
            roles=roles,
            auth_mode="keycloak",
        )

    async def check_health(self) -> dict[str, Any]:
        if not self.settings.auth_enabled:
            return {"ok": True, "enabled": False, "detail": "Autenticação desabilitada (modo demo)"}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(self.settings.keycloak_jwks_url)
                return {
                    "ok": resp.status_code == 200,
                    "enabled": True,
                    "status_code": resp.status_code,
                    "realm": self.settings.keycloak_realm,
                }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "enabled": True,
                "realm": self.settings.keycloak_realm,
                "error": str(exc),
            }


def _extract_bearer(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def get_verifier(request: Request) -> KeycloakVerifier:
    verifier = getattr(request.app.state, "keycloak_verifier", None)
    if verifier is None:
        settings: G5Settings = getattr(request.app.state, "settings", None) or get_settings()
        verifier = KeycloakVerifier(settings)
        request.app.state.keycloak_verifier = verifier
    return verifier


def _app_settings(request: Request) -> G5Settings:
    return getattr(request.app.state, "settings", None) or get_settings()


async def get_optional_user(
    request: Request,
    settings: G5Settings = Depends(_app_settings),
) -> CurrentUser | None:
    if not settings.auth_enabled:
        return CurrentUser(username="demo", email="demo@fala-grande-natal.local", roles=["user", "gestor"], auth_mode="disabled")

    token = _extract_bearer(request)
    if not token:
        return None

    verifier = get_verifier(request)
    return await verifier.verify_token(token)


async def require_manager(
    request: Request,
    settings: G5Settings = Depends(_app_settings),
) -> CurrentUser:
    if not settings.auth_enabled:
        return CurrentUser(username="demo", email="demo@fala-grande-natal.local", roles=["user", "gestor"], auth_mode="disabled")

    token = _extract_bearer(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária. Faça login no Keycloak para aprovar ou rejeitar recomendações.",
        )

    verifier = get_verifier(request)
    user = await verifier.verify_token(token)
    required_role = settings.keycloak_required_role
    if required_role and required_role not in user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Usuário '{user.username}' não possui o papel exigido ('{required_role}').",
        )
    return user
