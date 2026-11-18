"""Utilidades criptográficas para contraseñas y tokens de acceso."""

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import jwt

from app.core.config import cargar_variables_entorno


JWT_ALGORITHM = "HS256"
JWT_ACCESS_TOKEN_MINUTES = 30
_PBKDF2_ITERATIONS = 600_000
_JWT_MINIMUM_SECRET_BYTES = 32


class AccessTokenClaims(NamedTuple):
    user_id: int
    token_id: str
    expires_at: datetime


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    salt_encoded = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_encoded = base64.urlsafe_b64encode(password_hash).decode("ascii")
    return (
        f"pbkdf2_sha256${_PBKDF2_ITERATIONS}"
        f"${salt_encoded}${hash_encoded}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, expected_hash = stored_hash.split("$")
        iterations = int(iterations_text)
        if algorithm != "pbkdf2_sha256" or not 1 <= iterations <= _PBKDF2_ITERATIONS:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations,
        )
        actual_encoded = base64.urlsafe_b64encode(actual_hash).decode("ascii")
        return hmac.compare_digest(actual_encoded, expected_hash)
    except (AttributeError, ValueError, TypeError):
        return False


def _jwt_secret() -> str:
    cargar_variables_entorno()
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret or len(secret.encode("utf-8")) < _JWT_MINIMUM_SECRET_BYTES:
        raise RuntimeError(
            "JWT_SECRET_KEY debe configurarse con al menos 32 bytes aleatorios."
        )
    return secret


def create_access_token(user_id: int) -> str:
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=JWT_ACCESS_TOKEN_MINUTES)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": issued_at,
            "exp": expires_at,
            "jti": secrets.token_urlsafe(32),
        },
        _jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )


def read_access_token(token: str) -> int | None:
    claims = read_access_token_claims(token)
    return claims.user_id if claims is not None else None


def read_access_token_claims(token: str) -> AccessTokenClaims | None:
    try:
        payload = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub", "jti"]},
        )
        token_id = payload["jti"]
        if not isinstance(token_id, str) or not token_id:
            return None
        return AccessTokenClaims(
            user_id=int(payload["sub"]),
            token_id=token_id,
            expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc),
        )
    except (
        jwt.InvalidTokenError,
        KeyError,
        OverflowError,
        TypeError,
        ValueError,
    ):
        return None
