"""Contratos de la API relacionados con documentos."""

from typing import Any

from pydantic import BaseModel


class InicioResponse(BaseModel):
    mensaje: str


class DocumentoCargaResultado(BaseModel):
    archivo: str
    exito: bool
    id_documento: str | None = None
    palabras_clave: list[str] | None = None
    error: str | None = None
    etapa_fallida: str | None = None
    datos_parciales_guardados: bool | None = None


class CargaDocumentosResponse(BaseModel):
    mensaje: str
    total: int
    exitosos: int
    fallidos: int
    representacion: dict[str, Any] | None
    resultados: list[DocumentoCargaResultado]


class ReprocesamientoResponse(BaseModel):
    mensaje: str
    id_documento: str
    archivo: str
    exito: bool
    palabras_clave: list[str] | None = None
    representacion: dict[str, Any] | None = None
    etapa_fallida: str | None = None
    datos_parciales_guardados: bool | None = None
    error: str | None = None
