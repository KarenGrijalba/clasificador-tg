"""Lógica de consulta del chatbot basada en búsqueda textual."""

from app.database.repositories.chatbot_repository import buscar_trabajos_chatbot
from app.models.chatbot import (
    ChatbotConsultaRequest,
    ChatbotConsultaResponse,
    ChatbotTrabajoResponse,
)


def consultar_trabajos(request: ChatbotConsultaRequest) -> ChatbotConsultaResponse:
    trabajos = buscar_trabajos_chatbot(
        request.consulta,
        request.palabras_clave,
        request.categoria,
        request.anio,
        request.limite,
    )
    return ChatbotConsultaResponse(
        resultados=[
            ChatbotTrabajoResponse(**trabajo)
            for trabajo in trabajos
        ]
    )
