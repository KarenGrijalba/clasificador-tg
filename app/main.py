from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.openapi.utils import get_openapi
from app.services.carga_service import guardar_pdf, actualizar_estado_documento
from app.database.db import generar_nuevo_codigo, obtener_pdf_documento
from app.services.validacion_service import validar_integridad_pdf
from app.services.extraccion_service import extraer_texto_pdf
from app.services.texto_service import guardar_resultado_extraccion
from app.services.preprocesamiento_service import procesar_texto, guardar_pln
from app.services.representacion_service import actualizar_representacion

app = FastAPI()


def _procesar_etapas_documento(id_documento, contenido_pdf):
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
            "palabras_clave": resultado_extraccion.get("palabras_clave", [])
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


def _reconstruir_representacion(codigos_documento):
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

@app.get("/")
def inicio():
    return {
        "mensaje": "Sistema de clasificación de trabajos de grado"
    }


@app.post("/documentos")
async def cargar_documento(
    documentos: list[UploadFile] = File(..., alias="archivo")
):
    if not documentos:
        raise HTTPException(
            status_code=400,
            detail="Debes enviar al menos un archivo PDF"
        )

    resultados = []
    documentos_para_vectorizar = []

    for documento in documentos:
        nombre = documento.filename or ""
        resultado = {"archivo": nombre, "exito": False}
        resultados.append(resultado)

        if not nombre.lower().endswith(".pdf"):
            resultado["error"] = "Solo se permiten archivos PDF"
            resultado["etapa_fallida"] = "validacion"
            continue

        contenido = await documento.read()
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
        except Exception as error:
            resultado["error"] = str(error)
            resultado["etapa_fallida"] = "guardado"
            continue

        resultado_procesamiento = _procesar_etapas_documento(id_doc, contenido)
        if not resultado_procesamiento["exito"]:
            resultado.update(resultado_procesamiento)
            resultado["datos_parciales_guardados"] = registrado
            continue

        resultado["palabras_clave"] = resultado_procesamiento["palabras_clave"]
        documentos_para_vectorizar.append((id_doc, resultado))

    resultado_representacion = None
    if documentos_para_vectorizar:
        try:
            resultado_representacion = _reconstruir_representacion(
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
                    error=str(error)
                )
                resultado["error"] = str(error)
                resultado["etapa_fallida"] = "representacion"
                resultado["datos_parciales_guardados"] = True

    return {
        "mensaje": "Procesamiento por lotes finalizado",
        "total": len(documentos),
        "exitosos": sum(1 for resultado in resultados if resultado["exito"]),
        "fallidos": sum(1 for resultado in resultados if not resultado["exito"]),
        "representacion": resultado_representacion,
        "resultados": resultados
    }


@app.post("/documentos/{codigo}/reprocesar")
def reprocesar_documento(codigo: str):
    documento = obtener_pdf_documento(codigo)
    if documento is None:
        raise HTTPException(
            status_code=404,
            detail=f"No existe el documento {codigo}"
        )

    nombre_original, contenido_pdf = documento
    resultado = _procesar_etapas_documento(codigo, contenido_pdf)
    if not resultado["exito"]:
        return {
            "mensaje": "No se pudo reprocesar el documento",
            "id_documento": codigo,
            "archivo": nombre_original,
            **resultado
        }

    try:
        representacion = _reconstruir_representacion([codigo])
    except Exception as error:
        actualizar_estado_documento(
            codigo,
            estado="error",
            etapa="representacion",
            error=str(error)
        )
        return {
            "mensaje": "El documento se reprocesó, pero falló la representación",
            "id_documento": codigo,
            "archivo": nombre_original,
            "exito": False,
            "etapa_fallida": "representacion",
            "datos_parciales_guardados": True,
            "error": str(error)
        }

    return {
        "mensaje": "Documento reprocesado correctamente",
        "id_documento": codigo,
        "archivo": nombre_original,
        "exito": True,
        "palabras_clave": resultado["palabras_clave"],
        "representacion": representacion
    }


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        openapi_version="3.0.3"
    )
    request_schema = schema["paths"]["/documentos"]["post"]["requestBody"][
        "content"
    ]["multipart/form-data"]["schema"]
    component_name = request_schema["$ref"].rsplit("/", 1)[-1]
    file_array = schema["components"]["schemas"][component_name]["properties"]["archivo"]
    file_array["items"].pop("contentMediaType", None)
    file_array["items"]["format"] = "binary"

    app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi