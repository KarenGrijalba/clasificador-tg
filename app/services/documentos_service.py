"""Operaciones de negocio para consultar y administrar documentos."""

from datetime import datetime

from app.database.repositories.documento_repository import (
    asignar_categoria_documento,
    actualizar_metadatos_documento,
    buscar_documentos_activos,
    buscar_documentos_admin,
    cambiar_estado_activo,
    eliminar_documento,
    listar_documentos_admin,
    obtener_documento_activo,
    obtener_pdf_documento,
)
from app.services.categorias_service import (
    obtener_categoria_activa_service,
    obtener_categoria_service,
)
from app.services.document_processing_service import reprocesar_documento_service
from app.services.errores_categoria import (
    CategoriaInactivaError,
    CategoriaNoEncontradaError,
)
from app.services.errores_documento import (
    DocumentoInactivoError,
    DocumentoNoEncontradoError,
)
from app.services.representacion_service import actualizar_representacion


def _agregar_url_pdf(documento):
    return {
        **documento,
        "pdf_url": (
            f"/documentos/{documento['codigo']}/pdf"
            if documento["activo"]
            else None
        ),
    }


def _actualizar_representacion_activa():
    try:
        resultado = actualizar_representacion()
    except Exception as error:
        return {
            "representacion_actualizada": False,
            "advertencia": str(error),
        }

    if resultado.get("exito"):
        if not resultado.get("representacion_activa", True):
            return {
                "representacion_actualizada": False,
                "advertencia": resultado.get(
                    "mensaje",
                    "No hay una representación activa para el corpus.",
                ),
            }
        return {
            "representacion_actualizada": True,
            "advertencia": None,
        }
    return {
        "representacion_actualizada": False,
        "advertencia": resultado.get(
            "mensaje",
            "No se pudo actualizar la representación del corpus.",
        ),
    }


def buscar_documentos_service(
    query,
    pagina,
    por_pagina,
    categoria_id=None,
):
    if categoria_id is not None:
        obtener_categoria_activa_service(categoria_id)
    total, documentos = buscar_documentos_activos(
        query,
        por_pagina,
        (pagina - 1) * por_pagina,
        categoria_id,
    )
    return {
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "documentos": [_agregar_url_pdf(documento) for documento in documentos],
    }


def listar_documentos_admin_service(pagina, por_pagina, categoria_id=None):
    if categoria_id is not None:
        obtener_categoria_service(categoria_id)
    total, documentos = listar_documentos_admin(
        por_pagina,
        (pagina - 1) * por_pagina,
        categoria_id,
    )
    return {
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "documentos": [_agregar_url_pdf(documento) for documento in documentos],
    }


def buscar_documentos_admin_service(
    query,
    pagina,
    por_pagina,
    categoria_id=None,
    activo=None,
):
    if not query or not query.strip():
        raise ValueError("La búsqueda administrativa necesita un término.")
    if categoria_id is not None:
        obtener_categoria_service(categoria_id)
    total, documentos = buscar_documentos_admin(
        query,
        por_pagina,
        (pagina - 1) * por_pagina,
        categoria_id,
        activo,
    )
    return {
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "documentos": [_agregar_url_pdf(documento) for documento in documentos],
    }


def obtener_documento_service(codigo):
    documento = obtener_documento_activo(codigo)
    if documento is None:
        raise DocumentoNoEncontradoError(codigo)
    return _agregar_url_pdf(documento)


def asignar_categoria_documento_service(codigo, categoria_id):
    estado, documento = asignar_categoria_documento(codigo, categoria_id)
    if estado == "documento_no_encontrado":
        raise DocumentoNoEncontradoError(codigo)
    if estado == "documento_inactivo":
        raise DocumentoInactivoError(codigo)
    if estado == "categoria_no_encontrada":
        raise CategoriaNoEncontradaError(categoria_id)
    if estado == "categoria_inactiva":
        raise CategoriaInactivaError(categoria_id)
    if estado != "ok":
        raise RuntimeError(f"Estado inesperado al asignar categoría: {estado}")
    return _agregar_url_pdf(documento)


def obtener_pdf_service(codigo):
    documento = obtener_pdf_documento(codigo)
    if documento is None:
        raise DocumentoNoEncontradoError(codigo)
    nombre_original, contenido_pdf, activo = documento
    if not activo:
        raise DocumentoInactivoError(codigo)
    return nombre_original, contenido_pdf


def actualizar_documento_service(codigo, cambios):
    documento = obtener_documento_activo(codigo)
    if documento is None:
        raise DocumentoNoEncontradoError(codigo)

    autores = cambios.get("autores", documento["autores"])
    palabras_clave = cambios.get(
        "palabras_clave",
        documento["palabras_clave"],
    )
    actualizar_metadatos_documento(
        codigo,
        cambios.get("titulo", documento["titulo"]),
        autores or [],
        cambios.get("anio_publicacion", documento["anio_publicacion"]),
        palabras_clave or [],
        datetime.now().isoformat(timespec="seconds"),
    )
    return obtener_documento_service(codigo)


def inactivar_documento_service(codigo):
    estado = cambiar_estado_activo(codigo, False)
    if estado is None:
        raise DocumentoNoEncontradoError(codigo)
    if estado["cambio"]:
        estado.update(_actualizar_representacion_activa())
    return estado


def reactivar_documento_service(codigo, reprocesar=False):
    estado = cambiar_estado_activo(codigo, True)
    if estado is None:
        raise DocumentoNoEncontradoError(codigo)

    if reprocesar:
        resultado = reprocesar_documento_service(codigo)
        return {
            **estado,
            "reprocesamiento": resultado,
        }
    if estado["cambio"]:
        estado.update(_actualizar_representacion_activa())
    return estado


def eliminar_documento_service(codigo):
    if not eliminar_documento(codigo):
        raise DocumentoNoEncontradoError(codigo)
    return {
        "codigo": codigo,
        **_actualizar_representacion_activa(),
    }
