"""Endpoints HTTP para carga y reprocesamiento de documentos."""

from urllib.parse import quote
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi import Query, Response

from app.api.deps import (
    administrador_requerido,
    borrado_permanente_requerido,
    usuario_actual,
)
from app.models.documento import (
    AsignarCategoriaDocumentoRequest,
    ActualizarDocumentoRequest,
    BuscarDocumentosResponse,
    CargaDocumentosResponse,
    CargaDocumentosInicioResponse,
    DocumentoEstadoResponse,
    DocumentoResponse,
    EstadoProcesamientoDocumentoResponse,
    EliminarDocumentoResponse,
    InicioResponse,
    PrediccionDocumentoResponse,
    ReprocesamientoResponse,
)
from app.services.document_processing_service import (
    procesar_documentos_registrados,
    procesar_lote_documentos,
    registrar_lote_documentos,
    reprocesar_documento_service,
)
from app.database.repositories.documento_repository import (
    obtener_estados_procesamiento_documentos,
)
from app.services.documentos_service import (
    asignar_categoria_documento_service,
    actualizar_documento_service,
    buscar_documentos_admin_service,
    buscar_documentos_service,
    eliminar_documento_service,
    inactivar_documento_service,
    obtener_documento_service,
    obtener_pdf_service,
    listar_documentos_admin_service,
    obtener_prediccion_documento_service,
    reactivar_documento_service,
)
from app.services.errores_documento import (
    DocumentoInactivoError,
    DocumentoNoEncontradoError,
    PrediccionNoEncontradaError,
)
from app.services.errores_categoria import (
    CategoriaInactivaError,
    CategoriaNoEncontradaError,
)

router = APIRouter(dependencies=[Depends(usuario_actual)])


@router.get("/", response_model=InicioResponse)
def inicio():
    return {
        "mensaje": "Sistema de clasificación de trabajos de grado"
    }


@router.post(
    "/documentos",
    response_model=CargaDocumentosResponse,
    response_model_exclude_unset=True,
    dependencies=[Depends(administrador_requerido)],
)
async def cargar_documento(
    documentos: list[UploadFile] = File(..., alias="archivo")
):
    if not documentos:
        raise HTTPException(
            status_code=400,
            detail="Debes enviar al menos un archivo PDF"
        )

    async def leer_archivos():
        for documento in documentos:
            yield documento.filename or "", await documento.read()

    return await procesar_lote_documentos(leer_archivos())


@router.post(
    "/documentos/cargas",
    response_model=CargaDocumentosInicioResponse,
    dependencies=[Depends(administrador_requerido)],
)
async def iniciar_carga_documentos(
    background_tasks: BackgroundTasks,
    documentos: list[UploadFile] = File(..., alias="archivo"),
):
    if not documentos:
        raise HTTPException(
            status_code=400,
            detail="Debes enviar al menos un archivo PDF",
        )

    archivos = [
        (documento.filename or "", await documento.read())
        for documento in documentos
    ]
    resultados, documentos_registrados = registrar_lote_documentos(archivos)
    if documentos_registrados:
        background_tasks.add_task(
            procesar_documentos_registrados,
            [codigo for codigo, _, _ in documentos_registrados],
        )

    return {
        "mensaje": "Carga recibida; procesamiento iniciado.",
        "total": len(resultados),
        "aceptados": len(documentos_registrados),
        "fallidos": len(resultados) - len(documentos_registrados),
        "resultados": resultados,
    }


@router.get(
    "/admin/documentos/estado-procesamiento",
    response_model=list[EstadoProcesamientoDocumentoResponse],
    dependencies=[Depends(administrador_requerido)],
)
def consultar_estados_procesamiento(
    codigos: list[str] = Query(min_length=1, max_length=100),
):
    return obtener_estados_procesamiento_documentos(codigos)


@router.get(
    "/documentos",
    response_model=BuscarDocumentosResponse,
    response_model_exclude_unset=True,
)
def consultar_documentos(
    q: str | None = Query(default=None),
    categoria_id: int | None = Query(default=None, ge=1),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
    usuario: dict = Depends(usuario_actual),
):
    try:
        if usuario["rol"] == "administrador":
            return buscar_documentos_service(
                q,
                pagina,
                por_pagina,
                categoria_id,
                "administrador",
            )
        return buscar_documentos_service(
            q,
            pagina,
            por_pagina,
            categoria_id,
        )
    except (CategoriaNoEncontradaError, CategoriaInactivaError) as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría activa con id {categoria_id}.",
        ) from error


@router.get(
    "/admin/documentos",
    response_model=BuscarDocumentosResponse,
    dependencies=[Depends(administrador_requerido)],
)
def consultar_todos_los_documentos_admin(
    categoria_id: int | None = Query(default=None, ge=1),
    activo: bool | None = Query(default=None),
    orden: Literal["codigo", "fecha_carga"] = Query(default="codigo"),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
):
    try:
        return listar_documentos_admin_service(
            pagina,
            por_pagina,
            categoria_id,
            activo,
            orden == "fecha_carga",
        )
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error


