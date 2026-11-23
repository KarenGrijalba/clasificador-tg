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
from app.database.repositories.document_classification_repository import (
    obtener_prediccion_documento,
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
    PrediccionNoEncontradaError,
)
from app.services.representacion_service import actualizar_representacion


def _agregar_url_pdf(documento, rol="consultor"):
    categoria_real_id = documento["categoria_id"]
    categoria_real_nombre = documento["categoria_nombre"]
    categoria_predicha_id = documento["categoria_predicha_id"]
    categoria_predicha_nombre = documento["categoria_predicha_nombre"]
    resultado = {
        **documento,
        "categoria_es_predicha": (
            categoria_real_id is None and categoria_predicha_id is not None
        ),
        "pdf_url": (
            f"/documentos/{documento['codigo']}/pdf"
            if documento["activo"]
            else None
        ),
    }

    if rol == "administrador":
        resultado["sugerencia_revision"] = (
            None
            if (
                documento["confianza"] is None
                or documento["umbral_revision"] is None
            )
            else documento["confianza"] < documento["umbral_revision"]
        )
    else:
        resultado["categoria_id"] = (
            categoria_real_id
            if categoria_real_id is not None
            else categoria_predicha_id
        )
        resultado["categoria_nombre"] = (
            categoria_real_nombre
            if categoria_real_id is not None
            else categoria_predicha_nombre
        )
        resultado.pop("categoria_predicha_id", None)
        resultado.pop("categoria_predicha_nombre", None)
        resultado.pop("confianza", None)
        resultado.pop("umbral_revision", None)
        resultado.pop("sugerencia_revision", None)
    return resultado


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
    rol="consultor",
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
        "documentos": [
            _agregar_url_pdf(documento, rol) for documento in documentos
        ],
    }


def listar_documentos_admin_service(
    pagina,
    por_pagina,
    categoria_id=None,
    activo=None,
    ordenar_por_fecha=False,
):
    if categoria_id is not None:
        obtener_categoria_service(categoria_id)
    total, documentos = listar_documentos_admin(
        por_pagina,
        (pagina - 1) * por_pagina,
        categoria_id,
        activo,
        ordenar_por_fecha,
    )
    return {
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "documentos": [
            _agregar_url_pdf(documento, "administrador")
            for documento in documentos
        ],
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
        "documentos": [
            _agregar_url_pdf(documento, "administrador")
            for documento in documentos
        ],
    }


def obtener_documento_service(codigo, rol="consultor"):
    documento = obtener_documento_activo(codigo)
    if documento is None:
        raise DocumentoNoEncontradoError(codigo)
    return _agregar_url_pdf(documento, rol)


def obtener_prediccion_documento_service(codigo):
    documento_encontrado, prediccion = obtener_prediccion_documento(codigo)
    if not documento_encontrado:
        raise DocumentoNoEncontradoError(codigo)
    if prediccion is None:
        raise PrediccionNoEncontradaError(codigo)
    return {
        "codigo": codigo,
        **prediccion,
        "sugerencia_revision": (
            prediccion["confianza"] < prediccion["umbral_revision"]
        ),
    }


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
    return _agregar_url_pdf(documento, "administrador")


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
        cambios.get("resumen", documento["resumen"]),
        autores or [],
        cambios.get("anio_publicacion", documento["anio_publicacion"]),
        palabras_clave or [],
        datetime.now().isoformat(timespec="seconds"),
    )
    return obtener_documento_service(codigo, "administrador")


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
