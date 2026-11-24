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

        actualizar_estado_documento(
            id_documento,
            estado="procesado",
            etapa="completo",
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


def _registrar_documento_para_procesamiento(nombre, contenido):
    resultado = {"archivo": nombre, "exito": False}
    if not nombre.lower().endswith(".pdf"):
        resultado["error"] = "Solo se permiten archivos PDF"
        resultado["etapa_fallida"] = "validacion"
        return resultado, None

    if not validar_integridad_pdf(contenido):
        resultado["error"] = "El archivo PDF está dañado o no es válido"
        resultado["etapa_fallida"] = "validacion"
        return resultado, None

    id_documento = generar_nuevo_codigo()
    try:
        guardar_pdf(id_documento, nombre, contenido)
    except DocumentoDuplicadoError as error:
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
        return resultado, None
    except Exception as error:
        resultado["error"] = str(error)
        resultado["etapa_fallida"] = "guardado"
        return resultado, None

    resultado["id_documento"] = id_documento
    return resultado, (id_documento, nombre, contenido)


def _procesar_documentos_registrados(documentos, resultados):
    for (id_documento, _nombre, contenido), resultado in zip(
        documentos,
        resultados,
    ):
        resultado_procesamiento = procesar_etapas_documento(
            id_documento,
            contenido,
        )
        if not resultado_procesamiento["exito"]:
            resultado.update(resultado_procesamiento)
            resultado["datos_parciales_guardados"] = True
            continue

        resultado["palabras_clave"] = resultado_procesamiento["palabras_clave"]
        resultado["clasificacion"] = resultado_procesamiento.get(
            "clasificacion"
        )
        resultado["exito"] = True
    return None


def registrar_lote_documentos(archivos):
    resultados = []
    documentos_registrados = []
    for nombre, contenido in archivos:
        resultado, documento = _registrar_documento_para_procesamiento(
            nombre,
            contenido,
        )
        resultado["aceptado"] = documento is not None
        resultados.append(resultado)
        if documento is not None:
            documentos_registrados.append(documento)
    return resultados, documentos_registrados


def procesar_documentos_registrados(codigos):
    documentos = []
    resultados = []
    for codigo in codigos:
        documento = obtener_pdf_documento(codigo)
        if documento is None:
            continue
        nombre, contenido, activo = documento
        if not activo:
            continue
        documentos.append((codigo, nombre, contenido))
        resultados.append({"archivo": nombre, "exito": False})
    _procesar_documentos_registrados(documentos, resultados)


async def procesar_lote_documentos(
    archivos: AsyncIterable[tuple[str, bytes]],
):
    resultados = []
    documentos_registrados = []

    async for nombre, contenido in archivos:
        resultado, documento = _registrar_documento_para_procesamiento(
            nombre,
            contenido,
        )
        resultados.append(resultado)
        if documento is not None:
            documentos_registrados.append(documento)

    resultados_registrados = [
        resultado
        for resultado in resultados
        if resultado.get("id_documento")
    ]
    _procesar_documentos_registrados(
        documentos_registrados,
        resultados_registrados,
    )

    return {
        "mensaje": "Procesamiento por lotes finalizado",
        "total": len(resultados),
        "exitosos": sum(1 for resultado in resultados if resultado["exito"]),
        "fallidos": sum(1 for resultado in resultados if not resultado["exito"]),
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

    return {
        "mensaje": "Documento reprocesado correctamente",
        "id_documento": codigo,
        "archivo": nombre_original,
        "exito": True,
        "palabras_clave": resultado["palabras_clave"],
        "clasificacion": resultado.get("clasificacion"),
    }

