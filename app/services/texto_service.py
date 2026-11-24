# Servicio para guardar el resultado de extracción en PostgreSQL.

from app.database.repositories.texto_repository import guardar_texto_documento
from app.services.carga_service import actualizar_metadata_documento


def guardar_resultado_extraccion(id_documento, resultado_extraccion):
    """Guarda el texto y los metadatos extraídos para un documento."""
    guardar_texto_documento(
        id_documento,
        resultado_extraccion["texto_crudo"],
        resultado_extraccion["texto_limpio"]
    )

    actualizar_metadata_documento(
        id_documento=id_documento,
        titulo_tg=resultado_extraccion["titulo_tg"],
        autores=resultado_extraccion["autores"],
        anio=resultado_extraccion["anio"],
        palabras_clave=resultado_extraccion["palabras_clave"],
        resumen=resultado_extraccion.get("resumen"),
    )


