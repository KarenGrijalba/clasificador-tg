"""Endpoints HTTP para carga y reprocesamiento de documentos."""

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.documento import (
    CargaDocumentosResponse,
    InicioResponse,
    ReprocesamientoResponse,
)
from app.services.document_processing_service import (
    DocumentoNoEncontradoError,
    procesar_lote_documentos,
    reprocesar_documento_service,
)

router = APIRouter()


@router.get("/", response_model=InicioResponse)
def inicio():
    return {
        "mensaje": "Sistema de clasificación de trabajos de grado"
    }


@router.post(
    "/documentos",
    response_model=CargaDocumentosResponse,
    response_model_exclude_unset=True,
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
    "/documentos/{codigo}/reprocesar",
    response_model=ReprocesamientoResponse,
    response_model_exclude_unset=True,
)
def reprocesar_documento(codigo: str):
    try:
        return reprocesar_documento_service(codigo)
    except DocumentoNoEncontradoError as error:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el documento {codigo}"
        ) from error


