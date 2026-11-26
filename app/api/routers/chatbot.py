"""Endpoint de consulta de trabajos para Botpress."""

from fastapi import APIRouter, Depends

from app.api.deps import botpress_api_key_requerida
from app.models.chatbot import ChatbotConsultaRequest, ChatbotConsultaResponse
from app.services.chatbot_service import consultar_trabajos


router = APIRouter(prefix="/chatbot", tags=["chatbot"])


@router.post(
    "/consultar",
    response_model=ChatbotConsultaResponse,
    dependencies=[Depends(botpress_api_key_requerida)],
)
def consultar_trabajos_endpoint(
    request: ChatbotConsultaRequest,
) -> ChatbotConsultaResponse:
    return consultar_trabajos(request)
