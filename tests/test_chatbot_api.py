import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.models.chatbot import ChatbotConsultaResponse


class ChatbotApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_requires_service_key_and_returns_search_results(self):
        payload = {"consulta": "redes neuronales"}
        response_body = ChatbotConsultaResponse(
            resultados=[],
            total_resultados=0,
            pagina=0,
            hay_mas=False,
            puede_mostrar_mas=False,
        )

        with patch.dict(os.environ, {"BOTPRESS_API_KEY": "test-key"}, clear=False):
            missing_key = self.client.post("/chatbot/consultar", json=payload)
            invalid_key = self.client.post(
                "/chatbot/consultar",
                json=payload,
                headers={"X-Botpress-API-Key": "wrong-key"},
            )
            with patch(
                "app.api.routers.chatbot.consultar_trabajos",
                return_value=response_body,
            ):
                valid_key = self.client.post(
                    "/chatbot/consultar",
                    json=payload,
                    headers={"X-Botpress-API-Key": "test-key"},
                )

        self.assertEqual(missing_key.status_code, 401)
        self.assertEqual(invalid_key.status_code, 401)
        self.assertEqual(valid_key.status_code, 200)
        self.assertEqual(valid_key.json(), {
            "resultados": [],
            "total_resultados": 0,
            "pagina": 0,
            "hay_mas": False,
            "puede_mostrar_mas": False,
        })

    def test_fails_explicitly_when_service_key_is_not_configured(self):
        with patch.dict(os.environ, {"BOTPRESS_API_KEY": ""}, clear=False):
            response = self.client.post(
                "/chatbot/consultar",
                json={"consulta": "redes neuronales"},
            )

        self.assertEqual(response.status_code, 503)

    def test_endpoint_applies_search_filters_and_returns_backend_results(self):
        resultado = {
            "id_documento": 42,
            "codigo": "TG-3743-0042",
            "titulo": "Procesamiento de lenguaje natural",
            "categoria": "Inteligencia artificial",
            "anio": 2021,
        }
        with (
            patch.dict(os.environ, {"BOTPRESS_API_KEY": "test-key"}, clear=False),
            patch(
                "app.services.chatbot_service.listar_nombres_categorias_activas",
                return_value=[],
            ),
            patch(
                "app.services.chatbot_service.buscar_trabajos_chatbot",
                return_value=([resultado], 1),
            ) as buscar,
        ):
            response = self.client.post(
                "/chatbot/consultar",
                json={
                    "consulta": (
                        "trabajos de grado sobre procesamiento de lenguaje "
                        "natural en 2021"
                    ),
                },
                headers={"X-Botpress-API-Key": "test-key"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resultados"], [resultado])
        self.assertEqual(response.json()["total_resultados"], 1)
        buscar.assert_called_once_with(
            "procesamiento lenguaje natural",
            [],
            None,
            2021,
            10,
            0,
        )


if __name__ == "__main__":
    unittest.main()
