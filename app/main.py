from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.openapi.utils import get_openapi
from app.services.carga_service import guardar_pdf, actualizar_estado_documento
from app.database.db import generar_nuevo_codigo
from app.services.validacion_service import validar_integridad_pdf
from app.services.texto_service import procesar_texto_documento
from app.services.representacion_service import actualizar_representacion

app = FastAPI()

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
        etapa = "guardado"
        try:
            guardar_pdf(id_doc, nombre, contenido)
            registrado = True
            etapa = "extraccion_preprocesamiento"
            actualizar_estado_documento(
                id_doc,
                estado="procesando",
                etapa=etapa
            )
            resultado_texto = procesar_texto_documento(id_doc, contenido)

            if not resultado_texto.get("exito"):
                error = resultado_texto.get(
                    "error",
                    "No se pudo extraer texto del documento"
                )
                actualizar_estado_documento(
                    id_doc,
                    estado="error",
                    etapa="extraccion",
                    error=error
                )
                resultado["error"] = error
                resultado["etapa_fallida"] = "extraccion"
                resultado["datos_parciales_guardados"] = True
                continue

            resultado["palabras_clave"] = resultado_texto.get("palabras_clave", [])
            etapa = "representacion"
            actualizar_estado_documento(
                id_doc,
                estado="preprocesado",
                etapa=etapa
            )
            documentos_para_vectorizar.append((id_doc, resultado))
        except Exception as error:
            if registrado:
                actualizar_estado_documento(
                    id_doc,
                    estado="error",
                    etapa=etapa,
                    error=str(error)
                )
                resultado["datos_parciales_guardados"] = True
            resultado["error"] = str(error)
            resultado["etapa_fallida"] = etapa
            continue

    resultado_representacion = None
    if documentos_para_vectorizar:
        try:
            resultado_representacion = actualizar_representacion()
            if not resultado_representacion.get("exito"):
                raise RuntimeError(
                    resultado_representacion.get(
                        "mensaje",
                        "No se pudo generar la representación del corpus"
                    )
                )

            for id_doc, resultado in documentos_para_vectorizar:
                actualizar_estado_documento(
                    id_doc,
                    estado="procesado",
                    etapa="completo"
                )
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