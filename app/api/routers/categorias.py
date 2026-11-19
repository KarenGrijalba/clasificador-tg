"""Endpoints para consultar y administrar el catálogo de categorías."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.deps import (
    administrador_requerido,
    borrado_permanente_requerido,
    usuario_actual,
)
from app.models.categoria import (
    ActualizarCategoriaRequest,
    CategoriaClasificacionResponse,
    CategoriaEstadoResponse,
    CategoriaResponse,
    CategoriasResponse,
    DatosCategoriaRequest,
    EliminarCategoriaResponse,
)
from app.services.categorias_service import (
    actualizar_categoria_service,
    crear_categoria_service,
    eliminar_categoria_service,
    inactivar_categoria_service,
    listar_categorias_activas_service,
    listar_categorias_service,
    obtener_categoria_service,
    reactivar_categoria_service,
)
from app.services.errores_categoria import (
    CategoriaAsignadaError,
    CategoriaDuplicadaError,
    CategoriaNoEncontradaError,
)


categorias_router = APIRouter(
    tags=["categorías"],
    dependencies=[Depends(usuario_actual)],
)


@categorias_router.get(
    "/categorias/activas",
    response_model=list[CategoriaClasificacionResponse],
)
def consultar_categorias_activas():
    return listar_categorias_activas_service()


admin_categorias_router = APIRouter(
    prefix="/categorias",
    tags=["categorías"],
    dependencies=[Depends(administrador_requerido)],
)


@admin_categorias_router.get("", response_model=CategoriasResponse)
def consultar_categorias(
    q: str | None = Query(default=None),
    incluir_inactivas: bool = Query(default=True),
    activo: bool | None = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
):
    return listar_categorias_service(
        q,
        incluir_inactivas,
        pagina,
        por_pagina,
        activo,
    )


@admin_categorias_router.post(
    "",
    response_model=CategoriaResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_categoria(request: DatosCategoriaRequest):
    try:
        return crear_categoria_service(request.nombre, request.descripcion)
    except CategoriaDuplicadaError as error:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una categoría con ese nombre.",
        ) from error


@admin_categorias_router.get(
    "/{categoria_id}",
    response_model=CategoriaResponse,
)
def consultar_categoria(
    categoria_id: Annotated[int, Path(ge=1)],
):
    try:
        return obtener_categoria_service(categoria_id)
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error


@admin_categorias_router.patch(
    "/{categoria_id}",
    response_model=CategoriaResponse,
)
def actualizar_categoria(
    categoria_id: Annotated[int, Path(ge=1)],
    request: ActualizarCategoriaRequest,
):
    cambios = request.model_dump(exclude_unset=True, exclude_none=True)
    if not cambios:
        raise HTTPException(
            status_code=422,
            detail="Debes enviar al menos un campo para actualizar.",
        )
    try:
        return actualizar_categoria_service(categoria_id, cambios)
    except CategoriaDuplicadaError as error:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una categoría con ese nombre.",
        ) from error
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error


@admin_categorias_router.delete(
    "/{categoria_id}/inactivar",
    response_model=CategoriaEstadoResponse,
)
def inactivar_categoria(
    categoria_id: Annotated[int, Path(ge=1)],
):
    try:
        return inactivar_categoria_service(categoria_id)
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error
    except CategoriaAsignadaError as error:
        raise HTTPException(
            status_code=409,
            detail=(
                f"No se puede inactivar la categoría {categoria_id}: "
                f"tiene {error.cantidad_documentos} documentos asignados. "
                "Reasigna esos documentos o quítales la categoría primero."
            ),
        ) from error


@admin_categorias_router.post(
    "/{categoria_id}/reactivar",
    response_model=CategoriaEstadoResponse,
)
def reactivar_categoria(
    categoria_id: Annotated[int, Path(ge=1)],
):
    try:
        return reactivar_categoria_service(categoria_id)
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error


@admin_categorias_router.delete(
    "/{categoria_id}",
    response_model=EliminarCategoriaResponse,
    dependencies=[Depends(borrado_permanente_requerido)],
)
def eliminar_categoria(
    categoria_id: Annotated[int, Path(ge=1)],
):
    try:
        return eliminar_categoria_service(categoria_id)
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error
    except CategoriaAsignadaError as error:
        raise HTTPException(
            status_code=409,
            detail=(
                f"No se puede eliminar la categoría {categoria_id} porque "
                "tiene documentos asignados. Reasígnalos o inactiva la categoría."
            ),
        ) from error
