"""Dependencias HTTP para autenticar y autorizar solicitudes."""

from typing import Annotated, Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import es_entorno_desarrollo
from app.services.autenticacion_service import obtener_id_desde_token
from app.services.errores_usuario import UsuarioNoEncontradoError
from app.services.usuarios_service import obtener_usuario_service


bearer_scheme = HTTPBearer(auto_error=False)


def usuario_actual(
    credenciales: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> dict[str, Any]:
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Debes iniciar sesión para acceder a este recurso.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = obtener_id_desde_token(credenciales.credentials)
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="El token de acceso no es válido o expiró.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return obtener_usuario_service(user_id, incluir_inactivo=False)
    except UsuarioNoEncontradoError as error:
        raise HTTPException(
            status_code=401,
            detail="La cuenta no existe o está inactiva.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


def administrador_requerido(
    usuario: Annotated[dict[str, Any], Depends(usuario_actual)],
) -> dict[str, Any]:
    if usuario["rol"] != "administrador":
        raise HTTPException(
            status_code=403,
            detail="Esta operación requiere el rol Administrador.",
        )
    return usuario


def borrado_permanente_requerido(
    usuario: Annotated[dict[str, Any], Depends(administrador_requerido)],
) -> dict[str, Any]:
    if not es_entorno_desarrollo():
        raise HTTPException(
            status_code=403,
            detail="El borrado definitivo solo está disponible en desarrollo.",
        )
    return usuario