@router.get(
    "/admin/documentos/buscar",
    response_model=BuscarDocumentosResponse,
    dependencies=[Depends(administrador_requerido)],
)
def buscar_documentos_admin_endpoint(
    q: str = Query(min_length=1),
    categoria_id: int | None = Query(default=None, ge=1),
    activo: bool | None = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
):
    try:
        return buscar_documentos_admin_service(
            q,
            pagina,
            por_pagina,
            categoria_id,
            activo,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {categoria_id}.",
        ) from error


@router.get(
    "/documentos/{codigo}",
    response_model=DocumentoResponse,
    response_model_exclude_unset=True,
)
def consultar_documento(
    codigo: str,
    usuario: dict = Depends(usuario_actual),
):
    try:
        return obtener_documento_service(codigo, usuario["rol"])
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe un documento activo con código {codigo}",
        ) from error


@router.get(
    "/admin/documentos/{codigo}/prediccion",
    response_model=PrediccionDocumentoResponse,
    dependencies=[Depends(administrador_requerido)],
)
def consultar_prediccion_documento(codigo: str):
    try:
        return obtener_prediccion_documento_service(codigo)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe un documento con código {codigo}.",
        ) from error
    except PrediccionNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"El documento {codigo} aún no tiene una predicción.",
        ) from error


@router.get("/documentos/{codigo}/pdf")
def visualizar_pdf_documento(codigo: str):
    try:
        nombre_original, contenido_pdf = obtener_pdf_service(codigo)
    except (DocumentoNoEncontradoError, DocumentoInactivoError) as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe un documento activo con código {codigo}",
        ) from error

    return Response(
        content=contenido_pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                "inline; filename*=UTF-8''"
                + quote(nombre_original, safe="")
            )
        },
    )


@router.patch(
    "/documentos/{codigo}/categoria",
    response_model=DocumentoResponse,
    dependencies=[Depends(administrador_requerido)],
)
def asignar_categoria_documento(
    codigo: str,
    request: AsignarCategoriaDocumentoRequest,
):
    try:
        return asignar_categoria_documento_service(
            codigo,
            request.categoria_id,
        )
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe un documento activo con código {codigo}.",
        ) from error
    except DocumentoInactivoError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except CategoriaNoEncontradaError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe una categoría con id {request.categoria_id}.",
        ) from error
    except CategoriaInactivaError as error:
        raise HTTPException(
            status_code=409,
            detail=f"La categoría {request.categoria_id} está inactiva.",
        ) from error


@router.patch(
    "/documentos/{codigo}",
    response_model=DocumentoResponse,
    dependencies=[Depends(administrador_requerido)],
)
def actualizar_documento(
    codigo: str,
    request: ActualizarDocumentoRequest,
):
    cambios = request.model_dump(exclude_unset=True)
    if not cambios:
        raise HTTPException(
            status_code=422,
            detail="Debes enviar al menos un campo para actualizar",
        )
    try:
        return actualizar_documento_service(codigo, cambios)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe un documento activo con código {codigo}",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.delete(
    "/documentos/{codigo}",
    response_model=EliminarDocumentoResponse,
    dependencies=[Depends(borrado_permanente_requerido)],
)
def eliminar_documento_definitivamente(codigo: str):
    try:
        resultado = eliminar_documento_service(codigo)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el documento {codigo}",
        ) from error
    return {
        **resultado,
        "mensaje": f"Documento {codigo} y sus datos relacionados fueron eliminados.",
    }


@router.delete(
    "/documentos/{codigo}/inactivar",
    response_model=DocumentoEstadoResponse,
    response_model_exclude_unset=True,
    dependencies=[Depends(administrador_requerido)],
)
def inactivar_documento(codigo: str):
    try:
        resultado = inactivar_documento_service(codigo)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el documento {codigo}",
        ) from error
    return {
        **resultado,
        "mensaje": f"Documento {codigo} inactivado.",
    }


@router.post(
    "/documentos/{codigo}/reactivar",
    response_model=DocumentoEstadoResponse,
    response_model_exclude_unset=True,
    dependencies=[Depends(administrador_requerido)],
)
def reactivar_documento(
    codigo: str,
    reprocesar: bool = Query(default=False),
):
    try:
        resultado = reactivar_documento_service(codigo, reprocesar)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el documento {codigo}",
        ) from error
    except DocumentoInactivoError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {
        **resultado,
        "mensaje": (
            f"Documento {codigo} reactivado y reprocesado."
            if reprocesar
            else f"Documento {codigo} reactivado."
        ),
    }


@router.post(
    "/documentos/{codigo}/reprocesar",
    response_model=ReprocesamientoResponse,
    response_model_exclude_unset=True,
    dependencies=[Depends(administrador_requerido)],
)
def reprocesar_documento(codigo: str):
    try:
        return reprocesar_documento_service(codigo)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el documento {codigo}"
        ) from error
    except DocumentoInactivoError as error:
        raise HTTPException(
            status_code=409,
            detail=f"El documento {codigo} está inactivo; reactívalo antes de reprocesarlo.",
        ) from error


