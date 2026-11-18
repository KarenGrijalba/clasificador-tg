"""Endpoints de registro e inicio de sesión."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials

from app.api.deps import bearer_scheme, usuario_actual
from app.models.usuario import (
    ActualizarUsuarioPropioRequest,
    CierreSesionResponse,
    LoginUsuarioRequest,
    RegistroUsuarioRequest,
    TokenResponse,
    UsuarioResponse,
)
from app.services.autenticacion_service import (
    cerrar_sesion_service,
    iniciar_sesion_service,
)
from app.services.errores_usuario import (
    CorreoUsuarioDuplicadoError,
    CredencialesInvalidasError,
    TokenAccesoInvalidoError,
    UsuarioNoEncontradoError,
)
from app.services.usuarios_service import (
    actualizar_usuario_service,
    registrar_usuario_service,
)


router = APIRouter(tags=["autenticación"])


@router.post(
    "/usuarios/registro",
    response_model=UsuarioResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_usuario(request: RegistroUsuarioRequest):
    try:
        return registrar_usuario_service(
            request.nombre,
            str(request.correo),
            request.contrasena,
        )
    except CorreoUsuarioDuplicadoError as error:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una cuenta con ese correo institucional.",
        ) from error


@router.post("/auth/login", response_model=TokenResponse)
def iniciar_sesion(request: LoginUsuarioRequest):
    try:
        return iniciar_sesion_service(
            str(request.correo),
            request.contrasena,
        )
    except CredencialesInvalidasError as error:
        raise HTTPException(
            status_code=401,
            detail="Correo o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


@router.get("/auth/me", response_model=UsuarioResponse)
def consultar_usuario_actual(
    usuario: Annotated[dict[str, Any], Depends(usuario_actual)],
):
    return usuario


@router.patch("/auth/me", response_model=UsuarioResponse)
def actualizar_usuario_actual(
    request: ActualizarUsuarioPropioRequest,
    usuario: Annotated[dict[str, Any], Depends(usuario_actual)],
):
    cambios = request.model_dump(exclude_unset=True, exclude_none=True)
    if not cambios:
        raise HTTPException(
            status_code=422,
            detail="Debes enviar al menos un campo para actualizar.",
        )
    try:
        return actualizar_usuario_service(usuario["id"], cambios)
    except CorreoUsuarioDuplicadoError as error:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una cuenta con ese correo institucional.",
        ) from error
    except UsuarioNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail="No existe un usuario activo con ese identificador.",
        ) from error


@router.post(
    "/auth/logout",
    response_model=CierreSesionResponse,
    dependencies=[Depends(usuario_actual)],
)
def cerrar_sesion(
    credenciales: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
):
    if credenciales is None:
        raise HTTPException(
            status_code=401,
            detail="Debes iniciar sesión para cerrar la sesión.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return cerrar_sesion_service(credenciales.credentials)
    except TokenAccesoInvalidoError as error:
        raise HTTPException(
            status_code=401,
            detail="El token de acceso no es válido o expiró.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
