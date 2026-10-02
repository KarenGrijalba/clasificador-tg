# Servicio para extraer y guardar texto de documentos en PostgreSQL.

from app.database.db import guardar_texto_documento
from app.services.extraccion_service import extraer_texto_pdf
from app.services.preprocesamiento_service import procesar_texto, guardar_pln
from app.services.carga_service import actualizar_metadata_documento


def procesar_texto_documento(id_documento, contenido_pdf):
    resultado = extraer_texto_pdf(contenido_pdf)

    if not resultado["exito"]:
        return resultado

    nuevo_registro = {
        "id_documento": id_documento,
        "texto_extraido": resultado["texto_crudo"],
        "texto_limpio": resultado["texto_limpio"]
    }

    guardar_texto_documento(
        id_documento,
        nuevo_registro["texto_extraido"],
        nuevo_registro["texto_limpio"]
    )
    
    actualizar_metadata_documento(
        id_documento=id_documento,
        titulo_tg=resultado["titulo_tg"],
        autores=resultado["autores"],
        anio=resultado["anio"],
        palabras_clave=resultado["palabras_clave"]
    )

    # Preprocesa el texto extraído.
    resultado_pln = procesar_texto(
        id_documento,
        nuevo_registro["texto_limpio"]
    )

    guardar_pln(resultado_pln)

    return {
        "exito": True,
        "texto": nuevo_registro,
        "pln": resultado_pln,
        "palabras_clave": resultado["palabras_clave"]
    }


