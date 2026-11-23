"""Contratos de la API relacionados con documentos."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class InicioResponse(BaseModel):
    mensaje: str


class DocumentoCargaResultado(BaseModel):
    archivo: str
    exito: bool
    id_documento: str | None = None
    palabras_clave: list[str] | None = None
    clasificacion: dict[str, Any] | None = None
    error: str | None = None
    etapa_fallida: str | None = None
    datos_parciales_guardados: bool | None = None
    id_documento_existente: str | None = None
    documento_inactivo: bool | None = None
    acciones_disponibles: list[str] | None = None


class CargaDocumentosResponse(BaseModel):
    mensaje: str
    total: int
    exitosos: int
    fallidos: int
    representacion: dict[str, Any] | None
    resultados: list[DocumentoCargaResultado]


class DocumentoCargaInicioResultado(BaseModel):
    archivo: str
    aceptado: bool
    id_documento: str | None = None
    error: str | None = None
    etapa_fallida: str | None = None
    id_documento_existente: str | None = None


class CargaDocumentosInicioResponse(BaseModel):
    mensaje: str
    total: int
    aceptados: int
    fallidos: int
    resultados: list[DocumentoCargaInicioResultado]


class EstadoProcesamientoDocumentoResponse(BaseModel):
    codigo: str
    estado: str
    etapa_procesamiento: str | None
    error_procesamiento: str | None


class ReprocesamientoResponse(BaseModel):
    mensaje: str
    id_documento: str
    archivo: str
    exito: bool
    palabras_clave: list[str] | None = None
    clasificacion: dict[str, Any] | None = None
    representacion: dict[str, Any] | None = None
    etapa_fallida: str | None = None
    datos_parciales_guardados: bool | None = None
    error: str | None = None


class PrediccionDocumentoResponse(BaseModel):
    codigo: str
    categoria_predicha_id: int
    categoria_predicha_nombre: str
    modelo: str
    parametros_modelo: dict[str, Any]
    probabilidades: dict[str, float]
    confianza: float
    umbral_revision: float
    sugerencia_revision: bool
    hash_artefacto: str | None
    fecha_clasificacion: datetime


class DocumentoResponse(BaseModel):
    codigo: str
    nombre_original: str
    titulo: str | None
    resumen: str | None = None
    autores: list[str]
    anio_publicacion: int | None
    palabras_clave: list[str]
    cantidad_paginas: int | None
    estado: str
    etapa_procesamiento: str | None
    error_procesamiento: str | None
    fecha_carga: datetime
    fecha_actualizacion: datetime
    activo: bool
    pdf_url: str | None
    categoria_id: int | None = None
    categoria_nombre: str | None = None
    categoria_es_predicha: bool = False
    categoria_predicha_id: int | None = None
    categoria_predicha_nombre: str | None = None
    confianza: float | None = None
    umbral_revision: float | None = None
    sugerencia_revision: bool | None = None


class AsignarCategoriaDocumentoRequest(BaseModel):
    categoria_id: int | None = Field(default=None, ge=1)


class BuscarDocumentosResponse(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    documentos: list[DocumentoResponse]


class ActualizarDocumentoRequest(BaseModel):
    titulo: str | None = None
    resumen: str | None = None
    autores: list[str] | None = None
    anio_publicacion: int | None = Field(default=None, ge=0, le=32767)
    palabras_clave: list[str] | None = None


class DocumentoEstadoResponse(BaseModel):
    codigo: str
    activo: bool
    cambio: bool
    mensaje: str
    representacion_actualizada: bool | None = None
    advertencia: str | None = None
    reprocesamiento: dict[str, Any] | None = None


class EliminarDocumentoResponse(BaseModel):
    codigo: str
    mensaje: str
    representacion_actualizada: bool
    advertencia: str | None = None
