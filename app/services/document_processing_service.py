"""Flujos de negocio para el procesamiento de documentos."""

from collections.abc import AsyncIterable

from app.database.repositories.documento_repository import (
    generar_nuevo_codigo,
    obtener_pdf_documento,
)
from app.services.carga_service import (
    actualizar_estado_documento,
    guardar_pdf,
)
from app.services.errores_documento import (
    DocumentoDuplicadoError,
    DocumentoInactivoError,
    DocumentoNoEncontradoError,
)
from app.services.extraccion_service import extraer_texto_pdf
from app.services.clasificacion_service import clasificar_y_guardar_documento
from app.services.preprocesamiento_service import procesar_texto, guardar_pln
from app.services.representacion_service import actualizar_representacion
from app.services.texto_service import guardar_resultado_extraccion
from app.services.validacion_service import validar_integridad_pdf


def procesar_etapas_documento(id_documento, contenido_pdf):
    etapa = "extraccion"
    actualizar_estado_documento(
        id_documento,
        estado="procesando",
        etapa=etapa
    )

    try:
        resultado_extraccion = extraer_texto_pdf(contenido_pdf)
        if not resultado_extraccion.get("exito"):
            error = resultado_extraccion.get(
                "error",
                "No se pudo extraer texto del documento."
            )
            actualizar_estado_documento(
                id_documento,
                estado="error",
                etapa=etapa,
                error=error
            )
            return {"exito": False, "error": error, "etapa_fallida": etapa}

        guardar_resultado_extraccion(id_documento, resultado_extraccion)

        etapa = "clasificacion"
        actualizar_estado_documento(
            id_documento,
            estado="procesando",
            etapa=etapa,
        )
        resultado_clasificacion = clasificar_y_guardar_documento(
            id_documento,
            resultado_extraccion["texto_limpio"],
        )

        etapa = "preprocesamiento"
        resultado_pln = procesar_texto(
            id_documento,
            resultado_extraccion["texto_limpio"]
        )
        guardar_pln(resultado_pln)
        actualizar_estado_documento(
            id_documento,
            estado="preprocesado",
            etapa="representacion"
        )

        return {
            "exito": True,
            "palabras_clave": resultado_extraccion.get("palabras_clave", []),
            "clasificacion": resultado_clasificacion,
        }
    except Exception as error:
        actualizar_estado_documento(
            id_documento,
            estado="error",
            etapa=etapa,
            error=str(error)
        )
        return {
            "exito": False,
            "error": str(error),
            "etapa_fallida": etapa,
            "datos_parciales_guardados": True
        }


def reconstruir_representacion(codigos_documento):
    resultado = actualizar_representacion()
    if not resultado.get("exito"):
        raise RuntimeError(
            resultado.get("mensaje", "No se pudo generar la representación del corpus")
        )
    for codigo in codigos_documento:
        actualizar_estado_documento(
            codigo,
            estado="procesado",
            etapa="completo"
        )
    return resultado


async def procesar_lote_documentos(
    archivos: AsyncIterable[tuple[str, bytes]],
):
    resultados = []
    documentos_para_vectorizar = []

    async for nombre, contenido in archivos:
        resultado = {"archivo": nombre, "exito": False}
        resultados.append(resultado)

        if not nombre.lower().endswith(".pdf"):
            resultado["error"] = "Solo se permiten archivos PDF"
            resultado["etapa_fallida"] = "validacion"
            continue

        if not validar_integridad_pdf(contenido):
            resultado["error"] = "El archivo PDF está dañado o no es válido"
            resultado["etapa_fallida"] = "validacion"
            continue

        id_doc = generar_nuevo_codigo()
        resultado["id_documento"] = id_doc
        registrado = False
        try:
            guardar_pdf(id_doc, nombre, contenido)
            registrado = True
        except DocumentoDuplicadoError as error:
            resultado.pop("id_documento", None)
            resultado.update({
                "error": str(error),
                "etapa_fallida": "guardado",
                "id_documento_existente": error.codigo,
                "documento_inactivo": not error.activo,
                "acciones_disponibles": (
                    ["consultar", "reprocesar"]
                    if error.activo
                    else ["reactivar", "reactivar_y_reprocesar"]
                ),
            })
            continue
        except Exception as error:
            resultado["error"] = str(error)
            resultado["etapa_fallida"] = "guardado"
            continue

        resultado_procesamiento = procesar_etapas_documento(id_doc, contenido)
        if not resultado_procesamiento["exito"]:
            resultado.update(resultado_procesamiento)
            resultado["datos_parciales_guardados"] = registrado
            continue

        resultado["palabras_clave"] = resultado_procesamiento["palabras_clave"]
        resultado["clasificacion"] = resultado_procesamiento.get(
            "clasificacion"
        )
        documentos_para_vectorizar.append((id_doc, resultado))

    resultado_representacion = None
    if documentos_para_vectorizar:
        try:
            resultado_representacion = reconstruir_representacion(
                [id_doc for id_doc, _ in documentos_para_vectorizar]
            )
            for _, resultado in documentos_para_vectorizar:
                resultado["exito"] = True
        except Exception as error:
            for id_doc, resultado in documentos_para_vectorizar:
                actualizar_estado_documento(
                    id_doc,
                    estado="error",
                    etapa="representacion",
                    error=str(error),
                )
                resultado["error"] = str(error)
                resultado["etapa_fallida"] = "representacion"
                resultado["datos_parciales_guardados"] = True

    return {
        "mensaje": "Procesamiento por lotes finalizado",
        "total": len(resultados),
        "exitosos": sum(1 for resultado in resultados if resultado["exito"]),
        "fallidos": sum(1 for resultado in resultados if not resultado["exito"]),
        "representacion": resultado_representacion,
        "resultados": resultados,
    }


def reprocesar_documento_service(codigo):
    documento = obtener_pdf_documento(codigo)
    if documento is None:
        raise DocumentoNoEncontradoError(codigo)

    nombre_original, contenido_pdf, activo = documento
    if not activo:
        raise DocumentoInactivoError(codigo)
    resultado = procesar_etapas_documento(codigo, contenido_pdf)
    if not resultado["exito"]:
        return {
            "mensaje": "No se pudo reprocesar el documento",
            "id_documento": codigo,
            "archivo": nombre_original,
            **resultado,
        }

    try:
        representacion = reconstruir_representacion([codigo])
    except Exception as error:
        actualizar_estado_documento(
            codigo,
            estado="error",
            etapa="representacion",
            error=str(error),
        )
        return {
            "mensaje": "El documento se reprocesó, pero falló la representación",
            "id_documento": codigo,
            "archivo": nombre_original,
            "exito": False,
            "etapa_fallida": "representacion",
            "datos_parciales_guardados": True,
            "error": str(error),
        }

    return {
        "mensaje": "Documento reprocesado correctamente",
        "id_documento": codigo,
        "archivo": nombre_original,
        "exito": True,
        "palabras_clave": resultado["palabras_clave"],
        "clasificacion": resultado.get("clasificacion"),
        "representacion": representacion,
    }

