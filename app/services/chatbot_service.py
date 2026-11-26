"""Lógica de consulta del chatbot basada en búsqueda textual."""

import re
import unicodedata

from app.database.repositories.chatbot_repository import (
    buscar_trabajos_chatbot,
    listar_nombres_categorias_activas,
)
from app.models.chatbot import (
    ChatbotConsultaRequest,
    ChatbotConsultaResponse,
    ChatbotTrabajoResponse,
)


def _normalizar_token(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(
        caracter
        for caracter in descompuesto
        if not unicodedata.combining(caracter)
    )


def _buscar_categoria_mencionada(
    consulta: str,
    categorias_activas: list[str],
) -> tuple[str | None, str]:
    tokens_consulta = [
        (
            _normalizar_token(coincidencia.group()),
            coincidencia.start(),
            coincidencia.end(),
        )
        for coincidencia in re.finditer(r"\w+", consulta, re.UNICODE)
    ]
    coincidencias: list[tuple[str, list[str], list[tuple[int, int]]]] = []

    for categoria in categorias_activas:
        tokens_categoria = [
            _normalizar_token(coincidencia.group())
            for coincidencia in re.finditer(r"\w+", categoria, re.UNICODE)
        ]
        if not tokens_categoria or len(tokens_categoria) > len(tokens_consulta):
            continue

        posiciones = [
            inicio
            for inicio in range(len(tokens_consulta) - len(tokens_categoria) + 1)
            if [
                token[0]
                for token in tokens_consulta[
                    inicio : inicio + len(tokens_categoria)
                ]
            ]
            == tokens_categoria
        ]
        if posiciones:
            spans = [
                (
                    tokens_consulta[inicio][1],
                    tokens_consulta[inicio + len(tokens_categoria) - 1][2],
                )
                for inicio in posiciones
            ]
            coincidencias.append((categoria, tokens_categoria, spans))

    if not coincidencias:
        return None, consulta

    longitud_maxima = max(len(tokens) for _, tokens, _ in coincidencias)
    coincidencias_mas_especificas = [
        coincidencia
        for coincidencia in coincidencias
        if len(coincidencia[1]) == longitud_maxima
    ]
    if len(coincidencias_mas_especificas) != 1:
        return None, consulta

    categoria, _, spans = coincidencias_mas_especificas[0]
    consulta_sin_categoria = consulta
    for inicio, fin in reversed(spans):
        consulta_sin_categoria = (
            consulta_sin_categoria[:inicio]
            + " "
            + consulta_sin_categoria[fin:]
        )
    return categoria, consulta_sin_categoria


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
    request_consulta = request
    if request.categoria is None:
        categoria_mencionada, consulta_sin_categoria = (
            _buscar_categoria_mencionada(
                request.consulta,
                listar_nombres_categorias_activas(),
            )
        )
        if categoria_mencionada is not None:
            request_consulta = request.model_copy(
                update={
                    "consulta": consulta_sin_categoria,
                    "categoria": categoria_mencionada,
                }
            )

    consulta, anio = _preparar_consulta(request_consulta)
    trabajos, total_resultados = buscar_trabajos_chatbot(
        consulta,
        request_consulta.palabras_clave,
        request_consulta.categoria,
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
