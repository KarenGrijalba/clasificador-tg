"""Lógica de consulta del chatbot basada en búsqueda textual."""

import re

from app.database.repositories.chatbot_repository import buscar_trabajos_chatbot
from app.models.chatbot import (
    ChatbotConsultaRequest,
    ChatbotConsultaResponse,
    ChatbotTrabajoResponse,
)


_ANIO_EN_CONSULTA = re.compile(
    r"\b(?:(?:en|de|del|durante)\s+(?:el\s+)?(?:año|ano)?\s*"
    r"|(?:año|ano)\s+)(?P<anio>(?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_PALABRAS_DE_INTENCION = re.compile(
    r"\btrabajos?\s+de\s+grado\b"
    r"|\b(?:qué|que|hay|existen|dame|quiero|necesito|"
    r"mu[eé]strame|muestra|mostrar|lista|listar|busca|buscar|"
    r"consulta|consultar|trabajos?|publicad[oa]s?|publicadas?|"
    r"en|el|la|los|las|del|durante|año|ano|de|sobre|por|favor)\b",
    re.IGNORECASE,
)


def _preparar_consulta(request: ChatbotConsultaRequest) -> tuple[str, int | None]:
    anio = request.anio
    anios_mencionados = {
        int(coincidencia.group("anio"))
        for coincidencia in _ANIO_EN_CONSULTA.finditer(request.consulta)
    }
    if anio is None and len(anios_mencionados) == 1:
        anio = anios_mencionados.pop()

    consulta = request.consulta
    hay_filtros = (
        anio is not None
        or request.categoria is not None
        or bool(request.palabras_clave)
    )
    if hay_filtros:
        if anio is not None:
            consulta = _ANIO_EN_CONSULTA.sub(
                lambda coincidencia: (
                    " "
                    if int(coincidencia.group("anio")) == anio
                    else coincidencia.group(0)
                ),
                consulta,
            )
            consulta = re.sub(rf"\b{anio}\b", " ", consulta)
        consulta = _PALABRAS_DE_INTENCION.sub(" ", consulta)
        consulta = re.sub(r"[^\w\s]", " ", consulta)
        consulta = " ".join(consulta.split())

    return consulta, anio


def consultar_trabajos(request: ChatbotConsultaRequest) -> ChatbotConsultaResponse:
    consulta, anio = _preparar_consulta(request)
    trabajos, total_resultados = buscar_trabajos_chatbot(
        consulta,
        request.palabras_clave,
        request.categoria,
        anio,
        request.limite,
        request.pagina,
    )
    return ChatbotConsultaResponse(
        resultados=[
            ChatbotTrabajoResponse(**trabajo)
            for trabajo in trabajos
        ],
        total_resultados=(
            total_resultados if total_resultados <= 30 else None
        ),
        pagina=request.pagina,
        hay_mas=(request.pagina + 1) * request.limite < total_resultados,
        puede_mostrar_mas=(
            request.pagina < 2
            and (request.pagina + 1) * request.limite < total_resultados
        ),
    )
