"""Reglas de negocio para autenticación de usuarios."""

from app.core.security import (
    JWT_ACCESS_TOKEN_MINUTES,
    create_access_token,
    read_access_token_claims,
)
from app.database.repositories.access_token_repository import (
    access_token_revocado,
    revocar_access_token,
)
from app.services.errores_usuario import (
    CredencialesInvalidasError,
    TokenAccesoInvalidoError,
)
from app.services.usuarios_service import autenticar_usuario_service


def iniciar_sesion_service(correo, contrasena):
    usuario = autenticar_usuario_service(correo, contrasena)
    if usuario is None:
        raise CredencialesInvalidasError
    return {
        "access_token": create_access_token(usuario["id"]),
        "token_type": "bearer",
        "expires_in": JWT_ACCESS_TOKEN_MINUTES * 60,
    }


def obtener_id_desde_token(token):
    claims = read_access_token_claims(token)
    if claims is None or access_token_revocado(claims.token_id):
        return None
    return claims.user_id


def cerrar_sesion_service(token):
    claims = read_access_token_claims(token)
    if claims is None:
        raise TokenAccesoInvalidoError
    revocar_access_token(claims.token_id, claims.expires_at)
    return {"mensaje": "Sesión cerrada correctamente."}
