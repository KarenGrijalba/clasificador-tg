"""Endpoints administrativos para consultar y administrar usuarios."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.deps import administrador_requerido
from app.models.usuario import (
    ActualizarUsuarioRequest,
    CrearUsuarioAdminRequest,
    UsuarioEstadoResponse,
    UsuarioResponse,
    UsuariosResponse,
)
from app.services.errores_usuario import (
    CorreoUsuarioDuplicadoError,
    UsuarioNoEncontradoError,
)
from app.services.usuarios_service import (
    actualizar_usuario_service,
    crear_usuario_service,
    inactivar_usuario_service,
    listar_usuarios_service,
    obtener_usuario_service,
    reactivar_usuario_service,
)


router = APIRouter(
    prefix="/usuarios",
    tags=["usuarios"],
    dependencies=[Depends(administrador_requerido)],
)


@router.get("", response_model=UsuariosResponse)
def consultar_usuarios(
    q: str | None = Query(default=None),
    incluir_inactivos: bool = Query(default=True),
    activo: bool | None = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
):
    return listar_usuarios_service(
        q,
        incluir_inactivos,
        pagina,
        por_pagina,
        activo,
    )


@router.post(
    "",
    response_model=UsuarioResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_usuario_administrativo(request: CrearUsuarioAdminRequest):
    try:
        return crear_usuario_service(
            request.nombre,
            str(request.correo),
            request.contrasena,
            request.rol,
        )
    except CorreoUsuarioDuplicadoError as error:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una cuenta con ese correo institucional.",
        ) from error


@router.get("/{usuario_id}", response_model=UsuarioResponse)
def consultar_usuario(
    usuario_id: Annotated[int, Path(ge=1)],
):
    try:
        return obtener_usuario_service(usuario_id)
    except UsuarioNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail="No existe un usuario con ese identificador.",
        ) from error


@router.patch("/{usuario_id}", response_model=UsuarioResponse)
def actualizar_usuario(
    usuario_id: Annotated[int, Path(ge=1)],
    request: ActualizarUsuarioRequest,
    administrador: Annotated[dict, Depends(administrador_requerido)],
):
    cambios = request.model_dump(exclude_unset=True, exclude_none=True)
    if not cambios:
        raise HTTPException(
            status_code=422,
            detail="Debes enviar al menos un campo para actualizar.",
        )
    if usuario_id == administrador["id"] and cambios.get("rol") not in (
        None,
        "administrador",
    ):
        raise HTTPException(
            status_code=409,
            detail="No puedes quitarte el rol de Administrador.",
        )
    try:
        return actualizar_usuario_service(usuario_id, cambios)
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


@router.delete(
    "/{usuario_id}",
    response_model=UsuarioEstadoResponse,
)
def inactivar_usuario(
    usuario_id: Annotated[int, Path(ge=1)],
    administrador: Annotated[dict, Depends(administrador_requerido)],
):
    if usuario_id == administrador["id"]:
        raise HTTPException(
            status_code=409,
            detail="No puedes inactivar tu propia cuenta.",
        )
    try:
        return inactivar_usuario_service(usuario_id)
    except UsuarioNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail="No existe un usuario con ese identificador.",
        ) from error


@router.post(
    "/{usuario_id}/reactivar",
    response_model=UsuarioEstadoResponse,
)
def reactivar_usuario(
    usuario_id: Annotated[int, Path(ge=1)],
):
    try:
        return reactivar_usuario_service(usuario_id)
    except UsuarioNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail="No existe un usuario con ese identificador.",
        ) from error
