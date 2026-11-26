# Servicio para guardar documentos y actualizar sus metadatos en PostgreSQL.

import hashlib
import fitz
import psycopg

from datetime import datetime, timezone
from app.database.repositories.documento_repository import (
    actualizar_estado_documento_db,
    actualizar_metadatos_documento,
    documento_existe_por_hash,
    guardar_documento,
)
from app.services.errores_documento import DocumentoDuplicadoError


def guardar_pdf(doc_id, nombre_original, contenido):
    """
    Guarda el PDF y su metadata directamente en PostgreSQL.
    """
    hash_archivo = calcular_hash_bytes(contenido)
    duplicado = buscar_documento_por_hash(hash_archivo)
    if duplicado:
        raise DocumentoDuplicadoError(
            duplicado["id_documento"],
            duplicado["activo"],
        )

    paginas = obtener_paginas(contenido)
    fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
    documento = {
        "id_documento": doc_id,
        "nombre_original": nombre_original,
        "hash": hash_archivo,
        "paginas": paginas,
        "fecha_carga": fecha,
        "fecha_actualizacion": fecha,
    }
    try:
        guardar_documento(documento, contenido)
    except psycopg.errors.UniqueViolation:
        duplicado = buscar_documento_por_hash(hash_archivo)
        if duplicado:
            raise DocumentoDuplicadoError(
                duplicado["id_documento"],
                duplicado["activo"],
            ) from None
        raise
    return doc_id


def calcular_hash_bytes(contenido: bytes):
    return hashlib.sha256(contenido).hexdigest()


def buscar_documento_por_hash(hash_archivo):
    documento_db = documento_existe_por_hash(hash_archivo)
    if documento_db:
        return {
            "id_documento": documento_db[0],
            "activo": documento_db[1],
        }
    return None


def obtener_paginas(contenido):
    documento = fitz.open(stream=contenido, filetype="pdf")
    paginas = len(documento)
    documento.close()
    return paginas

def actualizar_metadata_documento(
    id_documento,
    titulo_tg,
    autores,
    anio,
    palabras_clave=None,
    resumen=None,
):
    fecha_actualizacion = datetime.now(timezone.utc).isoformat(timespec="seconds")
    actualizar_metadatos_documento(
        code=id_documento,
        title=titulo_tg,
        summary=resumen,
        authors=autores,
        year=anio,
        keywords=palabras_clave or [],
        updated_at=fecha_actualizacion,
        preservar_resumen=True,
    )


def actualizar_estado_documento(id_documento, estado, etapa=None, error=None):
    """Actualiza el estado del procesamiento en PostgreSQL."""
    fecha_actualizacion = datetime.now(timezone.utc).isoformat(timespec="seconds")
    actualizar_estado_documento_db(
        id_documento,
        estado,
        etapa,
        error,
        fecha_actualizacion
    )
